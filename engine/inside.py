"""Inside the house, for the pictures only, not part of the design: floor tiles, ceilings, an inside wall colour, door
and window trims, open door leaves with panels, the furniture from shared/furnish.py, clear glass and one soft ceiling
light per room. Runs inside Blender 5.2.

add() is called after the checks, the 3D model export, the .blend file and the day stills, so nothing here is ever
measured, counted or exported. It adds objects of kind "context" (flag "inside") and, on the house's own objects, only
changes what does not change a volume: the material of the wall faces that face a room, the window glass for a clear
one, and the closed door leaves, which give way to open ones (doors are not in the volume checks; the door count is
the number of door objects, which stays the same)."""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector

from core import box, finish, hex_rgba
from shared import furnish as plan
from shared import look
from shared.geom import point_in_poly
from shared.rules import wall_t

INSIDE_WALL = "#ECE9E2"           # the inside wall colour: a warm off-white
LIGHT = (1.0, 0.84, 0.68)         # ceiling lights: warm white
LIGHT_W_PER_M2 = 10.0             # ceiling light power per square metre of floor (Blender watts)
TRIM = 0.07                       # door and window trim width
TRIM_T = 0.015                    # trim thickness, proud of the wall face

SOFT = {"sofa": 0.035, "sofa_back": 0.035, "sofa_arm": 0.03, "cushion": 0.03, "mattress": 0.04, "blanket": 0.02,
        "pillow": 0.04, "car_body": 0.16, "car_cabin": 0.1, "car_roof": 0.06, "car_bumper": 0.03, "wc": 0.08,
        "wc_seat": 0.05, "cistern": 0.03, "basin": 0.05, "chair": 0.01, "fridge": 0.03}


# ---------------------------------------------------------------- materials
def _principled(key, colour, rough=0.6, metal=0.0, emit=0.0):
    m = bpy.data.materials.get(key)
    if m:
        return m
    m = bpy.data.materials.new(key)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = hex_rgba(colour)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = hex_rgba(colour)
        b.inputs["Emission Strength"].default_value = emit
    m.diffuse_color = hex_rgba(colour)
    return m


def clear_glass(key="inside_clear_glass", tint="#D6E4EA", gloss=0.1):
    """Glass you can see through, from both sides: mostly transparent with a faint reflection; shadow rays pass, so the
    sun comes into the rooms."""
    m = bpy.data.materials.get(key)
    if m:
        return m
    m = bpy.data.materials.new(key)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_MATERIAL":
            nt.nodes.remove(n)
    out = nt.nodes.get("Material Output")
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    tr.inputs["Color"].default_value = hex_rgba(tint)
    gl = nt.nodes.new("ShaderNodeBsdfGlossy")
    gl.inputs["Roughness"].default_value = 0.04
    fr = nt.nodes.new("ShaderNodeLayerWeight")
    fr.inputs["Blend"].default_value = 0.2
    fac = nt.nodes.new("ShaderNodeMapRange")
    fac.inputs["To Min"].default_value, fac.inputs["To Max"].default_value = gloss * 0.5, gloss * 3
    nt.links.new(fr.outputs["Fresnel"], fac.inputs["Value"])
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(fac.outputs["Result"], mix.inputs[0])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(gl.outputs[0], mix.inputs[2])
    lp = nt.nodes.new("ShaderNodeLightPath")
    tr2 = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix2 = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Shadow Ray"], mix2.inputs[0])
    nt.links.new(mix.outputs[0], mix2.inputs[1])
    nt.links.new(tr2.outputs[0], mix2.inputs[2])
    nt.links.new(mix2.outputs[0], out.inputs["Surface"])
    m.diffuse_color = hex_rgba(tint)
    return m


def tile_material(tile, colour, joint):
    key = "inside_tile_%s_%s_%s" % (int(round(tile * 1000)), colour.lstrip("#"), joint.lstrip("#"))
    m = bpy.data.materials.get(key)
    if m:
        return m
    m = bpy.data.materials.new(key)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    br = nt.nodes.new("ShaderNodeTexBrick")
    nt.links.new(tc.outputs["Object"], br.inputs["Vector"])
    c = hex_rgba(colour)
    br.inputs["Color1"].default_value = c
    br.inputs["Color2"].default_value = [x * 0.94 for x in c[:3]] + [1]
    br.inputs["Mortar"].default_value = hex_rgba(joint)
    br.inputs["Scale"].default_value = 1.0
    br.inputs["Mortar Size"].default_value = 0.004 if tile >= 0.5 else 0.003
    br.inputs["Mortar Smooth"].default_value = 0.2
    br.inputs["Bias"].default_value = 0.0
    br.inputs["Brick Width"].default_value = tile
    br.inputs["Row Height"].default_value = tile
    br.offset = 0.0
    br.squash = 1.0
    # a faint stone vein so a large tile is not flat
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 3.0
    nz.inputs["Detail"].default_value = 6.0
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 0.12
    nt.links.new(br.outputs["Color"], mix.inputs[6])
    nt.links.new(nz.outputs["Color"], mix.inputs[7])
    nt.links.new(mix.outputs[2], b.inputs["Base Color"])
    rough = nt.nodes.new("ShaderNodeMapRange")       # joints matt, tiles a little polished
    rough.inputs["To Min"].default_value, rough.inputs["To Max"].default_value = 0.9, 0.14
    nt.links.new(br.outputs["Fac"], rough.inputs["Value"])
    rough.inputs["From Min"].default_value, rough.inputs["From Max"].default_value = 1.0, 0.0
    nt.links.new(rough.outputs["Result"], b.inputs["Roughness"])
    m.diffuse_color = c
    return m


FABRIC = ("sofa", "sofa_back", "sofa_arm", "cushion", "mattress", "blanket", "pillow", "curtain", "chair", "chair_back")
WOOD = ("bed_frame", "headboard", "side_table", "table_top", "table_shelf", "table_leg", "dining_top", "desk", "desk_side",
        "bookshelf", "tv_unit", "pooja_cabinet", "pooja_back", "pooja_shelf", "picture_frame", "chair_leg", "wardrobe_line")


def part_material(part, colour):
    import dress
    key = "inside_%s_%s" % (part, colour.lstrip("#"))
    if part in ("shower_screen",):
        return clear_glass("inside_shower_glass", colour, 0.25)
    if bpy.data.materials.get(key):
        return bpy.data.materials[key]
    if part in ("steel", "sink", "tap", "rim", "fridge_handle", "shower_head", "curtain_rod"):
        m = _principled(key, colour, 0.25, 1.0)
        dress.metal(m, 0.22)
        return m
    if part == "mirror":
        return _principled(key, "#E4E8EA", 0.0, 1.0)
    if part in ("tv", "hob", "car_cabin"):
        return _principled(key, colour, 0.08)
    if part in ("car_body", "car_roof"):
        m = _principled(key, colour, 0.25, 0.6)
        m.node_tree.nodes.get("Principled BSDF").inputs["Coat Weight"].default_value = 0.8
        return m
    if part in ("lamp", "car_lamp"):
        return _principled(key, colour, 0.4)
    if part in ("wc", "wc_seat", "cistern", "basin", "basin_pedestal", "shower_tray"):
        m = _principled(key, colour, 0.06)
        m.node_tree.nodes.get("Principled BSDF").inputs["Coat Weight"].default_value = 0.5
        return m
    if part in ("counter_top",):
        return _granite(key, colour)
    if part in FABRIC:
        m = _principled(key, colour, 0.9)
        _fabric(m, 0.004 if part not in ("curtain",) else 0.006, part == "curtain")
        return m
    if part in ("rug",):
        m = _principled(key, colour, 0.95)
        _rug(m)
        return m
    if part in WOOD:
        m = _principled(key, colour, 0.45)
        dress.wood(m, 0.0, "X")
        return m
    if part in ("wardrobe", "counter_cabinet", "wall_cabinet", "fridge", "laminate"):
        m = _principled(key, colour, 0.3)
        dress.paint(m, 0.0, 0.25)
        return m
    if part in ("wall_tile",):
        m = _principled(key, colour, 0.1)
        dress.tiles(m, 0.3, None, 0.08, 0.0, 0.03, rect=(0.3, 0.45))
        return m
    if part in ("splash",):
        m = _principled(key, colour, 0.1)
        dress.tiles(m, 0.1, "#F0F0EC", 0.06, 0.0, 0.05, rect=(0.2, 0.075))
        return m
    if part == "picture":
        return _painting(key, colour)
    if part in ("pendant", "pendant_cord"):
        return _principled(key, colour, 0.35, 0.8)
    if part in ("plant_pot",):
        m = _principled(key, colour, 0.5)
        dress.concrete(m)
        return m
    return _principled(key, colour, 0.6)


def _fabric(m, size, sheer=False):
    """Woven cloth: a fine cross weave you see up close, soft, a little sheen at a slant."""
    import dress
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    c = list(b.inputs["Base Color"].default_value)
    v = dress.coords(nt)
    wa = nt.nodes.new("ShaderNodeTexWave")
    wa.inputs["Scale"].default_value = 1.0 / size
    wa.wave_type, wa.bands_direction = "BANDS", "X"
    wb = nt.nodes.new("ShaderNodeTexWave")
    wb.inputs["Scale"].default_value = 1.0 / size
    wb.wave_type, wb.bands_direction = "BANDS", "Y"
    for w in (wa, wb):
        nt.links.new(v, w.inputs["Vector"])
    h = dress.add(nt, wa.outputs["Fac"], wb.outputs["Fac"])
    mot = dress.noise(nt, v, 3.0, 4.0)
    dress._set(nt, b, dress.scale_colour(nt, c, dress.remap(nt, mot.outputs["Fac"], 0.3, 0.7, 0.92, 1.06)), 0.92,
               dress.normal(nt, h, 0.18, 0.001))
    try:
        b.inputs["Sheen Weight"].default_value = 0.6
        b.inputs["Sheen Roughness"].default_value = 0.4
    except KeyError:
        pass
    if sheer:
        b.inputs["Transmission Weight"].default_value = 0.0
        try:
            b.inputs["Subsurface Weight"].default_value = 0.15
        except KeyError:
            pass


def _rug(m):
    """A flat-woven rug: a border band and a quiet pattern of stripes, in two shades of its colour."""
    import dress
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    c = list(b.inputs["Base Color"].default_value)
    v = dress.coords(nt)
    wv = nt.nodes.new("ShaderNodeTexWave")
    wv.inputs["Scale"].default_value = 6.0
    wv.inputs["Distortion"].default_value = 0.4
    wv.wave_type, wv.bands_direction = "BANDS", "X"
    nt.links.new(v, wv.inputs["Vector"])
    pile = dress.noise(nt, v, 300.0, 2.0)
    f = dress.mul(nt, dress.remap(nt, wv.outputs["Fac"], 0.3, 0.7, 0.7, 1.15), dress.remap(nt, pile.outputs["Fac"], 0.3, 0.7, 0.9, 1.1))
    dress._set(nt, b, dress.scale_colour(nt, c, f), 1.0, dress.normal(nt, pile.outputs["Fac"], 0.4, 0.002))


def _granite(key, colour):
    import dress
    m = _principled(key, colour, 0.12)
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    c = list(b.inputs["Base Color"].default_value)
    v = dress.coords(nt)
    vo = nt.nodes.new("ShaderNodeTexVoronoi")
    vo.inputs["Scale"].default_value = 180.0
    nt.links.new(v, vo.inputs["Vector"])
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(vo.outputs["Color"], sep.inputs[0])
    dress._set(nt, b, dress.scale_colour(nt, c, dress.remap(nt, sep.outputs[0], 0.0, 1.0, 0.6, 1.6)), 0.12)
    return m


def _painting(key, colour):
    """A picture: soft abstract fields of colour, the canvas colour and the house's trim colour, with a faint canvas
    weave. Each picture differs, by where it hangs."""
    import dress
    m = _principled(key, colour, 0.7)
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    v = dress.coords(nt)
    w = dress.noise(nt, v, 1.6, 3.0, 0.5, 2.5)
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    els = ramp.color_ramp.elements
    els[0].position, els[0].color = 0.35, hex_rgba("#2F4B5C")
    els[1].position, els[1].color = 0.68, hex_rgba("#E4E0D6")
    mid = els.new(0.5)
    mid.color = hex_rgba(colour)
    nt.links.new(w.outputs["Fac"], ramp.inputs["Fac"])
    dress._set(nt, b, ramp.outputs["Color"], 0.75)
    m["accent_painting"] = True
    return m


# ---------------------------------------------------------------- geometry helpers
def _bevel(ob, width, segments=3):
    if width <= 0:
        return
    md = ob.modifiers.new("soft", "BEVEL")
    md.width = width
    md.segments = segments
    md.limit_method = "ANGLE"
    md.use_clamp_overlap = True
    md.harden_normals = False
    for p in ob.data.polygons:
        p.use_smooth = segments > 1


def _cylinder(bm, s):
    """A wheel: a cylinder filling the box, its axis along the box's thinnest horizontal side."""
    lo, hi = Vector(s["min"]), Vector(s["max"])
    d = hi - lo
    c = (lo + hi) / 2
    if d.x <= d.y:
        rot, depth, r = Matrix.Rotation(math.pi / 2, 4, "Y"), d.x, min(d.y, d.z) / 2
    else:
        rot, depth, r = Matrix.Rotation(math.pi / 2, 4, "X"), d.y, min(d.x, d.z) / 2
    bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=r, radius2=r, depth=depth,
                          matrix=Matrix.Translation(c) @ rot)


def _obj(name, solids_, mat, storey, bevel=0.0, **props):
    bm = bmesh.new()
    for s in solids_:
        if s.get("part") in ("tyre", "rim"):
            _cylinder(bm, s)
        else:
            box(bm, s["min"], s["max"])
    ob = finish(bm, name, [mat], "context", inside=True, storey=storey or "", **props)
    if bevel:
        _bevel(ob, bevel, 3 if bevel >= 0.02 else 1)
    return ob


# ---------------------------------------------------------------- the car, drawn as a car
# A small hatchback in side view, x from the back (0) to the nose (3.85), z up: the body to the waist line, the glass
# house above it, the roof on top. Extruded across the car, rounded with a bevel. The live view draws the boxes.
CAR_BODY = [(0.0, 0.26), (0.0, 0.92), (0.08, 1.0), (2.9, 1.0), (3.66, 0.9), (3.85, 0.72), (3.85, 0.26)]
CAR_GLASS = [(0.1, 0.98), (0.38, 1.42), (2.12, 1.46), (2.9, 0.98)]
CAR_ROOF = [(0.4, 1.4), (0.46, 1.5), (2.08, 1.52), (2.16, 1.44)]
CAR_LEN, CAR_W = 3.85, 1.72
AXLES = (0.68, 3.15)
WHEEL_R, WHEEL_W = 0.31, 0.2


def _profile(bm, prof, y0, y1, M):
    a = [bm.verts.new(M @ Vector((x, y0, z))) for x, z in prof]
    b = [bm.verts.new(M @ Vector((x, y1, z))) for x, z in prof]
    n = len(prof)
    bm.faces.new(a)
    bm.faces.new(list(reversed(b)))
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((a[i], a[j], b[j], b[i]))


def car(r, piece, floor_z, mats):
    """mats: body, glass, tyre, rim, lamp. The nose points at the wall the car stands against."""
    x0, y0, x1, y1 = piece["rect"]
    cx0, cy0, cx1, cy1 = r["clear"]
    along_x = (x1 - x0) > (y1 - y0)
    if along_x:
        nose_plus = (cx1 - x1) < (x0 - cx0)
        ang = 0.0 if nose_plus else math.pi
        origin = Vector((x0 if nose_plus else x1, (y0 + y1) / 2, floor_z))
    else:
        nose_plus = (cy1 - y1) < (y0 - cy0)
        ang = math.pi / 2 if nose_plus else -math.pi / 2
        origin = Vector(((x0 + x1) / 2, y0 if nose_plus else y1, floor_z))
    M = Matrix.Translation(origin) @ Matrix.Rotation(ang, 4, "Z")
    made = []
    bm = bmesh.new()
    _profile(bm, CAR_BODY, -CAR_W / 2 + 0.02, CAR_W / 2 - 0.02, M)
    _profile(bm, CAR_ROOF, -0.68, 0.68, M)
    ob = finish(bm, "inside_car_body", [mats[0]], "context", inside=True, storey=r["storey"])
    _bevel(ob, 0.07, 3)
    made.append(ob)
    bm = bmesh.new()
    _profile(bm, CAR_GLASS, -0.7, 0.7, M)
    ob = finish(bm, "inside_car_glass", [mats[1]], "context", inside=True, storey=r["storey"])
    _bevel(ob, 0.04, 2)
    made.append(ob)
    bm, bh = bmesh.new(), bmesh.new()
    for ax in AXLES:
        for side in (-1, 1):
            c = M @ Vector((ax, side * (CAR_W / 2 - WHEEL_W / 2), WHEEL_R))
            rot = M.to_3x3().to_4x4() @ Matrix.Rotation(math.pi / 2, 4, "X")
            bmesh.ops.create_cone(bm, cap_ends=True, segments=28, radius1=WHEEL_R, radius2=WHEEL_R, depth=WHEEL_W,
                                  matrix=Matrix.Translation(c) @ rot)
            ch = M @ Vector((ax, side * (CAR_W / 2 + 0.004), WHEEL_R))
            bmesh.ops.create_cone(bh, cap_ends=True, segments=20, radius1=0.19, radius2=0.19, depth=0.02,
                                  matrix=Matrix.Translation(ch) @ rot)
    made.append(finish(bm, "inside_car_tyres", [mats[2]], "context", inside=True, storey=r["storey"]))
    made.append(finish(bh, "inside_car_hubs", [mats[3]], "context", inside=True, storey=r["storey"]))
    bm = bmesh.new()
    for side in (-1, 1):                              # head lamps on the nose, tail lamps on the back
        for x, w in ((CAR_LEN - 0.02, 0.04), (-0.015, 0.03)):
            lo = M @ Vector((x, side * 0.55 - 0.16, 0.74))
            hi = M @ Vector((x + w, side * 0.55 + 0.16, 0.86))
            box(bm, [min(lo[i], hi[i]) for i in range(3)], [max(lo[i], hi[i]) for i in range(3)])
    made.append(finish(bm, "inside_car_lamps", [mats[4]], "context", inside=True, storey=r["storey"]))
    return made


# ---------------------------------------------------------------- the house's own objects, picture side only
def _paint_inside(spec, paint):
    """The wall faces that face a room get the inside wall colour: both faces of an inside wall, the inner face of an
    outside wall. Only a material index changes; no vertex moves."""
    fp = spec["footprint"]
    n = 0
    for ob in bpy.context.scene.objects:
        if ob.get("kind") != "wall" or ob.type != "MESH":
            continue
        me = ob.data
        me.materials.append(paint)
        mi = len(me.materials) - 1
        ext = ob.get("wall_type") == "ext"
        mw = ob.matrix_world
        along = (mw.to_3x3() @ Vector((1, 0, 0))).normalized()
        rot = mw.to_3x3()
        for p in me.polygons:
            nn = (rot @ p.normal).normalized()
            if abs(nn.z) > 0.1:
                continue
            if ext:
                if abs(nn.dot(along)) > 0.1:
                    continue
                c = mw @ p.center
                q = c + nn * 0.2
                if not point_in_poly(q.x, q.y, fp):
                    continue
            p.material_index = mi
            n += 1
    return n


def _clear_windows(glass):
    """The window panes get the clear glass. Returns what it changed so it can be put back."""
    changed = []
    for ob in bpy.context.scene.objects:
        if ob.get("kind") == "window" and ob.type == "MESH" and len(ob.data.materials) > 1:
            changed.append((ob, ob.data.materials[1]))
            ob.data.materials[1] = glass
    return changed


def _drop_closed_leaves():
    """Take the closed leaf (material slot 1) out of every door object; the open leaves are drawn instead."""
    n = 0
    for ob in bpy.context.scene.objects:
        if ob.get("kind") != "door" or ob.type != "MESH":
            continue
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        faces = [f for f in bm.faces if f.material_index == 1]
        if faces:
            bmesh.ops.delete(bm, geom=faces, context="FACES")
            bm.to_mesh(ob.data)
            n += 1
        bm.free()
    return n


def _leaves(spec, rooms, mats):
    out = []
    for lf in plan.door_leaves(spec, rooms):
        lo, hi = Vector(lf["min"]), Vector(lf["max"])
        bm = bmesh.new()
        box(bm, lo, hi, 0)
        thin_x = (hi.x - lo.x) < (hi.y - lo.y)
        L = (hi.y - lo.y) if thin_x else (hi.x - lo.x)
        H = hi.z - lo.z
        for z0, z1 in ((0.12, 0.45), (0.55, 0.92)):          # two raised panels on each face
            for side in (0, 1):
                if thin_x:
                    x0, x1 = (lo.x - 0.006, lo.x) if side == 0 else (hi.x, hi.x + 0.006)
                    box(bm, (x0, lo.y + 0.1, lo.z + H * z0), (x1, hi.y - 0.1, lo.z + H * z1), 1)
                else:
                    y0, y1 = (lo.y - 0.006, lo.y) if side == 0 else (hi.y, hi.y + 0.006)
                    box(bm, (lo.x + 0.1, y0, lo.z + H * z0), (hi.x - 0.1, y1, lo.z + H * z1), 1)
        # handle at the free edge
        hz = lo.z + 1.0
        hx, hy = lf["hinge"]
        if thin_x:
            fy = lo.y + 0.08 if abs(hi.y - hy) < abs(lo.y - hy) else hi.y - 0.08
            box(bm, (lo.x - 0.05, fy - 0.01, hz), (hi.x + 0.05, fy + 0.01, hz + 0.12), 2)
        else:
            fx = lo.x + 0.08 if abs(hi.x - hx) < abs(lo.x - hx) else hi.x - 0.08
            box(bm, (fx - 0.01, lo.y - 0.05, hz), (fx + 0.01, hi.y + 0.05, hz + 0.12), 2)
        out.append(finish(bm, "inside_leaf_" + lf["id"], mats, "context", inside=True, storey=lf["storey"]))
        _ = L
    return out


def _trims(spec, mat_trim, mat_ledge):
    """Trims round doors on the room side(s) and round windows on the inside, and an inside ledge under each window;
    a stone threshold in each doorway. One object of each per storey."""
    st = [s["name"] for s in spec["storeys"]]
    out = []
    for name in st:
        out += _trims_storey(spec, name, mat_trim, mat_ledge)
    return out


def _trims_storey(spec, storey, mat_trim, mat_ledge):
    st = {s["name"]: s for s in spec["storeys"]}
    fp = spec["footprint"]
    walls = {w["id"]: w for w in spec.get("walls", []) if w.get("storey") == storey}
    bm_t, bm_l, bm_h = bmesh.new(), bmesh.new(), bmesh.new()
    for o in spec.get("openings", []):
        w = walls.get(o.get("wall"))
        if not w:
            continue
        fill = (o.get("fill") or {}).get("type", "window")
        if fill == "arch" and o.get("sill", 0) > 0.3:
            continue
        a, b = Vector(w["start"]), Vector(w["end"])
        L = (b - a).length
        if L < 1e-6:
            continue
        u = (b - a) / L
        n = Vector((-u.y, u.x))
        t = wall_t(w)
        mid = (a + b) / 2 + n * 0.3
        out = -1.0 if point_in_poly(mid.x, mid.y, fp) else 1.0
        ext = w.get("type") == "ext"
        z0 = st[w["storey"]]["elevation"] + plan.FINISH_T
        M = Matrix.Translation((a.x, a.y, z0)) @ Matrix.Rotation(math.atan2(u.y, u.x), 4, "Z")
        sides = [-out] if ext else [1.0, -1.0]
        off, wd = o["offset"], o["width"]
        if fill in ("door", "arch") and o.get("sill", 0) < 0.3:     # a stone threshold across the wall in the opening
            start = len(bm_h.verts)
            box(bm_h, (off, -t / 2 - (0.0 if ext else 0.0), -plan.FINISH_T), (off + wd, t / 2, 0.004))
            bm_h.verts.ensure_lookup_table()
            for v in bm_h.verts[start:]:
                v.co = M @ v.co
        s, h = o.get("sill", 0), o["height"]
        lo_a, hi_a = max(0.12, off - TRIM), min(L - 0.12, off + wd + TRIM)
        if fill == "car" or (fill == "arch" and wd >= 2.0):
            continue
        for sg in sides:
            y0, y1 = sorted((sg * t / 2, sg * (t / 2 + TRIM_T)))
            # no two trim boxes share any volume: coincident faces render as dark specks in Cycles
            if fill in ("door", "arch"):
                parts = [(lo_a, off, 0.0, h), (off + wd, hi_a, 0.0, h), (lo_a, hi_a, h, h + TRIM)]
            else:
                parts = [(lo_a, off, s + 0.005, s + h), (off + wd, hi_a, s + 0.005, s + h),
                         (lo_a, hi_a, s + h, s + h + TRIM), (lo_a, hi_a, s - 0.1, s - 0.03)]
            for a0, a1, za, zb in parts:
                if a1 - a0 < 0.01:
                    continue
                start = len(bm_t.verts)
                box(bm_t, (a0, y0, za), (a1, y1, zb))
                bm_t.verts.ensure_lookup_table()
                for v in bm_t.verts[start:]:
                    v.co = M @ v.co
            if fill in ("window", "vent"):            # the ledge, from the frame to just proud of the wall face
                ya, yb = sorted((sg * 0.04, sg * (t / 2 + 0.035)))
                start = len(bm_l.verts)
                box(bm_l, (off - 0.03, ya, s - 0.03), (off + wd + 0.03, yb, s + 0.005))
                bm_l.verts.ensure_lookup_table()
                for v in bm_l.verts[start:]:
                    v.co = M @ v.co
    out = []
    if bm_t.verts:
        out.append(finish(bm_t, "inside_trims_" + storey, [mat_trim], "context", inside=True, storey=storey))
    else:
        bm_t.free()
    if bm_l.verts:
        out.append(finish(bm_l, "inside_ledges_" + storey, [mat_ledge], "context", inside=True, storey=storey))
    else:
        bm_l.free()
    if bm_h.verts:
        out.append(finish(bm_h, "inside_thresholds_" + storey, [mat_ledge], "context", inside=True, storey=storey))
    else:
        bm_h.free()
    return out


def _skirting(rooms, mat):
    """A skirting 80 mm high round each room's floor, stopping at the doors. One object per storey."""
    out = []
    for storey in sorted({r["storey"] for r in rooms}):
        out += _skirting_storey([r for r in rooms if r["storey"] == storey], storey, mat)
    return out


def _skirting_storey(rooms, storey, mat):
    bm = bmesh.new()
    for r in rooms:
        if not r["clear"]:
            continue
        x0, y0, x1, y1 = r["clear"]
        z0 = r["floor_z"] + plan.FINISH_T
        z1 = z0 + 0.08
        k = 0.012
        for e in ("S", "N", "W", "E"):
            lo, hi = (x0, x1) if e in ("S", "N") else (y0, y1)
            gaps = sorted(((d["centre"][0] if e in ("S", "N") else d["centre"][1]) - d["width"] / 2,
                           (d["centre"][0] if e in ("S", "N") else d["centre"][1]) + d["width"] / 2)
                          for d in r["doors"] if d["edge"] == e)
            runs, a = [], lo
            for g0, g1 in gaps:
                if g0 - a > 0.05:
                    runs.append((a, g0))
                a = max(a, g1)
            if hi - a > 0.05:
                runs.append((a, hi))
            for a0, a1 in runs:
                if e == "S":
                    box(bm, (a0, y0, z0), (a1, y0 + k, z1))
                elif e == "N":
                    box(bm, (a0, y1 - k, z0), (a1, y1, z1))
                elif e == "W":
                    box(bm, (x0, a0, z0), (x0 + k, a1, z1))
                else:
                    box(bm, (x1 - k, a0, z0), (x1, a1, z1))
    if not bm.verts:
        bm.free()
        return []
    return [finish(bm, "inside_skirting_" + storey, [mat], "context", inside=True, storey=storey)]


# ---------------------------------------------------------------- lights
def _lights(rooms, fixture_mat):
    """One soft ceiling light per room: an area light just under the ceiling, the size of a third of the room, and a
    round glowing fixture where it hangs. Returns [(light object, room)]."""
    made = []
    for r in rooms:
        if not r["clear"]:
            continue
        ceil = [s for s in r["solids"] if s["part"] == "ceiling"]
        if not ceil:
            continue
        big = max(ceil, key=lambda s: (s["max"][0] - s["min"][0]) * (s["max"][1] - s["min"][1]))
        cx, cy = (big["min"][0] + big["max"][0]) / 2, (big["min"][1] + big["max"][1]) / 2
        w, d = big["max"][0] - big["min"][0], big["max"][1] - big["min"][1]
        z = big["min"][2] - 0.04
        ld = bpy.data.lights.new("inside_light_%s_%s" % (r["storey"], r["name"]), "AREA")
        ld.shape = "RECTANGLE"
        ld.size, ld.size_y = max(0.4, w * 0.4), max(0.4, d * 0.4)
        ld.energy = min(600.0, max(60.0, LIGHT_W_PER_M2 * w * d))
        ld.color = LIGHT
        lo = bpy.data.objects.new(ld.name, ld)
        bpy.context.scene.collection.objects.link(lo)
        lo.location = (cx, cy, z)            # an area light shines down its -Z, which is down here
        lo["inside"] = True
        lo["storey"] = r["storey"]
        lo["base_energy"] = ld.energy
        try:
            lo.visible_camera = False
        except AttributeError:
            pass
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=32, radius1=0.2, radius2=0.2, depth=0.04,
                              matrix=Matrix.Translation((cx, cy, big["min"][2] - 0.02)))
        fx = finish(bm, "inside_fixture_%s_%s" % (r["storey"], r["name"]), [fixture_mat], "context", inside=True,
                    storey=r["storey"], ceiling=True)
        made.append((lo, r, fx))
    return made


def _stair_lights(spec, fixture_mat):
    """A ceiling light over each stair, under the slab of the storey it climbs to, so the stair is not a dark well."""
    made = []
    sts = sorted(spec["storeys"], key=lambda s: s["elevation"])
    for s in spec.get("stairs") or []:
        names = [x["name"] for x in sts]
        if s.get("storey") not in names:
            continue
        i = names.index(s["storey"])
        top = sts[i + 1] if i + 1 < len(sts) else sts[i]
        (x, y), (w, d) = s["origin"], s["size"]
        z = top["elevation"] + top["height"] - top.get("slab_thickness", 0.15) - 0.04
        ld = bpy.data.lights.new("inside_light_stair_%s" % s["storey"], "AREA")
        ld.shape = "RECTANGLE"
        ld.size, ld.size_y = max(0.4, w * 0.4), max(0.4, d * 0.4)
        ld.energy = min(600.0, max(60.0, LIGHT_W_PER_M2 * w * d))
        ld.color = LIGHT
        lo = bpy.data.objects.new(ld.name, ld)
        bpy.context.scene.collection.objects.link(lo)
        lo.location = (x + w / 2, y + d / 2, z)
        lo["inside"] = True
        lo["storey"] = top["name"]
        lo["base_energy"] = ld.energy
        try:
            lo.visible_camera = False
        except AttributeError:
            pass
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=32, radius1=0.2, radius2=0.2, depth=0.04,
                              matrix=Matrix.Translation((x + w / 2, y + d / 2, z + 0.02)))
        fx = finish(bm, "inside_fixture_stair_%s" % s["storey"], [fixture_mat], "context", inside=True,
                    storey=top["name"], ceiling=True)
        made.append((lo, None, fx))
    return made


def fixture_material(strength=4.0):
    m = bpy.data.materials.get("inside_fixture")
    if m:
        return m
    m = bpy.data.materials.new("inside_fixture")
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (0.95, 0.95, 0.93, 1)
    b.inputs["Emission Color"].default_value = (1.0, 0.86, 0.72, 1)
    b.inputs["Emission Strength"].default_value = strength
    return m


DUSK_LIGHT = (1.0, 0.7, 0.42)     # warmer at dusk, so the rooms glow against the blue


def set_lights(state, factor, colour=LIGHT):
    """Ceiling lights at factor times their base power, and the fixtures' glow with them."""
    for lo, _, _ in state["lights"]:
        lo.data.energy = lo["base_energy"] * factor
        lo.data.color = colour
    m = bpy.data.materials.get("inside_fixture")
    if m:
        m.node_tree.nodes.get("Principled BSDF").inputs["Emission Strength"].default_value = 4.0 * max(factor, 0.05)


# ---------------------------------------------------------------- floors, accent walls, plants, lamps
def wood_floor():
    """Bedroom floor: oak-look planks, 0.18 m wide, joints staggered, each plank its own shade, a satin finish."""
    import dress
    m = bpy.data.materials.get("inside_wood_floor")
    if m:
        return m
    m = _principled("inside_wood_floor", "#A58E74", 0.35)
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    c = list(b.inputs["Base Color"].default_value)
    v = dress.coords(nt)
    br = nt.nodes.new("ShaderNodeTexBrick")
    br.offset, br.squash = 0.37, 1.0
    for k, val in (("Scale", 1.0), ("Mortar Size", 0.0015), ("Mortar Smooth", 0.0), ("Bias", 0.0),
                   ("Brick Width", 1.2), ("Row Height", 0.18)):
        br.inputs[k].default_value = val
    br.inputs["Color1"].default_value = (1, 1, 1, 1)
    br.inputs["Color2"].default_value = (0.82, 0.82, 0.82, 1)
    br.inputs["Mortar"].default_value = (0.5, 0.5, 0.5, 1)
    nt.links.new(v, br.inputs["Vector"])
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.08, 1.0, 1.0)
    nt.links.new(v, mp.inputs["Vector"])
    gr = nt.nodes.new("ShaderNodeTexWave")
    gr.inputs["Scale"].default_value = 30.0
    gr.inputs["Distortion"].default_value = 6.0
    gr.wave_type, gr.bands_direction = "BANDS", "Y"
    nt.links.new(mp.outputs[0], gr.inputs["Vector"])
    f = dress.mul(nt, dress._bw(nt, br.outputs["Color"]), dress.remap(nt, gr.outputs["Fac"], 0.0, 1.0, 0.85, 1.12))
    dress._set(nt, b, dress.scale_colour(nt, c, f), dress.remap(nt, gr.outputs["Fac"], 0.0, 1.0, 0.25, 0.4),
               dress.normal(nt, dress.mul(nt, br.outputs["Fac"], -1.0), 0.3, 0.001))
    return m


def accent_walls(spec, rooms, paint):
    """One wall in each living room, bedroom and dining room takes a soft shade of the house's trim colour: the wall
    behind the sofa, the bed head or the dining table, else the longest wall with no door. The inside paint chooses
    the colour by where a point is, so no face of a measured wall is split or moved."""
    import dress
    acc = look.colour(spec, "accent")
    a = hex_rgba(acc)
    soft = [0.5 * 0.8 + 0.5 * a[i] for i in range(3)] + [1]        # half a warm white, half the trim colour
    boxes = []
    for r in rooms:
        if not r["clear"] or r["type"] not in ("living", "bedroom", "dining", "study"):
            continue
        host = next((p for p in r["pieces"] if p["name"] in ("sofa", "bed", "dining")), None)
        e = None
        if host:
            x0, y0, x1, y1 = r["clear"]
            hx0, hy0, hx1, hy1 = host["rect"]
            gaps = {"S": hy0 - y0, "N": y1 - hy1, "W": hx0 - x0, "E": x1 - hx1}
            e = min(gaps, key=gaps.get)
        if e is None:
            e = min(("S", "E", "N", "W"), key=lambda k: (sum(1 for d in r["doors"] if d["edge"] == k), "SENW".index(k)))
        x0, y0, x1, y1 = r["clear"]
        t = 0.06
        z0, z1 = r["floor_z"], r["ceiling_z"]
        bx = {"S": (x0, y0 - t, x1, y0 + t), "N": (x0, y1 - t, x1, y1 + t), "W": (x0 - t, y0, x0 + t, y1),
              "E": (x1 - t, y0, x1 + t, y1)}[e]
        boxes.append((bx, z0, z1))
    if not boxes:
        return
    nt = paint.node_tree
    b = nt.nodes.get("Principled BSDF")
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Position"], sep.inputs[0])
    total = None
    for (bx0, by0, bx1, by1), z0, z1 in boxes:
        inside = None
        for comp, lo, hi in (("X", bx0, bx1), ("Y", by0, by1), ("Z", z0, z1)):
            for val, op in ((lo, "GREATER_THAN"), (hi, "LESS_THAN")):
                mth = nt.nodes.new("ShaderNodeMath")
                mth.operation = op
                nt.links.new(sep.outputs[comp], mth.inputs[0])
                mth.inputs[1].default_value = val
                inside = mth.outputs[0] if inside is None else dress.mul(nt, inside, mth.outputs[0])
        total = inside if total is None else dress.add(nt, total, inside)
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    cl = nt.nodes.new("ShaderNodeClamp")
    nt.links.new(total, cl.inputs["Value"])
    nt.links.new(cl.outputs[0], mix.inputs["Factor"])
    mix.inputs[6].default_value = b.inputs["Base Color"].default_value
    mix.inputs[7].default_value = soft
    nt.links.new(mix.outputs[2], b.inputs["Base Color"])
    v = dress.coords(nt)
    fine = dress.noise(nt, v, 60.0, 6.0, 0.6)
    nt.links.new(dress.normal(nt, fine.outputs["Fac"], 0.04, 0.002), b.inputs["Normal"])


def _plants(ss, storey):
    """A pot plant: the box says where; the foliage is leaves round a core, as for the shrubs outside."""
    import random
    import setting
    rng = random.Random(11)
    bm = bmesh.new()
    for s in ss:
        lo, hi = Vector(s["min"]), Vector(s["max"])
        c = (lo + hi) / 2
        r = min(hi.x - lo.x, hi.y - lo.y) / 2
        setting._clumps(bm, (c.x, c.y, c.z + 0.05), r * 0.95, 700, rng, (0.05, 0.09), squash=(hi.z - lo.z) / (2 * r) * 0.9,
                        seed=c.x)
    ob = finish(bm, "inside_plants_" + storey, [setting.material("shrub", "#4F7140")], "context", inside=True,
                storey=storey)
    for p in ob.data.polygons:
        p.use_smooth = True
    return [ob]


def _lamps(rooms):
    """Small warm lights in the bedside lamps and under the dining pendant. Off by day; on at dusk."""
    made = []
    for r in rooms:
        for s in r["solids"]:
            if s["part"] not in ("lamp", "pendant"):
                continue
            lo, hi = Vector(s["min"]), Vector(s["max"])
            c = (lo + hi) / 2
            ld = bpy.data.lights.new("inside_lamp", "POINT")
            ld.energy = 0.0
            ld.color = DUSK_LIGHT
            ld.shadow_soft_size = 0.06
            ob = bpy.data.objects.new("inside_lamp", ld)
            bpy.context.scene.collection.objects.link(ob)
            ob.location = (c.x, c.y, lo.z - 0.04 if s["part"] == "pendant" else c.z + 0.02)
            ob["inside"] = True
            ob["storey"] = r["storey"]
            ob["base_energy"] = 18.0 if s["part"] == "pendant" else 8.0
            made.append(ob)
    return made


def set_lamps(state, factor):
    for ob in state.get("lamps", []):
        ob.data.energy = ob["base_energy"] * factor


# ---------------------------------------------------------------- all of it
def _placed(spec):
    """Draw the catalogue objects the user dragged into the rooms (shared/catalogue.py), for the picture only, not part
    of the design. Each object's boxes are built in its own local frame, then the object is placed and turned by its
    own matrix (so a free yaw works, unlike a world axis-aligned box). Same materials as the furniture."""
    from shared import catalogue
    try:
        ss = catalogue.placed_solids(spec)
    except Exception:  # noqa: BLE001  the picture must never stop the build
        return []
    made = []
    groups = {}                 # (index, storey, part, colour) -> {boxes, pos, yaw, base_z}
    plants = {}                 # storey -> world-space plant boxes (foliage is radial, so a rotated centre is enough)
    for s in ss:
        part, storey = s["part"], s.get("storey") or ""
        if part == "plant":
            cx, cy = (s["min"][0] + s["max"][0]) / 2, (s["min"][1] + s["max"][1]) / 2
            a = math.radians(s["yaw"])
            wx = s["pos"][0] + cx * math.cos(a) - cy * math.sin(a)
            wy = s["pos"][1] + cx * math.sin(a) + cy * math.cos(a)
            hx, hy = (s["max"][0] - s["min"][0]) / 2, (s["max"][1] - s["min"][1]) / 2
            plants.setdefault(storey, []).append(
                {"part": "plant", "colour": s["colour"], "min": [wx - hx, wy - hy, s["base_z"] + s["min"][2]],
                 "max": [wx + hx, wy + hy, s["base_z"] + s["max"][2]]})
            continue
        key = (s["index"], storey, part, s["colour"])
        groups.setdefault(key, {"boxes": [], "pos": s["pos"], "yaw": s["yaw"], "base_z": s["base_z"]})["boxes"].append(s)
    for (index, storey, part, colour), g in sorted(groups.items()):
        bm = bmesh.new()
        for s in g["boxes"]:
            if part in ("tyre", "rim"):
                _cylinder(bm, s)
            else:
                box(bm, s["min"], s["max"])
        M = Matrix.Translation((g["pos"][0], g["pos"][1], g["base_z"])) @ Matrix.Rotation(math.radians(g["yaw"]), 4, "Z")
        ob = finish(bm, "placed_%d_%s_%s" % (index, part, colour.lstrip("#")), [part_material(part, colour)],
                    "context", matrix=M, inside=True, storey=storey)
        bevel = SOFT.get(part, 0.004)
        if bevel:
            _bevel(ob, bevel, 3 if bevel >= 0.02 else 1)
        made.append(ob)
    for storey, ss2 in sorted(plants.items()):
        made += _plants(ss2, storey)
    return made


def add(spec, glass_clear=True):
    """Add the inside for the pictures. Returns a state dict: rooms (shared/furnish.py), objects made, lights,
    and what was changed on the house's own objects."""
    rooms = plan.furnish(spec)
    made = []
    groups = {}
    cars = []
    for r in rooms:
        for p in r["pieces"]:
            if p["name"] == "car":
                cars.append((r, p))
        skip = {id(x) for p in r["pieces"] if p["name"] == "car" for x in p["solids"]}
        for s in r["solids"]:
            if s["part"] == "floor_finish" or id(s) in skip:
                continue
            key = (s["storey"], s["part"], s["colour"])
            groups.setdefault(key, []).append(s)
    for r in rooms:                                     # floor finish, one object per room
        fl = [s for s in r["solids"] if s["part"] == "floor_finish"]
        if fl:
            m = wood_floor() if r["type"] == "bedroom" else tile_material(fl[0]["tile"], fl[0]["colour"], fl[0]["joint"])
            made.append(_obj("inside_floor_%s_%s" % (r["storey"], r["name"]), fl, m, r["storey"], floor=True))
    for (storey, part, colour), ss in sorted(groups.items()):
        if part == "plant":
            made += _plants(ss, storey)
            continue
        m = _principled("inside_ceiling", plan.CEILING, 0.9) if part == "ceiling" else part_material(part, colour)
        made.append(_obj("inside_%s_%s_%s" % (storey, part, colour.lstrip("#")), ss, m, storey, SOFT.get(part, 0.004),
                         ceiling=(part == "ceiling")))
    for r, p in cars:
        made += car(r, p, r["floor_z"] + plan.FINISH_T,
                    [part_material("car_body", plan.C["car"]), part_material("car_cabin", plan.C["car_glass"]),
                     _principled("inside_tyre", plan.C["tyre"], 0.85), part_material("rim", plan.C["rim"]),
                     part_material("lamp", plan.C["lamp"])])
    paint = _principled("inside_paint", INSIDE_WALL, 0.85)
    accent_walls(spec, rooms, paint)
    painted = _paint_inside(spec, paint)
    dropped = _drop_closed_leaves()
    door_c = look.colour(spec, "door")
    frame_c = look.colour(spec, "door_frame") if look.colour(spec, "door_frame") else "#F3F3EF"
    leaf_mats = [_principled("inside_leaf_%s" % door_c.lstrip("#"), door_c, 0.45),
                 _principled("inside_panel_%s" % door_c.lstrip("#"), _shade(door_c, 1.12), 0.4),
                 _principled("inside_handle", "#A7ADB1", 0.3, 0.85)]
    made += _leaves(spec, rooms, leaf_mats)
    made += _trims(spec, _principled("inside_trim_%s" % frame_c.lstrip("#"), frame_c, 0.5),
                   _principled("inside_ledge", "#B9B7B1", 0.4))
    made += _skirting(rooms, _principled("inside_skirting", "#9A958C", 0.5))
    made += _placed(spec)                               # catalogue objects, for the picture only, not part of the design
    lights = _lights(rooms, fixture_material()) + _stair_lights(spec, fixture_material())
    lamps = _lamps(rooms)
    made += [fx for _, _, fx in lights]
    glass = _clear_windows(clear_glass()) if glass_clear else []
    return {"rooms": rooms, "objects": made, "lights": lights, "lamps": lamps, "painted_faces": painted, "doors_opened": dropped,
            "glass": glass, "note": plan.NOTE}


def _shade(h, f):
    h = h.lstrip("#")
    c = [min(255, int(int(h[i:i + 2], 16) * f)) for i in (0, 2, 4)]
    return "#%02X%02X%02X" % tuple(c)
