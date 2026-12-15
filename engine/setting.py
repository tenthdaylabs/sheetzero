"""The setting round a house in the Blender stills: paving, drive, compound wall, road and the ground beyond.
For the picture only, not part of the design. The geometry comes from shared/setting.py (the live view draws the same
solids). It is built after the checks, the 3D model export and the .blend file, so it is never measured, counted or
exported, and every object carries kind "context" or "ground". Runs inside Blender 5.2."""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector, noise

from core import box, finish, hex_rgba
from shared import setting as plan

# Ground beyond the plot fades into the sky's horizon colour between these distances (metres from the plot), so the
# far ground meets the sky with no line and no dark band.
FADE = (35.0, 260.0)


def _nodes(m):
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    return nt, b


def _coords(nt):
    tc = nt.nodes.new("ShaderNodeTexCoord")
    return tc.outputs["Object"]


def _vary(nt, b, colour, scale, amount, vec=None):
    """Base colour with a gentle noise in lightness, so a large flat area does not look printed."""
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = scale
    if vec is not None:
        nt.links.new(vec, nz.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    c = hex_rgba(colour)
    ramp.color_ramp.elements[0].color = [x * (1 - amount) for x in c[:3]] + [1]
    ramp.color_ramp.elements[1].color = [min(1.0, x * (1 + amount)) for x in c[:3]] + [1]
    ramp.color_ramp.elements[0].position = 0.3
    ramp.color_ramp.elements[1].position = 0.7
    nt.links.new(nz.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    return ramp


def material(part, colour):
    key = "setting_%s_%s" % (part, colour.lstrip("#"))
    m = bpy.data.materials.get(key)
    if m:
        return m
    import dress
    m = bpy.data.materials.new(key)
    m.diffuse_color = hex_rgba(colour)
    nt, b = _nodes(m)
    b.inputs["Base Color"].default_value = hex_rgba(colour)
    b.inputs["Roughness"].default_value = 0.9
    if part == "paving":
        dress.tiles(m, 0.4, None, 0.7, 0.0, 0.07)            # cement tiles, 400 mm
    elif part in ("drive", "path"):
        dress.tiles(m, 1.5, None, 0.85, 0.0, 0.04, rect=(1.5, 1.2))   # cast concrete in bays with cut joints
        _grain(m, 0.1)
    elif part == "footpath":
        dress.tiles(m, 0.6, None, 0.85, 0.0, 0.08)          # pavement slabs
    elif part == "road":
        _asphalt(m)
    elif part == "kerb":
        dress.tiles(m, 1.0, None, 0.85, 0.0, 0.06, rect=(1.0, 0.5))
    elif part in ("compound_wall",):
        dress.plaster(m)
    elif part in ("compound_coping", "compound_pier"):
        dress.paint(m, 0.0, 0.55)
    elif part in ("railing", "gate"):
        b.inputs["Roughness"].default_value = 0.4
        b.inputs["Metallic"].default_value = 0.5
    elif part == "pot":
        dress.concrete(m)
    elif part == "trunk":
        _bark(m)
    elif part in ("tree", "shrub"):
        _leaves(m, colour, part)
    elif part == "far_tree":
        _far(m)
    return m


def _far(m):
    """Far trees: a dark green with some lighter lumps, veiled by the haze with distance, as the far field is."""
    import core
    import dress
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    c = list(b.inputs["Base Color"].default_value)
    v = dress.coords(nt)
    n = dress.noise(nt, v, 0.3, 3.0)
    dress._set(nt, b, dress.scale_colour(nt, c, dress.remap(nt, n.outputs["Fac"], 0.3, 0.7, 0.75, 1.25)), 0.9)
    cd = nt.nodes.new("ShaderNodeCameraData")
    hz = dress.remap(nt, cd.outputs["View Distance"], 40.0, 320.0, 0.04, 0.45)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    neg = nt.nodes.new("ShaderNodeVectorMath")
    neg.operation = "SCALE"
    neg.inputs["Scale"].default_value = -1.0
    nt.links.new(geo.outputs["Incoming"], neg.inputs[0])
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(core.sky_view_colour(nt, neg.outputs[0], -35.0, 38.0), em.inputs["Color"])
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(hz, mix.inputs[0])
    nt.links.new(b.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], nt.nodes.get("Material Output").inputs["Surface"])


def _grain(m, amount):
    """Darker specks and stains over a finish already made."""
    import dress
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    src = b.inputs["Base Color"].links[0].from_socket
    v = dress.coords(nt)
    st = dress.noise(nt, v, 0.7, 5.0, 0.6)
    f = dress.remap(nt, st.outputs["Fac"], 0.45, 0.75, 1.0, 1.0 - amount)
    nt.links.new(dress.scale_colour(nt, src, f), b.inputs["Base Color"])


def _asphalt(m):
    """Road: fine stone aggregate in black bitumen, worn paler where the wheels run, a few dark patches."""
    import dress
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    c = list(b.inputs["Base Color"].default_value)
    v = dress.coords(nt)
    agg = nt.nodes.new("ShaderNodeTexVoronoi")
    agg.inputs["Scale"].default_value = 160.0
    agg.inputs["Randomness"].default_value = 1.0
    nt.links.new(v, agg.inputs["Vector"])
    broad = dress.noise(nt, v, 0.25, 4.0)
    patch = dress.noise(nt, v, 0.9, 3.0, 0.5)
    stone = dress.remap(nt, agg.outputs["Distance"], 0.0, 0.5, 1.25, 0.8)
    f = dress.mul(nt, stone, dress.remap(nt, broad.outputs["Fac"], 0.3, 0.7, 0.88, 1.12))
    f = dress.mul(nt, f, dress.remap(nt, patch.outputs["Fac"], 0.6, 0.7, 1.0, 0.82))
    rough = dress.remap(nt, agg.outputs["Distance"], 0.0, 0.5, 0.62, 0.95)
    dress._set(nt, b, dress.scale_colour(nt, c, f), rough,
               dress.normal(nt, agg.outputs["Distance"], 0.35, 0.003))


def _bark(m):
    import dress
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    c = list(b.inputs["Base Color"].default_value)
    v = dress.coords(nt)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (6.0, 6.0, 0.8)
    nt.links.new(v, mp.inputs["Vector"])
    n = dress.noise(nt, mp.outputs[0], 4.0, 8.0, 0.7, 1.0)
    dress._set(nt, b, dress.scale_colour(nt, c, dress.remap(nt, n.outputs["Fac"], 0.3, 0.7, 0.7, 1.2)), 0.95,
               dress.normal(nt, n.outputs["Fac"], 0.6, 0.01))
    _fade_near_camera(nt, nt.nodes.get("Material Output"), b.outputs[0])


def _leaves(m, colour, part):
    """Foliage: each clump its own shade (the "clump" attribute, 0 to 1) from a deep green to a lighter, warmer one,
    a leafy bump, and a little light through the leaves."""
    import dress
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    c = hex_rgba(colour)
    at = nt.nodes.new("ShaderNodeAttribute")
    at.attribute_name = "clump"
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    els = ramp.color_ramp.elements
    els[0].position, els[0].color = 0.0, [c[0] * 0.62, c[1] * 0.7, c[2] * 0.62, 1]
    els[1].position, els[1].color = 1.0, [min(1, c[0] * 1.35), min(1, c[1] * 1.22), c[2] * 0.8, 1]
    mid = els.new(0.55)
    mid.color = c
    nt.links.new(at.outputs["Fac"], ramp.inputs["Fac"])
    v = dress.coords(nt)
    vo = nt.nodes.new("ShaderNodeTexVoronoi")
    vo.inputs["Scale"].default_value = 9.0 if part == "tree" else 16.0
    nt.links.new(v, vo.inputs["Vector"])
    fine = dress.noise(nt, v, 22.0, 4.0)
    shade = dress.mul(nt, dress.remap(nt, vo.outputs["Distance"], 0.0, 0.6, 1.15, 0.7),
                      dress.remap(nt, fine.outputs["Fac"], 0.3, 0.7, 0.85, 1.12))
    col = dress.scale_colour(nt, ramp.outputs["Color"], shade)
    dress._set(nt, b, col, 0.62, dress.normal(nt, vo.outputs["Distance"], 0.6, 0.05))
    try:
        b.inputs["Specular IOR Level"].default_value = 0.4
        b.inputs["Subsurface Weight"].default_value = 0.0
    except KeyError:
        pass
    tr = nt.nodes.new("ShaderNodeBsdfTranslucent")
    nt.links.new(col, tr.inputs["Color"])
    mix = nt.nodes.new("ShaderNodeMixShader")
    mix.inputs[0].default_value = 0.18
    out = nt.nodes.get("Material Output")
    nt.links.new(b.outputs[0], mix.inputs[1])
    nt.links.new(tr.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    _fade_near_camera(nt, out, mix.outputs[0])


def _fade_near_camera(nt, out, shader):
    """Plants closer to the camera than the node "fade" says (metres, start and end) fade out for camera rays, so a
    tree the turntable camera passes does not fill the frame; they still cast their shadow. Off unless a pass sets it."""
    cd = nt.nodes.new("ShaderNodeCameraData")
    fade = nt.nodes.new("ShaderNodeMapRange")
    fade.name = "fade"
    fade.inputs["From Min"].default_value, fade.inputs["From Max"].default_value = -2.0, -1.0
    fade.inputs["To Min"].default_value, fade.inputs["To Max"].default_value = 1.0, 0.0
    nt.links.new(cd.outputs["View Distance"], fade.inputs["Value"])
    lp = nt.nodes.new("ShaderNodeLightPath")
    m = nt.nodes.new("ShaderNodeMath")
    m.operation = "MULTIPLY"
    nt.links.new(fade.outputs["Result"], m.inputs[0])
    nt.links.new(lp.outputs["Is Camera Ray"], m.inputs[1])
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(m.outputs[0], mix.inputs[0])
    nt.links.new(shader, mix.inputs[1])
    nt.links.new(tr.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])


def set_plant_fade(near, far):
    """Plants nearer the camera than near metres are not seen, beyond far fully seen; near < 0 turns it off."""
    for m in bpy.data.materials:
        if m.name.startswith(("setting_tree", "setting_shrub", "setting_trunk")) and m.node_tree:
            n = m.node_tree.nodes.get("fade")
            if n:
                n.inputs["From Min"].default_value = near if near >= 0 else -2.0
                n.inputs["From Max"].default_value = far if near >= 0 else -1.0


def field_material(horizon):
    """The ground beyond the plot: grass in patches of different greens and dry ground, fading far away into the sky
    the camera sees just above the horizon in that direction, so the ground meets the sky with no line."""
    import core
    import dress
    m = bpy.data.materials.new("setting_field")
    m.diffuse_color = hex_rgba(plan.COLOURS["field"])
    nt, b = _nodes(m)
    b.inputs["Base Color"].default_value = hex_rgba(plan.COLOURS["field"])
    b.inputs["Roughness"].default_value = 1.0
    vec = _coords(nt)
    c = hex_rgba(plan.COLOURS["field"])
    big = dress.noise(nt, vec, 0.08, 4.0, 0.6)
    mid = dress.noise(nt, vec, 0.6, 5.0, 0.6, 0.3)
    small = dress.noise(nt, vec, 7.0, 6.0, 0.7)
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    els = ramp.color_ramp.elements
    els[0].position, els[0].color = 0.32, [c[0] * 0.72, c[1] * 0.85, c[2] * 0.66, 1]      # lush
    els[1].position, els[1].color = 0.72, [min(1, c[0] * 1.45), c[1] * 1.12, c[2] * 1.05, 1]   # dry
    mid_el = els.new(0.5)
    mid_el.color = c
    mixf = dress.add(nt, dress.mul(nt, big.outputs["Fac"], 0.55), dress.mul(nt, mid.outputs["Fac"], 0.45))
    nt.links.new(mixf, ramp.inputs["Fac"])
    col = dress.scale_colour(nt, ramp.outputs["Color"], dress.remap(nt, small.outputs["Fac"], 0.3, 0.7, 0.86, 1.1))
    dress._set(nt, b, col, 1.0, dress.normal(nt, small.outputs["Fac"], 0.3, 0.02))
    xy = nt.nodes.new("ShaderNodeVectorMath")
    xy.operation = "MULTIPLY"
    xy.inputs[1].default_value = (1.0, 1.0, 0.0)
    nt.links.new(vec, xy.inputs[0])
    ln = nt.nodes.new("ShaderNodeVectorMath")
    ln.operation = "LENGTH"
    nt.links.new(xy.outputs[0], ln.inputs[0])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = FADE
    mr.interpolation_type = "SMOOTHSTEP"
    nt.links.new(ln.outputs["Value"], mr.inputs["Value"])
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    neg = nt.nodes.new("ShaderNodeVectorMath")
    neg.operation = "SCALE"
    neg.inputs["Scale"].default_value = -1.0
    nt.links.new(geo.outputs["Incoming"], neg.inputs[0])
    em = nt.nodes.new("ShaderNodeEmission")
    em.name = "far"
    nt.links.new(core.sky_view_colour(nt, neg.outputs[0], -35.0, 38.0), em.inputs["Color"])
    em.inputs["Strength"].default_value = 1.0
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(mr.outputs["Result"], mix.inputs[0])
    nt.links.new(b.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    out = nt.nodes.get("Material Output")
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    return m


def _clumps(bm, centre, radius, n, rng, size=(0.18, 0.26), squash=1.0, seed=0.0):
    """Foliage filling a ball: a dark lumpy core, so the crown is not see-through, and n single leaves (small
    diamonds, each turned its own way and with its own shade, the "clump" attribute) over the outer part of the
    ball. The leaves give the crown a broken edge and dappled light."""
    layer = bm.verts.layers.float.get("clump") or bm.verts.layers.float.new("clump")
    c0 = Vector(centre)
    core = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=radius * 0.72, matrix=Matrix.Translation(c0))
    for v in core["verts"]:
        q = v.co - c0
        q.z *= squash
        v.co = c0 + q * (1.0 + noise.noise(v.co * 2.0 + Vector((seed, 0, 0))) * 0.25)
        v[layer] = 0.0
    for i in range(n):
        while True:
            d = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)))
            if 0.3 < d.length <= 1.0 and d.z > -0.55:
                break
        dn = d.normalized()
        p = c0 + dn * radius * (0.7 + 0.38 * rng.random() ** 0.6)
        p.z = c0.z + (p.z - c0.z) * squash
        L = rng.uniform(*size)
        # the leaf lies roughly across the ball's skin, tipped at random
        t = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)))
        a1 = dn.cross(t).normalized()
        a2 = dn.cross(a1).normalized()
        tilt = rng.uniform(-0.6, 0.6)
        a2 = (a2 + dn * tilt).normalized()
        vs = [bm.verts.new(p + a1 * L * 0.5), bm.verts.new(p + a2 * L * 0.22),
              bm.verts.new(p - a1 * L * 0.5), bm.verts.new(p - a2 * L * 0.22)]
        shade = min(1.0, rng.random() * 0.8 + (0.2 if dn.z > 0.2 else 0.0))
        for v in vs:
            v[layer] = shade
        bm.faces.new(vs)


def _branch(bm, a, b, r0, r1, segs=6):
    a, b = Vector(a), Vector(b)
    d = b - a
    L = d.length
    if L < 1e-3:
        return
    rot = d.to_track_quat("Z", "Y").to_matrix().to_4x4()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=segs, radius1=r0, radius2=r1, depth=L,
                          matrix=Matrix.Translation((a + b) / 2) @ rot)


def _trees(ts):
    """Each tree: a trunk that leans a little, branches up and out into each crown ball, and the crown as many leaf
    clumps with broken edges and their own shades (the balls from shared/setting.py say where the foliage is)."""
    import random
    if not ts:
        return []
    bt, bc = bmesh.new(), bmesh.new()
    for k, t in enumerate(ts):
        rng = random.Random(1000 + k)
        x, y, _ = t["base"]
        r, h = t["trunk"]
        top = Vector((x + rng.uniform(-0.15, 0.15), y + rng.uniform(-0.15, 0.15), h * 0.82))
        _branch(bt, (x, y, -0.05), top, r * 1.35, r * 0.8, 9)
        bmesh.ops.create_cone(bt, cap_ends=True, segments=9, radius1=r * 2.0, radius2=r * 1.3, depth=0.35,
                              matrix=Matrix.Translation((x, y, 0.12)))         # the flare at the foot
        for cx, cy, cz, cr in t["crowns"]:
            tip = Vector((cx, cy, cz)) + Vector((rng.uniform(-0.2, 0.2), rng.uniform(-0.2, 0.2), -cr * 0.2)) * cr
            fork = top.lerp(tip, 0.45) + Vector((0, 0, cr * 0.15))
            _branch(bt, top, fork, r * 0.75, r * 0.5, 7)
            _branch(bt, fork, tip, r * 0.5, r * 0.18, 6)
            for j in range(3):
                tw = tip + Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-0.2, 0.8))) * cr * 0.7
                _branch(bt, fork.lerp(tip, 0.5), tw, r * 0.22, r * 0.06, 5)
            _clumps(bc, (cx, cy, cz), cr, int(2000 * cr * cr), rng, (0.13, 0.21), seed=k * 3.7)
    trunk = finish(bt, "setting_tree_trunks", [material("trunk", plan.COLOURS["trunk"])], "context", setting=True)
    for p in trunk.data.polygons:
        p.use_smooth = True
    crown = finish(bc, "setting_tree_crowns", [material("tree", ts[0]["colour"])], "context", setting=True)
    for p in crown.data.polygons:
        p.use_smooth = True
    return [trunk, crown]


def _plants(ex):
    """Shrubs in the bed behind the road wall, potted plants by the steps, and the gate leaf (shared/setting.py
    extras)."""
    import random
    made = []
    shrubs = [e for e in ex if e["shape"] == "shrub"]
    pots = [e for e in ex if e["shape"] == "pot"]
    if shrubs or pots:
        bc, bp = bmesh.new(), bmesh.new()
        rng = random.Random(7)
        for s in shrubs:
            x, y, _ = s["base"]
            _clumps(bc, (x, y, s["h"] * 0.5), s["r"], int(2600 * s["r"] ** 2), rng, (0.06, 0.1), squash=0.9, seed=x)
        for p in pots:
            x, y, _ = p["base"]
            bmesh.ops.create_cone(bp, cap_ends=True, segments=20, radius1=p["r"] * 0.72, radius2=p["r"], depth=p["h"],
                                  matrix=Matrix.Translation((x, y, p["h"] / 2)))
            _clumps(bc, (x, y, p["h"] + 0.28), 0.3, 260, rng, (0.06, 0.1), squash=1.1, seed=y)
        if bc.verts:
            ob = finish(bc, "setting_shrubs", [material("shrub", "#557A3E")], "context", setting=True)
            for f in ob.data.polygons:
                f.use_smooth = True
            made.append(ob)
        else:
            bc.free()
        if bp.verts:
            made.append(finish(bp, "setting_pots", [material("pot", "#9C8F84")], "context", setting=True))
        else:
            bp.free()
    gate = [e for e in ex if e["shape"] == "box"]
    if gate:
        bm = bmesh.new()
        for s in gate:
            box(bm, s["min"], s["max"])
        made.append(finish(bm, "setting_gate", [material("gate", plan.COLOURS["railing"])], "context", setting=True))
    return made


def _far_trees(spec):
    """Groups of trees far off in the fields (60 to 170 m from the plot, never on the road), so the land does not run
    empty to the horizon. Lumps of foliage only: at that distance a lump reads as a tree."""
    import random
    F = plan.Frame(spec["plot"])
    rng = random.Random(5)
    bm = bmesh.new()
    road_v = -plan.FOOTPATH - plan.KERB_W - plan.ROAD_W / 2
    n = 0
    while n < 90:
        ang = rng.uniform(0, 2 * math.pi)
        rad = rng.uniform(60.0, 170.0)
        u, v = F.W / 2 + math.cos(ang) * rad, F.D / 2 + math.sin(ang) * rad
        if abs(v - road_v) < 12.0:
            continue
        x, y = F.world(u, v)
        size = rng.uniform(2.5, 5.5)
        bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=size * 0.07, radius2=size * 0.05, depth=size * 0.7,
                              matrix=Matrix.Translation((x, y, size * 0.35)))
        for k in range(rng.randint(3, 6)):
            c = Vector((x + rng.uniform(-0.7, 0.7) * size, y + rng.uniform(-0.7, 0.7) * size, size * rng.uniform(0.75, 1.25)))
            res = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=size * rng.uniform(0.5, 0.8), matrix=Matrix.Translation(c))
            for vv in res["verts"]:
                q = vv.co - c
                vv.co = c + q * (1.0 + noise.noise(vv.co * 0.8) * 0.35)
        n += 1
    ob = finish(bm, "setting_far_trees", [material("far_tree", "#4A6339")], "context", setting=True)
    for p in ob.data.polygons:
        p.use_smooth = True
    return [ob]


def build(spec, horizon):
    """Add the setting to the scene. Returns the objects made (empty when the spec has no plot)."""
    solids = plan.setting(spec)
    if not solids:
        return []
    groups = {}
    for s in solids:                     # one object per part and colour keeps the scene small
        if s["shape"] == "box":
            groups.setdefault((s["part"], s["colour"], s["kind"]), []).append(s)
    made = _trees([s for s in solids if s["shape"] == "tree"]) + _plants(plan.extras(spec)) + _far_trees(spec)
    for (part, colour, kind), ss in groups.items():
        bm = bmesh.new()
        for s in ss:
            box(bm, s["min"], s["max"])
        ob = finish(bm, "setting_" + part, [material(part, colour)], kind, setting=True)
        made.append(ob)
    # the ground beyond: centre it on the plot and give it the field look
    pl = plan.Frame(spec["plot"])
    cx, cy = pl.ox + pl.pw / 2, pl.oy + pl.pd / 2
    fm = field_material(horizon)
    for ob in bpy.context.scene.objects:
        if ob.get("kind") == "ground":
            ob.data.materials.clear()
            ob.data.materials.append(fm)
            ob.location.x, ob.location.y = ob.location.x + cx, ob.location.y + cy
            ob["setting"] = True
            made.append(ob)
    return made
