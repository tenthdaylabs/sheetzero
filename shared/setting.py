"""The setting round a house: a picture of the plot, the road and the ground beyond. For the picture only, not part of the design.

setting(spec) gives plain solids in the same form as shared/solids.py (kind, element, part, colour, shape box with
min and max, metres, Z up, spec coordinates). The Blender build (engine/setting.py) and the live 3D view
(web/setting.js) both draw from it. Nothing here is a part of the house: every solid has kind "context" or
"ground", none of it is counted in the quantities or the checks, and none of it is drawn in the plans, the
elevations or the DXF. A spec with no plot gets no setting.

What it holds, when the spec has a plot:
  paving    over the plot inside the compound wall, a few centimetres thick, under the house
  drive     from the road to the parking door, or to the main door when there is no parking door
  wall      a compound wall along the plot boundary, about 1.5 m high: solid on the sides and rear; on the road
            side a low solid wall with a steel railing above, with a gate opening in front of the drive
  road      a kerb, a footpath and a strip of road along the road side of the plot, and a kerb on the far side

hero_camera(spec, aspect) works out a still camera from the road side: three quarters on, about eye height,
level (upright walls stay upright), the whole house and some of the plot in frame, with the horizon in frame.
The engine and the tests use it.

All geometry is made in a road frame (u along the road, v into the plot, the road at v < 0) and turned to the
spec's frame by a quarter turn, so every road side works the same way.
"""
import math

from . import look
from .geom import poly_bbox
from .rules import outer_footprint

NOTE = "setting, for the picture only, not part of the design"

WALL_H = 1.5            # compound wall height
WALL_T = 0.2            # compound wall thickness
INSET = 0.03            # the wall's outer face stands this far inside the plot line, so the piers stand proud of it
LOW_H = 0.9             # road side: solid wall up to here, railing above
PIER = 0.35             # piers at the corners and both sides of the gate
PIER_H = 1.65
COPING_T = 0.05
BAR = 0.02              # railing bar, square
BAR_STEP = 0.125
FOOTPATH = 1.5          # between the plot boundary and the kerb
KERB_W, KERB_H = 0.15, 0.15
ROAD_W = 7.0
ROAD_RUN = 150.0        # road length either side of the plot
PAVE_T = 0.02           # paving top; the house apron (shared/solids.py) is 0.04 high and sits on it
DRIVE_T = 0.03
PATH_W = 1.2            # least path and wicket gate width

COLOURS = {             # no red and no yellow (tests/test_palette.py)
    "paving": "#B5B1A7", "drive": "#8F918E", "road": "#4B4E53", "kerb": "#C8C9C4", "footpath": "#A6A49D",
    "railing": "#2F3A40", "field": "#7E8C66", "tree": "#4C6A3A", "trunk": "#5B5650",
}

SIDES = ("front", "rear", "left", "right")


# ---------------------------------------------------------------- road frame
class Frame:
    """Road frame of a plot. u runs along the road, v from the road into the plot; the plot is [0, W] x [0, D]."""

    def __init__(self, plot):
        self.side = plot.get("road", "front") if plot.get("road") in SIDES else "front"
        self.ox, self.oy = (plot.get("origin") or [0.0, 0.0])[:2]
        self.pw, self.pd = float(plot["width"]), float(plot["depth"])
        self.W, self.D = (self.pd, self.pw) if self.side in ("left", "right") else (self.pw, self.pd)

    def world(self, u, v):
        ox, oy, pw, pd = self.ox, self.oy, self.pw, self.pd
        return {"front": (ox + u, oy + v), "rear": (ox + pw - u, oy + pd - v),
                "left": (ox + v, oy + pd - u), "right": (ox + pw - v, oy + u)}[self.side]

    def local(self, x, y):
        ox, oy, pw, pd = self.ox, self.oy, self.pw, self.pd
        return {"front": (x - ox, y - oy), "rear": (ox + pw - x, oy + pd - y),
                "left": (oy + pd - y, x - ox), "right": (y - oy, ox + pw - x)}[self.side]

    def world_dir(self, du, dv):
        a = self.world(du, dv)
        b = self.world(0.0, 0.0)
        return a[0] - b[0], a[1] - b[1]

    def box(self, u0, u1, v0, v1, z0, z1):
        """A box given in the road frame, as world min and max."""
        p, q = self.world(u0, v0), self.world(u1, v1)
        return [min(p[0], q[0]), min(p[1], q[1]), z0], [max(p[0], q[0]), max(p[1], q[1]), z1]


def _r(x):
    return round(x + 0.0, 6)


def _solid(F, element, part, colour, u0, u1, v0, v1, z0, z1, kind="context"):
    lo, hi = F.box(min(u0, u1), max(u0, u1), min(v0, v1), max(v0, v1), z0, z1)
    return {"kind": kind, "element": "setting:" + element, "part": part, "colour": colour, "shape": "box",
            "min": [_r(c) for c in lo], "max": [_r(c) for c in hi]}


# ---------------------------------------------------------------- where the drive and the path go
CAR_OPENING = 2.0       # an opening this wide or wider, door or arch, on the road side of the ground storey takes the drive
GATE_EXTRA = 0.5        # a gate is this much wider than the opening it serves
WICKET_GAP = 1.0        # the main door gets its own wicket gate and path when it is further than this from the drive


def _ground_openings(spec, F):
    """Doors and arches on outside walls of the lowest storey, in the road frame: dicts with u (centre along the
    road), half (half width), face (the wall's outer face, v), faces_road, main, width."""
    storeys = spec.get("storeys") or []
    if not storeys:
        return []
    from .geom import point_in_poly
    from .rules import wall_t
    low = min(storeys, key=lambda s: s.get("elevation", 0))["name"]
    walls = {w["id"]: w for w in spec.get("walls", []) if w.get("storey") == low and w.get("type") == "ext"}
    fp = spec.get("footprint") or []
    out = []
    for o in spec.get("openings", []):
        kind = (o.get("fill") or {}).get("type", "window")
        if kind not in ("door", "arch") or o.get("wall") not in walls:
            continue
        w = walls[o["wall"]]
        (ax, ay), (bx, by) = w["start"], w["end"]
        L = math.hypot(bx - ax, by - ay)
        if L < 1e-9:
            continue
        ux, uy = (bx - ax) / L, (by - ay) / L
        nx, ny = -uy, ux
        m = o["offset"] + o["width"] / 2
        cx, cy = ax + ux * m, ay + uy * m
        if point_in_poly(cx + nx * 0.3, cy + ny * 0.3, fp):
            nx, ny = -nx, -ny
        u, v = F.local(cx, cy)
        _, dv = F.local(cx + nx, cy + ny)
        out.append({"u": u, "half": o["width"] / 2, "width": o["width"], "face": v - wall_t(w) / 2,
                    "faces_road": (dv - v) < -0.99, "main": bool((o.get("fill") or {}).get("main")), "kind": kind})
    return out


def entries(spec, F=None):
    """The ways in from the road, in the road frame: a list of {"name": "drive" or "path", "g0", "g1" (the gate
    opening along the road), "end" (where it stops: the house face)}. The first is the drive (its gate is the main
    gate). The widest opening of CAR_OPENING or more on the road side of the ground storey, door or arch, takes the
    drive, with a gate GATE_EXTRA wider. The main door shares the drive when it is within WICKET_GAP of it, and
    otherwise gets a narrow wicket gate and a path of its own. With no car opening the drive is a path to the main
    door. With nothing on the road side, a path runs to the house's road face."""
    F = F or Frame(spec["plot"])
    W = F.W
    lo_u, hi_u = 2 * PIER, W - 2 * PIER
    hx0, hy0, hx1, hy1 = poly_bbox(outer_footprint(spec))
    us, vs = zip(*[F.local(x, y) for x in (hx0, hx1) for y in (hy0, hy1)])
    hu0, hu1, hv0 = min(us), max(us), max(min(vs), 0.0)
    ops = _ground_openings(spec, F)
    road = [o for o in ops if o["faces_road"]]
    cars = [o for o in road if o["width"] >= CAR_OPENING - 1e-9]
    car = max(cars, key=lambda o: (o["width"], -o["u"])) if cars else None
    mains = [o for o in road if o["main"] and o is not car] or [o for o in road if o["kind"] == "door" and o is not car]
    main = mains[0] if mains else None

    def span(c, w):
        w = min(w, hi_u - lo_u)
        g0 = min(max(c - w / 2, lo_u), hi_u - w)
        return g0, g0 + w

    out = []
    if car:
        g0, g1 = span(car["u"], car["width"] + GATE_EXTRA)
        drive = {"name": "drive", "g0": g0, "g1": g1, "end": max(car["face"], 0.0)}
        out.append(drive)
        if main:
            m0, m1 = main["u"] - main["half"], main["u"] + main["half"]
            gap = max(m0 - g1, g0 - m1, 0.0)
            p0, p1 = span(main["u"], max(main["width"] + 0.3, PATH_W))
            apart = p1 + 2 * PIER + 0.3 <= g0 or g1 + 2 * PIER + 0.3 <= p0
            if gap > WICKET_GAP and apart:
                out.append({"name": "path", "g0": p0, "g1": p1, "end": max(main["face"], 0.0)})
            else:                                   # the door is next to the drive: widen the drive to take it in
                drive["g0"], drive["g1"] = span((min(g0, m0 - 0.2) + max(g1, m1 + 0.2)) / 2, max(g1, m1 + 0.2) - min(g0, m0 - 0.2))
                drive["end"] = max(min(car["face"], main["face"]), 0.0)
    elif main:
        g0, g1 = span(main["u"], max(main["width"] + GATE_EXTRA, PATH_W))
        out.append({"name": "drive", "g0": g0, "g1": g1, "end": max(main["face"], 0.0)})
    else:
        c = (hu0 + hu1) / 2
        for o in ops:
            if o["main"]:
                c = min(max(o["u"], hu0 + PATH_W / 2), hu1 - PATH_W / 2)
        g0, g1 = span(c, PATH_W)
        out.append({"name": "drive", "g0": g0, "g1": g1, "end": hv0})
    return out


# ---------------------------------------------------------------- the setting
CLOSE = 0.6             # a side where the house comes this close to the plot line has no compound wall beside the house
MIN_RUN = 0.3           # shorter wall stretches are left out


def house_box(spec, F=None):
    """The house's body in plan (walls, plinth, slabs, roof, floor bands; not the steps, canopy, sills or sunshades), in
    the road frame: u0, u1, v0, v1. And the main door's steps and canopy, which stand out in front of a door, as a list
    of (u0, u1, v0, v1): no wall or pier stands under them. Sills and sunshades are high up and only a few centimetres
    to half a metre out, so they are not counted."""
    from . import solids as _solids
    F = F or Frame(spec["plot"])
    sl = _solids.solids(spec)
    lo, hi = _solids.bounds(sl, skip=("context",) + OUT_IN_FRONT + ("sill", "sunshade"))
    return _local_box(F, lo[0], lo[1], hi[0], hi[1]), [_local_box(F, t["min"][0], t["min"][1], t["max"][0], t["max"][1])
                                                        for t in sl if t["kind"] in OUT_IN_FRONT and t["shape"] == "box"]


OUT_IN_FRONT = ("steps", "canopy")


def _local_box(F, x0, y0, x1, y1):
    us, vs = zip(*[F.local(x, y) for x in (x0, x1) for y in (y0, y1)])
    return min(us), max(us), min(vs), max(vs)


def _clear(runs, spans):
    """Wall runs with the spans (a, b) taken out, 50 mm either side; stretches shorter than MIN_RUN are left out."""
    for a, b in spans:
        out = []
        for x, y in runs:
            for p, q in ((x, min(y, a - 0.05)), (max(x, b + 0.05), y)):
                if q - p >= MIN_RUN:
                    out.append((p, q))
        runs = out
    return runs


def setting(spec, house=None):
    """Solids of the setting, or [] when the spec has no plot (or is not a building)."""
    if not isinstance(spec, dict) or spec.get("kind") != "building" or not spec.get("plot"):
        return []
    pl = spec["plot"]
    try:
        F = Frame(pl)
    except (KeyError, TypeError, ValueError):
        return []
    if F.W <= 2 * PIER or F.D <= 2 * PIER:
        return []
    W, D = F.W, F.D
    wall_c = look.colour(spec, "wall")
    cap_c = look.colour(spec, "coping")
    out = []
    S = lambda *a, **k: out.append(_solid(F, *a, **k))  # noqa: E731

    # Each side of the plot gets a compound wall only where there is room for it: where the house's body (walls,
    # plinth, floor bands) comes within CLOSE of the plot line on a side, the house is the boundary there and that side
    # has no wall, pier, railing or gate. The main door's steps and canopy are kept clear of every wall and pier.
    (bu0, bu1, bv0, bv1), steps = house if house is not None else house_box(spec, F)
    close = {"left": bu0 < CLOSE, "right": W - bu1 < CLOSE, "road": bv0 < CLOSE, "rear": D - bv1 < CLOSE}
    i0, i1 = INSET, INSET + WALL_T

    # paving over the plot, inside the wall where there is one
    S("paving", "paving", COLOURS["paving"], 0.0 if close["left"] else i1, W if close["right"] else W - i1,
      0.0 if close["road"] else i1, D if close["rear"] else D - i1, 0.0, PAVE_T)

    # the drive, and a path to the main door when it has a gate of its own
    ways = entries(spec, F)
    for e in ways:
        S(e["name"], e["name"], COLOURS["drive"], e["g0"], e["g1"], -FOOTPATH if e["name"] == "drive" else 0.0, e["end"], 0.0, DRIVE_T)
    gates = [] if close["road"] else sorted([e["g0"], e["g1"]] for e in ways)
    reach = PIER + 0.05                      # steps this near a wall line would meet the wall or a pier
    for su0, su1, sv0, sv1 in steps:          # a gate in front of steps opens wide enough to clear them
        if sv0 < reach:
            for g in gates:
                if su1 > g[0] - 2 * PIER - 0.3 and su0 < g[1] + 2 * PIER + 0.3:
                    g[0], g[1] = max(min(g[0], su0 - 0.05), PIER), min(max(g[1], su1 + 0.05), W - PIER)
    merged = []
    for g in gates:                           # gates that now meet become one
        if merged and g[0] < merged[-1][1] + 2 * PIER + 0.3:
            merged[-1][1] = max(merged[-1][1], g[1])
        else:
            merged.append(g)
    gates = [tuple(g) for g in merged]

    def wall(name, u0, u1, v0, v1, h):
        S(name, "compound_wall", wall_c, u0, u1, v0, v1, 0.0, h)
        if u1 - u0 < v1 - v0:            # the coping stands 20 mm proud across the wall (less than INSET), never past the plot line
            u0, u1 = max(u0 - 0.02, 0.0), min(u1 + 0.02, W)
        else:
            v0, v1 = max(v0 - 0.02, 0.0), min(v1 + 0.02, D)
        S(name + ":coping", "compound_coping", cap_c, u0, u1, v0, v1, h, h + COPING_T)

    def pier(name, u, v):
        S(name, "compound_pier", cap_c, u - PIER / 2, u + PIER / 2, v - PIER / 2, v + PIER / 2, 0.0, PIER_H)

    def runs(a, b, side):
        """The wall run along a side: none where the house stands within CLOSE of the plot line."""
        return [] if close[side] else [(a, b)]

    # Piers stand proud of the wall on both faces: two faces in one plane would show as a black seam in Cycles.
    left = _clear(runs(i1, D - i1, "left"), [(a[2], a[3]) for a in steps if a[0] < reach])
    right = _clear(runs(i1, D - i1, "right"), [(a[2], a[3]) for a in steps if W - a[1] < reach])
    rear = _clear(runs(i0, W - i0, "rear"), [(a[0], a[1]) for a in steps if D - a[3] < reach])
    if close["road"]:
        road = []
    else:
        edges = [PIER] + [x for a, b in gates for x in (a - PIER, b + PIER)] + [W - PIER]
        road = [(edges[k], edges[k + 1]) for k in range(0, len(edges), 2) if edges[k + 1] - edges[k] >= 0.05]
    for k, (a, b) in enumerate(left):
        wall("wall_left_%d" % k, i0, i1, a, b, WALL_H)
    for k, (a, b) in enumerate(right):
        wall("wall_right_%d" % k, W - i1, W - i0, a, b, WALL_H)
    for k, (a, b) in enumerate(rear):
        wall("wall_rear_%d" % k, a, b, D - i1, D - i0, WALL_H)
    c = PIER / 2
    near = lambda x, y: abs(x - y) < 1e-6  # noqa: E731
    corners = (("pier_0", c, c, any(near(a, i1) for a, _ in left) or any(near(a, PIER) for a, _ in road)),
               ("pier_1", W - c, c, any(near(a, i1) for a, _ in right) or any(near(b, W - PIER) for _, b in road)),
               ("pier_2", c, D - c, any(near(b, D - i1) for _, b in left) or any(near(a, i0) for a, _ in rear)),
               ("pier_3", W - c, D - c, any(near(b, D - i1) for _, b in right) or any(near(b, W - i0) for _, b in rear)))
    for name, u, v, on in corners:
        if on:
            pier(name, u, v)
    for k, (a, b) in enumerate(gates):
        pier("gate_pier_%d_a" % k, a - PIER / 2, c)
        pier("gate_pier_%d_b" % k, b + PIER / 2, c)
    c = (i0 + i1) / 2
    for k, (u0, u1) in enumerate(road):
        name = "wall_road_%d" % k
        wall(name, u0, u1, i0, i1, LOW_H)
        top = LOW_H + COPING_T
        S(name + ":rail", "railing", COLOURS["railing"], u0, u1, c - BAR, c + BAR, WALL_H - 0.05, WALL_H)
        n = max(1, int((u1 - u0) / BAR_STEP))
        for i in range(1, n):
            u = u0 + (u1 - u0) * i / n
            S("%s:bar_%d" % (name, i), "railing", COLOURS["railing"], u - BAR / 2, u + BAR / 2, c - BAR / 2, c + BAR / 2, top, WALL_H - 0.05)

    # the kerb is dropped at the drive
    g0, g1 = ways[0]["g0"], ways[0]["g1"]

    # road side: footpath, kerb (dropped at the drive), road, far kerb
    S("footpath_a", "footpath", COLOURS["footpath"], -ROAD_RUN, g0, -FOOTPATH, 0.0, 0.0, 0.1)
    S("footpath_b", "footpath", COLOURS["footpath"], g1, W + ROAD_RUN, -FOOTPATH, 0.0, 0.0, 0.1)
    S("kerb_a", "kerb", COLOURS["kerb"], -ROAD_RUN, g0, -FOOTPATH - KERB_W, -FOOTPATH, 0.0, KERB_H)
    S("kerb_b", "kerb", COLOURS["kerb"], g1, W + ROAD_RUN, -FOOTPATH - KERB_W, -FOOTPATH, 0.0, KERB_H)
    r0 = -FOOTPATH - KERB_W - ROAD_W
    S("road", "road", COLOURS["road"], -ROAD_RUN, W + ROAD_RUN, r0, -FOOTPATH - KERB_W, 0.0, 0.01)
    S("kerb_far", "kerb", COLOURS["kerb"], -ROAD_RUN, W + ROAD_RUN, r0 - KERB_W, r0, 0.0, KERB_H)
    S("footpath_far", "footpath", COLOURS["footpath"], -ROAD_RUN, W + ROAD_RUN, r0 - KERB_W - FOOTPATH, r0 - KERB_W, 0.0, 0.1)
    out.extend(trees(F))
    return out


# A tree is a trunk and a crown of a few overlapping balls, all outside the compound wall. The places are chosen so
# that neither still camera (hero from the road side front left, rear from the far side rear right) looks through a
# tree at the house, and both stand well clear of it and lower than a two storey house: one on the footpath to the
# right, one beyond the left wall towards the rear. tests/test_setting.py checks this for every road side.
TREE_SPOTS = (("right", 4.5, "road", -0.75, 0.85), ("left", -6.5, "rear", -1.0, 0.9))
# (edge the place is measured from, metres along the road from it, road or rear line, metres from that line, size)
CROWN = ((0.0, 0.0, 0.0, 1.0), (0.55, 0.2, -0.3, 0.72), (-0.5, 0.3, -0.25, 0.7), (0.1, -0.55, -0.2, 0.74), (-0.05, 0.1, 0.5, 0.62))
TREE_H, TREE_R, TRUNK_R = 5.2, 1.7, 0.13


def trees(F):
    out = []
    for k, (edge, du, line, dv, size) in enumerate(TREE_SPOTS):
        u = (F.W if edge == "right" else 0.0) + du
        v = (F.D if line == "rear" else 0.0) + dv
        x, y = F.world(u, v)
        h, r = TREE_H * size, TREE_R * size
        cz = h - r * 0.8
        crowns = []
        for ox, oy, oz, rr in CROWN:
            dx, dy = F.world_dir(ox * r, oy * r)
            crowns.append([_r(x + dx), _r(y + dy), _r(cz + oz * r), _r(rr * r)])
        out.append({"kind": "context", "element": "setting:tree_%d" % k, "part": "tree", "colour": COLOURS["tree"],
                    "shape": "tree", "base": [_r(x), _r(y), 0.0], "trunk": [_r(TRUNK_R * size), _r(cz)], "crowns": crowns,
                    "min": [_r(x - r * 1.6), _r(y - r * 1.6), 0.0], "max": [_r(x + r * 1.6), _r(y + r * 1.6), _r(h + r * 0.2)]})
    return out


# ---------------------------------------------------------------- planting and the gate leaf, for the Blender pictures
SHRUB_STEP = 1.2        # shrubs along the inside of the road wall, this far apart
SHRUB_R = 0.32
POT_R, POT_H = 0.2, 0.42
GATE_LEAF_H = 1.35


def extras(spec, house=None):
    """Shrubs, potted plants and a sliding gate leaf, for the Blender pictures only (the live view does not draw them
    yet). Shapes: "shrub" {"base": [x, y, 0], "r", "h"}, "pot" {"base", "r", "h"} (a pot with a plant in it), and the
    gate leaf as box solids (frame and bars, part "gate"), slid open behind the road wall beside the drive's gate.
    Nothing stands on the drive, a path, the steps, in the house, or between a road-side door, arch or window and the
    road; a shrub keeps 0.6 m from the house."""
    if not isinstance(spec, dict) or spec.get("kind") != "building" or not spec.get("plot"):
        return []
    F = Frame(spec["plot"])
    W, D = F.W, F.D
    (bu0, bu1, bv0, bv1), steps = house if house is not None else house_box(spec, F)
    ways = entries(spec, F)
    ops = [o for o in _ground_openings(spec, F) if o["faces_road"]]
    sl = setting(spec, ((bu0, bu1, bv0, bv1), steps))
    gates = [(t["min"], t["max"]) for t in sl if t["element"].startswith("setting:gate_pier_")]
    road_walls = [_local_box(F, t["min"][0], t["min"][1], t["max"][0], t["max"][1]) for t in sl
                  if t["part"] == "compound_wall" and t["element"].startswith("setting:wall_road_")]
    piers = [_local_box(F, a[0], a[1], b[0], b[1]) for a, b in gates]
    out = []

    def free(u0, u1, v0, v1, clear_house=0.6):
        if u0 < 0.05 or u1 > W - 0.05 or v1 > D - 0.05:
            return False
        if u1 > bu0 - clear_house and u0 < bu1 + clear_house and v1 > bv0 - clear_house and v0 < bv1 + clear_house:
            return False
        for e in ways:
            if u1 > e["g0"] - 0.15 and u0 < e["g1"] + 0.15 and v0 < e["end"] + 0.05:
                return False
        for su0, su1, sv0, sv1 in steps:
            if u1 > su0 - 0.1 and u0 < su1 + 0.1 and v1 > sv0 - 0.1 and v0 < sv1 + 0.1:
                return False
        for o in ops:
            if v1 <= o["face"] + 1e-6 and u0 < o["u"] + o["half"] + 0.1 and u1 > o["u"] - o["half"] - 0.1:
                return False
        for p in piers + road_walls:
            if u1 > p[0] - 0.02 and u0 < p[1] + 0.02 and v1 > p[2] - 0.02 and v0 < p[3] + 0.02:
                return False
        return True

    def put(shape, u, v, r, h, k):
        x, y = F.world(u, v)
        out.append({"kind": "context", "element": "setting:%s_%d" % (shape, k), "part": shape, "colour": COLOURS["tree"],
                    "shape": shape, "base": [_r(x), _r(y), 0.0], "r": _r(r), "h": _r(h),
                    "min": [_r(x - r), _r(y - r), 0.0], "max": [_r(x + r), _r(y + r), _r(h)]})

    # shrubs in a bed along the inside of the road wall
    k = 0
    for a0, a1, v0w, v1w in road_walls:
        v = v1w + 0.05 + SHRUB_R
        n = int((a1 - a0 - 0.3) / SHRUB_STEP)
        for i in range(n + 1):
            u = a0 + 0.15 + SHRUB_R + i * SHRUB_STEP
            if u + SHRUB_R > a1:
                break
            r = SHRUB_R * (0.85 + 0.3 * ((i * 7 + 3) % 5) / 4)
            if free(u - r, u + r, v - r, v + r, clear_house=0.35):
                put("shrub", u, v, r, r * 1.7, k)
                k += 1
    # a pot either side of the main door's steps
    k = 0
    for su0, su1, sv0, sv1 in steps:
        if sv1 - sv0 < 0.5:
            continue
        for u in (su0 - POT_R - 0.15, su1 + POT_R + 0.15):
            for dv in (0.05, 0.25, 0.45):
                v = max(sv0 + POT_R + dv, -FOOTPATH + POT_R + 0.3)
                if v + POT_R <= sv1 + 0.3 and free(u - POT_R, u + POT_R, v - POT_R, v + POT_R, clear_house=0.0) \
                        and not (u + POT_R > bu0 and u - POT_R < bu1 and v + POT_R > bv0):
                    put("pot", u, v, POT_R, POT_H, k)
                    k += 1
                    break
    # the gate leaf, slid open behind the road wall on the side with room for it
    if gates and ways and road_walls:
        g0, g1 = ways[0]["g0"], ways[0]["g1"]
        L = g1 - g0
        vv = INSET + WALL_T + 0.08
        for side in (-1, 1):
            u0 = g0 - PIER - L + 0.1 if side < 0 else g1 + PIER - 0.1
            u1 = u0 + L
            if u0 < 0.3 or u1 > W - 0.3:
                continue
            behind = [w for w in road_walls if w[0] <= u0 + 0.05 and w[1] >= u1 - 0.05]
            if not behind or not free(u0, u1, vv, vv + 0.06, clear_house=0.3):
                continue
            c = vv + 0.03
            S = lambda name, a0, a1, b0, b1, z0, z1: out.append(_solid(F, name, "gate", COLOURS["railing"], a0, a1, b0, b1, z0, z1))  # noqa: E731
            S("gate_leaf:bottom", u0, u1, c - 0.025, c + 0.025, 0.08, 0.14)
            S("gate_leaf:top", u0, u1, c - 0.025, c + 0.025, GATE_LEAF_H - 0.06, GATE_LEAF_H)
            for uu in (u0, u1 - 0.05):
                S("gate_leaf:post_%d" % int(uu > u0), uu, uu + 0.05, c - 0.025, c + 0.025, 0.08, GATE_LEAF_H)
            n = max(2, int(L / 0.12))
            for i in range(1, n):
                uu = u0 + L * i / n
                S("gate_leaf:bar_%d" % i, uu - 0.01, uu + 0.01, c - 0.01, c + 0.01, 0.14, GATE_LEAF_H - 0.06)
            S("gate_leaf:wheel_a", u0 + 0.1, u0 + 0.22, c - 0.02, c + 0.02, 0.0, 0.08)
            S("gate_leaf:wheel_b", u1 - 0.22, u1 - 0.1, c - 0.02, c + 0.02, 0.0, 0.08)
            break
    return out


def gate(spec):
    """The main gate on the road side, in spec coordinates: {"side", "a": [x, y], "b": [x, y]} (the two ends of the
    opening on the plot boundary), or None."""
    if not isinstance(spec, dict) or not spec.get("plot") or spec.get("kind") != "building":
        return None
    F = Frame(spec["plot"])
    if house_box(spec, F)[0][2] < CLOSE:       # no room for a wall on the road side: no gate
        return None
    e = entries(spec, F)[0]
    piers = {t["element"]: _local_box(F, t["min"][0], t["min"][1], t["max"][0], t["max"][1])
             for t in setting(spec) if t["element"].startswith("setting:gate_pier_")}
    mid = (e["g0"] + e["g1"]) / 2
    for k in range(len(piers) // 2):           # the drive's gate as built (it may have opened wider to clear steps)
        a, b = piers["setting:gate_pier_%d_a" % k][1], piers["setting:gate_pier_%d_b" % k][0]
        if a <= mid <= b:
            e = {"g0": a, "g1": b}
    return {"side": F.side, "a": list(F.world(e["g0"], 0.0)), "b": list(F.world(e["g1"], 0.0))}


def sun_azimuth(spec, local_az=35.0):
    """Sun azimuth in degrees for the engine (0 = the sun towards -y, the front; positive towards +x), turned so the
    sun stands at local_az from the road normal, to the right of a person facing the house from the road. The
    picture shows the road side lit."""
    if not isinstance(spec, dict) or not spec.get("plot"):
        return local_az
    F = Frame(spec["plot"])
    a = math.radians(local_az)
    dx, dy = F.world_dir(math.sin(a), -math.cos(a))
    return math.degrees(math.atan2(dx, -dy))


# ---------------------------------------------------------------- camera
def _house_box(spec):
    from . import solids as _solids
    lo, hi = _solids.bounds(_solids.solids(spec))
    return lo, hi


def project(cam, p):
    """Sensor position in mm (x right, y up) and depth of point p for a level camera."""
    lx, ly = cam["look"]
    dx, dy, dz = p[0] - cam["location"][0], p[1] - cam["location"][1], p[2] - cam["location"][2]
    depth = dx * lx + dy * ly
    right = dx * ly - dy * lx
    if depth <= 1e-6:
        return None
    f = cam["lens"]
    return f * right / depth, f * dz / depth, depth


def in_frame(cam, p, aspect, pad=0.0):
    s = project(cam, p)
    if s is None:
        return False
    hw, hh = 18.0, 18.0 / aspect
    sx, sy = cam["shift_x"] * 36.0, cam["shift_y"] * 36.0
    return abs(s[0] - sx) <= hw * (1 - pad) and abs(s[1] - sy) <= hh * (1 - pad)


def horizon_fraction(cam, aspect):
    """Where the horizon is in the frame, from the bottom (0) to the top (1)."""
    hh = 18.0 / aspect
    return (0.0 - (cam["shift_y"] * 36.0 - hh)) / (2 * hh)


def hero_camera(spec, aspect=16 / 9, view="hero", lens=35.0, angle=34.0, margin=0.22):
    """A level still camera from the road side (view "hero") or the far side ("rear"): three quarters on, a little
    above eye level, the whole house and the near part of the plot in frame. Returns {"location", "look" (unit xy),
    "lens", "sensor", "shift_x", "shift_y", "points"} or None when the spec has no plot. Shift is in units of the
    sensor width (Blender's camera shift with a horizontal sensor fit)."""
    if not isinstance(spec, dict) or not spec.get("plot") or spec.get("kind") != "building":
        return None
    F = Frame(spec["plot"])
    lo, hi = _house_box(spec)
    H = hi[2] - lo[2]
    corners = [(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
    us, vs = zip(*[F.local(x, y) for x, y, _ in corners])
    hu0, hu1, hv0, hv1 = min(us), max(us), min(vs), max(vs)
    if view == "rear":
        # from beyond the rear wall, the other diagonal: the plot points are the rear wall's
        near_v, sgn_v, sgn_u = F.D, 1.0, 1.0
        cu, cv = (hu0 + hu1) / 2, (hv0 + hv1) / 2
    else:
        near_v, sgn_v, sgn_u = 0.0, -1.0, -1.0
        cu, cv = (hu0 + hu1) / 2, (hv0 + hv1) / 2
    ground_pts = []
    for u in (max(0.0, hu0 - 2.5), min(F.W, hu1 + 2.5)):
        x, y = F.world(u, near_v)
        ground_pts.append((x, y, 0.0))
    pts = corners + ground_pts
    a = math.radians(angle)
    du, dv = sgn_u * math.sin(a), sgn_v * math.cos(a)          # from the house towards the camera, road frame
    dx, dy = F.world_dir(du, dv)
    cx, cy = F.world(cu, cv)
    h = lo[2] + 1.6 + 0.12 * H                                  # about eye height, a person standing on the road
    look_xy = (-dx, -dy)
    aspect = float(aspect)
    hw, hh = 18.0 * (1 - margin), 18.0 / aspect * (1 - margin)
    best = None
    dist = 4.0
    while dist < 400:
        cam = {"location": [cx + dx * dist, cy + dy * dist, h], "look": look_xy, "lens": lens, "sensor": 36.0}
        ss = [project(cam, p) for p in pts]
        if all(s is not None for s in ss):
            xs = [s[0] for s in ss]
            ys = [s[1] for s in ss]
            if max(xs) - min(xs) <= 2 * hw and max(ys) - min(ys) <= 2 * hh:
                cam["shift_x"] = round((max(xs) + min(xs)) / 2 / 36.0, 4)
                cam["shift_y"] = round((max(ys) + min(ys)) / 2 / 36.0, 4)
                best = cam
                break
        dist += 0.25
    if best is None:
        return None
    best["location"] = [_r(c) for c in best["location"]]
    best["look"] = [_r(c) for c in look_xy]
    best["points"] = [list(p) for p in pts]
    return best
