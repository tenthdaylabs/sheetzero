"""Doors and windows, placed by code after the rooms.

A door goes where two rooms must connect (the links), then more doors are added until every room can be
reached from the main door. Windows go on outside walls.
"""
import math

from .rulesdata import DEFAULTS, forbidden_pair
from shared.rules import G as APP  # the app's own guideline figures: a plan should raise none of them

WINDOW_H_MM = 1200  # the bridge draws windows 1.2 m high on a 0.9 m sill
BALCONY_END_MM = 300  # wall kept at each end of a balcony's open side
TALL_H_MM = 1350  # or, where a room needs it, 1.35 m high on a 0.75 m sill: the head stays at 2.1 m
WINDOW_MAX_MM = 2400  # one window at most this wide; a room that needs more gets a second window
CANOPY_SIDE_MM = 200  # the starting look's door canopy runs this far past the main door at each side
CANOPY_CLEAR_MM = CANOPY_SIDE_MM + 150 + 50  # a window's sunshade (0.15 m past it) stays clear of the canopy

LIGHT = set(DEFAULTS["needs_outside_wall"]) | {"dining", "stair", "pooja", "utility"}
# which neighbour to open into first when a room is not yet reachable
PREFER = ["passage", "living", "family", "dining", "sitout", "utility", "bedroom", "kitchen", "study", "office", "guest", "stair", "terrace"]


def shared(a, b):
    """The wall a and b share: ('v', x, y0, y1) or ('h', y, x0, x1), or None."""
    if a["x"] + a["w"] == b["x"] or b["x"] + b["w"] == a["x"]:
        x = b["x"] if a["x"] + a["w"] == b["x"] else a["x"]
        y0, y1 = max(a["y"], b["y"]), min(a["y"] + a["h"], b["y"] + b["h"])
        if y1 > y0:
            return ("v", x, y0, y1)
    if a["y"] + a["h"] == b["y"] or b["y"] + b["h"] == a["y"]:
        y = b["y"] if a["y"] + a["h"] == b["y"] else a["y"]
        x0, x1 = max(a["x"], b["x"]), min(a["x"] + a["w"], b["x"] + b["w"])
        if x1 > x0:
            return ("h", y, x0, x1)
    return None


def outer_edges(r, fp):
    """Edges of room r on the footprint outline: list of (side, seg) with seg like shared()."""
    out = []
    if r["y"] == fp["y"]:
        out.append(("front", ("h", r["y"], r["x"], r["x"] + r["w"])))
    if r["y"] + r["h"] == fp["y"] + fp["h"]:
        out.append(("rear", ("h", r["y"] + r["h"], r["x"], r["x"] + r["w"])))
    if r["x"] == fp["x"]:
        out.append(("left", ("v", r["x"], r["y"], r["y"] + r["h"])))
    if r["x"] + r["w"] == fp["x"] + fp["w"]:
        out.append(("right", ("v", r["x"] + r["w"], r["y"], r["y"] + r["h"])))
    return out


def usable(seg, fp, t_out, t_in):
    """The clear part of a wall piece: less half the crossing wall at each end (half the outside wall at the outline)."""
    o, c, a, b = seg
    lo, hi = (fp["y"], fp["y"] + fp["h"]) if o == "v" else (fp["x"], fp["x"] + fp["w"])
    ha = t_out / 2 if a in (lo, hi) else t_in / 2
    hb = t_out / 2 if b in (lo, hi) else t_in / 2
    return (o, c, a + ha, b - hb)


def _cut(seg, width, at=0.5):
    """An opening of `width` on the clear segment, centred near `at`, kept inside it."""
    o, c, s0, s1 = seg
    mid = s0 + (s1 - s0) * at
    a = max(s0, min(s1 - width, mid - width / 2))
    a = int(math.ceil(a / 10.0) * 10)
    if a + width > s1:
        a = int(math.floor((s1 - width) / 10.0) * 10)
    if o == "v":
        return {"x1": c, "y1": a, "x2": c, "y2": a + width}
    return {"x1": a, "y1": c, "x2": a + width, "y2": c}


def _door_width(t1, t2):
    """Never under the app's guideline: a door that does not fit a wall goes on another wall, it is not made narrower."""
    w = DEFAULTS["door_width_mm"]
    if "toilet" in (t1, t2):
        mm = w["toilet"]
    elif "stair" in (t1, t2):
        mm = w["stair"]
    else:
        mm = w["room"]
    return max(mm, int(round(APP["door_width"] * 1000)))


def clear_area_m2(r, fp, t_out, t_in):
    def half(on_edge):
        return (t_out if on_edge else t_in) / 2
    w = r["w"] - half(r["x"] == fp["x"]) - half(r["x"] + r["w"] == fp["x"] + fp["w"])
    d = r["h"] - half(r["y"] == fp["y"]) - half(r["y"] + r["h"] == fp["y"] + fp["h"])
    return max(w, 0) * max(d, 0) / 1e6


STAIR_SIDE_MM = 1200  # a side-wall door into the stair has its far jamb within this of the box's road-side end


def stair_stretch(st, seg, level):
    """The part of a wall piece of the stair box where its door may go, or None. The app's dog-leg starts and arrives at
    the box's road-side end (low y): the door sits on that edge anywhere along it, or on the right side wall with its far
    jamb within STAIR_SIDE_MM of that end (every floor), or on the left side wall there (ground floor only: upstairs the
    left half at that end is the open well)."""
    o, c, a, b = seg
    if o == "h":
        return seg if c == st["y"] else None
    if c == st["x"] + st["w"] or (c == st["x"] and level == 0):
        hi = min(b, st["y"] + STAIR_SIDE_MM)
        return (o, c, a, hi) if hi > a else None
    return None


def place(plan, links, entrance, brief_floors, stair_position="inside"):
    """Adds 'doors' and 'windows' to every floor of plan. links: [(floor, a, b)]. Returns plan."""
    fp = plan["footprint"]
    walls = plan.get("walls") or {"outer": DEFAULTS["walls_mm"]["outer"], "inner": DEFAULTS["walls_mm"]["inner"]}
    t_out, t_in = walls["outer"], walls["inner"]

    def U(seg):
        return usable(seg, fp, t_out, t_in)

    for fl in plan["floors"]:
        f = fl["level"]
        rooms = {r["id"]: r for r in fl["rooms"]}
        doors, have = [], set()

        def add(a, b, main=False):
            ra, rb = rooms[a], rooms[b]
            if forbidden_pair(ra["type"], rb["type"]):
                return False
            seg = shared(ra, rb)
            wd = _door_width(ra["type"], rb["type"])
            if not seg:
                return False
            seg = U(seg)
            at = 0.5
            if "stair" in (ra["type"], rb["type"]):
                seg = stair_stretch(ra if ra["type"] == "stair" else rb, seg, f)
                if seg is None:
                    return False
                at = 0.0 if seg[0] == "v" else 0.5  # on a side wall, as near the road-side end as it goes
            if seg[3] - seg[2] < wd + 40:
                return False
            d = dict(_cut(seg, wd, at), a=a, b=b, width=wd)
            doors.append(d)
            have.add(tuple(sorted((a, b))))
            return True

        for (lf, a, b) in links:
            if lf == f and a in rooms and b in rooms and tuple(sorted((a, b))) not in have:
                add(a, b)
        starts = set()
        if f == 0 and entrance in rooms:
            r = rooms[entrance]
            for side, seg in outer_edges(r, fp):
                seg = U(seg)
                if side == "front" and seg[3] - seg[2] >= DEFAULTS["door_width_mm"]["main"] + 40:
                    # at one end of the room's front wall, so the rest of it is one stretch for a wide window
                    doors.append(dict(_cut(seg, DEFAULTS["door_width_mm"]["main"], at=0.0), a=entrance, b="outside", width=DEFAULTS["door_width_mm"]["main"], main=True))
                    starts.add(entrance)
                    break
        for r in fl["rooms"]:
            if f == 0 and r["type"] == "parking":
                for side, seg in outer_edges(r, fp):
                    if side == "front":
                        seg = U(seg)
                        wd = int(min(seg[3] - seg[2] - 40, 3000) // 10 * 10)
                        doors.append(dict(_cut(seg, wd), a=r["id"], b="outside", width=wd, vehicle=True))
                        break
            if r["type"] == "stair" and f == 0 and stair_position == "outside":
                edges = sorted(outer_edges(r, fp), key=lambda e: e[0] != "front")
                if edges and U(edges[0][1])[3] - U(edges[0][1])[2] >= 840:
                    doors.append(dict(_cut(U(edges[0][1]), 800), a=r["id"], b="outside", width=800))
                    starts.add(r["id"])
        if f > 0 and "stair" in rooms:
            starts.add("stair")
        if f == 0 and "stair" in rooms and stair_position == "outside":
            starts.add("stair")
        # make every room reachable
        skip = {"parking"} if f == 0 else set()

        def reach():
            seen, todo = set(), list(starts)
            adj = {}
            for d in doors:
                if d["b"] != "outside":
                    adj.setdefault(d["a"], set()).add(d["b"])
                    adj.setdefault(d["b"], set()).add(d["a"])
            while todo:
                n = todo.pop()
                if n in seen:
                    continue
                seen.add(n)
                todo.extend(adj.get(n, ()))
            return seen

        for _ in range(len(rooms) + 2):
            seen = reach()
            missing = [r for r in fl["rooms"] if r["id"] not in seen and r["type"] not in skip]
            if not missing:
                break
            grew = False
            for r in missing:
                opts = []
                for o in fl["rooms"]:
                    if o["id"] in seen and o["id"] != r["id"] and tuple(sorted((o["id"], r["id"]))) not in have:
                        rank = PREFER.index(o["type"]) if o["type"] in PREFER else len(PREFER)
                        if r["type"] == "toilet" and o["type"] in ("kitchen", "dining"):
                            continue
                        if o["type"] == "bedroom" and r["type"] not in ("toilet", "terrace", "study", "store"):
                            rank += 20
                        opts.append((rank, o["id"]))
                for _, oid in sorted(opts):
                    if add(r["id"], oid):
                        grew = True
                        break
            if not grew:
                break
        fl["doors"] = doors
        # windows: enough glass for the app's guideline (10% of the clear floor, 12.5% for a kitchen) where the outside walls
        # have the length; otherwise the most that fits, and the room is named in plan["window_short"]
        outside = [d for d in doors if d["b"] == "outside"]
        wins = []
        for r in fl["rooms"]:
            if (r["type"] not in LIGHT and not (r["type"] == "terrace" and f > 0)) or r["type"] == "parking":
                continue
            edges = outer_edges(r, fp)
            if not edges:
                continue
            free = []
            for side, seg in edges:
                o, c, a, b = U(seg)
                cuts = []
                for d in outside:
                    margin = CANOPY_CLEAR_MM if d.get("main") else 100
                    if o == "h" and d["y1"] == d["y2"] == c:
                        cuts.append((min(d["x1"], d["x2"]) - margin, max(d["x1"], d["x2"]) + margin))
                    if o == "v" and d["x1"] == d["x2"] == c:
                        cuts.append((min(d["y1"], d["y2"]) - margin, max(d["y1"], d["y2"]) + margin))
                start = a
                for lo, hi in sorted(cuts):
                    if min(lo, b) > start:
                        free.append((o, c, start, min(lo, b), side))
                    start = max(start, hi)
                if b > start:
                    free.append((o, c, start, b, side))
            # the road side first, so a room at the front looks out at the front; then the longest stretches
            free.sort(key=lambda f: (f[4] != "front", f[2] - f[3]))
            exact = 0
            if r["type"] == "terrace" and f > 0:
                # a covered balcony: one open arch on each outside wall, 0.3 m of wall kept at each end (bridge: sill 1.0 m)
                for side, seg in edges:
                    o, c, a, b = U(seg)
                    end = BALCONY_END_MM if b - a - 2 * BALCONY_END_MM >= 600 else 150  # a short side keeps 0.15 m at each end
                    wd = int((b - a - 2 * end) // 10 * 10)
                    if wd >= 600:
                        wins.append(dict(_cut((o, c, a + end, b - end), wd), room=r["id"], width=wd, side=side, kind="arch"))
                continue
            if r["type"] == "toilet":
                widths = [600]
            elif r["type"] == "stair":
                widths = [900]
            else:
                ratio = APP["window_ratio_kitchen" if r["type"] == "kitchen" else "window_ratio"]
                exact = clear_area_m2(r, fp, t_out, t_in) * ratio / (WINDOW_H_MM / 1000.0) * 1000
                need = int(math.ceil(exact / 50.0) * 50) + 50  # a little over, so rounding never leaves it short
                widths = [max(900, need)]
            got, left = 0, widths[0]
            for o, c, lo, hi, side in free:
                if left <= 0 or len([w for w in wins if w["room"] == r["id"]]) >= 3:
                    break
                room_for = int((hi - lo - 20) // 10 * 10)
                if room_for < 600 or (got and room_for < 900):
                    continue
                wd = min(room_for, WINDOW_MAX_MM if left > WINDOW_MAX_MM else max(left, 900 if r["type"] not in ("toilet",) else 600))
                if r["type"] in ("toilet", "stair"):
                    wd = min(room_for, widths[0])
                wins.append(dict(_cut((o, c, lo, hi), wd), room=r["id"], width=wd, side=side))
                got += wd
                left -= wd
                if r["type"] in ("toilet", "stair"):
                    break
            if r["type"] not in ("toilet", "stair") and exact * WINDOW_H_MM / TALL_H_MM <= got < exact:
                # a little short at 1.2 m: the same windows 1.35 m high (sill 0.75 m, head still at 2.1 m) give enough glass
                for w in wins:
                    if w["room"] == r["id"]:
                        w["height_mm"] = TALL_H_MM
                got = exact
            if r["type"] not in ("toilet", "stair") and got < exact:
                plan.setdefault("window_short", []).append(r["name"])
        fl["windows"] = wins
    return plan


def links_from_programme(prog):
    out = []
    for r in prog["rooms"]:
        for o in r["adjacent_to"]:
            if r["id"] < o or o == "stair":
                out.append((r["floor"], r["id"], o))
    return out
