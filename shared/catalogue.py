"""A searchable catalogue of procedural 3D objects the user drags into the rooms: for the picture only, not part of
the design.

Everything here is plain geometry, the same boxes, parts and colours as shared/furnish.py (the look pass), so a placed
sofa looks like a furnished sofa. Nothing in this module is ever counted in the quantities, checked, drawn in the plans
or the DXF, or written to the model file. A placed object lives only in spec["placed"]:

    spec["placed"] = [ {"id": "<catalogue id>", "storey": "<storey name>", "pos": [x, y], "yaw": <deg>}, ... ]

    catalogue()          the item list: one dict per object (id, name, category, tags, size [w, d, h], footprint [w, d])
    categories()         the category names, in display order
    solids(id)           the object's solids in its own local frame: origin at the centre of the footprint on the floor,
                         facing +y, z up. Each solid is a box: kind "context", part, colour, shape "box", min, max.
    placed_solids(spec)  a flat list of solids for every object in spec["placed"], each carrying its placement
                         (pos, yaw, base_z, storey, index) so a drawer applies it as one object transform. See below.
    icon(id)             a tiny flat SVG line drawing by category (the UI may use it or draw its own).

The transform: our solids are axis-aligned boxes (min/max), which cannot be rotated to a free yaw and stay a min/max
box. So placed_solids keeps each solid's local min/max and carries pos/yaw/base_z/index; a drawer (the live view or
engine/inside.py) builds the boxes in the local frame and puts the object at (pos[0], pos[1], base_z) rotated yaw
degrees about Z. base_z already includes the floor finish. A bad id or a bad entry is skipped, never raises.
"""
import math

from .furnish import C, FINISH_T
from . import furnish

# Local round, to 1/10 mm, same spirit as furnish._r.
def _r(x):
    return round(float(x) + 0.0, 4) + 0.0


def _b(part, colour, x0, x1, y0, y1, z0, z1):
    """A box in the local frame: x left-right, y the facing (+y), z up. Corner order does not matter here."""
    return {"part": part, "colour": colour, "min": [x0, y0, z0], "max": [x1, y1, z1]}


# ---------------------------------------------------------------- builders that reuse the look-pass pieces
def _wall_frame():
    """A furnish.Wall on the south edge, its corner at the origin, so a furnish piece builder (sofa, bed, ...) laid at
    a0 = 0, g = 0 comes out running along +x from x = 0 and into +y from y = 0. solids() then recentres it."""
    return furnish.Wall((0.0, 0.0, 1000.0, 1000.0), "S", 0.0)


def _from_furnish(make, *args, **kw):
    """Take the boxes of a furnish piece builder (same look, same materials)."""
    W = _wall_frame()
    piece = make(W, 0.0, 0.0, *args, **kw)
    return [dict(b) for b in piece["boxes"]]


# ---------------------------------------------------------------- small procedural builders (boxes only)
def _legs(part, colour, x0, x1, y0, y1, z0, z1, t=0.04):
    return [_b(part, colour, x0, x0 + t, y0, y0 + t, z0, z1),
            _b(part, colour, x1 - t, x1, y0, y0 + t, z0, z1),
            _b(part, colour, x0, x0 + t, y1 - t, y1, z0, z1),
            _b(part, colour, x1 - t, x1, y1 - t, y1, z0, z1)]


def _stool(w=0.36, d=0.36, h=0.46):
    return [_b("fabric", C["fabric"], 0.0, w, 0.0, d, h - 0.08, h)] + _legs("wood", C["wood"], 0.0, w, 0.0, d, 0.0, h - 0.08)


def _bench(w=1.2, d=0.4, h=0.45):
    return [_b("wood", C["wood"], 0.0, w, 0.0, d, h - 0.06, h)] + _legs("wood", C["wood"], 0.0, w, 0.0, d, 0.0, h - 0.06, t=0.06)


def _dining_chair(w=0.45, d=0.5, h=0.9, seat=0.46):
    bx = [_b("chair", C["chair"], 0.0, w, 0.0, d, seat - 0.05, seat),
          _b("chair", C["chair"], 0.0, w, 0.0, 0.05, seat, h)]
    bx += _legs("wood", C["wood"], 0.0, w, 0.0, d, 0.0, seat, t=0.03)
    return bx


def _side_table(w=0.45, d=0.45, h=0.5):
    bx = [_b("wood", C["wood"], 0.0, w, 0.0, d, h - 0.04, h),
          _b("wood_light", C["wood_light"], 0.05, w - 0.05, 0.05, d - 0.05, 0.1, 0.14)]
    bx += _legs("wood", C["wood"], 0.0, w, 0.0, d, 0.0, h - 0.04, t=0.04)
    return bx


def _console(w=1.2, d=0.35, h=0.8):
    bx = [_b("wood", C["wood"], 0.0, w, 0.0, d, h - 0.04, h),
          _b("laminate", C["laminate"], 0.04, w - 0.04, 0.02, d - 0.02, 0.4, h - 0.04)]
    bx += _legs("wood", C["wood"], 0.0, w, 0.0, d, 0.0, 0.4, t=0.05)
    return bx


def _dining_table(w=1.6, d=0.9, h=0.76):
    bx = [_b("wood", C["wood"], 0.0, w, 0.0, d, h - 0.04, h)]
    bx += _legs("wood", C["wood"], 0.05, w - 0.05, 0.05, d - 0.05, 0.0, h - 0.04, t=0.06)
    return bx


def _cot(w=0.7, d=1.3, h=0.8):
    bx = [_b("wood", C["wood"], 0.0, w, 0.0, d, 0.25, 0.3),
          _b("sheet", C["sheet"], 0.03, w - 0.03, 0.03, d - 0.03, 0.3, 0.42)]
    for b0, b1 in ((0.0, 0.05), (d - 0.05, d)):            # head and foot rails
        bx.append(_b("wood", C["wood"], 0.0, w, b0, b1, 0.0, h))
    for a0, a1 in ((0.0, 0.05), (w - 0.05, w)):            # side rails
        bx.append(_b("wood", C["wood"], a0, a1, 0.0, d, 0.0, h * 0.6))
    return bx


def _chest(w=0.8, d=0.45, h=0.8):
    bx = [_b("laminate", C["laminate"], 0.0, w, 0.0, d, 0.0, h)]
    for k in range(1, 4):                                 # drawer lines
        z = h * k / 4
        bx.append(_b("wood", C["wood"], 0.0, w, d - 0.015, d, z - 0.004, z + 0.004))
        bx.append(_b("steel", C["steel"], w / 2 - 0.08, w / 2 + 0.08, d, d + 0.015, z - h / 8 - 0.01, z - h / 8 + 0.01))
    return bx


def _shoe_rack(w=0.8, d=0.3, h=0.9):
    bx = [_b("wood_light", C["wood_light"], 0.0, w, 0.0, d, 0.0, h)]
    for k in range(1, 4):
        z = h * k / 4
        bx.append(_b("wood", C["wood"], 0.0, w, 0.0, d, z - 0.01, z + 0.01))
    return bx


def _cabinet(w=0.9, d=0.45, h=1.6):
    bx = [_b("laminate", C["laminate"], 0.0, w, 0.0, d, 0.0, h),
          _b("wood", C["wood"], w / 2 - 0.004, w / 2 + 0.004, d - 0.02, d, 0.05, h - 0.05)]
    for ax in (w / 2 - 0.1, w / 2 + 0.06):
        bx.append(_b("steel", C["steel"], ax, ax + 0.04, d, d + 0.02, h / 2 - 0.12, h / 2 + 0.12))
    return bx


def _wall_cabinet(w=0.6, d=0.35, h=0.7):
    # a wall cabinet hangs high: its geometry sits in a band near the top of a 2.3 m object height
    top = 2.25
    return [_b("wall_cabinet", C["cabinet"], 0.0, w, 0.0, d, top - h, top),
            _b("wood", C["wood"], w / 2 - 0.004, w / 2 + 0.004, d - 0.02, d, top - h + 0.05, top - 0.05)]


def _washing_machine(w=0.6, d=0.6, h=0.85):
    bx = [_b("fridge", C["fridge"], 0.0, w, 0.0, d, 0.0, h),
          _b("screen", C["screen"], 0.12, w - 0.12, 0.0, 0.03, 0.22, h - 0.1)]            # door glass
    bx.append(_b("steel", C["steel"], w / 2 - 0.16, w / 2 + 0.16, 0.0, 0.02, 0.25, h - 0.13))
    return bx


def _fridge_tall(w=0.7, d=0.7, h=1.75):
    bx = [_b("fridge", C["fridge"], 0.0, w, 0.0, d, 0.0, h),
          _b("steel", C["steel"], w - 0.1, w - 0.07, 0.0, 0.02, h * 0.55, h - 0.1),
          _b("steel", C["steel"], w - 0.1, w - 0.07, 0.0, 0.02, 0.1, h * 0.45),
          _b("wood", C["wood"], 0.0, w, 0.0, d, h * 0.5 - 0.004, h * 0.5 + 0.004)]
    return bx


def _mirror(w=0.6, d=0.03, h=1.0):
    # a wall mirror, centred on the wall at about eye level
    z0 = 1.0
    return [_b("frame", C["frame"], 0.0, w, 0.0, d, z0, z0 + h),
            _b("mirror", C["mirror"], 0.03, w - 0.03, 0.0, d - 0.01, z0 + 0.03, z0 + h - 0.03)]


def _pendant(w=0.44, d=0.44, h=2.6):
    # hangs from the ceiling: cord from near the top down to the shade
    cx = w / 2
    return [_b("pendant_cord", C["pendant"], cx - 0.006, cx + 0.006, cx - 0.006, cx + 0.006, h - 0.4, h),
            _b("pendant", C["pendant"], 0.0, w, 0.0, d, h - 0.58, h - 0.4)]


def _floor_lamp(w=0.4, d=0.4, h=1.6):
    cx, cy = w / 2, d / 2
    bx = [_b("steel", C["steel"], cx - 0.14, cx + 0.14, cy - 0.14, cy + 0.14, 0.0, 0.03),
          _b("steel", C["steel"], cx - 0.015, cx + 0.015, cy - 0.015, cy + 0.015, 0.03, h - 0.22),
          _b("lamp", C["lamp"], 0.0, w, 0.0, d, h - 0.22, h)]
    return bx


def _table_lamp(w=0.26, d=0.26, h=0.5):
    cx, cy = w / 2, d / 2
    return [_b("wood", C["wood"], cx - 0.05, cx + 0.05, cy - 0.05, cy + 0.05, 0.0, h - 0.2),
            _b("lamp", C["lamp"], 0.0, w, 0.0, d, h - 0.2, h)]


def _ceiling_fan(w=1.3, d=1.3, h=2.75):
    # a ceiling fan: a down-rod, a central motor and three blades, all near the ceiling
    cx, cy = w / 2, d / 2
    z = h - 0.3
    bx = [_b("steel", C["steel"], cx - 0.02, cx + 0.02, cy - 0.02, cy + 0.02, z + 0.12, h),
          _b("unit", C["unit"], cx - 0.12, cx + 0.12, cy - 0.12, cy + 0.12, z, z + 0.12)]
    bx += [_b("laminate", C["laminate"], 0.0, cx - 0.1, cy - 0.11, cy + 0.11, z + 0.03, z + 0.05),
           _b("laminate", C["laminate"], cx + 0.1, w, cy - 0.11, cy + 0.11, z + 0.03, z + 0.05),
           _b("laminate", C["laminate"], cx - 0.11, cx + 0.11, 0.0, cy - 0.1, z + 0.03, z + 0.05)]
    return bx


def _split_ac(w=0.9, d=0.22, h=2.3):
    # a wall split-AC unit, mounted high
    top = h
    return [_b("fridge", C["fridge"], 0.0, w, 0.0, d, top - 0.3, top),
            _b("steel", C["steel"], 0.04, w - 0.04, d - 0.02, d, top - 0.3, top - 0.27)]      # vent line


def _water_dispenser(w=0.34, d=0.34, h=1.0):
    bx = [_b("fridge", C["fridge"], 0.0, w, 0.0, d, 0.0, h - 0.18),
          _b("glass", C["glass"], 0.06, w - 0.06, 0.06, d - 0.06, h - 0.18, h)]               # the bottle
    bx.append(_b("steel", C["steel"], w / 2 - 0.05, w / 2 + 0.05, 0.0, 0.04, h * 0.55, h * 0.62))
    return bx


def _tv(w=1.2, d=0.3, h=1.1):
    # a free-standing TV on a small stand
    cx = w / 2
    sw = min(w, 1.15)
    bx = [_b("screen", C["screen"], cx - sw / 2, cx + sw / 2, d / 2 - 0.02, d / 2, 0.5, 0.5 + sw * 0.5625),
          _b("steel", C["steel"], cx - 0.04, cx + 0.04, d / 2 - 0.04, d / 2 + 0.04, 0.42, 0.5),
          _b("wood", C["wood"], cx - 0.25, cx + 0.25, 0.0, d, 0.4, 0.42)]
    return bx


def _framed_picture(w=0.9, d=0.04, h=0.65):
    z0 = 1.3
    return [_b("picture_frame", C["frame"], 0.0, w, 0.0, d, z0, z0 + h),
            _b("picture", C["canvas"], 0.05, w - 0.05, 0.0, d - 0.02, z0 + 0.05, z0 + h - 0.05)]


def _wall_clock(w=0.35, d=0.05, h=0.35):
    z0 = 1.7
    return [_b("wood", C["wood"], 0.0, w, 0.0, d, z0, z0 + h),
            _b("lamp", C["lamp"], 0.03, w - 0.03, 0.0, d - 0.02, z0 + 0.03, z0 + h - 0.03)]


def _rug(w=1.6, d=1.1, h=0.012):
    return [_b("rug", C["rug"], 0.0, w, 0.0, d, 0.0, h)]


def _floor_plant(w=0.5, d=0.5, h=1.2):
    cx, cy = w / 2, d / 2
    return [_b("plant_pot", C["pot"], cx - 0.17, cx + 0.17, cy - 0.17, cy + 0.17, 0.0, 0.36),
            _b("plant", C["plant"], 0.0, w, 0.0, d, 0.36, h)]


def _pot(w=0.3, d=0.3, h=0.34):
    cx, cy = w / 2, d / 2
    return [_b("plant_pot", C["pot"], cx - 0.14, cx + 0.14, cy - 0.14, cy + 0.14, 0.0, h - 0.06),
            _b("plant", C["plant"], 0.0, w, 0.0, d, h - 0.06, h + 0.22)]


def _potted_plant(w=0.45, d=0.45, h=0.9):
    cx, cy = w / 2, d / 2
    return [_b("plant_pot", C["pot"], cx - 0.16, cx + 0.16, cy - 0.16, cy + 0.16, 0.0, 0.3),
            _b("plant", C["plant"], 0.0, w, 0.0, d, 0.3, h)]


# ---------------------------------------------------------------- the item list
# Each item: id, name, category, tags, and a builder() -> local boxes (corner at the origin, z from 0).
_ITEMS = [
    ("sofa_3seat", "3-seat sofa", "seating", ["sofa", "couch", "settee", "living"], lambda: _from_furnish(furnish.sofa, 2.1)),
    ("sofa_2seat", "2-seat sofa", "seating", ["sofa", "loveseat", "couch", "living"], lambda: _from_furnish(furnish.sofa, 1.5)),
    ("armchair", "Armchair", "seating", ["chair", "armchair", "accent", "living"], lambda: _from_furnish(furnish.sofa, 0.95)),
    ("bench", "Bench", "seating", ["bench", "seat", "entry"], _bench),
    ("stool", "Stool", "seating", ["stool", "ottoman", "pouffe", "seat"], _stool),
    ("dining_chair", "Dining chair", "seating", ["chair", "dining", "seat"], _dining_chair),

    ("dining_table", "Dining table", "tables", ["dining", "table", "eating"], _dining_table),
    ("coffee_table", "Coffee table", "tables", ["coffee", "low", "table", "centre", "living"], lambda: _from_furnish(furnish.low_table, 1.1, 0.6)),
    ("side_table", "Side table", "tables", ["side", "end", "table", "lamp"], _side_table),
    ("console", "Console table", "tables", ["console", "hall", "table", "entry"], _console),
    ("study_desk", "Study desk", "tables", ["desk", "study", "work", "table", "office"], lambda: _from_furnish(furnish.desk)),

    ("double_bed", "Double bed", "beds", ["bed", "double", "queen", "king", "bedroom"], lambda: _from_furnish(furnish.bed, 1.8, True)),
    ("single_bed", "Single bed", "beds", ["bed", "single", "bedroom"], lambda: _from_furnish(furnish.bed, 0.9, False)),
    ("cot", "Cot", "beds", ["cot", "crib", "baby", "child", "nursery"], _cot),

    ("wardrobe", "Wardrobe", "storage", ["wardrobe", "almirah", "closet", "cupboard", "bedroom"], lambda: _from_furnish(furnish.wardrobe, 1.2)),
    ("chest_drawers", "Chest of drawers", "storage", ["drawers", "chest", "dresser", "storage"], _chest),
    ("bookshelf", "Bookshelf", "storage", ["bookshelf", "books", "shelf", "study"], lambda: _from_furnish(furnish.bookshelf)),
    ("tv_unit", "TV unit", "storage", ["tv", "unit", "media", "console", "living"], lambda: _from_furnish(furnish.tv_unit, 1.6)),
    ("shoe_rack", "Shoe rack", "storage", ["shoe", "rack", "entry", "footwear"], _shoe_rack),
    ("cabinet", "Cabinet", "storage", ["cabinet", "cupboard", "storage", "almirah"], _cabinet),

    ("base_counter", "Kitchen base counter", "kitchen", ["counter", "kitchen", "base", "platform", "granite"], lambda: _from_furnish(furnish.counter, 1.8)),
    ("wall_cabinet", "Kitchen wall cabinet", "kitchen", ["cabinet", "kitchen", "wall", "overhead"], _wall_cabinet),
    ("fridge", "Refrigerator", "kitchen", ["fridge", "refrigerator", "kitchen", "appliance"], _fridge_tall),
    ("washing_machine", "Washing machine", "kitchen", ["washing", "machine", "laundry", "utility", "appliance"], _washing_machine),

    ("basin", "Wash basin", "bath", ["basin", "sink", "wash", "bathroom"], lambda: _from_furnish(furnish.basin)),
    ("wc", "WC", "bath", ["wc", "toilet", "commode", "bathroom"], lambda: _from_furnish(furnish.wc)),
    ("shower_tray", "Shower", "bath", ["shower", "tray", "bathroom", "cubicle"], lambda: _from_furnish(furnish.shower)),
    ("bath_mirror", "Bathroom mirror", "bath", ["mirror", "bathroom", "wall"], lambda: _mirror(0.6, 0.03, 0.9)),

    ("pendant", "Pendant light", "lighting", ["pendant", "light", "hanging", "ceiling", "lamp"], _pendant),
    ("floor_lamp", "Floor lamp", "lighting", ["floor", "lamp", "light", "standing"], _floor_lamp),
    ("table_lamp", "Table lamp", "lighting", ["table", "lamp", "light", "desk", "bedside"], _table_lamp),
    ("ceiling_fan", "Ceiling fan", "lighting", ["fan", "ceiling", "cooling", "india"], _ceiling_fan),

    ("split_ac", "Wall split-AC", "appliances", ["ac", "air", "conditioner", "split", "cooling", "india"], _split_ac),
    ("water_dispenser", "Water dispenser", "appliances", ["water", "dispenser", "cooler", "india"], _water_dispenser),
    ("tv", "Television", "appliances", ["tv", "television", "screen", "media"], _tv),

    ("framed_picture", "Framed picture", "decor", ["picture", "frame", "art", "painting", "wall"], _framed_picture),
    ("wall_clock", "Wall clock", "decor", ["clock", "wall", "time"], _wall_clock),
    ("rug", "Rug", "decor", ["rug", "carpet", "mat", "floor"], _rug),
    ("floor_plant", "Floor plant", "decor", ["plant", "indoor", "greenery", "floor"], _floor_plant),
    ("pot", "Flower pot", "decor", ["pot", "flower", "plant", "small"], _pot),

    ("potted_plant", "Potted plant", "plants", ["plant", "potted", "greenery", "money plant"], _potted_plant),
]

CATEGORIES = ["seating", "tables", "beds", "storage", "kitchen", "bath", "lighting", "appliances", "decor", "plants"]
_BY_ID = {it[0]: it for it in _ITEMS}


def categories():
    return list(CATEGORIES)


def _local(item_id):
    """The raw boxes of an item, then recentred so the origin is the centre of the footprint, on the floor."""
    it = _BY_ID.get(item_id)
    if it is None:
        return []
    boxes = it[4]()
    if not boxes:
        return []
    xs = [b["min"][0] for b in boxes] + [b["max"][0] for b in boxes]
    ys = [b["min"][1] for b in boxes] + [b["max"][1] for b in boxes]
    zs = [b["min"][2] for b in boxes]
    cx, cy, z0 = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, min(zs)
    out = []
    for b in boxes:
        out.append({"kind": "context", "part": b["part"], "colour": b["colour"], "shape": "box",
                    "min": [_r(b["min"][0] - cx), _r(b["min"][1] - cy), _r(b["min"][2] - z0)],
                    "max": [_r(b["max"][0] - cx), _r(b["max"][1] - cy), _r(b["max"][2] - z0)]})
    return out


def _size(item_id):
    boxes = _local(item_id)
    if not boxes:
        return [0.0, 0.0, 0.0]
    xs = [c for b in boxes for c in (b["min"][0], b["max"][0])]
    ys = [c for b in boxes for c in (b["min"][1], b["max"][1])]
    zs = [c for b in boxes for c in (b["min"][2], b["max"][2])]
    return [_r(max(xs) - min(xs)), _r(max(ys) - min(ys)), _r(max(zs) - min(zs))]


def catalogue():
    """The item list, one dict per object, in display order (by category, then as listed)."""
    out = []
    order = {c: i for i, c in enumerate(CATEGORIES)}
    for it in sorted(_ITEMS, key=lambda x: (order.get(x[2], 99),)):
        iid, name, cat, tags = it[0], it[1], it[2], it[3]
        w, d, h = _size(iid)
        out.append({"id": iid, "name": name, "category": cat, "tags": list(tags),
                    "size": [w, d, h], "footprint": [w, d]})
    return out


def solids(item_id):
    """The object's solids in its own local frame (origin at the centre of the footprint, on the floor, facing +y)."""
    return _local(item_id)


# ---------------------------------------------------------------- placement
def _storey_floor_z(spec, name):
    for s in spec.get("storeys") or []:
        if isinstance(s, dict) and s.get("name") == name:
            return float(s.get("elevation", 0.0)) + FINISH_T
    return None


def _ok_entry(e):
    if not isinstance(e, dict):
        return None
    iid = e.get("id")
    storey = e.get("storey")
    pos = e.get("pos")
    yaw = e.get("yaw", 0.0)
    if iid not in _BY_ID or not isinstance(storey, str):
        return None
    if (not isinstance(pos, (list, tuple)) or len(pos) != 2
            or not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in pos)):
        return None
    if isinstance(yaw, bool) or not isinstance(yaw, (int, float)) or not math.isfinite(yaw):
        return None
    return iid, storey, [float(pos[0]), float(pos[1])], float(yaw)


def placed_solids(spec):
    """A flat list of solids for every object in spec["placed"]. Each solid keeps its LOCAL min/max and carries its
    placement (pos, yaw, base_z, storey, index), so a drawer applies it as one object transform. For the picture only.
    A bad id or a bad entry is skipped, never raises."""
    if not isinstance(spec, dict):
        return []
    out = []
    for i, e in enumerate(spec.get("placed") or []):
        ok = _ok_entry(e)
        if not ok:
            continue
        iid, storey, pos, yaw = ok
        base_z = _storey_floor_z(spec, storey)
        if base_z is None:
            continue
        for s in _local(iid):
            out.append({"kind": "context", "element": "placed:%d:%s" % (i, iid), "part": s["part"],
                        "colour": s["colour"], "shape": "box", "min": list(s["min"]), "max": list(s["max"]),
                        "pos": [_r(pos[0]), _r(pos[1])], "yaw": _r(yaw), "base_z": _r(base_z),
                        "storey": storey, "index": i, "id": iid})
    return out


# ---------------------------------------------------------------- a simple flat icon per category (optional for the UI)
_ICONS = {
    "seating": "<rect x='3' y='11' width='18' height='7' rx='1.5'/><rect x='4' y='8' width='16' height='5' rx='1.5'/><line x1='5' y1='18' x2='5' y2='21'/><line x1='19' y1='18' x2='19' y2='21'/>",
    "tables": "<rect x='3' y='8' width='18' height='3' rx='1'/><line x1='5' y1='11' x2='5' y2='20'/><line x1='19' y1='11' x2='19' y2='20'/>",
    "beds": "<rect x='3' y='12' width='18' height='6' rx='1'/><rect x='3' y='8' width='7' height='5' rx='1'/><line x1='3' y1='18' x2='3' y2='21'/><line x1='21' y1='18' x2='21' y2='21'/>",
    "storage": "<rect x='5' y='3' width='14' height='18' rx='1'/><line x1='12' y1='4' x2='12' y2='20'/><circle cx='10' cy='12' r='0.6'/><circle cx='14' cy='12' r='0.6'/>",
    "kitchen": "<rect x='4' y='9' width='16' height='11' rx='1'/><line x1='4' y1='13' x2='20' y2='13'/><circle cx='8' cy='6' r='2'/>",
    "bath": "<path d='M4 11 h16 v2 a5 5 0 0 1 -5 5 h-6 a5 5 0 0 1 -5 -5 z'/><line x1='8' y1='4' x2='8' y2='11'/>",
    "lighting": "<path d='M9 14 a5 5 0 1 1 6 0 l-1 3 h-4 z'/><line x1='10' y1='20' x2='14' y2='20'/>",
    "appliances": "<rect x='6' y='3' width='12' height='18' rx='1'/><line x1='6' y1='9' x2='18' y2='9'/><circle cx='9' cy='6' r='0.8'/>",
    "decor": "<rect x='4' y='4' width='16' height='16' rx='1'/><path d='M7 15 l4 -5 3 4 3 -3'/>",
    "plants": "<path d='M12 20 v-7'/><path d='M12 13 c-4 0 -6 -3 -6 -6 c4 0 6 3 6 6'/><path d='M12 13 c4 0 6 -3 6 -6 c-4 0 -6 3 -6 6'/><path d='M9 20 h6'/>",
}


def icon(item_id):
    """A tiny flat SVG line drawing for the item's category. The UI may use it or draw its own."""
    it = _BY_ID.get(item_id)
    body = _ICONS.get(it[2] if it else "", _ICONS["decor"])
    return ("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' width='24' height='24' fill='none' "
            "stroke='currentColor' stroke-width='1.3' stroke-linecap='round' stroke-linejoin='round'>%s</svg>" % body)
