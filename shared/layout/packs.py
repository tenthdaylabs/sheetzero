"""Rule packs: setbacks and limits as data, one file per region. No region is named in this code."""
import json
import os

from . import DATA

PACK_DIR = os.path.join(DATA, "packs")
CONDITION_KEYS = ("plot_area_m2", "plot_width_m", "plot_depth_m", "road_width_m", "height_m")


class PackError(ValueError):
    pass


def available(pack_dir=PACK_DIR):
    return sorted(f[:-5] for f in os.listdir(pack_dir) if f.endswith(".json"))


def load(pack_id, pack_dir=PACK_DIR):
    if not isinstance(pack_id, str) or not pack_id.replace("_", "").isalnum():
        raise PackError("a pack id is letters, digits and underscores")
    path = os.path.join(pack_dir, pack_id + ".json")
    if not os.path.exists(path):
        raise PackError("no rule pack named %r (have: %s)" % (pack_id, ", ".join(available(pack_dir))))
    with open(path, encoding="utf-8") as f:
        pack = json.load(f)
    problems = validate(pack)
    if problems:
        raise PackError("pack %s: %s" % (pack_id, "; ".join(problems)))
    return pack


def validate(pack):
    p = []
    for k in ("id", "name", "verified", "sources", "setbacks"):
        if k not in pack:
            p.append("missing %s" % k)
    if pack.get("verified") is not False and pack.get("verified") is not True:
        p.append("verified must be true or false")
    srcs = pack.get("sources", {})
    for i, row in enumerate(pack.get("setbacks", [])):
        for k in ("when", "front_m", "rear_m", "sides_m", "source", "verified"):
            if k not in row:
                p.append("setbacks[%d] missing %s" % (i, k))
        for s in str(row.get("source", "")).split(","):
            if s and s not in srcs:
                p.append("setbacks[%d] cites unknown source %s" % (i, s))
        for k in row.get("when", {}):
            if k not in CONDITION_KEYS:
                p.append("setbacks[%d] has unknown condition %s" % (i, k))
        if not isinstance(row.get("sides_m"), list) or not row.get("sides_m"):
            p.append("setbacks[%d] sides_m must list at least one (left, right) pair" % i)
    return p


def site_values(brief, plinth_mm=450):
    return {"plot_area_m2": brief["plot_w"] * brief["plot_d"] / 1e6, "plot_width_m": brief["plot_w"] / 1000.0,
            "plot_depth_m": brief["plot_d"] / 1000.0, "road_width_m": brief["road_w"] / 1000.0,
            "height_m": (brief["floors"] * brief["floor_h"] + plinth_mm) / 1000.0}


def _in(v, rng):
    lo, hi = rng
    return (lo is None or v > lo) and (hi is None or v <= hi)


def _value(spec, site, brief):
    if isinstance(spec, (int, float)):
        return float(spec)
    if "by" in spec:
        v = site[spec["by"]]
        for upto, val in spec["steps"]:
            if upto is None or v <= upto:
                return float(val)
        raise PackError("no step for %s = %s" % (spec["by"], v))
    if "pct_of" in spec:
        return site[spec["pct_of"]] * spec["pct"] / 100.0
    if "from_brief" in spec:
        cs = brief.get("custom_setbacks") or {}
        if cs.get(spec["from_brief"]) is None:
            raise PackError("the brief gives no %s setback" % spec["from_brief"])
        return cs[spec["from_brief"]] / 1000.0
    raise PackError("cannot read value %r" % (spec,))


def setbacks(brief, pack_dir=PACK_DIR):
    """{'front','rear','side_options':[(left,right)], 'clause','source','verified','pack'} in mm, or raises PackError."""
    pack = load(brief["pack"], pack_dir)
    site = site_values(brief)
    for row in pack["setbacks"]:
        if all(_in(site[k], rng) for k, rng in row["when"].items()):
            opts = [(int(round(_value(l, site, brief) * 1000)), int(round(_value(r, site, brief) * 1000))) for l, r in row["sides_m"]]
            return {"pack": pack["id"], "front": int(round(_value(row["front_m"], site, brief) * 1000)),
                    "rear": int(round(_value(row["rear_m"], site, brief) * 1000)), "side_options": opts,
                    "clause": row.get("clause", ""), "source": row["source"], "verified": bool(row["verified"]),
                    "coverage_max": (pack.get("coverage_max") or {}).get("value"),
                    "height_max_m": (pack.get("height_max_m") or {}).get("value"), "site": site}
    raise PackError("pack %s has no row for this plot (area %.1f m2, width %.2f m, road %.1f m, height %.2f m)" % (
        pack["id"], site["plot_area_m2"], site["plot_width_m"], site["road_width_m"], site["height_m"]))


def buildable(brief, sb, grid=100):
    """The buildable rectangle (x, y, w, h) in mm, snapped inwards to the grid. y = 0 is the road side.
    Of the allowed side pairs, the one leaving the widest rectangle is used (the first on a tie)."""
    best = None
    for l, r in sb["side_options"]:
        w = brief["plot_w"] - l - r
        if best is None or w > best[2]:
            best = (l, r, w)
    l, r, _ = best
    x0 = -(-l // grid) * grid
    x1 = ((brief["plot_w"] - r) // grid) * grid
    y0 = -(-sb["front"] // grid) * grid
    y1 = ((brief["plot_d"] - sb["rear"]) // grid) * grid
    return {"x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0, "left": l, "right": r}
