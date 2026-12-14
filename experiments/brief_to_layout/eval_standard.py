"""The standard room list (written by code, no model) through the product pipeline on a test set. No model calls.

  python3 eval_standard.py test|test2
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, REPO)
from shared import rules  # noqa: E402
from shared.layout import design  # noqa: E402


def main(set_name):
    briefs = json.load(open(os.path.join(HERE, "briefs", "briefs_%s.json" % set_name)))
    out_p = os.path.join(HERE, "results", "standard_%s.json" % set_name)
    rows = json.load(open(out_p)) if os.path.exists(out_p) else {}
    for raw in briefs:
        if raw["id"] in rows:
            continue
        t0 = time.time()
        res, specs = design.run(raw, "standard", rules_validate=rules.validate)
        p = res["plans"][0] if res["plans"] else None
        fl = raw.get("floors", 1)
        row = {"status": res["status"], "reasons": res["reasons"][:3], "floors": fl, "seconds": round(time.time() - t0, 1),
               "first_s": p["solver_seconds"] if p else None, "relaxed": p["relaxed"] if p else None, "plans": len(res["plans"])}
        row["pass_10s_floor"] = bool(p and p["solver_seconds"] is not None and p["solver_seconds"] <= 10 * fl)
        row["pass_60s"] = bool(p and p["solver_seconds"] is not None and p["solver_seconds"] <= 60)
        rows[raw["id"]] = row
        json.dump(rows, open(out_p, "w"), indent=1)
        print(raw["id"], row, flush=True)
    n = len(rows)
    print("standard room list on %s: %d briefs; drawn %d; within 10 s/floor %d; within 60 s %d; refused %d; conflict %d; undecided %d" % (
        set_name, n, sum(r["status"] == "plans" for r in rows.values()), sum(r["pass_10s_floor"] for r in rows.values()),
        sum(r["pass_60s"] for r in rows.values()), sum(r["status"] == "refused" for r in rows.values()),
        sum(r["status"] == "conflict" for r in rows.values()), sum(r["status"] == "undecided" for r in rows.values())))


if __name__ == "__main__":
    main(sys.argv[1])
