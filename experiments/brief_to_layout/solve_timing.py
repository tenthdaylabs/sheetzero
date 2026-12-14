"""Solver timing on this machine (2 CPU cores): the last programme of every brief in a route A run, solved again
at a 10 s and a 30 s limit per floor. No model calls.

  python3 solve_timing.py A-test-1
"""
import glob
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from b2l import pipeline, programme as progmod, solver  # noqa: E402
from b2l.routes import _parse  # noqa: E402


def main(run, limits=(10, 30)):
    briefs = {b["id"]: b for b in json.load(open(os.path.join(HERE, "briefs", "briefs_test.json")))}
    out_p = os.path.join(HERE, "results", "timing_%s.json" % run)
    res = json.load(open(out_p)) if os.path.exists(out_p) else {}
    for bid, raw in briefs.items():
        if bid in res:
            continue
        files = sorted(glob.glob(os.path.join(HERE, "traces", run, bid + "_r*.json")), key=lambda p: int(p.rsplit("_r", 1)[1][:-5]))
        if not files:
            continue
        prog, err = _parse(json.load(open(files[-1]))["result"]["content"])
        if err:
            continue
        try:
            b, sb, bld = pipeline.site(raw)
        except Exception:
            continue
        prog, issues, _ = progmod.check(prog, b)
        if issues:
            res[bid] = {"programme_issues": len(issues)}
            continue
        row = {"floors": b["floors"]}
        for lim in limits:
            t0 = time.time()
            s = solver.solve(b, prog, bld, limit_per_floor=lim, n_solutions=1, core_check=False)
            row["limit_%d" % lim] = {"status": s["status"], "first_seconds": s.get("first_seconds"), "search_seconds": (s.get("seconds") or [None])[0], "wall_seconds": round(time.time() - t0, 2)}
        res[bid] = row
        print(bid, row, flush=True)
        json.dump(res, open(out_p, "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
