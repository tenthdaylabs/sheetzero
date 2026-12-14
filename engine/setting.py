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
    m = bpy.data.materials.new(key)
    m.diffuse_color = hex_rgba(colour)
    nt, b = _nodes(m)
    b.inputs["Base Color"].default_value = hex_rgba(colour)
    b.inputs["Roughness"].default_value = 0.9
    vec = _coords(nt)
    if part == "paving":
        # square cement tiles, 400 mm, with thin joints
        br = nt.nodes.new("ShaderNodeTexBrick")
        nt.links.new(vec, br.inputs["Vector"])
        c = hex_rgba(colour)
        br.inputs["Color1"].default_value = c
        br.inputs["Color2"].default_value = [x * 0.93 for x in c[:3]] + [1]
        br.inputs["Mortar"].default_value = [x * 0.72 for x in c[:3]] + [1]
        br.inputs["Scale"].default_value = 1.0
        br.inputs["Mortar Size"].default_value = 0.006
        br.inputs["Brick Width"].default_value = 0.4
        br.inputs["Row Height"].default_value = 0.4
        br.offset = 0.0
        nt.links.new(br.outputs["Color"], b.inputs["Base Color"])
    elif part in ("drive", "path", "road", "footpath"):
        _vary(nt, b, colour, {"drive": 3.0, "path": 3.0, "road": 1.5, "footpath": 2.0}[part], 0.08, vec)
    elif part == "tree":
        _vary(nt, b, colour, 2.5, 0.22, vec)
        b.inputs["Roughness"].default_value = 0.8
    elif part == "railing":
        b.inputs["Roughness"].default_value = 0.45
        b.inputs["Metallic"].default_value = 0.6
    elif part in ("compound_wall", "compound_coping", "compound_pier", "kerb"):
        b.inputs["Roughness"].default_value = 0.85
    return m


def field_material(horizon):
    """The ground beyond the plot: dry grass with a little variation, fading to the horizon colour far away."""
    m = bpy.data.materials.new("setting_field")
    m.diffuse_color = hex_rgba(plan.COLOURS["field"])
    nt, b = _nodes(m)
    b.inputs["Roughness"].default_value = 1.0
    vec = _coords(nt)
    _vary(nt, b, plan.COLOURS["field"], 0.35, 0.12, vec)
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
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = hex_rgba(horizon)
    em.inputs["Strength"].default_value = 1.0
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(mr.outputs["Result"], mix.inputs[0])
    nt.links.new(b.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    out = nt.nodes.get("Material Output")
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    return m


def _trees(ts):
    """Trunks as eight-sided posts, crowns as lumpy balls (a fixed noise moves each point in or out)."""
    if not ts:
        return []
    bt, bc = bmesh.new(), bmesh.new()
    for t in ts:
        x, y, _ = t["base"]
        r, h = t["trunk"]
        bmesh.ops.create_cone(bt, cap_ends=True, segments=8, radius1=r * 1.3, radius2=r * 0.7, depth=h,
                              matrix=Matrix.Translation((x, y, h / 2)))
        for cx, cy, cz, cr in t["crowns"]:
            res = bmesh.ops.create_icosphere(bc, subdivisions=3, radius=cr, matrix=Matrix.Translation((cx, cy, cz)))
            for v in res["verts"]:
                d = v.co - Vector((cx, cy, cz))
                n = noise.noise(v.co * 1.4) * 0.55 + noise.noise(v.co * 3.5) * 0.12
                v.co = Vector((cx, cy, cz)) + d * (1.0 + 0.28 * n)
    trunk = finish(bt, "setting_tree_trunks", [material("trunk", plan.COLOURS["trunk"])], "context", setting=True)
    crown = finish(bc, "setting_tree_crowns", [material("tree", ts[0]["colour"])], "context", setting=True)
    for p in crown.data.polygons:
        p.use_smooth = True
    return [trunk, crown]


def build(spec, horizon):
    """Add the setting to the scene. Returns the objects made (empty when the spec has no plot)."""
    solids = plan.setting(spec)
    if not solids:
        return []
    groups = {}
    for s in solids:                     # one object per part and colour keeps the scene small
        if s["shape"] == "box":
            groups.setdefault((s["part"], s["colour"], s["kind"]), []).append(s)
    made = _trees([s for s in solids if s["shape"] == "tree"])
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
