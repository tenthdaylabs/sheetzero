"""Solver speed with real walls, on saved programmes only (no model calls).

  python3 bench_speed.py CONFIG_NAME [--spare 0.15] [--set passing|all]

'passing' = the programme that passed in the A-test-1-walls replay (13 briefs); 'all' = for every brief that passes the
feasibility check, the first saved programme with no programme issue once spare area is left (see --spare).
Writes results/bench/<config>.json.
"""
import argparse
import copy
import glob
import json
import os
import statistics
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from b2l import feasibility, pipeline, programme as progmod, solver  # noqa: E402
from b2l.packs import PackError  # noqa: E402
from b2l.routes import _parse  # noqa: E402

CONFIGS = {
    "base": {},
    "gross": {"gross_bound": True},
    "hint": {"hint": True},
    "gross_hint": {"gross_bound": True, "hint": True},
    "gross_hint_sym": {"gross_bound": True, "hint": True, "symmetry": True},
    "gross_sym": {"gross_bound": True, "symmetry": True},
    "gross_hint_w1": {"gross_bound": True, "hint": True, "workers": 1},
    "gross2": {"gross_bound": True, "gross_width": True},
    "final": {"gross_bound": True, "gross_width": True, "total_s": 60},
    "base60": {"total_s": 60},
    "gross2_sym": {"gross_bound": True, "gross_width": True, "symmetry": True},
    "gross2_w1": {"gross_bound": True, "gross_width": True, "workers": 1},
}
DEFAULT = {"gross_bound": False, "gross_width": False, "total_s": 60, "hint": False, "hint_limit": 4.0, "workers": 2, "symmetry": False}


def saved_programmes(bid):
    files = sorted(glob.glob(os.path.join(HERE, "traces", "A-test-1", bid + "_r*.json")), key=lambda q: int(q.rsplit("_r", 1)[1][:-5]))
    out = []
    for f in files:
        p, err = _parse(json.load(open(f))["result"]["content"])
        if not err:
            out.append(p)
    return out


def leave_spare(b, prog, bld, spare):
    """Lower each floor's area minimums (in proportion to how far each is above its wall-aware minimum) until the floor's
    minimums use at most (1 - spare) of what the floor holds. Returns (programme, note) or (None, reason)."""
    prog = copy.deepcopy(prog)
    fw = solver.footprint_width(b, prog, bld)
    lim = solver.inner_limits(b, bld)
    cap = fw * lim["h"] / 1e6
    target = (1 - spare) * cap
    notes = []
    for f, (lo, hi) in enumerate(solver.floor_areas(b, prog)):
        if lo <= target:
            continue
        rooms = [r for r in prog["rooms"] if r["floor"] == f]
        gm = {r["id"]: solver.gross_min_m2(r["type"], b, max(1, b["cars"])) for r in rooms}
        slack = sum(max(0.0, r["area_min_m2"] - gm[r["id"]]) for r in rooms)
        need = lo - target
        if slack < need:
            return None, "floor %d: the rooms at their wall-aware minimums already use %.0f%% of the floor" % (f, 100 * (lo - slack) / cap)
        k = need / slack
        for r in rooms:
            r["area_min_m2"] = round(r["area_min_m2"] - k * max(0.0, r["area_min_m2"] - gm[r["id"]]), 2)
            r["area_max_m2"] = max(r["area_max_m2"], r["area_min_m2"] + 1.0)
        notes.append("floor %d minimums lowered by %.1f m2" % (f, need))
    return prog, "; ".join(notes)


def cases(which, spare):
    briefs = json.load(open(os.path.join(HERE, "briefs", "briefs_test.json")))
    out = []
    for raw in briefs:
        try:
            b, sb, bld = pipeline.site(raw)
        except PackError:
            continue
        if feasibility.check(b, bld):
            continue
        progs = saved_programmes(raw["id"])
        if which == "passing":
            r = json.load(open(os.path.join(HERE, "results", "A-test-1-walls", raw["id"] + ".json")))
            if r["status"] != "pass":
                continue
            prog = progs[len(r["rounds"]) - 1] if len(progs) >= len(r["rounds"]) else progs[-1]
            out.append((raw, prog, ""))
            continue
        chosen = None
        for p in progs:
            p0, issues, _ = progmod.check(p, b)
            if issues:
                continue
            p1, note = leave_spare(b, p0, bld, spare) if spare else (p0, "")
            if p1 is None:
                chosen = ("cannot", note)
                continue
            chosen = (p1, note)
            break
        if chosen:
            out.append((raw, chosen[0], chosen[1]))
    return out


def run(config, which, spare, limit=10):
    solver.OPTS.clear()
    solver.OPTS.update(DEFAULT)
    solver.OPTS.update(CONFIGS[config])
    solver.OPTS["no_explain"] = True  # conflicts are counted, not explained, here
    rows = []
    for raw, prog, note in cases(which, spare):
        if prog == "cannot":
            rows.append({"brief": raw["id"], "status": "cannot leave spare", "note": note})
            print(raw["id"], "cannot leave spare:", note, flush=True)
            continue
        t0 = time.time()
        o = pipeline.from_programme(raw, prog, limit_per_floor=limit, n_solutions=1)
        s = o["solve"] or {}
        pl = o["plans"][0] if o["plans"] else None
        floors = raw.get("floors", 1)
        row = {"brief": raw["id"], "floors": floors, "status": s.get("status") or "programme issue",
               "issues": o["programme_issues"][:2], "note": note,
               "first_s": pl["first_seconds"] if pl else None,
               "solver_s": round(sum(s.get("seconds") or [0]), 2), "wall_s": round(time.time() - t0, 1),
               "relaxed": bool(pl and pl.get("relaxed")), "hard": pl["check"]["hard_failures"] if pl else None}
        row["pass"] = bool(pl and row["hard"] == 0)
        row["pass_10s_floor"] = bool(row["pass"] and row["first_s"] is not None and row["first_s"] <= 10 * floors)
        row["pass_60s"] = bool(row["pass"] and row["first_s"] is not None and row["first_s"] <= 60)
        rows.append(row)
        print(row, flush=True)
    firsts = [r["first_s"] / r["floors"] for r in rows if r.get("first_s") is not None]
    summ = {"config": config, "set": which, "spare": spare, "n": len(rows), "pass": sum(r.get("pass", False) for r in rows),
            "pass_10s_per_floor": sum(r.get("pass_10s_floor", False) for r in rows), "pass_60s_total": sum(r.get("pass_60s", False) for r in rows),
            "relaxed": sum(r.get("relaxed", False) for r in rows),
            "median_first_s_per_floor": round(statistics.median(firsts), 2) if firsts else None,
            "worst_first_s_per_floor": round(max(firsts), 2) if firsts else None}
    os.makedirs(os.path.join(HERE, "results", "bench"), exist_ok=True)
    name = "%s_%s_spare%02d" % (config, which, int(round(spare * 100)))
    json.dump({"summary": summ, "rows": rows, "opts": dict(solver.OPTS)}, open(os.path.join(HERE, "results", "bench", name + ".json"), "w"), indent=1)
    print("SUMMARY", summ)
    return summ


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("config", choices=sorted(CONFIGS))
    ap.add_argument("--set", default="passing", choices=["passing", "all"])
    ap.add_argument("--spare", type=float, default=0.0)
    a = ap.parse_args()
    run(a.config, a.set, a.spare)
