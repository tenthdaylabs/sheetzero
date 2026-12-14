"""SVG and PNG for every plan of a run, a contact sheet per run, and the five-plan sheet for the human review.

  python3 make_pictures.py RUN [RUN ...]
"""
import glob
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from b2l import draw  # noqa: E402


def run_pictures(run, all_solutions=False):
    rdir = os.path.join(HERE, "results", run)
    pdir = os.path.join(HERE, "pictures", run)
    items = []
    for p in sorted(glob.glob(os.path.join(rdir, "[!_]*.json"))):
        r = json.load(open(p))
        if not r["plans"]:
            continue
        idx = range(len(r["plans"])) if all_solutions else [r.get("best", 0)]
        for i in idx:
            plan = r["plans"][i]
            hf = plan["check"]["hard_failures"]
            title = "%s  route %s  plan %d  %s" % (r["brief"], r["route"], i + 1, "no hard failures" if hf == 0 else "%d hard failure(s)" % hf)
            sub = "%s; model %s" % (r.get("brief_text", ""), r["model"])
            svg = draw.write(plan, os.path.join(pdir, "%s_plan%d.svg" % (r["brief"], i + 1)), title, sub)
            png = draw.to_png(svg, svg[:-4] + ".png")
            items.append((png, "%s plan %d: %s" % (r["brief"], i + 1, "pass" if hf == 0 else "FAIL " + ",".join(c["id"] for c in plan["check"]["checks"] if not c["pass"]))))
    if items:
        draw.contact_sheet(items, os.path.join(HERE, "pictures", "contact_%s.png" % run), cols=4, title="Run %s: chosen plan per brief" % run)
    return items




def five_sheet(run, seed=20261213, k=5):
    """Five passing plans picked at random with a fixed seed, on one sheet, for the drafter's 'edit, not redraw' review."""
    rdir = os.path.join(HERE, "results", run)
    passing = []
    for p in sorted(glob.glob(os.path.join(rdir, "T*.json"))):
        r = json.load(open(p))
        if r["status"] == "pass":
            passing.append(r)
    rng = random.Random(seed)
    pick = sorted(rng.sample(passing, min(k, len(passing))), key=lambda r: r["brief"])
    items = []
    for r in pick:
        bi = r.get("best", 0)
        png = os.path.join(HERE, "pictures", run, "%s_plan%d.png" % (r["brief"], bi + 1))
        if not os.path.exists(png):
            svg = draw.write(r["plans"][bi], png[:-4] + ".svg", "%s route %s" % (r["brief"], r["route"]), "")
            draw.to_png(svg, png)
        items.append((png, "%s (plan %d): edit or redraw?" % (r["brief"], bi + 1)))
    out = os.path.join(HERE, "pictures", "review_five_%s.png" % run)
    draw.contact_sheet(items, out, cols=3, cell_w=700, title="Five plans picked at random (seed %d) from run %s, for a drafter: 'edit, not redraw'?" % (seed, run))
    return out, [r["brief"] for r in pick]


if __name__ == "__main__":
    for run in sys.argv[1:]:
        print(run, len(run_pictures(run, all_solutions=True)))
        print(five_sheet(run))
