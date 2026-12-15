"""Furniture and finishes inside a house: for the picture only, not part of the design.

furnish(spec) gives, per room, plain solids in the same form as shared/solids.py and shared/setting.py (kind
"context", element, part, colour, shape "box" with min and max; metres, Z up, spec coordinates): the floor finish, the
ceiling and simple furniture. The Blender build (engine/inside.py) and the live 3D view both draw from it. Nothing here
is a part of the house: it is never counted in the quantities, never checked, never drawn in the plans or the DXF and
never exported in the model file.

    furnish(spec) -> list of rooms, each a dict:
        name, storey, type      the room's name and storey, and its type (bedroom, living, dining, kitchen, toilet,
                                parking, pooja, balcony, passage, study, store or other)
        floor_z, ceiling_z      the finished floor level and the underside of the slab over the room
        clear                   [x0, y0, x1, y1], the room's clear rectangle inside the wall faces (None when the room
                                is not a rectangle on the axes: then it gets no furniture and no finish)
        doors                   [{"id", "centre" [x, y], "width", "edge" S|E|N|W, "kind" door|arch|car, "to"}], "to"
                                being the room on the other side, "Stair", "outside" or None
        windows                 [{"id", "edge", "span" [a, b] along the edge, "sill", "top"}]
        pieces                  [{"name", "rect" [x0, y0, x1, y1], "solids"}] one per piece of furniture
        solids                  every solid of the room: the floor finish, the ceiling and the furniture
        stand                   [x, y, z], an eye-height point clear of the furniture that every door reaches by a
                                0.6 m path (None when the room has no clear rectangle)
        pano                    True for the rooms a person stands in (living, dining, kitchen, bedrooms, the upper
                                passage, the balcony, a study): these get a 360 picture
    solids(spec) -> every solid of every room, one flat list (what the live view draws)
    door_leaves(spec) -> the door leaves drawn open at a right angle into one of the two rooms, for the pictures

The rules, all tested (tests/test_furnish.py): every piece inside its room's clear rectangle; no piece overlaps another;
0.9 m clear in front of every door on both sides (a car opening keeps 0.3 m); nothing in front of a window higher than
its sill except a kitchen counter under it (its top, sink and tap, up to 1.2 m); a 0.6 m walking path from each door to the standing point in the room's
middle; a room too small for a piece does not get it; the same spec gives the same result.
"""
import math

from .geom import on_segment
from .rules import room_clear, wall_t

NOTE = "furniture and finishes, for the picture only, not part of the design"

EYE = 1.55            # eye height above the floor for the 360 pictures and the walk
DOOR_CLEAR = 0.9      # clear depth in front of a door, both sides
CAR_CLEAR = 0.3       # in front of a car opening
DOOR_SIDE = 0.08      # the clear zone is this much wider than the door on each side (the door trim)
WINDOW_DEPTH = 0.75   # depth of the zone in front of a window where nothing may stand higher than the sill
PATH = 0.6            # walking path width
COUNTER_TOP = 1.2     # a kitchen counter under a window may stand in front of it up to here (its top, the sink and the tap)
STEP = 0.05           # grid for the path and the standing point
FINISH_T = 0.01       # floor finish thickness
CEILING_T = 0.01

PANO_TYPES = ("living", "dining", "kitchen", "bedroom", "passage", "balcony", "study")

# Room types by the bridge's own room type (shared/layout), and by words in the room's name for older projects.
TYPE_MAP = {"bedroom": "bedroom", "guest": "bedroom", "living": "living", "family": "living", "dining": "dining",
            "kitchen": "kitchen", "toilet": "toilet", "passage": "passage", "parking": "parking", "pooja": "pooja",
            "terrace": "balcony", "sitout": "balcony", "balcony": "balcony", "study": "study", "office": "study",
            "utility": "store", "store": "store", "stair": "passage"}
NAME_WORDS = (("toilet", "toilet"), ("bath", "toilet"), ("wash", "toilet"), ("wc", "toilet"),
              ("kitchen", "kitchen"), ("dining", "dining"), ("bed", "bedroom"), ("guest", "bedroom"),
              ("living", "living"), ("hall", "living"), ("drawing", "living"), ("family", "living"), ("lounge", "living"),
              ("parking", "parking"), ("garage", "parking"), ("car", "parking"), ("pooja", "pooja"), ("puja", "pooja"),
              ("prayer", "pooja"), ("mandir", "pooja"), ("balcony", "balcony"), ("terrace", "balcony"),
              ("sit out", "balcony"), ("sitout", "balcony"), ("verandah", "balcony"), ("passage", "passage"),
              ("corridor", "passage"), ("lobby", "passage"), ("foyer", "passage"), ("study", "study"),
              ("office", "study"), ("utility", "store"), ("store", "store"))
USAGE_TYPE = {"wet": "toilet", "kitchen": "kitchen", "circulation": "passage"}

# Floor tiles by room type: tile size (m), colour, joint colour. Quiet colours, no red and no yellow.
FLOORS = {"living": (0.8, "#D8D4CC", "#B9B4AA"), "dining": (0.8, "#D8D4CC", "#B9B4AA"),
          "passage": (0.8, "#D8D4CC", "#B9B4AA"), "bedroom": (0.6, "#CDC5B9", "#ADA597"),
          "study": (0.6, "#CDC5B9", "#ADA597"), "kitchen": (0.6, "#C4C7C5", "#A0A4A3"),
          "toilet": (0.3, "#B9C3C8", "#8F9AA0"), "parking": (0.4, "#9D9F9C", "#7E807E"),
          "pooja": (0.6, "#ECEBE6", "#CFCDC6"), "balcony": (0.3, "#ABA79F", "#8B8780"),
          "store": (0.6, "#C9C9C4", "#A9A9A4"), "other": (0.6, "#CFCDC6", "#AFADA6")}
CEILING = "#F5F5F2"

C = {"wood": "#6F665B", "wood_light": "#A59B8B", "fabric": "#73838C", "cushion": "#B7BDB8", "sheet": "#E6E4DE",
     "blanket": "#7F909C", "pillow": "#F0EFEA", "laminate": "#CBC6BC", "granite": "#3C4043", "cabinet": "#D9D7D1",
     "plinth": "#55595B", "steel": "#A7ADB1", "hob": "#26282A", "ceramic": "#F3F3F0", "glass": "#BFD3DC",
     "tray": "#E6E6E2", "screen": "#1F2225", "unit": "#5E5A55", "car": "#BCC3C8", "car_glass": "#262C31",
     "tyre": "#232527", "rim": "#9EA4A8", "lamp": "#E9E7E0", "chair": "#5E686E", "mirror": "#C8D5DB",
     "fridge": "#D5D8D9", "shelf": "#BCB3A6", "brass": "#8E8676", "rug": "#8A9399",
     "curtain": "#D6D1C7", "rug_bed": "#A9A39A", "frame": "#3A3733", "canvas": "#9DB0B6", "pendant": "#2E3235",
     "wall_tile": "#E2E5E3", "splash": "#C9D1D0", "pot": "#8D847C", "plant": "#4F7140"}


def _r(x):
    return round(x + 0.0, 4)


# ---------------------------------------------------------------- room type
def room_type(room):
    """The room's type: its own "type" when the spec has one, else from the words of its name, else from its usage."""
    t = str(room.get("type") or "").lower()
    if t in TYPE_MAP:
        return TYPE_MAP[t]
    name = " " + str(room.get("name") or "").lower() + " "
    for word, typ in NAME_WORDS:
        if word == "wc":
            if " wc " in name:
                return typ
        elif word in name:
            return typ
    return USAGE_TYPE.get(room.get("usage"), "other")


# ---------------------------------------------------------------- rectangles
def _overlap(a, b, eps=1e-6):
    return a[0] < b[2] - eps and b[0] < a[2] - eps and a[1] < b[3] - eps and b[1] < a[3] - eps


def _inside(a, box, eps=1e-6):
    return a[0] >= box[0] - eps and a[1] >= box[1] - eps and a[2] <= box[2] + eps and a[3] <= box[3] + eps


def _clip(a, box):
    r = (max(a[0], box[0]), max(a[1], box[1]), min(a[2], box[2]), min(a[3], box[3]))
    return r if r[2] > r[0] + 1e-6 and r[3] > r[1] + 1e-6 else None


def subtract(box, holes):
    """The rectangle box less the rectangles in holes, as a few rectangles (cells of the cut grid, merged along x)."""
    holes = [h for h in (_clip(h, box) for h in holes) if h]
    if not holes:
        return [tuple(box)]
    xs = sorted({box[0], box[2]} | {h[0] for h in holes} | {h[2] for h in holes})
    ys = sorted({box[1], box[3]} | {h[1] for h in holes} | {h[3] for h in holes})
    out = []
    for j in range(len(ys) - 1):
        run = None
        for i in range(len(xs) - 1):
            c = (xs[i], ys[j], xs[i + 1], ys[j + 1])
            free = not any(_overlap(c, h) for h in holes)
            if free and run:
                run = (run[0], run[1], c[2], run[3])
            elif free:
                run = c
            else:
                if run:
                    out.append(run)
                run = None
        if run:
            out.append(run)
    return out


# ---------------------------------------------------------------- reading the spec
def _rect_poly(p):
    """(x0, y0, x1, y1) when the polygon is a rectangle on the axes, else None."""
    if not isinstance(p, list) or len(p) != 4:
        return None
    xs = sorted({round(q[0], 6) for q in p})
    ys = sorted({round(q[1], 6) for q in p})
    if len(xs) != 2 or len(ys) != 2:
        return None
    for i in range(4):
        a, b = p[i], p[(i + 1) % 4]
        if abs(a[0] - b[0]) > 1e-6 and abs(a[1] - b[1]) > 1e-6:
            return None
    return xs[0], ys[0], xs[1], ys[1]


def _storeys(spec):
    return {s["name"]: s for s in spec.get("storeys") or []}


def _stair_rects(spec, storey):
    out = []
    for s in spec.get("stairs") or []:
        if s.get("storey") == storey and s.get("origin") and s.get("size"):
            (x, y), (w, d) = s["origin"], s["size"]
            out.append((x, y, x + w, y + d))
    return out


def _below(spec, storey):
    sts = sorted(spec.get("storeys") or [], key=lambda s: s.get("elevation", 0))
    names = [s["name"] for s in sts]
    i = names.index(storey) if storey in names else -1
    return names[i - 1] if i > 0 else None


def _openings(spec, storey, poly, clear):
    """Openings on the edges of a rectangular room: (doors, windows). Positions are along the edge's axis."""
    px0, py0, px1, py1 = poly
    walls = {w["id"]: w for w in spec.get("walls") or [] if w.get("storey") == storey}
    doors, wins = [], []
    for i, o in enumerate(spec.get("openings") or []):
        w = walls.get(o.get("wall"))
        if not w:
            continue
        (ax, ay), (bx, by) = w["start"], w["end"]
        L = math.hypot(bx - ax, by - ay)
        if L < 1e-9:
            continue
        ux, uy = (bx - ax) / L, (by - ay) / L
        p = (ax + ux * o["offset"], ay + uy * o["offset"])
        q = (ax + ux * (o["offset"] + o["width"]), ay + uy * (o["offset"] + o["width"]))
        if abs(ay - by) < 1e-6:                      # wall along x
            if abs(ay - py0) < 1e-3:
                edge = "S"
            elif abs(ay - py1) < 1e-3:
                edge = "N"
            else:
                continue
            a, b = sorted((p[0], q[0]))
            lo, hi = clear[0], clear[2]
        elif abs(ax - bx) < 1e-6:                    # wall along y
            if abs(ax - px0) < 1e-3:
                edge = "W"
            elif abs(ax - px1) < 1e-3:
                edge = "E"
            else:
                continue
            a, b = sorted((p[1], q[1]))
            lo, hi = clear[1], clear[3]
        else:
            continue
        if min(b, hi) - max(a, lo) < 0.3:            # not on this room's stretch of the wall
            continue
        fill = (o.get("fill") or {}).get("type", "window")
        sill = float(o.get("sill", 0) or 0)
        oid = o.get("id") or "%s.o%d" % (o.get("wall"), i + 1)
        if fill in ("door", "arch") and sill < 0.3:
            doors.append({"id": oid, "edge": edge, "span": [a, b], "width": o["width"], "fill": fill,
                          "main": bool((o.get("fill") or {}).get("main")), "ext": w.get("type") == "ext",
                          "wall": w["id"], "t": wall_t(w), "height": o["height"]})
        else:
            wins.append({"id": oid, "edge": edge, "span": [a, b], "sill": sill, "top": sill + o["height"], "fill": fill})
    return doors, wins


def _edge_point(clear, edge, s, d):
    """A point s along the edge (along its axis) and d into the room from the wall face."""
    x0, y0, x1, y1 = clear
    return {"S": (s, y0 + d), "N": (s, y1 - d), "W": (x0 + d, s), "E": (x1 - d, s)}[edge]


def _zone(clear, edge, a, b, depth):
    """The rectangle in front of the span a..b (along the edge's axis) of an edge, depth into the room."""
    x0, y0, x1, y1 = clear
    return {"S": (a, y0, b, y0 + depth), "N": (a, y1 - depth, b, y1), "W": (x0, a, x0 + depth, b),
            "E": (x1 - depth, a, x1, b)}[edge]


# ---------------------------------------------------------------- pieces in a wall frame
class Wall:
    """A frame on one edge of the room: a runs along the wall (from the edge's low end), b from the wall face into the
    room, z up from the floor."""

    def __init__(self, clear, edge, z):
        self.clear, self.edge, self.z = clear, edge, z
        x0, y0, x1, y1 = clear
        self.length = (x1 - x0) if edge in ("S", "N") else (y1 - y0)
        self.depth = (y1 - y0) if edge in ("S", "N") else (x1 - x0)

    def rect(self, a0, a1, b0, b1):
        x0, y0, x1, y1 = self.clear
        if self.edge == "S":
            return (x0 + a0, y0 + b0, x0 + a1, y0 + b1)
        if self.edge == "N":
            return (x0 + a0, y1 - b1, x0 + a1, y1 - b0)
        if self.edge == "W":
            return (x0 + b0, y0 + a0, x0 + b1, y0 + a1)
        return (x1 - b1, y0 + a0, x1 - b0, y0 + a1)

    def box(self, part, colour, a0, a1, b0, b1, z0, z1, **extra):
        r = self.rect(a0, a1, b0, b1)
        s = {"part": part, "colour": colour, "min": [r[0], r[1], self.z + z0], "max": [r[2], r[3], self.z + z1]}
        s.update(extra)
        return s


def _piece(name, wall, a0, a1, b0, b1, boxes):
    return {"name": name, "rect": wall.rect(a0, a1, b0, b1), "boxes": boxes}


# Each maker takes a Wall frame and the place (a0 along the wall, g off the wall) and gives a piece, or None.
def bed(W, a0, g, width, tables):
    L = 1.9                      # a 6 ft 3 in mattress, the usual size here
    bb, hb = 0.06, 1.0
    side = 0.5 if tables else 0.0
    x = a0 + side
    bx = [W.box("bed_frame", C["wood"], x, x + width, g, g + bb + L, 0.08, 0.34),
          W.box("headboard", C["wood"], x, x + width, g, g + bb, 0.0, hb),
          W.box("mattress", C["sheet"], x + 0.02, x + width - 0.02, g + bb, g + bb + L - 0.02, 0.34, 0.55),
          W.box("blanket", C["blanket"], x + 0.01, x + width - 0.01, g + bb + 0.75, g + bb + L - 0.01, 0.55, 0.58)]
    pw = (width - 0.12) / 2 if width > 1.0 else width - 0.1
    for k in range(2 if width > 1.0 else 1):
        px = x + 0.05 + k * (pw + 0.02)
        bx.append(W.box("pillow", C["pillow"], px, px + pw, g + bb + 0.05, g + bb + 0.45, 0.55, 0.67))
    if tables:
        for tx in (a0, x + width + 0.05):
            bx.append(W.box("side_table", C["wood_light"], tx, tx + 0.45, g, g + 0.4, 0.0, 0.5))
            bx.append(W.box("lamp", C["lamp"], tx + 0.15, tx + 0.3, g + 0.12, g + 0.27, 0.5, 0.75))
    return _piece("bed", W, a0, a0 + width + 2 * side, g, g + bb + L, bx)


def wardrobe(W, a0, g, length):
    d, h = 0.6, 2.1
    bx = [W.box("wardrobe", C["laminate"], a0, a0 + length, g, g + d - 0.02, 0.0, h)]
    n = max(2, int(round(length / 0.5)))
    for k in range(1, n):                       # door lines, so it reads as a wardrobe
        x = a0 + length * k / n
        bx.append(W.box("wardrobe_line", C["wood"], x - 0.004, x + 0.004, g + d - 0.02, g + d, 0.05, h - 0.05))
    return _piece("wardrobe", W, a0, a0 + length, g, g + d, bx)


def sofa(W, a0, g, length):
    d = 0.88
    bx = [W.box("sofa_base", C["plinth"], a0 + 0.05, a0 + length - 0.05, g + 0.05, g + d - 0.05, 0.0, 0.08),
          W.box("sofa", C["fabric"], a0, a0 + length, g, g + d, 0.08, 0.4),
          W.box("sofa_back", C["fabric"], a0, a0 + length, g, g + 0.22, 0.4, 0.82),
          W.box("sofa_arm", C["fabric"], a0, a0 + 0.16, g, g + d, 0.4, 0.62),
          W.box("sofa_arm", C["fabric"], a0 + length - 0.16, a0 + length, g, g + d, 0.4, 0.62)]
    n = 3 if length >= 1.9 else 2
    cw = (length - 0.32) / n
    for k in range(n):
        x = a0 + 0.16 + k * cw
        bx.append(W.box("cushion", C["cushion"], x + 0.01, x + cw - 0.01, g + 0.22, g + d - 0.02, 0.4, 0.5))
    return _piece("sofa", W, a0, a0 + length, g, g + d, bx)


def low_table(W, a0, g, length=1.0, depth=0.5):
    bx = [W.box("table_top", C["wood"], a0, a0 + length, g, g + depth, 0.36, 0.4),
          W.box("table_shelf", C["wood_light"], a0 + 0.06, a0 + length - 0.06, g + 0.06, g + depth - 0.06, 0.05, 0.08)]
    for ax in (a0 + 0.03, a0 + length - 0.07):
        for b in (g + 0.03, g + depth - 0.07):
            bx.append(W.box("table_leg", C["wood"], ax, ax + 0.04, b, b + 0.04, 0.0, 0.36))
    return _piece("low_table", W, a0, a0 + length, g, g + depth, bx)


def tv_unit(W, a0, g, length, d=0.4):
    bx = [W.box("tv_unit", C["unit"], a0, a0 + length, g, g + d, 0.1, 0.48),
          W.box("tv_unit_base", C["plinth"], a0 + 0.05, a0 + length - 0.05, g, g + d - 0.05, 0.0, 0.1)]
    tw = min(1.25, length - 0.2)
    tx = a0 + (length - tw) / 2
    bx.append(W.box("tv", C["screen"], tx, tx + tw, g, g + 0.05, 0.9, 0.9 + tw * 0.5625))
    return _piece("tv_unit", W, a0, a0 + length, g, g + d, bx)


def dining(W, a0, g, seats):
    tl, td = (1.6, 0.9) if seats == 6 else (1.2, 0.8)
    cd = 0.55                                      # chair zone each side
    bx = [W.box("dining_top", C["wood"], a0, a0 + tl, g + cd, g + cd + td, 0.72, 0.76)]
    for ax in (a0 + 0.05, a0 + tl - 0.1):
        for b in (g + cd + 0.05, g + cd + td - 0.1):
            bx.append(W.box("table_leg", C["wood"], ax, ax + 0.05, b, b + 0.05, 0.0, 0.72))
    per = seats // 2
    for k in range(per):
        cx = a0 + tl * (k + 0.5) / per - 0.22
        for b0, back in ((g + 0.07, g + 0.07), (g + cd + td + 0.03, g + cd + td + 0.03 + 0.4)):
            bx.append(W.box("chair", C["chair"], cx, cx + 0.44, b0, b0 + 0.44, 0.42, 0.47))
            for lx in (cx + 0.02, cx + 0.39):
                for lb in (b0 + 0.02, b0 + 0.39):
                    bx.append(W.box("chair_leg", C["wood"], lx, lx + 0.03, lb, lb + 0.03, 0.0, 0.42))
            bb = back if back == b0 else b0 + 0.4
            bx.append(W.box("chair_back", C["chair"], cx, cx + 0.44, bb, bb + 0.04, 0.47, 0.9))
    return _piece("dining", W, a0, a0 + tl, g, g + 2 * cd + td, bx)


def counter(W, a0, length, sink=None, hob=None):
    d = 0.6
    bx = [W.box("counter_plinth", C["plinth"], a0, a0 + length, 0.0, d - 0.06, 0.0, 0.1),
          W.box("counter_cabinet", C["cabinet"], a0, a0 + length, 0.0, d - 0.02, 0.1, 0.84),
          W.box("counter_top", C["granite"], a0, a0 + length, 0.0, d, 0.84, 0.88)]
    if sink is not None:
        bx.append(W.box("sink", C["steel"], sink - 0.3, sink + 0.3, 0.08, 0.5, 0.88, 0.895))
        bx.append(W.box("tap", C["steel"], sink - 0.02, sink + 0.02, 0.03, 0.1, 0.88, 1.12))
    if hob is not None:
        bx.append(W.box("hob", C["hob"], hob - 0.3, hob + 0.3, 0.08, 0.52, 0.88, 0.9))
    p = _piece("counter", W, a0, a0 + length, 0.0, d, bx)
    p["counter"] = True
    return p


def fridge(W, a0, g):
    bx = [W.box("fridge", C["fridge"], a0, a0 + 0.65, g, g + 0.66, 0.0, 1.75),
          W.box("fridge_handle", C["steel"], a0 + 0.55, a0 + 0.58, g + 0.66, g + 0.68, 0.9, 1.4)]
    return _piece("fridge", W, a0, a0 + 0.65, g, g + 0.7, bx)


def wc(W, a0, g):
    bx = [W.box("cistern", C["ceramic"], a0, a0 + 0.4, g, g + 0.17, 0.38, 0.8),
          W.box("wc", C["ceramic"], a0 + 0.04, a0 + 0.36, g + 0.15, g + 0.66, 0.0, 0.38),
          W.box("wc_seat", C["ceramic"], a0 + 0.03, a0 + 0.37, g + 0.15, g + 0.68, 0.38, 0.42)]
    return _piece("wc", W, a0, a0 + 0.4, g, g + 0.68, bx)


def basin(W, a0, g):
    bx = [W.box("basin_pedestal", C["ceramic"], a0 + 0.17, a0 + 0.33, g, g + 0.22, 0.0, 0.72),
          W.box("basin", C["ceramic"], a0, a0 + 0.5, g, g + 0.42, 0.72, 0.86),
          W.box("tap", C["steel"], a0 + 0.23, a0 + 0.27, g + 0.02, g + 0.1, 0.86, 0.98),
          W.box("mirror", C["mirror"], a0 + 0.05, a0 + 0.45, g, g + 0.02, 1.15, 1.75)]
    return _piece("basin", W, a0, a0 + 0.5, g, g + 0.42, bx)


def shower(W, a0, g, size=0.9):
    bx = [W.box("shower_tray", C["tray"], a0, a0 + size, g, g + size, 0.0, 0.05),
          W.box("shower_screen", C["glass"], a0, a0 + 0.01, g, g + size, 0.05, 1.95),
          W.box("shower_head", C["steel"], a0 + size / 2 - 0.1, a0 + size / 2 + 0.1, g, g + 0.3, 2.0, 2.03)]
    return _piece("shower", W, a0, a0 + size, g, g + size, bx)


def car(W, a0, g):
    """A small hatchback, 3.85 x 1.72 x 1.5 m, nose to the wall. a across the car, b along it."""
    w, L = 1.72, 3.85
    bx = []
    for b in (g + 0.55, g + L - 1.2):
        for ax in (a0 + 0.02, a0 + w - 0.22):
            bx.append(W.box("tyre", C["tyre"], ax, ax + 0.2, b, b + 0.62, 0.0, 0.62))
            hub = ax + (0.2 - 0.004 if ax > a0 + 0.5 else -0.004)
            bx.append(W.box("rim", C["rim"], max(hub, ax), min(hub + 0.204, ax + 0.204), b + 0.14, b + 0.48, 0.14, 0.48))
    bx += [W.box("car_body", C["car"], a0 + 0.03, a0 + w - 0.03, g + 0.02, g + L - 0.02, 0.2, 0.86),
           W.box("car_cabin", C["car_glass"], a0 + 0.16, a0 + w - 0.16, g + 1.05, g + L - 0.35, 0.86, 1.42),
           W.box("car_roof", C["car"], a0 + 0.2, a0 + w - 0.2, g + 1.25, g + L - 0.45, 1.42, 1.5),
           W.box("car_bumper", C["plinth"], a0 + 0.05, a0 + w - 0.05, g, g + 0.08, 0.22, 0.4),
           W.box("car_bumper", C["plinth"], a0 + 0.05, a0 + w - 0.05, g + L - 0.08, g + L, 0.22, 0.4)]
    for ax in (a0 + 0.12, a0 + w - 0.4):        # lamps at both ends
        bx.append(W.box("car_lamp", C["lamp"], ax, ax + 0.28, g + L - 0.03, g + L, 0.62, 0.74))
        bx.append(W.box("car_lamp", C["rim"], ax, ax + 0.28, g, g + 0.03, 0.66, 0.78))
    return _piece("car", W, a0, a0 + w, g, g + L, bx)


def pooja_shelf(W, a0, g, length=0.9):
    bx = [W.box("pooja_cabinet", C["shelf"], a0, a0 + length, g, g + 0.45, 0.0, 0.75),
          W.box("pooja_back", C["shelf"], a0, a0 + length, g, g + 0.04, 0.75, 1.6),
          W.box("pooja_shelf", C["shelf"], a0, a0 + length, g, g + 0.28, 1.2, 1.24),
          W.box("lamp_brass", C["brass"], a0 + length / 2 - 0.05, a0 + length / 2 + 0.05, g + 0.2, g + 0.3, 0.75, 0.85)]
    return _piece("pooja_shelf", W, a0, a0 + length, g, g + 0.45, bx)


def chairs_pair(W, a0, g):
    bx = []
    for k, cx in enumerate((a0, a0 + 1.1)):
        bx.append(W.box("chair", C["chair"], cx, cx + 0.55, g + 0.05, g + 0.55, 0.38, 0.44))
        bx.append(W.box("chair_back", C["chair"], cx, cx + 0.55, g, g + 0.06, 0.38, 0.85))
        for lx in (cx + 0.03, cx + 0.49):
            for lb in (g + 0.03, g + 0.49):
                bx.append(W.box("chair_leg", C["wood"], lx, lx + 0.03, lb, lb + 0.03, 0.0, 0.38))
    bx.append(W.box("table_top", C["wood"], a0 + 0.6, a0 + 1.05, g + 0.05, g + 0.5, 0.46, 0.5))
    bx.append(W.box("table_leg", C["wood"], a0 + 0.8, a0 + 0.85, g + 0.25, g + 0.3, 0.0, 0.46))
    return _piece("chairs", W, a0, a0 + 1.65, g, g + 0.55, bx)


def chair_one(W, a0, g):
    p = chairs_pair(W, a0, g)
    keep = [b for b in p["boxes"] if _overlap((b["min"][0], b["min"][1], b["max"][0], b["max"][1]), W.rect(a0, a0 + 1.05, g, g + 0.55))]
    return {"name": "chairs", "rect": W.rect(a0, a0 + 1.05, g, g + 0.55), "boxes": keep}


def desk(W, a0, g):
    bx = [W.box("desk", C["wood_light"], a0, a0 + 1.2, g, g + 0.6, 0.72, 0.76),
          W.box("desk_side", C["wood_light"], a0, a0 + 0.04, g, g + 0.6, 0.0, 0.72),
          W.box("desk_side", C["wood_light"], a0 + 1.16, a0 + 1.2, g, g + 0.6, 0.0, 0.72),
          W.box("chair", C["chair"], a0 + 0.38, a0 + 0.82, g + 0.62, g + 1.06, 0.42, 0.47),
          W.box("chair_back", C["chair"], a0 + 0.38, a0 + 0.82, g + 1.02, g + 1.06, 0.47, 0.9),
          W.box("chair_leg", C["plinth"], a0 + 0.58, a0 + 0.62, g + 0.82, g + 0.86, 0.0, 0.42)]
    return _piece("desk", W, a0, a0 + 1.2, g, g + 1.06, bx)


def bookshelf(W, a0, g):
    bx = [W.box("bookshelf", C["wood_light"], a0, a0 + 0.9, g, g + 0.35, 0.0, 1.8)]
    return _piece("bookshelf", W, a0, a0 + 0.9, g, g + 0.35, bx)


# ---------------------------------------------------------------- one room
class Room:
    def __init__(self, spec, r):
        self.spec, self.r = spec, r
        self.name, self.storey = r.get("name") or "Room", r.get("storey")
        self.type = room_type(r)
        st = _storeys(spec).get(self.storey) or {}
        self.floor_z = float(st.get("elevation", 0.0))
        self.ceiling_z = self.floor_z + float(st.get("height", 3.0)) - float(st.get("slab_thickness", 0.15))
        self.poly = _rect_poly(r.get("polygon"))
        self.clear = None
        if self.poly:
            c = room_clear(spec, r)
            cr = (min(p[0] for p in c), min(p[1] for p in c), max(p[0] for p in c), max(p[1] for p in c))
            if cr[2] - cr[0] > 0.3 and cr[3] - cr[1] > 0.3:
                self.clear = tuple(_r(v) for v in cr)
        self.doors, self.windows = ([], []) if not self.clear else _openings(spec, self.storey, self.poly, self.clear)
        self.pieces = []
        # stairs standing in this room and the stair hole in its floor block furniture
        self.stair_here = [s for s in (_clip(x, self.clear) for x in _stair_rects(spec, self.storey)) if s] if self.clear else []
        below = _below(spec, self.storey)
        self.hole = [s for s in (_clip(x, self.clear) for x in _stair_rects(spec, below)) if s] if (self.clear and below) else []
        self.blocked = self.stair_here + self.hole
        self.door_zones = []
        self.entries = []
        for d in self.doors:
            car_door = d["width"] >= 2.0 and self.type == "parking"      # the car opening, an arch or a wide door
            d["kind"] = "car" if car_door else d["fill"]
            depth = CAR_CLEAR if car_door else DOOR_CLEAR
            a, b = d["span"]
            self.door_zones.append(_zone(self.clear, d["edge"], a - DOOR_SIDE, b + DOOR_SIDE, depth))
            m = (max(a, self._lo(d["edge"])) + min(b, self._hi(d["edge"]))) / 2
            d["centre"] = _edge_point(self.clear, d["edge"], m, 0.0)
            self.entries.append(_edge_point(self.clear, d["edge"], m, 0.45 if not car_door else 0.35))
        self.win_zones = [(_zone(self.clear, w["edge"], w["span"][0] - 0.05, w["span"][1] + 0.05, WINDOW_DEPTH), w["sill"])
                          for w in self.windows]

    def _lo(self, edge):
        return self.clear[0] if edge in ("S", "N") else self.clear[1]

    def _hi(self, edge):
        return self.clear[2] if edge in ("S", "N") else self.clear[3]

    def wall(self, edge):
        return Wall(self.clear, edge, self.floor_z + FINISH_T)

    def edge_openings(self, edge):
        return [d for d in self.doors if d["edge"] == edge], [w for w in self.windows if w["edge"] == edge]

    # -- rules
    def fits(self, p, path=True):
        if not _inside(p["rect"], self.clear):
            return False
        if any(_overlap(p["rect"], q["rect"]) for q in self.pieces):
            return False
        if any(_overlap(p["rect"], z) for z in self.door_zones + self.blocked):
            return False
        for b in p["boxes"]:
            fr = (b["min"][0], b["min"][1], b["max"][0], b["max"][1])
            top = b["max"][2] - self.floor_z - FINISH_T
            for z, sill in self.win_zones:
                if _overlap(fr, z) and top > sill - 0.01 and not (p.get("counter") and top <= COUNTER_TOP):
                    return False
        if path and not self.reachable(self.pieces + [p]):
            return False
        return True

    def add(self, p, path=True):
        if p and self.fits(p, path):
            self.pieces.append(p)
            return True
        return False

    # -- the grid for the path and the standing point
    def _grid(self, pieces, pad):
        x0, y0, x1, y1 = self.clear
        nx, ny = int(math.floor((x1 - x0) / STEP + 1e-6)), int(math.floor((y1 - y0) / STEP + 1e-6))
        free = [[True] * ny for _ in range(nx)]
        for i in range(nx):
            cx = x0 + (i + 0.5) * STEP
            for j in range(ny):
                cy = y0 + (j + 0.5) * STEP
                if cx - x0 < pad or x1 - cx < pad or cy - y0 < pad or y1 - cy < pad:
                    free[i][j] = False
        for r in [q["rect"] for q in pieces] + self.blocked:
            i0 = max(0, int(math.floor((r[0] - pad - x0) / STEP)))
            i1 = min(nx, int(math.ceil((r[2] + pad - x0) / STEP)))
            j0 = max(0, int(math.floor((r[1] - pad - y0) / STEP)))
            j1 = min(ny, int(math.ceil((r[3] + pad - y0) / STEP)))
            for i in range(i0, i1):
                cx = x0 + (i + 0.5) * STEP
                for j in range(j0, j1):
                    cy = y0 + (j + 0.5) * STEP
                    if r[0] - pad < cx < r[2] + pad and r[1] - pad < cy < r[3] + pad:
                        free[i][j] = False
        return free, nx, ny

    def _cell(self, p):
        x0, y0 = self.clear[0], self.clear[1]
        return int((p[0] - x0) / STEP), int((p[1] - y0) / STEP)

    def _flood(self, pieces):
        """Cells a person 0.6 m wide reaches from the first door. Returns (reached set, grid size) or None."""
        free, nx, ny = self._grid(pieces, PATH / 2)
        starts = [self._cell(e) for e in self.entries]
        starts = [(i, j) for i, j in starts if 0 <= i < nx and 0 <= j < ny]
        if not starts:
            return set(), free, nx, ny
        seen = set()
        i, j = starts[0]
        if not free[i][j]:
            return None
        todo = [(i, j)]
        seen.add((i, j))
        while todo:
            i, j = todo.pop()
            for a, b in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
                if 0 <= a < nx and 0 <= b < ny and free[a][b] and (a, b) not in seen:
                    seen.add((a, b))
                    todo.append((a, b))
        if any(s not in seen for s in starts):
            return None
        return seen, free, nx, ny

    def stand_point(self, pieces):
        """The reachable point clearest of furniture and walls, nearest the room's middle."""
        fl = self._flood(pieces)
        if fl is None:
            return None
        seen, free0, nx, ny = fl
        x0, y0, x1, y1 = self.clear
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        for pad in (0.5, 0.42, 0.35, PATH / 2):
            free, _, _ = self._grid(pieces, pad)
            best = None
            for i in range(nx):
                for j in range(ny):
                    if not free[i][j] or (self.entries and (i, j) not in seen):
                        continue
                    cx, cy = x0 + (i + 0.5) * STEP, y0 + (j + 0.5) * STEP
                    d = (cx - mx) ** 2 + (cy - my) ** 2
                    if best is None or d < best[0] - 1e-9:
                        best = (d, cx, cy)
            if best:
                return [_r(best[1]), _r(best[2]), _r(self.floor_z + FINISH_T + EYE)]
        return None

    def reachable(self, pieces):
        return self.stand_point(pieces) is not None

    # -- placing
    def edges_by(self, key):
        return sorted(("S", "E", "N", "W"), key=key)

    def free_edges(self):
        """Edges with no door and no window first, then by fewest openings, then longest."""
        def k(e):
            d, w = self.edge_openings(e)
            return (len(d) > 0, len(w) > 0, len(d) + len(w), -self.wall(e).length, "SENW".index(e))
        return self.edges_by(k)

    def positions(self, W, width, centre_first=True):
        L = W.length
        if width > L + 1e-9:
            return []
        n = int(math.floor((L - width) / 0.05 + 1e-6))
        ps = [k * 0.05 for k in range(n + 1)] + [L - width]
        mid = (L - width) / 2
        if centre_first:
            ps.sort(key=lambda a: (abs(a - mid), a))
        else:                                     # corners first
            ps.sort(key=lambda a: (min(a, L - width - a), a))
        out = []
        for a in ps:
            if not out or all(abs(a - b) > 1e-6 for b in out):
                out.append(a)
        return out

    def place(self, make, width, edges, centre_first=True, g=0.0):
        for e in edges:
            W = self.wall(e)
            for a in self.positions(W, width, centre_first):
                p = make(W, a, g)
                if p and self.add(p):
                    p["edge"] = e
                    return p
        return None


# ---------------------------------------------------------------- furnishing by type
def _bedroom(R):
    # the bed's head against the wall with fewest openings, sized to the room
    for e in R.free_edges():
        W = R.wall(e)
        if W.depth < 1.96 + 0.6:
            continue
        for width in (1.8, 1.5, 1.2, 0.9):
            if width > W.length - 0.1 or (width == 1.8 and W.length < 3.4) or (width == 1.5 and W.length < 2.8):
                continue
            for tables in (True, False):
                total = width + (1.0 if tables else 0.0)
                for a in R.positions(W, total):
                    p = bed(W, a, 0.0, width, tables)
                    if R.add(p):
                        p["edge"] = e
                        break
                else:
                    continue
                break
            if R.pieces:
                break
        if R.pieces:
            break
    head = R.pieces[0]["edge"] if R.pieces else None
    for length in (2.0, 1.8, 1.5, 1.2, 0.9):
        edges = [e for e in R.free_edges() if e != head] + ([head] if head else [])
        if R.place(lambda W, a, g, L=length: wardrobe(W, a, g, L), length, edges, centre_first=False):
            break


def _living(R, with_dining):
    # sofa on the longest wall with no door, the table in front, the TV unit on the facing wall
    def k(e):
        d, w = R.edge_openings(e)
        return (len(d), -R.wall(e).length, "SENW".index(e))
    opp = {"S": "N", "N": "S", "E": "W", "W": "E"}
    sofa_p = None
    for length in (2.0, 1.6, 1.3):
        for e in R.edges_by(k):
            if R.wall(e).depth < 0.88 + 1.2:
                continue
            sofa_p = R.place(lambda W2, a, g, L=length: sofa(W2, a, g, L), length, [e])
            if sofa_p:
                break
        if sofa_p:
            break
    if sofa_p:
        e = sofa_p["edge"]
        W = R.wall(e)
        a0 = _along(W, sofa_p["rect"])
        R.add(low_table(W, a0 + (sofa_p_len(W, sofa_p) - 1.0) / 2, 0.88 + 0.4))
        o = opp[e]
        Wo = R.wall(o)
        mid = a0 + sofa_p_len(W, sofa_p) / 2     # both walls measure along the same axis from its low end
        def tv(depths):
            for d in depths:
                for length in (1.8, 1.5, 1.2, 1.0):
                    cand = sorted(R.positions(Wo, length), key=lambda a: (abs(a + length / 2 - mid), a))
                    for a in cand:
                        p = tv_unit(Wo, a, 0.0, length, d)
                        if R.add(p):
                            p["edge"] = o
                            return True
            return False
        if not tv((0.4, 0.3)):
            # a narrow room: a slim unit, and the low table smaller and nearer the sofa, or none
            table = next((p for p in R.pieces if p["name"] == "low_table"), None)
            if table:
                R.pieces.remove(table)
            if tv((0.3,)):
                for L_, D_, g_ in ((0.9, 0.4, 0.88 + 0.3), (0.7, 0.35, 0.88 + 0.25)):
                    if R.add(low_table(W, a0 + (sofa_p_len(W, sofa_p) - L_) / 2, g_, L_, D_)):
                        break
            elif table:
                R.add(table)
    if with_dining:
        _dining(R, far_from=sofa_p)


def _along(W, rect):
    x0, y0, x1, y1 = W.clear
    return (rect[0] - x0) if W.edge in ("S", "N") else (rect[1] - y0)


def sofa_p_len(W, p):
    r = p["rect"]
    return (r[2] - r[0]) if W.edge in ("S", "N") else (r[3] - r[1])


def _dining(R, far_from=None):
    x0, y0, x1, y1 = R.clear
    if far_from:
        r = far_from["rect"]
        fx, fy = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
    else:
        fx, fy = None, None
    for seats in (6, 4):
        tl = 1.6 if seats == 6 else 1.2
        cands = []
        for e in ("S", "W"):                       # two orientations; g steps off the wall
            W = R.wall(e)
            for a in R.positions(W, tl):
                gmax = W.depth - (1.1 + (0.9 if seats == 6 else 0.8))
                k = 0
                while k * 0.05 <= gmax + 1e-9:
                    g = k * 0.05
                    p = dining(W, a, g, seats)
                    r = p["rect"]
                    cx, cy = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
                    far = -((cx - fx) ** 2 + (cy - fy) ** 2) if fx is not None else (cx - (x0 + x1) / 2) ** 2 + (cy - (y0 + y1) / 2) ** 2
                    cands.append((round(far, 6), e, round(a, 4), round(g, 4), p))
                    k += 1
        cands.sort(key=lambda c: c[:4])
        for c in cands:
            if R.add(c[4]):
                c[4]["edge"] = c[1]
                return


def _kitchen(R):
    # the counter along the wall with a window (the sink under it), else the longest wall with no door
    def k(e):
        d, w = R.edge_openings(e)
        return (len(w) == 0, len(d), -R.wall(e).length, "SENW".index(e))
    first = None
    for e in R.edges_by(k):
        W = R.wall(e)
        _, wins = R.edge_openings(e)
        lo = R._lo(e)
        target = ((wins[0]["span"][0] + wins[0]["span"][1]) / 2 - lo) if wins else None
        L = W.length
        n = int(round(L / 0.1))
        for k2 in range(n, 11, -1):
            length = min(L, k2 * 0.1)
            for a in R.positions(W, length, centre_first=False):
                if target is not None and not (a + 0.35 <= target <= a + length - 0.35):
                    continue
                sink = target if target is not None else a + length * 0.3
                sink = min(max(sink, a + 0.35), a + length - 0.35)
                hob = sink + 0.95 if sink + 0.95 + 0.35 <= a + length else (sink - 0.95 if sink - 0.95 - 0.35 >= a else None)
                p = counter(W, a, length, sink, hob)
                if R.add(p):
                    p["edge"] = e
                    first = p
                    break
            if first:
                break
        if first:
            break
    if first:   # an L return on a wall next to it, when there is room
        e = first["edge"]
        for e2 in (("E", "W") if e in ("S", "N") else ("S", "N")):
            W2 = R.wall(e2)
            n = int(round(W2.length / 0.1))
            done = False
            for k2 in range(n, 9, -1):
                length = k2 * 0.1
                for a in ((0.6, ) if _near_low(R, e, e2) else ()) + ((W2.length - 0.6 - length, ) if not _near_low(R, e, e2) else ()):
                    if a < 0:
                        continue
                    p = counter(W2, a, length)
                    if R.add(p):
                        p["edge"] = e2
                        done = True
                        break
                if done:
                    break
            if done:
                break
    R.place(lambda W, a, g: fridge(W, a, g), 0.65, R.free_edges(), centre_first=False)


def _near_low(R, e, e2):
    """Whether edge e lies at the low end of edge e2's axis (so an L return starts at a = 0.6 on e2)."""
    return e in ("S", "W")


def _toilet(R):
    far = {}
    for d in R.doors:
        far[d["edge"]] = True
    order = sorted(("S", "E", "N", "W"), key=lambda e: (e in far, "SENW".index(e)))
    # shower in a far corner, then the WC and the basin along the walls
    for e in order:
        W = R.wall(e)
        for size in (0.9, 0.8):
            for a, screen_at in ((0.0, size - 0.01), (W.length - size, 0.0)):
                if a < 0:
                    continue
                p = shower(W, a, 0.0, size)
                p["boxes"][1] = W.box("shower_screen", C["glass"], a + screen_at, a + screen_at + 0.01, 0.0, size, 0.05, 1.95)
                if R.add(p):
                    p["edge"] = e
                    break
            else:
                continue
            break
        if any(q["name"] == "shower" for q in R.pieces):
            break
    R.place(lambda W, a, g: wc(W, a, g), 0.4, order, centre_first=False)
    R.place(lambda W, a, g: basin(W, a, g), 0.5, order, centre_first=False)


def _parking(R):
    car_d = [d for d in R.doors if d["kind"] == "car"]
    opp = {"S": "N", "N": "S", "E": "W", "W": "E"}
    edges = [opp[d["edge"]] for d in car_d] or R.free_edges()
    for e in edges:
        W = R.wall(e)
        for g in (0.3, 0.2, 0.1):
            if W.depth < g + 3.85 + CAR_CLEAR:
                continue
            if R.place(lambda W2, a, g2: car(W2, a, g2), 1.72, [e], g=g):
                return


def _pooja(R):
    opp = {"S": "N", "N": "S", "E": "W", "W": "E"}
    edges = [opp[d["edge"]] for d in R.doors] + R.free_edges()
    seen = []
    for e in edges:
        if e not in seen:
            seen.append(e)
    for length in (1.2, 0.9, 0.6):
        if R.place(lambda W, a, g, L=length: pooja_shelf(W, a, g, L), length, seen):
            return


def _balcony(R):
    # two chairs and a small table, backs to the house wall, facing out
    def k(e):
        d, w = R.edge_openings(e)
        return (len(w) > 0, -len(d), -R.wall(e).length, "SENW".index(e))
    if not R.place(lambda W, a, g: chairs_pair(W, a, g), 1.65, R.edges_by(k)):
        R.place(lambda W, a, g: chair_one(W, a, g), 1.05, R.edges_by(k))


def _study(R):
    R.place(lambda W, a, g: desk(W, a, g), 1.2, R.free_edges())
    R.place(lambda W, a, g: bookshelf(W, a, g), 0.9, R.free_edges(), centre_first=False)


def _furnish_room(R):
    t = R.type
    if t == "bedroom":
        _bedroom(R)
    elif t == "living":
        x0, y0, x1, y1 = R.clear
        _living(R, with_dining=(x1 - x0) * (y1 - y0) >= 16.0)
    elif t == "dining":
        _dining(R)
    elif t == "kitchen":
        _kitchen(R)
    elif t == "toilet":
        _toilet(R)
    elif t == "parking":
        _parking(R)
    elif t == "pooja":
        _pooja(R)
    elif t == "balcony":
        _balcony(R)
    elif t == "study":
        _study(R)


# ---------------------------------------------------------------- things on the walls, floor and ceiling
# Decor: what makes a room a home, placed after the furniture. Curtains at the sides of windows with a rod over them,
# a rug, a picture on a wall, a pendant over the dining table, wall cabinets and a tiled splash-back in the kitchen,
# tiled walls in a toilet. None stands in front of a door (0.9 m clear) or covers a window (curtains hang at its sides,
# the rod above it), none passes through a piece of furniture, and all stay inside the room's clear rectangle. They are
# flat against a wall, on the floor or hung from the ceiling, so a person walks round them as before.
CURTAIN_W, CURTAIN_D = 0.32, 0.1
DECOR_TYPES_CURTAINS = ("living", "dining", "bedroom", "study")


def _box_xy(b):
    return (b["min"][0], b["min"][1], b["max"][0], b["max"][1])


def _hits_furniture(R, b, skip=()):
    for p in R.pieces:
        for q in p["boxes"]:
            if q["part"] in skip:
                continue
            if _overlap(_box_xy(b), _box_xy(q)) and b["min"][2] < q["max"][2] - 1e-6 and q["min"][2] < b["max"][2] - 1e-6:
                return True
    return False


def _wall_clear(R, e, a0, a1, z0, z1):
    """The stretch a0..a1 (from the edge's low end) of wall e between heights z0 and z1 above the floor misses every
    door on it (to 0.1 m past its jambs) and every window opening (to 0.05 m)."""
    lo = R._lo(e)
    for d in R.doors:
        if d["edge"] == e and a0 < d["span"][1] - lo + 0.1 and a1 > d["span"][0] - lo - 0.1 and z0 < d["height"] + 0.15:
            return False
    for w in R.windows:
        if w["edge"] == e and a0 < w["span"][1] - lo + 0.05 and a1 > w["span"][0] - lo - 0.05 and z0 < w["top"] and z1 > w["sill"]:
            return False
    return True


def _decor_ok(R, b, skip=()):
    r = _box_xy(b)
    if not _inside(r, R.clear):
        return False
    if b["min"][2] - R.floor_z < 2.0 and any(_overlap(r, z) for z in R.door_zones):
        return False
    if any(_overlap(r, z) for z in R.blocked):
        return False
    return not _hits_furniture(R, b, skip)


def _curtains(R):
    out = []
    if R.type not in DECOR_TYPES_CURTAINS:
        return out
    top_room = R.ceiling_z - R.floor_z - FINISH_T
    for w in R.windows:
        if w["fill"] != "window" or w["sill"] > 1.3 or w["span"][1] - w["span"][0] < 0.5:
            continue
        e = w["edge"]
        W = R.wall(e)
        lo = R._lo(e)
        a, b = w["span"][0] - lo, w["span"][1] - lo
        z1 = min(w["top"] + 0.22, top_room - 0.06)
        panels = []
        for a0 in (a - CURTAIN_W - 0.06, b + 0.06):
            bx = W.box("curtain", C["curtain"], a0, a0 + CURTAIN_W, 0.03, 0.03 + CURTAIN_D, 0.02, z1 - 0.03)
            if a0 >= 0 and a0 + CURTAIN_W <= W.length and _wall_clear(R, e, a0, a0 + CURTAIN_W, 0.0, z1) \
                    and _decor_ok(R, bx):
                panels.append(bx)
        if panels:
            ra, rb = max(0.0, a - CURTAIN_W - 0.08), min(W.length, b + CURTAIN_W + 0.08)
            rod = W.box("curtain_rod", C["steel"], ra, rb, 0.06, 0.08, z1 - 0.03, z1 - 0.01)
            if _decor_ok(R, rod):
                out += panels + [rod]
    return out


def _rug(R):
    """Under the low table in a living room; at the foot of the bed in a bedroom. Shrunk until it keeps clear of every
    door and stair; dropped when it gets small."""
    want = None
    for p in R.pieces:
        if R.type == "living" and p["name"] == "low_table":
            x0, y0, x1, y1 = p["rect"]
            want = (x0 - 0.55, y0 - 0.45, x1 + 0.55, y1 + 0.45), C["rug"]
        if R.type == "bedroom" and p["name"] == "bed":
            x0, y0, x1, y1 = p["rect"]
            want = (x0 - 0.1, y0 - 0.1, x1 + 0.1, y1 + 0.1), C["rug_bed"]
    if not want:
        return []
    (x0, y0, x1, y1), col = want
    c = R.clear
    x0, y0, x1, y1 = max(x0, c[0] + 0.15), max(y0, c[1] + 0.15), min(x1, c[2] - 0.15), min(y1, c[3] - 0.15)
    for _ in range(30):
        r = (x0, y0, x1, y1)
        if x1 - x0 < 1.0 or y1 - y0 < 0.8:
            return []
        hit = [z for z in R.door_zones + R.blocked if _overlap(r, z)]
        if not hit:
            z = R.floor_z + FINISH_T
            return [{"part": "rug", "colour": col, "min": [x0, y0, z], "max": [x1, y1, z + 0.008]}]
        z = hit[0]
        # take the side of the rug that overlaps least away
        cut = [(z[2] - x0, "x0"), (x1 - z[0], "x1"), (z[3] - y0, "y0"), (y1 - z[1], "y1")]
        d, k = min(cut)
        if k == "x0":
            x0 += d + 0.01
        elif k == "x1":
            x1 -= d + 0.01
        elif k == "y0":
            y0 += d + 0.01
        else:
            y1 -= d + 0.01
    return []


def _picture(R):
    """A framed picture over the sofa or the bed head, else on the longest wall with nothing against it."""
    host = next((p for p in R.pieces if p["name"] in ("sofa", "bed")), None)
    cands = []
    if host and host.get("edge"):
        e = host["edge"]
        W = R.wall(e)
        lo = R._lo(e)
        r = host["rect"]
        m = ((r[0] + r[2]) / 2 if e in ("S", "N") else (r[1] + r[3]) / 2) - lo
        cands.append((e, m))
    if R.type in ("living", "bedroom", "dining", "study", "passage"):
        for e in R.free_edges():
            cands.append((e, R.wall(e).length / 2))
    for e, m in cands:
        W = R.wall(e)
        for w, h in ((1.0, 0.65), (0.7, 0.5)):
            a0 = m - w / 2
            if a0 < 0.2 or a0 + w > W.length - 0.2:
                continue
            z0 = 1.3 if R.type != "bedroom" else 1.25
            if z0 + h > R.ceiling_z - R.floor_z - 0.3 or not _wall_clear(R, e, a0, a0 + w, z0, z0 + h):
                continue
            fr = W.box("picture_frame", C["frame"], a0, a0 + w, 0.0, 0.03, z0, z0 + h)
            cv = W.box("picture", C["canvas"], a0 + 0.04, a0 + w - 0.04, 0.03, 0.035, z0 + 0.04, z0 + h - 0.04)
            if _decor_ok(R, fr):
                return [fr, cv]
    return []


def _pendant(R):
    t = next((p for p in R.pieces if p["name"] == "dining"), None)
    if not t:
        return []
    top = next(b for b in t["boxes"] if b["part"] == "dining_top")
    cx, cy = (top["min"][0] + top["max"][0]) / 2, (top["min"][1] + top["max"][1]) / 2
    zc = R.ceiling_z - CEILING_T
    zs = top["max"][2] + 0.75
    out = [{"part": "pendant_cord", "colour": C["pendant"], "min": [cx - 0.006, cy - 0.006, zs + 0.18], "max": [cx + 0.006, cy + 0.006, zc]},
           {"part": "pendant", "colour": C["pendant"], "min": [cx - 0.22, cy - 0.22, zs], "max": [cx + 0.22, cy + 0.22, zs + 0.18]}]
    return out if zc - zs > 0.4 else []


def _kitchen_walls(R):
    """Wall cabinets over the counters where the wall has no window, and a tiled splash-back between the counter top
    and the cabinets (or up to the sill under a window)."""
    out = []
    top_room = R.ceiling_z - R.floor_z - FINISH_T
    for p in R.pieces:
        if p["name"] != "counter" or not p.get("edge"):
            continue
        e = p["edge"]
        W = R.wall(e)
        lo = R._lo(e)
        r = p["rect"]
        a, b = ((r[0], r[2]) if e in ("S", "N") else (r[1], r[3]))
        a, b = a - lo, b - lo
        z0, z1 = 1.5, min(2.2, top_room - 0.05)
        cuts = [(w["span"][0] - lo - 0.08, w["span"][1] - lo + 0.08, w["sill"]) for w in R.windows if w["edge"] == e]
        # splash-back: the whole counter run, up to the cabinets, or up to the sill under a window
        x = a
        for c0, c1, sill in sorted(cuts) + [(b, b, None)]:
            if c0 - x > 0.1:
                bx = W.box("splash", C["splash"], x, min(c0, b), 0.0, 0.008, 0.88, z0 - 0.02)
                if _decor_ok(R, bx, skip=("counter_top", "counter_cabinet", "tap", "sink", "hob")):
                    out.append(bx)
            if sill is not None and sill > 0.95 and c1 > c0:
                bx = W.box("splash", C["splash"], max(c0, a), min(c1, b), 0.0, 0.008, 0.88, sill - 0.02)
                if _decor_ok(R, bx, skip=("counter_top", "counter_cabinet", "tap", "sink", "hob")):
                    out.append(bx)
            x = max(x, c1)
        if z1 - z0 < 0.4:
            continue
        x = a
        for c0, c1, _ in sorted(cuts) + [(b, b, None)]:
            run0, run1 = x, min(c0, b)
            n = int((run1 - run0) / 0.6 + 1e-6)
            for k in range(n):
                u0 = run0 + k * 0.6
                bx = W.box("wall_cabinet", C["cabinet"], u0 + 0.003, u0 + 0.597, 0.0, 0.35, z0, z1)
                if _wall_clear(R, e, u0, u0 + 0.6, z0, z1) and _decor_ok(R, bx):
                    out.append(bx)
            x = max(x, c1)
    return out


def _toilet_tiles(R):
    """Wall tiles to 2.1 m round a toilet, stopping at the door and the window."""
    out = []
    h = min(2.1, R.ceiling_z - R.floor_z - 0.2)
    for e in ("S", "E", "N", "W"):
        W = R.wall(e)
        lo = R._lo(e)
        spans = sorted([(d["span"][0] - lo, d["span"][1] - lo, 0.0) for d in R.doors if d["edge"] == e]
                       + [(w["span"][0] - lo, w["span"][1] - lo, w["sill"]) for w in R.windows if w["edge"] == e])
        x = 0.0
        for c0, c1, sill in spans + [(W.length, W.length, None)]:
            if c0 - x > 0.03:
                out.append(W.box("wall_tile", C["wall_tile"], x, min(c0, W.length), 0.0, 0.006, 0.0, h))
            if sill and sill > 0.3 and c1 > c0:
                out.append(W.box("wall_tile", C["wall_tile"], max(c0, 0.0), min(c1, W.length), 0.0, 0.006, 0.0, sill - 0.01))
            x = max(x, c1)
    return [b for b in out if _inside(_box_xy(b), R.clear)]


def _plant(R):
    """A potted plant in a free corner of a living room or bedroom."""
    if R.type not in ("living", "bedroom", "study", "dining"):
        return
    for e in R.free_edges():
        W = R.wall(e)
        for a in (0.05, W.length - 0.5):
            bx = [W.box("plant_pot", C["pot"], a + 0.08, a + 0.37, 0.08, 0.37, 0.0, 0.34),
                  W.box("plant", C["plant"], a, a + 0.45, 0.0, 0.45, 0.34, 1.15)]
            p = _piece("plant", W, a, a + 0.45, 0.0, 0.45, bx)
            if a >= 0 and R.add(p):
                p["edge"] = e
                return


def _decorate(R):
    R.decor = []
    if not R.clear:
        return
    _plant(R)
    R.decor += _curtains(R)
    R.decor += _rug(R)
    if R.type in ("living", "bedroom", "dining", "study"):
        R.decor += _picture(R)
    R.decor += _pendant(R)
    if R.type == "kitchen":
        R.decor += _kitchen_walls(R)
    if R.type == "toilet":
        R.decor += _toilet_tiles(R)


# ---------------------------------------------------------------- the result
def _solid(R, s, piece):
    out = {"kind": "context", "element": "furnish:%s:%s" % (R.storey, R.name), "part": s["part"],
           "colour": s["colour"], "shape": "box", "min": [_r(c) for c in s["min"]], "max": [_r(c) for c in s["max"]],
           "room": R.name, "storey": R.storey, "piece": piece}
    for k in ("tile", "joint"):
        if k in s:
            out[k] = s[k]
    return out


def _door_to(spec, R, d):
    """The room on the other side of a door, "Stair", "outside" or None."""
    x, y = d["centre"]
    n = {"S": (0, -1), "N": (0, 1), "W": (-1, 0), "E": (1, 0)}[d["edge"]]
    px, py = x + n[0] * (d["t"] / 2 + 0.3), y + n[1] * (d["t"] / 2 + 0.3)
    from .geom import point_in_poly
    for r in spec.get("rooms") or []:
        if r is R.r or r.get("storey") != R.storey:
            continue
        if isinstance(r.get("polygon"), list) and len(r["polygon"]) >= 3 and point_in_poly(px, py, r["polygon"]):
            return r.get("name")
    for s in _stair_rects(spec, R.storey) + _stair_rects(spec, _below(spec, R.storey)):
        if s[0] - 0.4 <= px <= s[2] + 0.4 and s[1] - 0.4 <= py <= s[3] + 0.4:
            return "Stair"
    return "outside" if d["ext"] else None


def _room_result(spec, R):
    res = {"name": R.name, "storey": R.storey, "type": R.type, "floor_z": _r(R.floor_z), "ceiling_z": _r(R.ceiling_z),
           "clear": list(R.clear) if R.clear else None, "doors": [], "windows": [], "pieces": [], "solids": [],
           "stand": None, "pano": False}
    if not R.clear:
        return res
    for d in R.doors:
        res["doors"].append({"id": d["id"], "centre": [_r(c) for c in d["centre"]], "width": _r(d["width"]),
                             "edge": d["edge"], "kind": d["kind"], "main": d["main"], "height": _r(d["height"]),
                             "to": _door_to(spec, R, d)})
    for w in R.windows:
        res["windows"].append({"id": w["id"], "edge": w["edge"], "span": [_r(c) for c in w["span"]],
                               "sill": _r(w["sill"]), "top": _r(w["top"])})
    # floor finish: the clear rectangle less the stair hole; ceiling: less the hole over a stair in this room
    tile, colour, joint = FLOORS.get(R.type, FLOORS["other"])
    for k, r in enumerate(subtract(R.clear, R.hole + R.stair_here)):
        res["solids"].append(_solid(R, {"part": "floor_finish", "colour": colour, "tile": tile, "joint": joint,
                                        "min": [r[0], r[1], R.floor_z], "max": [r[2], r[3], R.floor_z + FINISH_T]}, "floor"))
    for r in subtract(R.clear, R.stair_here):
        res["solids"].append(_solid(R, {"part": "ceiling", "colour": CEILING,
                                        "min": [r[0], r[1], R.ceiling_z - CEILING_T], "max": [r[2], r[3], R.ceiling_z]},
                                    "ceiling"))
    for p in R.pieces:
        ss = [_solid(R, b, p["name"]) for b in p["boxes"]]
        res["pieces"].append({"name": p["name"], "rect": [_r(c) for c in p["rect"]], "solids": ss})
        res["solids"].extend(ss)
    for b in getattr(R, "decor", []):
        res["solids"].append(_solid(R, b, "decor"))
    res["stand"] = R.stand_point(R.pieces)
    res["pano"] = R.type in PANO_TYPES and res["stand"] is not None
    return res


def furnish(spec):
    """Per room: the floor finish, the ceiling and the furniture, for the picture only. See the module text."""
    if not isinstance(spec, dict) or spec.get("kind") != "building":
        return []
    out = []
    for r in spec.get("rooms") or []:
        if not isinstance(r, dict):
            continue
        R = Room(spec, r)
        if R.clear:
            _furnish_room(R)
        _decorate(R)
        out.append(_room_result(spec, R))
    return out


def solids(spec, rooms=None):
    """Every solid of every room in one list."""
    rooms = furnish(spec) if rooms is None else rooms
    return [s for r in rooms for s in r["solids"]]


# ---------------------------------------------------------------- door leaves, open, for the pictures
SWING_INTO = ("toilet", "bedroom", "kitchen", "pooja", "study", "store", "balcony", "parking", "dining", "other",
              "living", "passage")


def door_leaves(spec, rooms=None):
    """One open leaf per door (fill "door"), at a right angle to the wall, hinged at the jamb nearer a room corner, in
    the room it swings into (a toilet, a bedroom or a kitchen before a passage or a living room; inwards from outside).
    Each: {"id", "room", "storey", "min", "max", "hinge" [x, y]}. The leaf stays inside that room's door clear zone."""
    rooms = furnish(spec) if rooms is None else rooms
    by = {}
    for r in rooms:
        for d in r["doors"]:
            if d["kind"] == "door":
                by.setdefault(d["id"], []).append((r, d))
    out = []
    for oid in sorted(by):
        cands = sorted(by[oid], key=lambda rd: (SWING_INTO.index(rd[0]["type"]) if rd[0]["type"] in SWING_INTO else 99))
        r, d = cands[0]
        x0, y0, x1, y1 = r["clear"]
        cx, cy = d["centre"]
        e = d["edge"]
        half = d["width"] / 2 - 0.06
        along_lo, along_hi = (x0, x1) if e in ("S", "N") else (y0, y1)
        c = cx if e in ("S", "N") else cy
        hinge = c - half if (c - along_lo) <= (along_hi - c) else c + half
        sgn = 1 if hinge < c else -1
        leaf = half * 2 - 0.02
        a0, a1 = sorted((hinge, hinge + sgn * 0.04))
        if e == "S":
            mn, mx = [a0, y0, 0], [a1, y0 + leaf, 0]
        elif e == "N":
            mn, mx = [a0, y1 - leaf, 0], [a1, y1, 0]
        elif e == "W":
            mn, mx = [x0, a0, 0], [x0 + leaf, a1, 0]
        else:
            mn, mx = [x1 - leaf, a0, 0], [x1, a1, 0]
        z = r["floor_z"] + FINISH_T
        mn[2], mx[2] = z + 0.005, r["floor_z"] + d["height"] - 0.06
        hp = [hinge, y0] if e == "S" else [hinge, y1] if e == "N" else [x0, hinge] if e == "W" else [x1, hinge]
        out.append({"id": oid, "room": r["name"], "storey": r["storey"], "min": [_r(v) for v in mn],
                    "max": [_r(v) for v in mx], "hinge": [_r(v) for v in hp], "edge": e})
    return out
