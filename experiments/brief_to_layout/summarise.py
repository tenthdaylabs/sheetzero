"""Tables for the report from the result files. No model calls.

  python3 summarise.py A-test-1 B-test-1 > results/summary.md
"""
import collections
import glob
import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from b2l import brief as B, packs  # noqa: E402
from b2l.rulesdata import MIN_SIZES, stair_box  # noqa: E402


def lower_bound(raw):
    """Is the brief impossible at the national minimum sizes by plain area arithmetic? (True / False / reason)"""
    try:
        b = B.load(raw)
        bld = packs.buildable(b, packs.setbacks(b))
    except Exception as e:
        return True, "rule pack: %s" % e
    if b["min_sizes"] != "national":
        return False, ""
    r = MIN_SIZES["rooms"]
    need = 0.0
    q = b["requested"]
    hab = sum(n for t, n in q.items() if t in MIN_SIZES["habitable_types"])
    need += r["habitable"]["first_area_m2"] + max(0, hab - 1) * r["habitable"]["other_area_m2"]
    need += q.get("kitchen", 0) * r["kitchen"]["area_m2"] + q.get("toilet", 0) * r["toilet"]["area_m2"]
    park = r["parking"]["stall_width_m"] * r["parking"]["stall_length_m"] * b["cars"]
    need += park
    stair = 0.0
    if b["floors"] == 2 and b["stair"] != "none":
        s, l, _ = stair_box(b["floor_h"])
        stair = s * l / 1e6
    avail = b["floors"] * (bld["w"] * bld["h"] / 1e6 - stair)
    if need > avail + 1e-6:
        return True, "requested rooms need at least %.1f m2 at the national minimums; %d floor(s) give %.1f m2" % (need, b["floors"], avail)
    return False, ""


def load(run):
    out = {}
    for p in glob.glob(os.path.join(HERE, "results", run, "[TS]*.json")):
        r = json.load(open(p))
        out[r["brief"]] = r
        r.setdefault("seconds_total", 0.0)
    return out


def chosen(r):
    if not r["plans"]:
        return None
    return r["plans"][r.get("best", 0)]


def columns(r, floors):
    """(pass within 10 s of solver time per floor, pass within 60 s of total solver time, relaxed?) for one brief result."""
    if r["status"] != "pass" or not r["plans"]:
        return False, False, False
    p = chosen(r)
    t = p.get("first_seconds")
    if t is None:
        return True, True, bool(p.get("relaxed"))
    return t <= 10 * floors + 1e-9, t <= 60 + 1e-9, bool(p.get("relaxed"))


def row(rs):
    n = len(rs)
    passed = sum(1 for r in rs if r["status"] == "pass")
    conf = sum(1 for r in rs if r["status"] == "conflict")
    usd = [r["usd"] for r in rs]
    secs = [r["seconds_total"] for r in rs]
    return n, passed, conf, sum(usd) / n if n else 0, statistics.median(secs) if secs else 0, max(secs) if secs else 0


def table(runs, briefs):
    keys = [("all", lambda b: "all"), ("rule pack", lambda b: b["rules"]["pack"]),
            ("plot", lambda b: "%sx%s %s" % (b["plot"]["width"], b["plot"]["depth"], b["plot"].get("unit", ""))),
            ("floors", lambda b: "G" if b["floors"] == 1 else "G+1"), ("bedrooms", lambda b: "%d bed" % b["bedrooms"])]
    lines = []
    for name, f in keys:
        lines.append("\n**By %s**\n" % name)
        lines.append("| %s | " % name + " | ".join("%s: drawn, 0 hard failures | %s: named conflicts | %s: USD per brief | %s: median s | %s: worst s" % (r, r, r, r, r) for r in runs) + " |")
        lines.append("|---" * (1 + 5 * len(runs)) + "|")
        groups = collections.OrderedDict()
        for bid in sorted(briefs):
            groups.setdefault(f(briefs[bid]), []).append(bid)
        for g, ids in groups.items():
            cells = []
            for run, res in runs.items():
                rs = [res[i] for i in ids if i in res]
                n, p, c, u, med, worst = row(rs)
                cells.append("%d / %d | %d | %.4f | %.0f | %.0f" % (p, n, c, u, med, worst))
            lines.append("| %s | " % g + " | ".join(cells) + " |")
    return "\n".join(lines)


def failures_by_check(res):
    c = collections.Counter()
    for r in res.values():
        p = chosen(r)
        if p and r["status"] != "pass":
            for ch in p["check"]["checks"]:
                if not ch["pass"]:
                    c[ch["id"]] += 1
    return c


def main(runs, set_name="test"):
    briefs = {b["id"]: b for b in json.load(open(os.path.join(HERE, "briefs", "briefs_%s.json" % set_name)))}
    data = collections.OrderedDict((r, load(r)) for r in runs)
    print("# Summary of runs: " + ", ".join(runs) + "\n")
    for run, res in data.items():
        rs = list(res.values())
        n, p, c, u, med, worst = row(rs) if rs else (0, 0, 0, 0, 0, 0)
        tin = sum(r["tokens_in"] for r in rs)
        tout = sum(r["tokens_out"] for r in rs)
        calls = sum(len(r["calls"]) for r in rs)
        cols = [columns(r, briefs[r["brief"]].get("floors", 1)) for r in rs]
        print("- **%s**: passes within 10 s of solver time per floor (the pass mark): **%d**; within 60 s of total solver time: **%d**; "
              "of these found with soft limits relaxed: %d (%s)" % (
                  run, sum(c[0] for c in cols), sum(c[1] for c in cols), sum(c[2] for c in cols),
                  ", ".join(r["brief"] for r, c in zip(rs, cols) if c[2]) or "none"))
        print("- **%s**: %d briefs run; drawn with zero hard failures %d; named conflicts %d (true: %d); other failures %d; "
              "USD %.4f in total (%.4f per brief), %d calls, %d tokens in, %d out; median %.0f s, worst %.0f s per brief (wall time, model and solver)." % (
                  run, n, p, c, sum(1 for r in rs if r["status"] == "conflict" and r.get("conflict_true")), n - p - c,
                  sum(r["usd"] for r in rs), u, calls, tin, tout, med, worst))
        fc = failures_by_check(res)
        if fc:
            print("  - hard failures in the chosen plan of failed briefs, by check: " + ", ".join("%s %d" % kv for kv in fc.most_common()))
        rounds = collections.Counter(len(r["calls"]) for r in rs)
        print("  - model calls per brief: " + ", ".join("%d calls: %d briefs" % kv for kv in sorted(rounds.items())))
    print(table(data, briefs))
    print("\n**Briefs impossible at the national minimum sizes by area alone (code arithmetic, no model):**\n")
    for bid in sorted(briefs):
        imp, why = lower_bound(briefs[bid])
        if imp:
            print("- %s: %s" % (bid, why))


if __name__ == "__main__":
    args = sys.argv[1:]
    set_name = "test"
    if args and args[0].startswith("--set="):
        set_name = args.pop(0)[6:]
    main(args, set_name)
