"""Bridge: turn a checked plan into a SheetZero spec.json and run the app's own rules and plan drawings on it.

  python3 bridge_spec.py RUN BRIEF_ID [BRIEF_ID ...]

Writes bridge/<BRIEF_ID>/spec.json, rules.json and one plan SVG per storey.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, REPO)

from shared.layout.bridge import to_spec  # noqa: E402


def main(run, ids, out_dir="bridge"):
    from shared import rules, drawings
    report = {}
    for bid in ids:
        r = json.load(open(os.path.join(HERE, "results", run, bid + ".json")))
        plan = r["plans"][r.get("best", 0)]
        spec = to_spec(plan, bid, None)
        out = os.path.join(HERE, out_dir, bid)
        os.makedirs(out, exist_ok=True)
        json.dump(spec, open(os.path.join(out, "spec.json"), "w"), indent=1)
        issues = rules.validate(spec)
        json.dump(issues, open(os.path.join(out, "rules.json"), "w"), indent=1, default=str)
        drawn = []
        for st in spec["storeys"]:
            try:
                svg = drawings.plan_svg(spec, st["name"])
                p = os.path.join(out, "plan_%s.svg" % st["name"])
                open(p, "w").write(svg if isinstance(svg, str) else svg[0])
                drawn.append(st["name"])
            except Exception as e:  # report, do not hide
                drawn.append("%s failed: %s" % (st["name"], e))
        lv = {}
        for i in issues if isinstance(issues, list) else []:
            lv[i.get("level", "?")] = lv.get(i.get("level", "?"), 0) + 1
        report[bid] = {"rule_issues_by_level": lv, "drawn": drawn,
                       "errors": [i for i in issues if isinstance(i, dict) and i.get("level") == "error"][:20],
                       "warnings": [i for i in issues if isinstance(i, dict) and i.get("level") == "warn"][:20]}
        print(bid, lv, drawn)
    json.dump(report, open(os.path.join(HERE, out_dir, "bridge_report.json"), "w"), indent=1, default=str)
    return report


if __name__ == "__main__":
    args = sys.argv[1:]
    out_dir = "bridge"
    if args and args[0].startswith("--out="):
        out_dir = args.pop(0)[6:]
    main(args[0], args[1:], out_dir)
