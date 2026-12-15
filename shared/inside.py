"""The rooms as the live 3D view walks them: where a person stands in each room, its clear size, and the doors that lead
on to the next room, up or down the stair, or outside. For the picture only, not part of the design: nothing here is
counted, checked or exported. Pure Python.

rooms(spec, furniture) -> list, one entry per room of spec["rooms"] (furniture: shared/furnish.py's furnish(spec), one
entry per room in the same order; its "stand" is used as the standing point, so the live view stands where the 360
pictures are taken):
  {"index", "storey", "name", "clear": [[x, y], ...], "box": [x0, y0, x1, y1], "size": [along x, along y],
   "floor": z, "ceiling": z, "eye": [x, y, z], "look": [x, y, z], "ways": [way, ...]}
  way = {"kind": "door" | "outside" | "up" | "down", "opening": id or None, "at": [x, y, z], "to": room index or None,
         "to_name": "Kitchen" | "Outside"}
"""
import bisect
import math

from .geom import point_in_poly, poly_bbox
from .rules import opening_ids, room_clear, wall_len, wall_t

EYE = 1.6          # eye height above the floor
MARK = 1.25        # door marks hang this high above the floor
MARGIN = 0.35      # the standing point keeps this far from the walls
STEP = 0.1
SIGHT = 1.0        # furniture lower than this (a bed, a table, a sofa) does not stop a line of sight at eye height


def furniture_boxes(f):
    """The plan boxes of one room's furniture (an entry of furnish(spec)): each piece's rectangle as (x0, y0, x1, y1, 0),
    which the standing point keeps clear of, and each part of a piece higher than SIGHT above the floor (a wardrobe, a
    fridge, a headboard) as (x0, y0, x1, y1, height), which stops a line of sight."""
    fz = f.get("floor_z") or 0.0
    out = []
    for p in f.get("pieces") or []:
        if p.get("rect"):
            out.append(tuple(p["rect"]) + (0.0,))
        for s in p.get("solids") or []:
            if "max" in s and s["max"][2] - fz >= SIGHT:
                out.append((s["min"][0], s["min"][1], s["max"][0], s["max"][1], round(s["max"][2] - fz, 4)))
    return out


def _storeys(spec):
    return {s["name"]: s for s in spec.get("storeys") or []}


def _room_at(clears, storey, x, y):
    for i, (st, c) in enumerate(clears):
        if st == storey and c and point_in_poly(x, y, c):
            return i
    return None


def _dist_box(x, y, b):
    dx = max(b[0] - x, 0.0, x - b[2])
    dy = max(b[1] - y, 0.0, y - b[3])
    return math.hypot(dx, dy)


def _eye(box, pieces):
    """A standing point clear of the furniture: the point of a 0.1 m grid, MARGIN in from the walls, that is furthest from
    every piece, a little in favour of the middle of the room."""
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    if not pieces:
        return round(cx, 3), round(cy, 3)
    best, at = -1e9, (cx, cy)
    nx = max(int((x1 - x0 - 2 * MARGIN) / STEP), 0)
    ny = max(int((y1 - y0 - 2 * MARGIN) / STEP), 0)
    for i in range(nx + 1):
        for j in range(ny + 1):
            x = x0 + MARGIN + i * STEP if nx else cx
            y = y0 + MARGIN + j * STEP if ny else cy
            clear = min(_dist_box(x, y, b) for b in pieces)
            score = min(clear, 1.2) - 0.25 * math.hypot(x - cx, y - cy)
            if score > best + 1e-9:
                best, at = score, (x, y)
    return round(at[0], 3), round(at[1], 3)


def _stair_box(st):
    ox, oy = st["origin"]
    sx, sy = st["size"]
    return ox, oy, ox + sx, oy + sy


def rooms(spec, furniture=()):
    if not isinstance(spec, dict) or spec.get("kind") != "building":
        return []
    sts = _storeys(spec)
    order = [s["name"] for s in sorted(spec.get("storeys") or [], key=lambda s: s.get("elevation", 0.0))]
    rs = spec.get("rooms") or []
    clears = []
    for r in rs:
        try:
            clears.append((r.get("storey"), room_clear(spec, r)))
        except (AttributeError, KeyError, TypeError, ValueError, ZeroDivisionError):
            clears.append((None, None))
    # furnish(spec) has one entry per room that is a dict, in order
    dict_rooms = [i for i, r in enumerate(rs) if isinstance(r, dict)]
    pieces, stands = {}, {}
    for k, f in enumerate(furniture or []):
        i = f.get("index", dict_rooms[k] if k < len(dict_rooms) else None)
        if i is None:
            continue
        if f.get("stand"):
            stands[i] = f["stand"]
        pieces.setdefault(i, []).extend(furniture_boxes(f))
        if not f.get("pieces"):
            for s in f.get("solids") or []:
                if s.get("part") in ("floor_finish", "ceiling") or "min" not in s:
                    continue
                pieces.setdefault(i, []).append((s["min"][0], s["min"][1], s["max"][0], s["max"][1]))
    walls = {w["id"]: w for w in spec.get("walls") or []}
    out = []
    for i, r in enumerate(rs):
        if not isinstance(r, dict):
            continue
        st, c = clears[i]
        if not c or st not in sts:
            continue
        s = sts[st]
        z0 = s.get("elevation", 0.0)
        ceil = z0 + s.get("height", 3.0) - s.get("slab_thickness", 0.15)
        box = poly_bbox(c)
        if i in stands:
            ex, ey, ez = (round(v, 4) for v in stands[i])
        else:
            ex, ey = _eye(box, pieces.get(i, []))
            ez = round(z0 + EYE, 4)
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        out.append({"index": i, "storey": st, "name": r.get("name") or "Room %d" % (i + 1),
                    "clear": [[round(p[0], 4), round(p[1], 4)] for p in c], "box": [round(v, 4) for v in box],
                    "size": [round(box[2] - box[0], 3), round(box[3] - box[1], 3)], "floor": z0, "ceiling": round(ceil, 4),
                    "eye": [ex, ey, ez], "look": [round(cx, 4), round(cy, 4), round(z0 + EYE, 4)], "ways": []})
    by_index = {o["index"]: o for o in out}
    halls = []                                 # doors from a room to a hall that is no room: (room index, storey, door, beyond)

    # doors and plain openings: the room on each side, or outside
    for oid, o in zip(opening_ids(spec), spec.get("openings") or []):
        kind = (o.get("fill") or {}).get("type", "window")
        w = walls.get(o.get("wall"))
        if kind not in ("door", "arch") or not w or w.get("storey") not in sts:
            continue
        L = wall_len(w)
        if L < 1e-9:
            continue
        ux, uy = (w["end"][0] - w["start"][0]) / L, (w["end"][1] - w["start"][1]) / L
        nx, ny = -uy, ux
        m = o["offset"] + o["width"] / 2
        px, py = w["start"][0] + ux * m, w["start"][1] + uy * m
        d = wall_t(w) / 2 + 0.2
        st = w["storey"]
        a = _room_at(clears, st, px + nx * d, py + ny * d)
        b = _room_at(clears, st, px - nx * d, py - ny * d)
        z = sts[st].get("elevation", 0.0) + MARK
        for here, there in ((a, b), (b, a)):
            if here is None or here not in by_index:
                continue
            if there is None and w.get("type") == "ext":
                way = {"kind": "outside", "to": None, "to_name": "Outside"}
            elif there is None:
                # a door to a hall that is no room: the stair may be there (linked below)
                sgn = 1 if here == b else -1
                halls.append((here, st, (px, py), (px + sgn * nx * d, py + sgn * ny * d)))
                continue
            elif there not in by_index:
                continue
            else:
                way = {"kind": "door", "to": there, "to_name": by_index[there]["name"]}
            way.update(opening=oid, at=[round(px, 4), round(py, 4), round(z, 4)], width=o["width"])
            by_index[here]["ways"].append(way)

    # the stair: from the room nearest its foot on its storey, to the room nearest it on the storey above, and back
    for k, sr in enumerate(spec.get("stairs") or []):
        try:
            sb = _stair_box(sr)
        except (KeyError, TypeError, ValueError):
            continue
        st = sr.get("storey")
        if st not in order or order.index(st) + 1 >= len(order):
            continue
        up = order[order.index(st) + 1]
        scx, scy = (sb[0] + sb[2]) / 2, (sb[1] + sb[3]) / 2

        def nearest(storey):
            best = None
            for o in out:
                if o["storey"] != storey:
                    continue
                dd = _dist_box(scx, scy, o["box"])
                if best is None or dd < best[0] - 1e-9:
                    best = (dd, o)
            return best[1] if best and best[0] < 3.0 else None
        def hall_door(storey):
            # a door from a room into the hall the stair stands in: the way to the stair goes through it
            best = None
            for i, hs, door, beyond in halls:
                if hs != storey:
                    continue
                dd = _dist_box(beyond[0], beyond[1], sb)
                if dd < 1.5 and (best is None or dd < best[0] - 1e-9):
                    best = (dd, by_index[i], door)
            return best
        at = {}
        lo, hi = nearest(st), nearest(up)
        for storey, which in ((st, "lo"), (up, "hi")):
            hd = hall_door(storey)
            if hd:
                at[which] = hd[2]
                if which == "lo":
                    lo = hd[1]
                else:
                    hi = hd[1]
        if not lo or not hi:
            continue
        for here, there, kind, which in ((lo, hi, "up", "lo"), (hi, lo, "down", "hi")):
            if which in at:
                x, y = at[which]
            else:
                # the mark stands on the edge of this room's box nearest the stair
                x = min(max(scx, here["box"][0]), here["box"][2])
                y = min(max(scy, here["box"][1]), here["box"][3])
            here["ways"].append({"kind": kind, "opening": None, "to": there["index"], "to_name": there["name"], "to_storey": there["storey"],
                                 "at": [round(x, 4), round(y, 4), round(here["floor"] + MARK, 4)]})

    # the first view in each room, and the view on arriving through each of its ways
    low = min((o["floor"] for o in out), default=0.0)
    for o in out:
        o["view"] = first_view(o, pieces.get(o["index"], []), ground=abs(o["floor"] - low) < 1e-6)
    for o in out:
        for w in o["ways"]:
            if w["to"] is None or w["to"] not in by_index:
                continue
            there = by_index[w["to"]]
            back = [v for v in there["ways"] if v["to"] == o["index"] and (v["opening"] == w["opening"] or w["kind"] in ("up", "down"))]
            door = (back[0] if back else w)["at"]
            w["arrive"] = arrive_view(there, pieces.get(there["index"], []), door)
    return out


# ---------------------------------------------------------------- views: where a person stands and looks
VIEW_MARGIN = 0.4      # the eye keeps this far from the walls and from every piece of furniture
VIEW_STEP = 0.2        # standing points are tried on this grid, then the best one is refined on a 0.05 m grid round it
DIRS = 36              # directions tried, every 10 degrees, then refined to 2.5 degrees
CAR_BACK = 1.8         # in a parking room open to the road, the eye stands this far out from the opening


def ray(box, pieces, p, u, inside=True):
    """How far a level line of sight from p along u runs in plan before it meets a piece of furniture higher than SIGHT
    (pieces are (x0, y0, x1, y1) or (x0, y0, x1, y1, height above the floor)) or leaves the room's clear box (a sight
    line from outside the box runs to the far side of the box)."""
    x0, y0, x1, y1 = box
    t_out = math.inf
    for a, d, lo, hi in ((p[0], u[0], x0, x1), (p[1], u[1], y0, y1)):
        if abs(d) > 1e-12:
            t_out = min(t_out, max((lo - a) / d, (hi - a) / d))
    t = t_out
    for b in pieces:
        if len(b) > 4 and b[4] < SIGHT:       # a piece's rectangle (height 0) or a low part: seen over
            continue
        lo, hi = 0.0, t
        for a, d, bl, bh in ((p[0], u[0], b[0], b[2]), (p[1], u[1], b[1], b[3])):
            if abs(d) < 1e-12:
                if a < bl or a > bh:
                    lo = math.inf
                continue
            ta, tb = sorted(((bl - a) / d, (bh - a) / d))
            lo, hi = max(lo, ta), min(hi, tb)
        if lo <= hi and lo >= 0:
            t = min(t, lo)
    return max(t, 0.0)


def _wall_dist(box, x, y):
    return min(x - box[0], box[2] - x, y - box[1], box[3] - y)


_CANDS = {}


def _candidates(box, pieces, margin):
    key = (tuple(box), tuple(map(tuple, pieces)), margin)
    if key not in _CANDS:
        if len(_CANDS) > 2000:
            _CANDS.clear()
        _CANDS[key] = _candidates_new(box, pieces, margin)
    return _CANDS[key]


def _candidates_new(box, pieces, margin):
    x0, y0, x1, y1 = box
    out = []
    nx = int((x1 - x0 - 2 * margin) / VIEW_STEP + 1e-9)
    ny = int((y1 - y0 - 2 * margin) / VIEW_STEP + 1e-9)
    if nx < 0 or ny < 0:
        return out
    for i in range(nx + 1):
        for j in range(ny + 1):
            x, y = x0 + margin + i * VIEW_STEP, y0 + margin + j * VIEW_STEP
            if all(_dist_box(x, y, b) >= margin - 1e-9 for b in pieces):
                out.append((x, y))
    return out


def _view(r, x, y, ux, uy, ahead):
    return {"eye": [round(x, 4), round(y, 4), round(r["floor"] + EYE, 4)], "dir": [round(ux, 6), round(uy, 6)], "pitch": PITCH,
            "ahead": round(ahead, 3)}


def _best(r, pieces, cands, score_extra=None, margin=None):
    b = _best_of(r, pieces, cands, score_extra)
    if b is None or margin is None:
        return b
    # refine round the best point, keeping the same margins
    _, bx, by = b[0], b[1], b[2]
    fine = [(bx + i * 0.05, by + j * 0.05) for i in range(-3, 4) for j in range(-3, 4)]
    box = r["box"]
    fine = [(x, y) for x, y in fine if _wall_dist(box, x, y) >= margin - 1e-9 and all(_dist_box(x, y, q) >= margin - 1e-9 for q in pieces)]
    b2 = _best_of(r, pieces, fine, score_extra, [math.atan2(b[4], b[3]) + math.radians(2.5 * k) for k in range(-4, 5)])
    return b2 if b2 and b2[0] > b[0] else b


HALF_VIEW = math.radians(37.5)    # half of the 75 degrees across that the live view shows inside
PITCH = -5.0                      # the first view looks this many degrees below level: nearly level, a little floor in view
NEAR = 1.2                        # floor nearer than this is below the bottom of a nearly level view


def _samples(box, pieces):
    """Points of the floor and of the furniture (every 0.3 m): what a view should take in."""
    x0, y0, x1, y1 = box
    nx, ny = max(int((x1 - x0) / 0.3), 1), max(int((y1 - y0) / 0.3), 1)
    floor = [(x0 + (i + 0.5) * (x1 - x0) / nx, y0 + (j + 0.5) * (y1 - y0) / ny) for i in range(nx) for j in range(ny)]
    # each piece by its area: points every 0.3 m over its plan, so a bed counts for more than a side table
    pts = []
    for q in pieces:
        if len(q) > 4 and q[4] > 0:          # the tall parts are already inside their piece's rectangle
            continue
        mx, my = max(int((q[2] - q[0]) / 0.3), 1), max(int((q[3] - q[1]) / 0.3), 1)
        pts += [(q[0] + (i + 0.5) * (q[2] - q[0]) / mx, q[1] + (j + 0.5) * (q[3] - q[1]) / my) for i in range(mx) for j in range(my)]
    return floor, pts


def _in_view(x, y, pts):
    """Sorted directions (radians) from (x, y) to each point more than 0.5 m away."""
    return sorted(math.atan2(py - y, px - x) for px, py in pts if math.hypot(px - x, py - y) > NEAR)


def _count(angles, a):
    """How many of the sorted angles lie within HALF_VIEW of a."""
    lo, hi = a - HALF_VIEW, a + HALF_VIEW
    n = 0
    for shift in (-2 * math.pi, 0.0, 2 * math.pi):
        n += bisect.bisect_right(angles, hi - shift) - bisect.bisect_left(angles, lo - shift)
    return n


def _best_of(r, pieces, cands, score_extra=None, angles=None):
    """Score of a view: the clear line ahead (up to the room's longer side), plus how much of the floor and how many
    pieces of furniture are in the 75 degrees across, so a view takes in the room rather than a blank wall. A view
    whose clear line ahead is shorter than half the room's longer side is only taken when there is no other."""
    best = None
    floor, mids = _samples(r["box"], pieces)
    L = max(r["box"][2] - r["box"][0], r["box"][3] - r["box"][1])
    for (x, y) in cands:
        fa, pa = _in_view(x, y, floor), _in_view(x, y, mids)
        for a in angles or [2 * math.pi * k / DIRS for k in range(DIRS)]:
            a = (a + math.pi) % (2 * math.pi) - math.pi
            ux, uy = math.cos(a), math.sin(a)
            d = ray(r["box"], pieces, (x, y), (ux, uy))
            sc = min(d, L) / L + 1.2 * _count(fa, a) / max(len(floor), 1) + (0.9 * _count(pa, a) / len(mids) if mids else 0.0)
            if d < L / 2 - 1e-9:
                sc -= 5.0
            if score_extra:
                sc += score_extra(x, y, ux, uy, d)
            if best is None or sc > best[0] + 1e-9:
                best = (sc, x, y, ux, uy, d)
    return best


_VIEWS = {}


def _cached(kind, r, pieces, extra, make):
    """Views depend only on the room's box, its furniture, its ways and the floor level; storeys that repeat (a block of
    flats) work them out once."""
    key = (kind, tuple(r["box"]), r["floor"], tuple(map(tuple, pieces)), extra,
           tuple((w["kind"], w.get("width"), tuple(w["at"])) for w in r["ways"]))
    if key not in _VIEWS:
        if len(_VIEWS) > 4000:
            _VIEWS.clear()
        _VIEWS[key] = make()
    return json_copy(_VIEWS[key])


def json_copy(v):
    return {k: (list(x) if isinstance(x, list) else x) for k, x in v.items()}


def first_view(r, pieces, ground=True):
    return _cached("first", r, pieces, ground, lambda: _first_view(r, pieces, ground))


def arrive_view(r, pieces, door):
    return _cached("arrive", r, pieces, tuple(door), lambda: _arrive_view(r, pieces, door))


def _first_view(r, pieces, ground=True):
    """The view on stepping into a room from the list: level, from eye height, along the longest clear line of the room,
    standing where that line is longest (a sight line meets a wall or a piece of furniture). A parking room open to the
    road is seen from outside its opening, the whole car in view."""
    box = r["box"]
    wide = [w for w in r["ways"] if w["kind"] == "outside" and (w.get("width") or 0) >= 2.0]
    if wide and pieces and ground:
        w = max(wide, key=lambda v: v.get("width") or 0)
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        nx, ny = cx - w["at"][0], cy - w["at"][1]
        if abs(nx) > abs(ny):
            nx, ny = math.copysign(1.0, nx), 0.0
        else:
            nx, ny = 0.0, math.copysign(1.0, ny)
        x, y = w["at"][0] - nx * CAR_BACK, w["at"][1] - ny * CAR_BACK
        return _view(r, x, y, nx, ny, ray(box, pieces, (x, y), (nx, ny)))
    for margin in (VIEW_MARGIN, 0.3, 0.2, 0.1):
        cands = _candidates(box, pieces, margin)
        if cands:
            b = _best(r, pieces, cands, margin=margin)
            return _view(r, b[1], b[2], b[3], b[4], b[5])
    x, y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    return _view(r, x, y, 1.0, 0.0, ray(box, pieces, (x, y), (1.0, 0.0)))


def _arrive_view(r, pieces, door):
    """The view on coming into a room through a door (or up or down the stair) at door: just inside it, looking on into
    the room, level, along the longest clear line from there."""
    box = r["box"]
    dx, dy = door[0], door[1]
    for margin in (VIEW_MARGIN, 0.3, 0.2, 0.1):
        cands = _candidates(box, pieces, margin)
        for reach in (1.3, 2.0, 3.0, 99.0):
            near = [c for c in cands if math.hypot(c[0] - dx, c[1] - dy) <= reach]
            if not near:
                continue

            def extra(x, y, ux, uy, d):
                L = math.hypot(x - dx, y - dy)
                into = ((x - dx) * ux + (y - dy) * uy) / L if L > 1e-9 else 0.0
                return -0.25 * L + (0.0 if into > 0.1 else -10.0)
            b = _best(r, pieces, near, extra, margin=margin)
            return _view(r, b[1], b[2], b[3], b[4], b[5])
    return first_view(r, pieces)
