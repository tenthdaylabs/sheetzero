"""Can the plot hold the rooms asked for at all? Plain arithmetic on the brief, before any model call."""
import copy

from .rulesdata import MIN_SIZES
from .sizing import gross_min_m2, inner_limits, stair_gross


def need_m2(b):
    """Smallest total area on wall centre lines the requested rooms can take, and the ground floor's share that must stay there."""
    q = b["requested"]
    total = 0.0
    first = True
    for t, n in q.items():
        for _ in range(n):
            g = gross_min_m2(t, b, max(1, b["cars"]))
            if t == "living" and first and b["min_sizes"] == "national":
                first = False
                bb = copy.deepcopy(b)
                g = _first_habitable(bb)
            total += g
    ground = gross_min_m2("parking", b, max(1, b["cars"])) if q.get("parking") else 0.0
    return total, ground


def _first_habitable(b):
    import math
    t = b.get("wall_in", 115)
    a = MIN_SIZES["rooms"]["habitable"]["first_area_m2"] * 1e6
    w0 = MIN_SIZES["rooms"]["habitable"]["min_width_m"] * 1000
    cw = max(w0, math.sqrt(a))
    ch = max(w0, a / cw)
    return (cw + t) * (ch + t) / 1e6


def capacity(b, bld, floors=None):
    floors = floors or b["floors"]
    lim = inner_limits(b, bld)
    per_floor = lim["w"] * lim["h"] / 1e6
    stair = 0.0
    if floors == 2:
        s, l, _ = stair_gross(b)
        stair = s * l / 1e6
    return per_floor, floors * (per_floor - stair), stair


def check(b, bld):
    """None when the arithmetic allows a plan; otherwise {'name','text','numbers','ways_out'} in plain words."""
    need, ground = need_m2(b)
    per_floor, avail, stair = capacity(b, bld)
    if need <= avail + 1e-6 and ground + stair <= per_floor + 1e-6:
        return None
    walls = "%d/%d mm walls" % (b.get("wall_out", 230), b.get("wall_in", 115))
    text = ("This plot cannot hold the rooms asked for. At their smallest allowed sizes (clear of %s) they need at least %.1f m2; "
            "after setbacks and outside walls one floor holds at most %.1f m2, so %d floor%s %.1f m2%s." % (
                walls, need, per_floor, b["floors"], "s give" if b["floors"] > 1 else " gives", avail,
                " once the stair takes %.1f m2 on each floor" % stair if stair else ""))
    ways, options = [], []
    if b["floors"] == 1:
        b2 = dict(b, floors=2, stair="inside")
        n2, g2 = need_m2(b2)
        pf2, av2, st2 = capacity(b2, bld, 2)
        ways.append("add a first floor (then %.1f m2 is available, %s)" % (av2, "enough" if n2 <= av2 and g2 + st2 <= pf2 else "still not enough"))
        options.append({"kind": "add_floor", "label": "Add a floor", "enough": n2 <= av2 and g2 + st2 <= pf2})
    gain = sorted(((gross_min_m2(t, b, max(1, b["cars"])), t) for t, n in b["requested"].items() if n and t not in ("living", "kitchen")), reverse=True)
    for g, t in gain[:3]:
        name = {"parking": "the parking", "bedroom": "one bedroom", "toilet": "one toilet", "family": "the family room", "sitout": "the sit-out",
                "pooja": "the pooja room", "dining": "the dining room", "office": "the office", "study": "the study", "utility": "the utility room",
                "store": "the store", "guest": "the guest room", "passage": "the passage"}.get(t, "the " + t)
        ok = need - g <= avail + 1e-6
        ways.append("drop %s (saves about %.1f m2, %s)" % (name, g, "enough" if ok else "not enough alone"))
        options.append({"kind": "drop", "type": t, "label": "Drop " + name, "enough": ok})
    ways.append("give your own setbacks if the plot has a relaxation (rules: custom)")
    options.append({"kind": "custom", "label": "Use my own setbacks", "enough": None})
    if b["min_sizes"] == "national":
        b3 = dict(b, min_sizes="off")
        n3, _ = need_m2(b3)
        ways.append("switch the national minimum sizes off (then about %.1f m2 is needed, %s)" % (n3, "enough" if n3 <= avail else "still not enough"))
        options.append({"kind": "min_off", "label": "Switch minimum sizes off", "enough": n3 <= avail})
    return {"name": "brief:too_small", "text": text, "numbers": {"need_m2": round(need, 1), "available_m2": round(avail, 1),
                                                                 "per_floor_m2": round(per_floor, 1), "stair_m2": round(stair, 1)}, "ways_out": ways,
            "options": options}
