"""The brief: what the user asks for. Validated and turned into millimetres."""
from .units import to_mm, UnitError

FACINGS = ("N", "E", "S", "W")
VASTU = ("none", "prefer", "strict")
EXTRA_TYPES = ("parking", "pooja", "sitout", "study", "office", "utility", "store", "dining", "family", "guest", "passage")
DEFAULT_ROAD_MM = 9000


class BriefError(ValueError):
    def __init__(self, problems):
        super().__init__("; ".join(problems))
        self.problems = problems


def _len(d, key, problems, unit=None, default=None):
    if key not in d:
        if default is None:
            problems.append("%s is missing" % key)
        return default
    v = d[key]
    try:
        if isinstance(v, dict):
            return to_mm(v.get("value"), v.get("unit"))
        return to_mm(v, unit)
    except UnitError as e:
        problems.append("%s: %s" % (key, e))
        return default


def load(raw):
    """Check a brief and return it normalised (all lengths in mm). Raises BriefError with every problem found."""
    p = []
    if not isinstance(raw, dict):
        raise BriefError(["a brief is a JSON object"])
    unit = raw.get("unit")
    plot = raw.get("plot") or {}
    if not isinstance(plot, dict):
        p.append("plot must be an object")
        plot = {}
    punit = plot.get("unit", unit)
    w = _len(plot, "width", p, punit)
    d = _len(plot, "depth", p, punit)
    facing = str(raw.get("facing", "")).upper()[:1]
    if facing not in FACINGS:
        p.append("facing must be one of N, E, S, W (the side the road is on)")
    road = _len(raw, "road_width", p, unit or "m", DEFAULT_ROAD_MM) if "road_width" in raw else DEFAULT_ROAD_MM
    rules = raw.get("rules") or {"pack": "none"}
    pack = rules.get("pack")
    if not isinstance(pack, str) or not pack:
        p.append("rules.pack must name a rule pack (a region id, custom or none)")
    custom = None
    if pack == "custom":
        sb = rules.get("setbacks") or {}
        su = sb.get("unit", unit or "m")
        custom = {k: _len(sb, k, p, su) for k in ("front", "rear", "left", "right")}
    floors = raw.get("floors", 1)
    if floors not in (1, 2):
        p.append("floors must be 1 (ground only) or 2 (ground plus one) in this experiment")
    fh = _len(raw, "floor_height", p, unit or "m", 3000) if "floor_height" in raw else 3000
    beds = raw.get("bedrooms")
    if not isinstance(beds, int) or isinstance(beds, bool) or not 0 <= beds <= 6:
        p.append("bedrooms must be a whole number from 0 to 6")
        beds = 0
    toilets = raw.get("toilets", beds if beds else 1)
    if not isinstance(toilets, int) or isinstance(toilets, bool) or not 1 <= toilets <= 6:
        p.append("toilets must be a whole number from 1 to 6")
        toilets = 1
    requested = {"living": 1, "kitchen": 1, "bedroom": beds, "toilet": toilets}
    names, cars = {}, 0
    for r in raw.get("rooms", []):
        t = r.get("type") if isinstance(r, dict) else None
        if t not in EXTRA_TYPES:
            p.append("room type %r is not one of %s" % (t, ", ".join(EXTRA_TYPES)))
            continue
        if t == "parking":
            n = r.get("cars", r.get("count", 1))
            if not isinstance(n, int) or not 1 <= n <= 3:
                p.append("parking cars must be 1 to 3")
                n = 1
            cars += n
            requested["parking"] = 1
        else:
            requested[t] = requested.get(t, 0) + int(r.get("count", 1))
        if r.get("name"):
            names.setdefault(t, []).append(str(r["name"])[:40])
    stair = raw.get("stair", "inside" if floors == 2 else "none")
    if stair not in ("inside", "outside", "none"):
        p.append("stair must be inside, outside or none")
    if floors == 2 and stair == "none":
        p.append("a two-floor house needs a stair (inside or outside)")
    vastu = raw.get("vastu", "none")
    if vastu not in VASTU:
        p.append("vastu must be none, prefer or strict")
    mins = raw.get("min_sizes", "national")
    if mins not in ("national", "off"):
        p.append("min_sizes must be national or off")
    wall_out, wall_in = 230, 115
    if "walls" in raw:
        wl = raw["walls"] if isinstance(raw["walls"], dict) else {}
        wu = wl.get("unit", "mm")
        wall_out = _len(wl, "outer", p, wu, 230)
        wall_in = _len(wl, "inner", p, wu, 115)
        for v in (wall_out, wall_in):
            if v is not None and not 50 <= v <= 400:
                p.append("wall thickness must be between 50 and 400 mm")
    if w is not None and d is not None and (w < 3000 or d < 3000 or w > 60000 or d > 60000):
        p.append("plot sides must be between 3 m and 60 m")
    if p:
        raise BriefError(p)
    return {"id": str(raw.get("id", "brief")), "plot_w": w, "plot_d": d, "facing": facing, "road_w": road,
            "pack": pack, "custom_setbacks": custom, "floors": floors, "floor_h": fh, "bedrooms": beds,
            "toilets": toilets, "requested": requested, "names": names, "cars": cars, "stair": stair,
            "vastu": vastu, "min_sizes": mins, "wall_out": wall_out, "wall_in": wall_in, "notes": str(raw.get("notes", ""))[:600]}


def describe(b):
    """One line a person can read."""
    ex = ", ".join("%s%s" % (t, " x%d" % n if n > 1 else "") for t, n in b["requested"].items()
                   if t not in ("living", "kitchen", "bedroom", "toilet") and n)
    return "%s: plot %.2f x %.2f m, road on %s (%.0f m), %s, %d bed, %d toilet%s, rules %s, Vastu %s" % (
        b["id"], b["plot_w"] / 1000, b["plot_d"] / 1000, b["facing"], b["road_w"] / 1000,
        "G+1" if b["floors"] == 2 else "G", b["bedrooms"], b["toilets"], (", " + ex) if ex else "", b["pack"], b["vastu"])
