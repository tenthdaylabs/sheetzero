"""Independent plan checker.

Takes only a finished plan and the brief (plus the rule data files) and re-measures everything itself.
It shares no code with the solver or the pipeline: lengths, setbacks and the stair arithmetic are worked
out here again on purpose, so a mistake in one place is caught by the other.

Every hard check returns pass or fail with the numbers behind it.
"""
import json
import math
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.dirname(HERE), "layout", "data")  # the rule data files only; no code is shared
TOL = 1  # mm


def _data(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


# ----------------------------------------------------------------------------- lengths
_UNITS = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "ft": 304.8, "feet": 304.8, "'": 304.8, "in": 25.4, "inch": 25.4, "inches": 25.4, '"': 25.4}


def length_mm(v, unit=None):
    if isinstance(v, dict):
        return length_mm(v.get("value"), v.get("unit"))
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v * _UNITS[(unit or "").lower()]
    s = str(v).strip().lower()
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(?:'|ft|feet)\s*(?:(\d+(?:\.\d+)?)\s*(?:\"|in|inch|inches)?)?", s)
    if m:
        return float(m.group(1)) * 304.8 + (float(m.group(2)) * 25.4 if m.group(2) else 0.0)
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(mm|cm|m|in|inch|inches|\")", s)
    if m:
        return float(m.group(1)) * _UNITS[m.group(2)]
    raise ValueError("cannot read length %r" % (v,))


# ----------------------------------------------------------------------------- walls
def walls_of(brief, D):
    """(outer, inner) wall thickness in mm from the brief, else the defaults data file."""
    w = brief.get("walls") or {}
    u = w.get("unit", "mm")
    out = length_mm(w["outer"], u) if "outer" in w else float(D["walls_mm"]["outer"])
    inn = length_mm(w["inner"], u) if "inner" in w else float(D["walls_mm"]["inner"])
    return out, inn


def clear_dims(r, fp, t_out, t_in):
    """Clear width and depth of a room drawn on wall centre lines: less half a wall each side,
    half the outside wall where the side lies on the footprint outline."""
    def half(on):
        return t_out / 2 if on else t_in / 2
    left = abs(r["x"] - fp["x"]) <= TOL
    right = abs(r["x"] + r["w"] - fp["x"] - fp["w"]) <= TOL
    front = abs(r["y"] - fp["y"]) <= TOL
    rear = abs(r["y"] + r["h"] - fp["y"] - fp["h"]) <= TOL
    return r["w"] - half(left) - half(right), r["h"] - half(front) - half(rear)


def _usable(seg, fp, t_out, t_in):
    """A wall piece (orientation, fixed, start, end) less half the crossing wall at each end."""
    o, c, a, b = seg
    if o == "v":
        ha = t_out / 2 if abs(a - fp["y"]) <= TOL or abs(a - fp["y"] - fp["h"]) <= TOL else t_in / 2
        hb = t_out / 2 if abs(b - fp["y"]) <= TOL or abs(b - fp["y"] - fp["h"]) <= TOL else t_in / 2
    else:
        ha = t_out / 2 if abs(a - fp["x"]) <= TOL or abs(a - fp["x"] - fp["w"]) <= TOL else t_in / 2
        hb = t_out / 2 if abs(b - fp["x"]) <= TOL or abs(b - fp["x"] - fp["w"]) <= TOL else t_in / 2
    return (o, c, a + ha, b - hb)


def _shared_seg(a, b):
    if abs(a["x"] + a["w"] - b["x"]) <= TOL or abs(b["x"] + b["w"] - a["x"]) <= TOL:
        x = b["x"] if abs(a["x"] + a["w"] - b["x"]) <= TOL else a["x"]
        lo, hi = max(a["y"], b["y"]), min(a["y"] + a["h"], b["y"] + b["h"])
        if hi > lo:
            return ("v", x, lo, hi)
    if abs(a["y"] + a["h"] - b["y"]) <= TOL or abs(b["y"] + b["h"] - a["y"]) <= TOL:
        y = b["y"] if abs(a["y"] + a["h"] - b["y"]) <= TOL else a["y"]
        lo, hi = max(a["x"], b["x"]), min(a["x"] + a["w"], b["x"] + b["w"])
        if hi > lo:
            return ("h", y, lo, hi)
    return None


def _outline_segs(r, fp):
    out = []
    if abs(r["y"] - fp["y"]) <= TOL:
        out.append(("h", r["y"], r["x"], r["x"] + r["w"]))
    if abs(r["y"] + r["h"] - fp["y"] - fp["h"]) <= TOL:
        out.append(("h", r["y"] + r["h"], r["x"], r["x"] + r["w"]))
    if abs(r["x"] - fp["x"]) <= TOL:
        out.append(("v", r["x"], r["y"], r["y"] + r["h"]))
    if abs(r["x"] + r["w"] - fp["x"] - fp["w"]) <= TOL:
        out.append(("v", r["x"] + r["w"], r["y"], r["y"] + r["h"]))
    return out


def _as_seg(d):
    if abs(d["x1"] - d["x2"]) <= TOL:
        return ("v", d["x1"], min(d["y1"], d["y2"]), max(d["y1"], d["y2"]))
    return ("h", d["y1"], min(d["x1"], d["x2"]), max(d["x1"], d["x2"]))


def _within(op, seg):
    return op[0] == seg[0] and abs(op[1] - seg[1]) <= TOL and op[2] >= seg[2] - TOL and op[3] <= seg[3] + TOL


# ----------------------------------------------------------------------------- what the brief asks
def requested(brief):
    beds = int(brief.get("bedrooms", 0))
    want = {"living": 1, "kitchen": 1, "bedroom": beds, "toilet": int(brief.get("toilets", beds if beds else 1))}
    cars = 0
    for r in brief.get("rooms", []):
        t = r.get("type")
        if t == "parking":
            cars += int(r.get("cars", r.get("count", 1)))
            want["parking"] = 1
        else:
            want[t] = want.get(t, 0) + int(r.get("count", 1))
    floors = int(brief.get("floors", 1))
    stair = brief.get("stair", "inside" if floors == 2 else "none")
    if floors == 2 and stair != "none":
        want["stair"] = 1
    return want, cars


def plot_mm(brief):
    plot = brief["plot"]
    u = plot.get("unit", brief.get("unit"))
    return length_mm(plot["width"], u), length_mm(plot["depth"], u)


def setback_options(brief):
    """[(front, rear, left, right)] in mm the footprint may sit inside, read from the rule pack data file."""
    rules = brief.get("rules") or {"pack": "none"}
    pid = rules.get("pack", "none")
    with open(os.path.join(DATA, "packs", pid + ".json"), encoding="utf-8") as f:
        pack = json.load(f)
    pw, pd = plot_mm(brief)
    floors = int(brief.get("floors", 1))
    fh = length_mm(brief["floor_height"], brief.get("unit") or "m") if "floor_height" in brief else 3000.0
    road = length_mm(brief["road_width"], brief.get("unit") or "m") if "road_width" in brief else 9000.0
    site = {"plot_area_m2": pw * pd / 1e6, "plot_width_m": pw / 1000, "plot_depth_m": pd / 1000,
            "road_width_m": road / 1000, "height_m": (floors * fh + 450) / 1000}
    sb = rules.get("setbacks") or {}

    def val(x):
        if isinstance(x, (int, float)):
            return float(x) * 1000
        if "by" in x:
            for upto, v in x["steps"]:
                if upto is None or site[x["by"]] <= upto:
                    return float(v) * 1000
        if "pct_of" in x:
            return site[x["pct_of"]] * x["pct"] * 10
        if "from_brief" in x:
            return length_mm(sb[x["from_brief"]], sb.get("unit", brief.get("unit") or "m"))
        raise ValueError("unreadable pack value")

    for row in pack["setbacks"]:
        ok = True
        for k, (lo, hi) in row["when"].items():
            v = site[k]
            if (lo is not None and not v > lo) or (hi is not None and not v <= hi):
                ok = False
        if ok:
            return [(val(row["front_m"]), val(row["rear_m"]), val(l), val(r)) for l, r in row["sides_m"]], row.get("clause", "")
    return None, "no row of pack %s fits this plot" % pid


# ----------------------------------------------------------------------------- geometry
def area(r):
    return r["w"] * r["h"]


def overlap(a, b):
    dx = min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"])
    dy = min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"])
    return max(0, dx) * max(0, dy)


def common_wall(a, b):
    if abs(a["x"] + a["w"] - b["x"]) <= TOL or abs(b["x"] + b["w"] - a["x"]) <= TOL:
        return max(0, min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"]))
    if abs(a["y"] + a["h"] - b["y"]) <= TOL or abs(b["y"] + b["h"] - a["y"]) <= TOL:
        return max(0, min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"]))
    return 0


def outline_contact(r, fp):
    c = 0
    if abs(r["y"] - fp["y"]) <= TOL:
        c = max(c, r["w"])
    if abs(r["y"] + r["h"] - fp["y"] - fp["h"]) <= TOL:
        c = max(c, r["w"])
    if abs(r["x"] - fp["x"]) <= TOL:
        c = max(c, r["h"])
    if abs(r["x"] + r["w"] - fp["x"] - fp["w"]) <= TOL:
        c = max(c, r["h"])
    return c


def _on_segment(d, r):
    """Is door d (x1,y1)-(x2,y2) on an edge of room r?"""
    x1, y1, x2, y2 = d["x1"], d["y1"], d["x2"], d["y2"]
    if abs(x1 - x2) <= TOL:  # vertical
        on_x = abs(x1 - r["x"]) <= TOL or abs(x1 - r["x"] - r["w"]) <= TOL
        return on_x and min(y1, y2) >= r["y"] - TOL and max(y1, y2) <= r["y"] + r["h"] + TOL
    if abs(y1 - y2) <= TOL:
        on_y = abs(y1 - r["y"]) <= TOL or abs(y1 - r["y"] - r["h"]) <= TOL
        return on_y and min(x1, x2) >= r["x"] - TOL and max(x1, x2) <= r["x"] + r["w"] + TOL
    return False


# ----------------------------------------------------------------------------- the checks
def check(plan, brief):
    """Returns {'hard_failures': n, 'checks': [{'id','pass','detail','numbers'}]}"""
    D = _data("defaults.json")
    NS = _data("min_sizes_national.json")
    out = []

    def res(cid, ok, detail, **nums):
        out.append({"id": cid, "pass": bool(ok), "detail": detail, "numbers": nums})

    fp = plan.get("footprint")
    floors = plan.get("floors") or []
    t_out, t_in = walls_of(brief, D)
    pw_ = plan.get("walls") or {}
    res("wall_convention", abs(pw_.get("outer", -1) - t_out) <= TOL and abs(pw_.get("inner", -1) - t_in) <= TOL,
        "plan drawn on wall centre lines with %.0f mm outside and %.0f mm inside walls, as the brief asks" % (t_out, t_in)
        if pw_ else "the plan does not say which wall thickness its numbers use", outer=t_out, inner=t_in)
    nfl = int(brief.get("floors", 1))
    all_rooms = [(fl["level"], r) for fl in floors for r in fl.get("rooms", [])]

    # 1. every requested room present
    want, cars = requested(brief)
    have = {}
    for f, r in all_rooms:
        if r["type"] == "stair":
            continue
        have[r["type"]] = have.get(r["type"], 0) + 1
    if nfl == 2 and want.get("stair"):
        have["stair"] = 1 if all(any(r["type"] == "stair" for r in fl.get("rooms", [])) for fl in floors) and len(floors) == 2 else 0
    miss = {t: (n, have.get(t, 0)) for t, n in want.items() if have.get(t, 0) < n}
    res("rooms_present", not miss and len(floors) == nfl,
        "all requested rooms present" if not miss else "missing: " + ", ".join("%s (want %d, have %d)" % (t, a, b) for t, (a, b) in miss.items()),
        floors_want=nfl, floors_have=len(floors))
    if not fp or not floors:
        res("plan_readable", False, "no footprint or no floors")
        return _summary(out)

    # 2, 3. overlap and gap
    worst, gaps = 0, []
    for fl in floors:
        rs = fl.get("rooms", [])
        for i in range(len(rs)):
            for j in range(i + 1, len(rs)):
                o = overlap(rs[i], rs[j])
                if o > worst:
                    worst = o
        inside = all(r["x"] >= fp["x"] - TOL and r["y"] >= fp["y"] - TOL and r["x"] + r["w"] <= fp["x"] + fp["w"] + TOL
                     and r["y"] + r["h"] <= fp["y"] + fp["h"] + TOL for r in rs)
        covered = sum(area(r) for r in rs)
        gap = area(fp) - covered
        if not inside or abs(gap) > 1000:  # more than 0.001 m2
            gaps.append((fl["level"], round(gap / 1e6, 3), inside))
    res("no_overlap", worst == 0, "no rooms overlap" if worst == 0 else "rooms overlap by up to %.2f m2" % (worst / 1e6), worst_m2=worst / 1e6)
    res("no_gap", not gaps, "rooms fill the footprint on every floor" if not gaps else
        "; ".join("floor %d: %.2f m2 not covered%s" % (f, g, "" if ins else ", a room is outside the footprint") for f, g, ins in gaps))

    # 4. footprint inside the buildable area
    opts, clause = setback_options(brief)
    pw, pd = plot_mm(brief)
    if opts is None:
        res("inside_buildable", False, clause)
    else:
        fits = []
        h = t_out / 2  # the outer face of the outside walls
        for fr, re_, l, r in opts:
            ok = fp["x"] - h >= l - TOL and fp["y"] - h >= fr - TOL and fp["x"] + fp["w"] + h <= pw - r + TOL and fp["y"] + fp["h"] + h <= pd - re_ + TOL
            fits.append(ok)
        fr, re_, l, r = opts[0]
        res("inside_buildable", any(fits), "outer wall faces %.2f x %.2f m at (%.2f, %.2f) inside plot %.2f x %.2f m minus setbacks (%s)" % (
            (fp["w"] + 2 * h) / 1000, (fp["h"] + 2 * h) / 1000, (fp["x"] - h) / 1000, (fp["y"] - h) / 1000, pw / 1000, pd / 1000, clause),
            front=fr, rear=re_, left=l, right=r)

    # 5. every room reachable from the main door
    nodes, adj = set(), {}
    starts = set()
    for fl in floors:
        f = fl["level"]
        ids = {r["id"]: r for r in fl.get("rooms", [])}
        for r in fl.get("rooms", []):
            nodes.add((f, r["id"]))
        for d in fl.get("doors", []):
            a, b = d.get("a"), d.get("b")
            if a not in ids or (b != "outside" and b not in ids):
                continue
            if b == "outside":
                if d.get("main") or (ids[a]["type"] == "stair" and brief.get("stair") == "outside"):
                    starts.add((f, a))
                continue
            adj.setdefault((f, a), set()).add((f, b))
            adj.setdefault((f, b), set()).add((f, a))
    stairs = [(fl["level"], r["id"]) for fl in floors for r in fl.get("rooms", []) if r["type"] == "stair"]
    for i in range(len(stairs) - 1):
        adj.setdefault(stairs[i], set()).add(stairs[i + 1])
        adj.setdefault(stairs[i + 1], set()).add(stairs[i])
    seen, todo = set(), list(starts)
    while todo:
        n = todo.pop()
        if n in seen:
            continue
        seen.add(n)
        todo.extend(adj.get(n, ()))
    vehicle = {(fl["level"], d["a"]) for fl in floors for d in fl.get("doors", []) if d.get("b") == "outside" and d.get("vehicle")}
    unreached = []
    for f, r in all_rooms:
        if (f, r["id"]) in seen:
            continue
        if r["type"] == "parking" and (f, r["id"]) in vehicle:
            continue
        unreached.append("%d:%s" % (f, r["id"]))
    has_main = any(d.get("main") for fl in floors for d in fl.get("doors", []))
    res("reachable", has_main and not unreached,
        ("every room reached from the main door" if not unreached else "not reached from the main door: " + ", ".join(unreached))
        + ("" if has_main else "; no main door"), unreached=len(unreached))

    # doors only on walls the two rooms share (or on the outline for outside doors)
    bad = []
    for fl in floors:
        ids = {r["id"]: r for r in fl.get("rooms", [])}
        for d in fl.get("doors", []):
            a, b = ids.get(d.get("a")), ids.get(d.get("b"))
            if a is None or (b is None and d.get("b") != "outside"):
                bad.append("%s-%s unknown room" % (d.get("a"), d.get("b")))
                continue
            if not _on_segment(d, a) or (b is not None and not _on_segment(d, b)):
                bad.append("%s-%s" % (d.get("a"), d.get("b")))
    res("doors_on_walls", not bad, "every door sits on a wall its rooms share" if not bad else "doors off their walls: " + ", ".join(bad[:6]))

    # 6. no toilet door into a kitchen or dining room
    bad = []
    for fl in floors:
        ids = {r["id"]: r for r in fl.get("rooms", [])}
        for d in fl.get("doors", []):
            ta = ids.get(d.get("a"), {}).get("type")
            tb = ids.get(d.get("b"), {}).get("type")
            if {ta, tb} & {"toilet"} and {ta, tb} & {"kitchen", "dining"}:
                bad.append("%s-%s" % (d["a"], d["b"]))
    res("toilet_door", not bad, "no toilet opens into a kitchen or dining room" if not bad else "toilet doors into kitchen/dining: " + ", ".join(bad))

    # 7. habitable rooms, kitchen and toilets on an outside wall
    need = set(NS["habitable_types"]) | {"kitchen", "toilet"}
    L = D["window_contact_mm"]
    bad = ["%d:%s (%.2f m)" % (f, r["id"], outline_contact(r, fp) / 1000) for f, r in all_rooms if r["type"] in need and outline_contact(r, fp) < L - TOL]
    res("outside_wall", not bad, "habitable rooms, kitchen and toilets touch an outside wall for at least %.1f m" % (L / 1000) if not bad
        else "inside rooms: " + ", ".join(bad))

    # 8. minimum sizes
    if brief.get("min_sizes", "national") == "national":
        rr = NS["rooms"]
        bad = []
        def clear_area(r):
            cw, ch = clear_dims(r, fp, t_out, t_in)
            return cw * ch
        hab = [(f, r) for f, r in all_rooms if r["type"] in NS["habitable_types"]]
        if hab:
            top = max(clear_area(r) for f, r in hab) / 1e6
            if top < rr["habitable"]["first_area_m2"] - 1e-6:
                bad.append("largest habitable room %.2f m2 < %.1f" % (top, rr["habitable"]["first_area_m2"]))
        for f, r in all_rooms:
            cw, ch = clear_dims(r, fp, t_out, t_in)
            a, mn = cw * ch / 1e6, min(cw, ch) / 1000
            t = r["type"]
            if t in NS["habitable_types"]:
                lim = rr["habitable"]
                if a < lim["other_area_m2"] - 1e-6 or mn < lim["min_width_m"] - 1e-6:
                    bad.append("%s %.2f m2 / %.2f m" % (r["id"], a, mn))
            elif t in ("kitchen", "toilet"):
                lim = rr[t]
                if a < lim["area_m2"] - 1e-6 or mn < lim["min_width_m"] - 1e-6:
                    bad.append("%s %.2f m2 / %.2f m" % (r["id"], a, mn))
        for f, r in all_rooms:
            if r["type"] == "parking":
                sw, sl = rr["parking"]["stall_width_m"] * 1000, rr["parking"]["stall_length_m"] * 1000
                n = max(1, cars)
                cw, ch = clear_dims(r, fp, t_out, t_in)
                fits = (cw >= n * sw - TOL and ch >= sl - TOL) or (ch >= n * sw - TOL and cw >= sl - TOL)
                if not fits:
                    bad.append("%s clear %.2f x %.2f m for %d car(s)" % (r["id"], cw / 1000, ch / 1000, n))
        res("min_sizes", not bad, "all rooms at or above the national minimums listed, measured clear of the walls" if not bad else "below minimum (clear): " + ", ".join(bad))
    else:
        res("min_sizes", True, "switched off by the brief")

    # 9. stair: the dog-leg the app will draw in the clear box (flights run along y), worked out here again
    if want.get("stair"):
        st = [r for f, r in all_rooms if r["type"] == "stair"]
        fh = plan.get("floor_height_mm") or 3000
        s = NS["stair"]
        a = NS.get("app_stair", {"flight_gap_m": 0.1, "landing_min_m": 0.9, "landing_share_of_depth": 0.28, "tread_max_m": 0.28})
        risers = math.ceil(fh / (s["riser_max_m"] * 1000) - 1e-9)
        if risers % 2:
            risers += 1
        treads = risers // 2 - 1
        same = len(st) == nfl and all((r["x"], r["y"], r["w"], r["h"]) == (st[0]["x"], st[0]["y"], st[0]["w"], st[0]["h"]) for r in st)
        worst = None
        for r in st:
            cw, cd = clear_dims(r, fp, t_out, t_in)  # width across x, depth along y
            flight = (cw / 1000 - a["flight_gap_m"]) / 2
            landing = min(flight, max(a["landing_min_m"], a["landing_share_of_depth"] * cd / 1000))
            tread = min(a["tread_max_m"], (cd / 1000 - landing) / max(1, treads))
            if worst is None or (flight, tread) < worst:
                worst = (flight, tread)
        fits = bool(st) and worst[0] >= s["width_min_m"] - 1e-6 and worst[1] >= s["tread_min_m"] - 1e-6
        # where each floor's door into the stair sits, as the app's dog-leg sees it (foot at the road-side end, left half;
        # arrival upstairs at the road-side end, right half)
        access = []
        for fl in floors:
            box = next((r for r in fl.get("rooms", []) if r["type"] == "stair"), None)
            if not box:
                continue
            where = "no door"
            for d in fl.get("doors", []):
                if "stair" not in (d.get("a"), d.get("b")) or d.get("b") == "outside":
                    continue
                y0, y1 = min(d["y1"], d["y2"]), max(d["y1"], d["y2"])
                if abs(d["y1"] - d["y2"]) <= TOL and abs(d["y1"] - box["y"]) <= TOL:
                    where = "road-side edge"
                elif abs(d["x1"] - d["x2"]) <= TOL and abs(d["x1"] - box["x"] - box["w"]) <= TOL:
                    where = "right side, %.1f m from the road-side end" % ((y1 - box["y"]) / 1000)
                elif abs(d["x1"] - d["x2"]) <= TOL and abs(d["x1"] - box["x"]) <= TOL:
                    where = "left side, %.1f m from the road-side end" % ((y1 - box["y"]) / 1000)
                else:
                    where = "far end"
            access.append("floor %d: %s" % (fl["level"], where))
        res("stair", same and fits, "the app will draw a dog-leg along y: %d risers of %.0f mm, flights %.2f m wide, treads %.0f mm (need %.2f m and %.0f mm); door into the stair: %s%s" % (
            risers, fh / risers, worst[0] if worst else 0, (worst[1] if worst else 0) * 1000, s["width_min_m"], s["tread_min_m"] * 1000,
            "; ".join(access) or "none", "" if same else "; stair boxes differ between floors or are missing"), box=[(r["w"], r["h"]) for r in st],
            access=access)
    # 10. toilets stacked (a note, not a failure: every toilet has an outside wall for its own pipe shaft),
    #     and none above the pooja room (a failure)
    if nfl == 2 and len(floors) == 2:
        g = [r for f, r in all_rooms if f == 0 and r["type"] == "toilet"]
        pj = [r for f, r in all_rooms if f == 0 and r["type"] == "pooja"]
        loose, over_pooja = [], []
        for f, r in all_rooms:
            if f == 1 and r["type"] == "toilet":
                best = max([overlap(r, x) for x in g] or [0]) / 1e6
                if best < 1.0 - 1e-6:
                    loose.append(r.get("name") or r["id"])
                if any(overlap(r, p) > 0 for p in pj):
                    over_pooja.append(r["id"])
        out.append({"id": "toilets_stacked", "pass": True, "note": True, "stacked": not loose, "not_stacked": loose,
                    "detail": "upstairs toilets sit over the toilet below" if not loose else "; ".join(
                        "upstairs %s is not over a toilet: it needs its own pipe shaft on the outside wall" % n for n in loose),
                    "numbers": {}})
        res("toilet_not_over_pooja", not over_pooja, "no upstairs toilet above the pooja room" if not over_pooja
            else "above the pooja room: " + ", ".join(over_pooja))
    # 11. parking on the road side
    pk = [r for f, r in all_rooms if r["type"] == "parking"]
    if want.get("parking"):
        bad = [r["id"] for r in pk if abs(r["y"] - fp["y"]) > TOL]
        res("parking_road_side", bool(pk) and not bad, "parking touches the road side" if pk and not bad else "parking away from the road side: " + ", ".join(bad or ["none"]))
    # 12. no sliver rooms
    cap = D["aspect_max"]
    bad = []
    for f, r in all_rooms:
        t = r["type"]
        lo, hi = min(r["w"], r["h"]), max(r["w"], r["h"])
        if lo <= 0:
            bad.append("%s has no size" % r["id"])
            continue
        if t in ("passage", "terrace"):
            clo = min(clear_dims(r, fp, t_out, t_in))
            if clo < D["passage_min_width_mm"] - TOL:
                bad.append("%s %.2f m wide clear" % (r["id"], clo / 1000))
            continue
        if t in ("stair", "shaft"):
            continue
        c = D["parking_aspect_max"] if t == "parking" else cap
        if hi / lo > c + 1e-6:
            bad.append("%s %.1f:1" % (r["id"], hi / lo))
    res("no_sliver", not bad, "no room longer than %.1f times its width (passages at least %.1f m wide clear)" % (cap, D["passage_min_width_mm"] / 1000)
        if not bad else "slivers: " + ", ".join(bad))

    # 13. openings fit their walls and do not overlap
    bad = []
    for fl in floors:
        ids = {r["id"]: r for r in fl.get("rooms", [])}
        ops = []
        for d in fl.get("doors", []):
            a, b = ids.get(d.get("a")), ids.get(d.get("b"))
            if a is None:
                continue
            op = _as_seg(d)
            if b is not None:
                seg = _shared_seg(a, b)
                walls = [_usable(seg, fp, t_out, t_in)] if seg else []
            else:
                walls = [_usable(sg, fp, t_out, t_in) for sg in _outline_segs(a, fp)]
            if not any(_within(op, w) for w in walls):
                bad.append("floor %d door %s-%s does not fit its wall" % (fl["level"], d.get("a"), d.get("b")))
            ops.append((op, "door %s-%s" % (d.get("a"), d.get("b"))))
        for w in fl.get("windows", []):
            r = ids.get(w.get("room"))
            if r is None:
                continue
            op = _as_seg(w)
            if not any(_within(op, _usable(sg, fp, t_out, t_in)) for sg in _outline_segs(r, fp)):
                bad.append("floor %d window of %s does not fit an outside wall" % (fl["level"], w.get("room")))
            ops.append((op, "window %s" % w.get("room")))
        for i in range(len(ops)):
            for j in range(i + 1, len(ops)):
                p, q = ops[i][0], ops[j][0]
                if p[0] == q[0] and abs(p[1] - q[1]) <= TOL and min(p[3], q[3]) - max(p[2], q[2]) > TOL:
                    bad.append("floor %d %s overlaps %s" % (fl["level"], ops[i][1], ops[j][1]))
    res("openings_fit", not bad, "every door and window fits its wall, clear of the crossing walls, and none overlap" if not bad
        else "; ".join(bad[:6]))
    return _summary(out)


def _summary(out):
    return {"hard_failures": sum(1 for c in out if not c["pass"]), "checks": out}
