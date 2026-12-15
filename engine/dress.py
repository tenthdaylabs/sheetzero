"""The look of the house in the pictures: procedural finishes on the house's own materials (plaster, paint, glass, wood,
concrete, tiles), rounded edges from the render (the Bevel shader node, no mesh is changed), a tiled floor over every
enclosed floor, and a metal handle on the outside doors. For the picture only, not part of the design.

outside() is called after the checks, the 3D model export and the .blend file, so the exported model and the saved
file keep their plain materials. It changes no vertex of a measured part: it only changes the node trees of their
materials (each keeps its picked colour as the base colour, so the colour rule of the day stills still holds) and adds
objects of kind "context". Runs inside Blender 5.2."""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector

from core import box, finish, hex_rgba, prism
from shared.geom import offset_polygon
from shared.quantities import slab_cells
from shared.rules import WALL_T

BEVEL = {"draft": 0, "standard": 1, "final": 1}     # the Bevel shader node costs time: not at draft


def _node(nt, kind, **inputs):
    n = nt.nodes.new(kind)
    for k, v in inputs.items():
        n.inputs[k].default_value = v
    return n


def coords(nt, kind="Object"):
    return nt.nodes.new("ShaderNodeTexCoord").outputs[kind]


def noise(nt, vec, scale, detail=4.0, rough=0.55, dist=0.0):
    n = _node(nt, "ShaderNodeTexNoise", Scale=scale, Detail=detail, Roughness=rough, Distortion=dist)
    nt.links.new(vec, n.inputs["Vector"])
    return n


def remap(nt, value, a0, a1, b0, b1, clamp=True):
    m = nt.nodes.new("ShaderNodeMapRange")
    m.clamp = clamp
    m.inputs["From Min"].default_value, m.inputs["From Max"].default_value = a0, a1
    m.inputs["To Min"].default_value, m.inputs["To Max"].default_value = b0, b1
    nt.links.new(value, m.inputs["Value"])
    return m.outputs["Result"]


def scale_colour(nt, colour, factor):
    """colour (RGBA list or socket) times factor (socket): a colour that keeps its hue and moves in lightness."""
    v = nt.nodes.new("ShaderNodeVectorMath")
    v.operation = "SCALE"
    if isinstance(colour, (list, tuple)):
        v.inputs[0].default_value = colour[:3]
    else:
        nt.links.new(colour, v.inputs[0])
    nt.links.new(factor, v.inputs["Scale"])
    return v.outputs[0]


def mul(nt, a, b):
    m = nt.nodes.new("ShaderNodeMath")
    m.operation = "MULTIPLY"
    for i, x in enumerate((a, b)):
        if isinstance(x, (int, float)):
            m.inputs[i].default_value = x
        else:
            nt.links.new(x, m.inputs[i])
    return m.outputs[0]


def add(nt, a, b):
    m = nt.nodes.new("ShaderNodeMath")
    m.operation = "ADD"
    for i, x in enumerate((a, b)):
        if isinstance(x, (int, float)):
            m.inputs[i].default_value = x
        else:
            nt.links.new(x, m.inputs[i])
    return m.outputs[0]


def normal(nt, height=None, strength=0.1, distance=0.002, bevel=0.0):
    """A normal from a height (bump) on top of rounded edges (bevel radius in metres), or None for neither."""
    nrm = None
    if bevel > 0:
        bv = _node(nt, "ShaderNodeBevel", Radius=bevel)
        bv.samples = 4
        nrm = bv.outputs["Normal"]
    if height is not None:
        bp = _node(nt, "ShaderNodeBump", Strength=strength, Distance=distance)
        nt.links.new(height, bp.inputs["Height"])
        if nrm is not None:
            nt.links.new(nrm, bp.inputs["Normal"])
        nrm = bp.outputs["Normal"]
    return nrm


def _bsdf(m):
    m.use_nodes = True
    nt = m.node_tree
    return nt, nt.nodes.get("Principled BSDF")


def _base(b):
    return list(b.inputs["Base Color"].default_value)


def _set(nt, b, colour=None, rough=None, nrm=None):
    if colour is not None:
        nt.links.new(colour, b.inputs["Base Color"])
    if rough is not None:
        if isinstance(rough, (int, float)):
            b.inputs["Roughness"].default_value = rough
        else:
            nt.links.new(rough, b.inputs["Roughness"])
    if nrm is not None:
        nt.links.new(nrm, b.inputs["Normal"])


# ---------------------------------------------------------------- finishes, each keeps the picked colour on average
def plaster(m, bevel=0.0, scale=1.0):
    """Sand-faced plaster: a fine grain you see in raking light, broad soft patches a few per cent lighter or darker,
    a faint darkening low down where rain splashes. Matt."""
    nt, b = _bsdf(m)
    c = _base(b)
    v = coords(nt)
    broad = noise(nt, v, 0.45 * scale, 3.0)
    mid = noise(nt, v, 4.0 * scale, 6.0, 0.6)
    lf = remap(nt, broad.outputs["Fac"], 0.3, 0.7, 0.965, 1.03)
    lf = mul(nt, lf, remap(nt, mid.outputs["Fac"], 0.35, 0.65, 0.985, 1.012))
    fine = noise(nt, v, 90.0 * scale, 8.0, 0.75)
    h = add(nt, mul(nt, fine.outputs["Fac"], 1.0), mul(nt, mid.outputs["Fac"], 0.6))
    _set(nt, b, scale_colour(nt, c, lf), 0.93, normal(nt, h, 0.12, 0.004, bevel))
    try:
        b.inputs["Specular IOR Level"].default_value = 0.35
    except KeyError:
        pass
    m["dressed"] = "plaster"


def paint(m, bevel=0.0, gloss=0.45):
    """Enamel or emulsion on concrete: smooth, a soft sheen, a faint roller texture."""
    nt, b = _bsdf(m)
    c = _base(b)
    v = coords(nt)
    broad = noise(nt, v, 0.8, 3.0)
    fine = noise(nt, v, 60.0, 5.0, 0.6)
    lf = remap(nt, broad.outputs["Fac"], 0.3, 0.7, 0.975, 1.02)
    rough = remap(nt, broad.outputs["Fac"], 0.3, 0.7, gloss - 0.06, gloss + 0.08)
    _set(nt, b, scale_colour(nt, c, lf), rough, normal(nt, fine.outputs["Fac"], 0.05, 0.002, bevel))
    m["dressed"] = "paint"


def stone(m, bevel=0.0):
    """The plinth: a rough dressed-stone face in the plinth colour, in courses 0.3 m high with thin dark joints."""
    nt, b = _bsdf(m)
    c = _base(b)
    v = coords(nt)
    br = _node(nt, "ShaderNodeTexBrick", Scale=1.0, **{"Mortar Size": 0.008, "Mortar Smooth": 0.3, "Bias": 0.0,
                                                       "Brick Width": 0.9, "Row Height": 0.3})
    br.offset, br.squash = 0.5, 1.0
    rot = nt.nodes.new("ShaderNodeMapping")           # courses run horizontally on any face
    rot.inputs["Rotation"].default_value = (1.5708, 0.0, 0.0)
    nt.links.new(v, rot.inputs["Vector"])
    nt.links.new(rot.outputs[0], br.inputs["Vector"])
    br.inputs["Color1"].default_value = (1, 1, 1, 1)
    br.inputs["Color2"].default_value = (0.9, 0.9, 0.9, 1)
    br.inputs["Mortar"].default_value = (0.55, 0.55, 0.55, 1)
    grain = noise(nt, v, 25.0, 8.0, 0.7)
    lf = mul(nt, _bw(nt, br.outputs["Color"]), remap(nt, grain.outputs["Fac"], 0.3, 0.7, 0.92, 1.08))
    h = add(nt, mul(nt, br.outputs["Fac"], -0.6), grain.outputs["Fac"])
    _set(nt, b, scale_colour(nt, c, lf), 0.78, normal(nt, h, 0.35, 0.006, bevel))
    m["dressed"] = "stone"


def _bw(nt, col):
    g = nt.nodes.new("ShaderNodeRGBToBW")
    nt.links.new(col, g.inputs[0])
    return g.outputs[0]


def wood(m, bevel=0.0, axis="Z"):
    """A painted or stained wooden door: grain along the leaf's height, slightly glossy."""
    nt, b = _bsdf(m)
    c = _base(b)
    v = coords(nt)
    sc = nt.nodes.new("ShaderNodeMapping")
    sc.inputs["Scale"].default_value = (1.0, 1.0, 0.06) if axis == "Z" else (0.06, 1.0, 1.0)
    nt.links.new(v, sc.inputs["Vector"])
    wv = _node(nt, "ShaderNodeTexWave", Scale=9.0, Distortion=7.0, Detail=3.0, **{"Detail Scale": 1.5})
    wv.wave_type, wv.bands_direction = "BANDS", "X"
    nt.links.new(sc.outputs[0], wv.inputs["Vector"])
    fine = noise(nt, sc.outputs[0], 40.0, 4.0)
    lf = mul(nt, remap(nt, wv.outputs["Fac"], 0.0, 1.0, 0.86, 1.12), remap(nt, fine.outputs["Fac"], 0.3, 0.7, 0.95, 1.05))
    rough = remap(nt, wv.outputs["Fac"], 0.0, 1.0, 0.32, 0.48)
    _set(nt, b, scale_colour(nt, c, lf), rough, normal(nt, wv.outputs["Fac"], 0.08, 0.002, bevel))
    m["dressed"] = "wood"


def concrete(m, bevel=0.0):
    """Cement finish: steps, stair, kerbs. Mottled, matt, a little pitted."""
    nt, b = _bsdf(m)
    c = _base(b)
    v = coords(nt)
    broad = noise(nt, v, 1.2, 4.0)
    fine = noise(nt, v, 70.0, 8.0, 0.7)
    pits = nt.nodes.new("ShaderNodeTexVoronoi")
    pits.inputs["Scale"].default_value = 140.0
    nt.links.new(v, pits.inputs["Vector"])
    lf = remap(nt, broad.outputs["Fac"], 0.25, 0.75, 0.9, 1.08)
    h = add(nt, fine.outputs["Fac"], remap(nt, pits.outputs["Distance"], 0.0, 0.12, -0.4, 0.0))
    _set(nt, b, scale_colour(nt, c, lf), remap(nt, broad.outputs["Fac"], 0.3, 0.7, 0.72, 0.9),
         normal(nt, h, 0.15, 0.003, bevel))
    m["dressed"] = "concrete"


def tiles(m, size=0.6, joint=None, gloss=0.25, bevel=0.0, vary=0.05, rect=None):
    """Square tiles of size metres with joints, each tile a shade apart, a soft polish, joints matt and sunk."""
    nt, b = _bsdf(m)
    c = _base(b)
    v = coords(nt)
    w, h = rect or (size, size)
    br = _node(nt, "ShaderNodeTexBrick", Scale=1.0, **{"Mortar Size": 0.004 if size >= 0.5 else 0.003,
                                                       "Mortar Smooth": 0.15, "Bias": 0.0, "Brick Width": w,
                                                       "Row Height": h})
    br.offset, br.squash = 0.0, 1.0
    nt.links.new(v, br.inputs["Vector"])
    br.inputs["Color1"].default_value = (1, 1, 1, 1)
    br.inputs["Color2"].default_value = (1 - vary, 1 - vary, 1 - vary, 1)
    br.inputs["Mortar"].default_value = (1, 1, 1, 1)
    vein = noise(nt, v, 2.5, 7.0, 0.6, 0.4)
    lf = mul(nt, _bw(nt, br.outputs["Color"]), remap(nt, vein.outputs["Fac"], 0.3, 0.7, 0.96, 1.04))
    jc = hex_rgba(joint) if joint else [x * 0.78 for x in c[:3]] + [1]
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    nt.links.new(br.outputs["Fac"], mix.inputs["Factor"])
    nt.links.new(scale_colour(nt, c, lf), mix.inputs[6])
    mix.inputs[7].default_value = jc
    rough = remap(nt, br.outputs["Fac"], 0.0, 1.0, gloss, 0.85)
    _set(nt, b, mix.outputs[2], rough, normal(nt, mul(nt, br.outputs["Fac"], -1.0), 0.25, 0.002, bevel))
    m["dressed"] = "tiles"


def metal(m, rough=0.3):
    nt, b = _bsdf(m)
    b.inputs["Metallic"].default_value = 1.0
    v = coords(nt)
    br = noise(nt, v, 300.0, 2.0)
    _set(nt, b, None, remap(nt, br.outputs["Fac"], 0.3, 0.7, rough - 0.08, rough + 0.08))
    m["dressed"] = "metal"


def glass(m):
    """Window glass for the outside views, when the rooms are not drawn: a pane that mirrors the sky above the horizon
    (more at a slant) over a dim room behind it, a little lighter towards the top. Reflections that look down (at the
    ground, or at nothing in a view with the setting hidden) give way to the dark room, so a pane reads as dark glass
    with a soft gradient, never as a light board. The material keeps its name; only its node tree is new."""
    tint = list(m.diffuse_color)
    nt = m.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_MATERIAL":
            nt.nodes.remove(n)
    out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Window"], sep.inputs[0])
    room = nt.nodes.new("ShaderNodeValToRGB")
    els = room.color_ramp.elements
    els[0].position, els[0].color = 0.0, [0.010, 0.011, 0.012, 1]
    els[1].position, els[1].color = 1.0, [0.045, 0.047, 0.05, 1]
    nz = noise(nt, tc.outputs["Object"], 1.5, 3.0)
    nt.links.new(nz.outputs["Fac"], room.inputs["Fac"])
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(room.outputs["Color"], em.inputs["Color"])
    gl = nt.nodes.new("ShaderNodeBsdfGlossy")
    gl.inputs["Roughness"].default_value = 0.02
    gl.inputs["Color"].default_value = [0.5 + 0.4 * c for c in tint[:3]] + [1]
    fr = nt.nodes.new("ShaderNodeLayerWeight")
    fr.inputs["Blend"].default_value = 0.3
    f = remap(nt, fr.outputs["Fresnel"], 0.0, 1.0, 0.3, 0.95)
    rz = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Reflection"], rz.inputs[0])
    f = mul(nt, f, remap(nt, rz.outputs["Z"], -0.05, 0.3, 0.12, 1.0))
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(f, mix.inputs[0])
    nt.links.new(em.outputs[0], mix.inputs[1])
    nt.links.new(gl.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    m["dressed"] = "glass"


# ---------------------------------------------------------------- the house
SLOTS = {"window": ("frame", "glass", "paint", "paint"), "door": ("frame", "wood", "paint", "concrete")}
ROLE_BY_KIND = {"wall": "plaster", "parapet": "plaster", "slab": "paint", "band": "paint", "coping": "paint",
                "stair": "concrete", "roof": "roof"}


def outside(spec, quality="draft"):
    """Dress the house's materials and add the floor finishes and door handles. Returns the objects added."""
    bev = BEVEL.get(quality, 0)
    done = set()

    def up(m, role):
        if m is None or m.name in done or m.get("dressed"):
            return
        done.add(m.name)
        if role == "plaster":
            plaster(m, 0.015 * bev)
        elif role == "paint":
            paint(m, 0.012 * bev)
        elif role == "frame":
            paint(m, 0.004 * bev, 0.32)
        elif role == "wood":
            wood(m, 0.003 * bev)
        elif role == "concrete":
            concrete(m, 0.012 * bev)
        elif role == "glass":
            glass(m)
        elif role == "roof":
            tiles(m, 0.3, None, 0.5, 0.0, 0.08, rect=(0.3, 0.22))
        elif role == "paving":
            tiles(m, 0.6, None, 0.6, 0.0, 0.06)

    for ob in list(bpy.context.scene.objects):
        if ob.type != "MESH":
            continue
        k = ob.get("kind")
        mats = ob.data.materials
        if k == "plinth" and mats:
            m = mats[0].copy()             # the plinth shares its colour with the slab edges, not its finish
            m.name = "plinth_stone"
            mats[0] = m
            stone(m, 0.01 * bev)
            done.add(m.name)
        elif k in SLOTS:
            for i, role in enumerate(SLOTS[k]):
                if i < len(mats):
                    up(mats[i], role)
        elif k in ROLE_BY_KIND:
            for m in mats:
                up(m, ROLE_BY_KIND[k])
        elif ob.name == "apron":
            for m in mats:
                up(m, "paving")
    made = floors(spec) + handles(spec)
    return made


def floors(spec):
    """A tiled floor over the whole of each storey's floor, just above the plinth or slab top and under the rooms'
    own floor finishes (shared/furnish.py), so no enclosed floor shows the bare plinth or slab from above."""
    fp = spec["footprint"]
    sts = sorted(spec["storeys"], key=lambda s: s["elevation"])
    m = bpy.data.materials.get("floor_cover")
    if m is None:
        m = bpy.data.materials.new("floor_cover")
        m.use_nodes = True
        m.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = hex_rgba("#CFCBC2")
        tiles(m, 0.6, "#ADA9A0", 0.3)
    made = []
    for i, st in enumerate(sts):
        z = st["elevation"]
        bm = bmesh.new()
        inner = offset_polygon(fp, -WALL_T["ext"] / 2 + 0.002)
        if i == 0:
            prism(bm, inner, z, z + 0.004)
        else:
            cells = slab_cells(spec, sts[i - 1]["name"])
            if cells:
                xs, ys, filled = cells
                for a in range(len(xs) - 1):
                    for c in range(len(ys) - 1):
                        if filled[a][c]:
                            box(bm, (xs[a], ys[c], z), (xs[a + 1], ys[c + 1], z + 0.004))
            else:
                prism(bm, inner, z, z + 0.004)
        if bm.verts:
            ob = finish(bm, "floor_cover_" + st["name"], [m], "context", storey=st["name"], dressed=True)
            made.append(ob)
        else:
            bm.free()
    return made


def handles(spec):
    """A steel pull handle on both faces of each outside door, at the free edge (the leaf's own hinge side is not
    drawn, so the handle goes at the end away from the nearer corner of the wall)."""
    m = bpy.data.materials.get("door_handle")
    if m is None:
        m = bpy.data.materials.new("door_handle")
        m.use_nodes = True
        m.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = hex_rgba("#B9BDBF")
        metal(m, 0.25)
    walls = {w["id"]: w for w in spec.get("walls", [])}
    sto = {s["name"]: s for s in spec["storeys"]}
    bm = bmesh.new()
    for o in spec.get("openings", []):
        if (o.get("fill") or {}).get("type") != "door":
            continue
        w = walls.get(o.get("wall"))
        if not w or w.get("type") != "ext":
            continue
        a, b = Vector(w["start"]), Vector(w["end"])
        L = (b - a).length
        if L < 1e-6:
            continue
        u = (b - a) / L
        z0 = sto[w["storey"]]["elevation"]
        M = Matrix.Translation((a.x, a.y, z0)) @ Matrix.Rotation(math.atan2(u.y, u.x), 4, "Z")
        off, wd = o["offset"], o["width"]
        x = off + wd - 0.14 if off > L - off - wd else off + 0.1
        start = len(bm.verts)
        for sg in (-1, 1):
            box(bm, (x, sg * 0.02, 0.95), (x + 0.025, sg * 0.07, 1.0))
            box(bm, (x, sg * 0.055, 0.85), (x + 0.025, sg * 0.075, 1.3))
        bm.verts.ensure_lookup_table()
        for vv in bm.verts[start:]:
            vv.co = M @ vv.co
    if not bm.verts:
        bm.free()
        return []
    return [finish(bm, "door_handles", [m], "context", dressed=True)]
