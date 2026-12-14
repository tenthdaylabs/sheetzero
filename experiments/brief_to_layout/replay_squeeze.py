"""An estimate, not a run: the saved programmes of a route A run, with the area minimums of an over-budget floor
lowered by code (in proportion, never below the clear national minimums with walls) before the solver.
It shows what a repair round that obeys the area budget could reach. No model calls.

  python3 replay_squeeze.py A-test-1 A-test-1-squeeze
"""
import copy
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from b2l import feasibility, pipeline, programme as progmod, solver  # noqa: E402
from b2l.packs import PackError  # noqa: E402
from b2l.routes import _parse  # noqa: E402


def squeeze(b, prog, bld):
    fw = solver.footprint_width(b, prog, bld)
    lim = solver.inner_limits(b, bld)
    cap = fw * lim["h"] / 1e6
    notes = []
    for f, (lo, hi) in enumerate(solver.floor_areas(b, prog)):
        if lo <= cap:
            continue
        core = 0.0
        if b["floors"] == 2 and b["stair"] != "none":
            s, l, _ = solver.stair_gross(b)
            core = s * l / 1e6
        rooms = [r for r in prog["rooms"] if r["floor"] == f]
        floor_min = {r["id"]: solver.gross_min_m2(r["type"], b, max(1, b["cars"])) for r in rooms}
        slack = sum(max(0.0, r["area_min_m2"] - floor_min[r["id"]]) for r in rooms)
        excess = lo - cap + 0.3
        if slack <= excess:
            notes.append("floor %d cannot be squeezed (needs %.1f m2 less, only %.1f m2 above the minimums)" % (f, excess, slack))
            continue
        k = excess / slack
        for r in rooms:
            extra = max(0.0, r["area_min_m2"] - floor_min[r["id"]])
            r["area_min_m2"] = round(r["area_min_m2"] - k * extra, 2)
            r["area_max_m2"] = max(r["area_max_m2"], r["area_min_m2"] + 1.0)
        notes.append("floor %d area minimums lowered by %.1f m2 in all" % (f, excess))
    return prog, notes


def main(run, out_run):
    briefs = json.load(open(os.path.join(HERE, "briefs", "briefs_test.json")))
    odir = os.path.join(HERE, "results", out_run)
    os.makedirs(odir, exist_ok=True)
    for raw in briefs:
        p = os.path.join(odir, raw["id"] + ".json")
        if os.path.exists(p):
            continue
        res = {"brief": raw["id"], "route": "A", "model": "replay+squeeze", "estimate": True, "status": "fail", "plans": [], "rounds": [],
               "calls": [], "conflicts": [], "usd": 0.0, "tokens_in": 0, "tokens_out": 0, "seconds_total": 0.0}
        try:
            b, sb, bld = pipeline.site(raw)
        except PackError as e:
            res.update(status="conflict", conflicts=[{"name": "pack:no_row", "text": str(e)}])
            json.dump(res, open(p, "w"))
            print(raw["id"], "conflict (no rule row)")
            continue
        fz = feasibility.check(b, bld)
        if fz:
            res.update(status="conflict", conflicts=[{"name": fz["name"], "text": fz["text"]}], plain=[fz["text"]])
            json.dump(res, open(p, "w"))
            print(raw["id"], "conflict (brief too small)")
            continue
        files = sorted(glob.glob(os.path.join(HERE, "traces", run, raw["id"] + "_r*.json")), key=lambda q: int(q.rsplit("_r", 1)[1][:-5]))
        for k, fpath in enumerate(files):
            prog, err = _parse(json.load(open(fpath))["result"]["content"])
            if err:
                continue
            prog0, issues, _ = progmod.check(prog, b)
            if issues:
                res["rounds"].append({"round": k, "problems": issues})
                continue
            prog1, notes = squeeze(b, copy.deepcopy(prog0), bld)
            out = pipeline.from_programme(raw, prog1, limit_per_floor=10)
            info = {"round": k, "squeeze": notes, "problems": out["programme_issues"]}
            if out["solve"]:
                info["solve"] = out["solve"]["status"]
                info["plain"] = out["solve"].get("plain")
            res["rounds"].append(info)
            if out["plans"]:
                res["plans"] = out["plans"]
                res["best"] = 0
                if out["plans"][0]["check"]["hard_failures"] == 0:
                    res["status"] = "pass"
                    break
            elif out["solve"] and out["solve"]["status"] == "conflict":
                res["status"] = "conflict"
                res["conflicts"] = out["solve"]["conflicts"]
                res["plain"] = out["solve"].get("plain")
        json.dump(res, open(p, "w"))
        print(raw["id"], res["status"], [r.get("solve") for r in res["rounds"]], flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
