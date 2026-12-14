"""Sizes and areas by plain arithmetic: what the walls take, the stair box, the smallest area a room can have.
No solver here, so the fit check works without the optional solver library."""
import math

from .rulesdata import GRID, min_size, stair_box

U = GRID


def _gu(mm):
    return int(math.ceil(mm / U - 1e-9))


def inner_limits(brief, bld):
    """Where the outside wall centre lines may run: the buildable area less half an outside wall on every side, on the grid."""
    h = int(math.ceil(brief.get("wall_out", 230) / 2.0))
    w = ((bld["w"] - 2 * h) // U) * U
    d = ((bld["h"] - 2 * h) // U) * U
    return dict(bld, x=bld["x"] + h, y=bld["y"] + h, w=w, h=d)  # the grid starts at (x, y)


def stair_gross(brief):
    """The smallest stair box on wall centre lines: the clear box the app's stair drawing needs plus an inside wall
    (half a wall each side). Where the box meets the outline it is a little larger; the solver works that out."""
    s, l, info = stair_box(brief["floor_h"])
    cw, cd = stair_clear_min(brief)
    t = brief.get("wall_in", 115)
    return _gu(cw + t) * U, _gu(cd + t) * U, info


def gross_min_m2(rtype, brief, cars=1):
    """Smallest centre-line area a room of this type can have once its clear minimums and the inside walls are counted."""
    a, w0, l0 = min_size(rtype, brief, cars)
    t = brief.get("wall_in", 115)
    if rtype == "parking":
        return (w0 + t) * (l0 + t) / 1e6
    if a <= 0:
        return (w0 + t) * (w0 + t) / 1e6
    cw = max(w0, math.sqrt(a * 1e6))
    ch = max(w0, a * 1e6 / cw)
    return (cw + t) * (ch + t) / 1e6


def footprint_width(brief, prog, bld):
    """The footprint width (mm, centre lines), chosen by code: the full width allowed, unless that is far wider than the rooms need."""
    lim = inner_limits(brief, bld)
    if lim["w"] <= 12000:
        return lim["w"]
    need = max(sum(r["area_max_m2"] for r in prog["rooms"] if r["floor"] == f) for f in range(brief["floors"]))
    need += 7.0 if brief["floors"] == 2 else 0.0
    w = int(math.sqrt(need * 1.3) * 1000)
    w = max(w, 8000, int(need * 1e6 / lim["h"]) + U)
    return min(lim["w"], (w // U) * U)


def typical_floor_m2(brief, prog):
    """The centre-line area each floor's rooms take at their typical sizes: halfway along each room's area range
    (never under its wall-aware minimum), plus the stair box. A terrace counts at its smallest size, since it takes up
    whatever is left of the upper floor."""
    core = 0.0
    if brief["floors"] == 2 and brief["stair"] != "none":
        s, l, _ = stair_gross(brief)
        core = s * l / 1e6
    out = []
    for f in range(brief["floors"]):
        a = core
        for r in prog["rooms"]:
            if r["floor"] != f:
                continue
            g = gross_min_m2(r["type"], brief, max(1, brief["cars"]))
            lo = max(r["area_min_m2"], g)
            hi = max(r["area_max_m2"], g)
            a += lo if r["type"] == "terrace" else lo + 0.5 * (hi - lo)
        out.append(a)
    return out


BIG_PLOT = 1.3  # the buildable area is this many times what the rooms need: the footprint is sized from the rooms


def footprint_sizes(brief, prog, bld):
    """On a plot far larger than the rooms need, a small set of footprints sized from the room list, the plot's own
    proportions deciding the shape: [{'w', 'd_lo', 'd_hi', 'target_m2'}] in mm (centre lines), nearest the target first.
    None on an ordinary plot, where the footprint is searched over the whole buildable area."""
    lim = inner_limits(brief, bld)
    ranges = floor_areas(brief, prog)
    lo, hi = max(r[0] for r in ranges), min(r[1] for r in ranges)
    if lo > hi:
        return None
    target = min(max(max(typical_floor_m2(brief, prog)), lo), hi)
    if lim["w"] * lim["h"] / 1e6 < BIG_PLOT * target:
        return None
    ratio = lim["w"] / float(lim["h"])
    out = []
    # a little wider than the plot's own proportions first: a wider front gives the day rooms and the stair room side
    # by side, and more outside wall for the rooms that need a window (narrower than 7.5 m did not lay out in trials)
    for k in (1.15, 1.3, 1.0):
        w0 = math.sqrt(target * 1e6 * ratio) * k
        w = int(min(lim["w"], max(min(lim["w"], 7500), w0)) // U) * U
        d_lo = max(lo * 1e6 / w, 0.88 * target * 1e6 / w, 3000)
        d_hi = min(hi * 1e6 / w, 1.15 * target * 1e6 / w, lim["h"])
        d_lo, d_hi = _gu(d_lo) * U, int(d_hi // U) * U
        if d_lo > d_hi or any(o["w"] == w for o in out):
            continue
        out.append({"w": w, "d_lo": d_lo, "d_hi": d_hi, "target_m2": round(target, 1)})
    return out or None


def floor_areas(brief, prog):
    """[(min_m2, max_m2)] of each floor on wall centre lines: the programme's ranges, raised to what the clear
    minimums need once walls are counted, plus the stair box."""
    core = 0.0
    if brief["floors"] == 2 and brief["stair"] != "none":
        s, l, _ = stair_gross(brief)
        core = s * l / 1e6
    out = []
    for f in range(brief["floors"]):
        lo = hi = core
        for r in prog["rooms"]:
            if r["floor"] != f:
                continue
            g = gross_min_m2(r["type"], brief, max(1, brief["cars"]))
            lo += max(r["area_min_m2"], g)
            hi += max(r["area_max_m2"], g)
        out.append((lo, hi))
    return out


def stair_clear_min(brief):
    """(clear width, clear depth) in mm the app's own dog-leg drawing needs for no stair warning: flights at least the
    national width, treads at least the national minimum, by the app's landing rule (numbers in min_sizes_national.json)."""
    from .rulesdata import MIN_SIZES
    st, a = MIN_SIZES["stair"], MIN_SIZES["app_stair"]
    s, l, info = stair_box(brief["floor_h"])
    treads = info["treads_per_flight"]
    fw = st["width_min_m"]
    cw = 2 * fw + a["flight_gap_m"]
    cd = 1.0
    while True:
        landing = min(fw, max(a["landing_min_m"], a["landing_share_of_depth"] * cd))
        if min(a["tread_max_m"], (cd - landing) / treads) >= st["tread_min_m"] - 1e-9:
            break
        cd += 0.01
    return int(math.ceil(cw * 1000 / 10.0) * 10), int(math.ceil(cd * 1000 / 10.0) * 10)
