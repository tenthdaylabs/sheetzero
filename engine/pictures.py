"""The picture outputs that come after the checks, the model file and the day stills: the turntable in the setting,
the dusk view, the 360 room pictures with panos.json, a cutaway of each storey and the walk through the house.
For the picture only: nothing here is measured. Runs inside Blender 5.2."""
import json
import math
import os
import subprocess
import time

import bpy
from mathutils import Vector

import core
import inside
import views

PANO = {"draft": (1536, 768, 6), "standard": (4096, 2048, 32), "final": (4096, 2048, 96)}
CUT = {"draft": (1280, 960, 16), "standard": (1920, 1440, 48), "final": (2400, 1800, 128)}
DUSK = {"draft": (960, 540, 32), "standard": (1600, 900, 96), "final": (1920, 1080, 256)}
WALK = {"draft": (480, 270, 4, 12), "standard": (960, 540, 8, 24), "final": (1280, 720, 16, 30)}   # w, h, samples, fps
TURN = {"draft": (960, 540, 12, 36), "standard": (1600, 900, 24, 72), "final": (1920, 1080, 64, 120)}  # w, h, samples, frames
WALK_SECONDS = 25.0         # aimed length of the walk
WALK_PACE = (0.8, 1.8)      # metres a second, slowest and quickest
WALK_LENS = 16.0            # mm on a 36 mm sensor: about 97 degrees across, a room reads


def _res(sc, w, h, samples):
    sc.render.resolution_x, sc.render.resolution_y = w, h
    sc.render.resolution_percentage = 100
    sc.cycles.samples = samples


def _quiet(sc):
    """Fewer bounces and adaptive sampling with the denoiser: enough for a room to read, fast on a CPU."""
    c = sc.cycles
    c.max_bounces = 4
    c.diffuse_bounces = 3
    c.glossy_bounces = 2
    c.transmission_bounces = 2
    c.transparent_max_bounces = 8
    c.volume_bounces = 0
    c.use_adaptive_sampling = True
    c.adaptive_threshold = 0.05
    c.sample_clamp_indirect = 3.0              # bright bounces off glossy tiles and the sky through glass: no fireflies
    c.sample_clamp_direct = 0.0
    c.blur_glossy = 1.0
    c.use_light_tree = True
    c.light_sampling_threshold = 0.01
    c.adaptive_min_samples = 0
    c.caustics_reflective = False
    c.caustics_refractive = False
    c.blur_glossy = 1.0
    c.use_denoising = True
    sc.render.use_persistent_data = True       # keep the scene between pictures: each next one starts sooner
    try:
        c.denoiser = "OPENIMAGEDENOISE"
        c.denoising_input_passes = "RGB_ALBEDO_NORMAL"     # keeps the tile joints, weave and grain through the denoiser
        c.denoising_prefilter = "ACCURATE"
    except (TypeError, AttributeError):
        pass


def _sun(sc):
    return next(o for o in sc.objects if o.type == "LIGHT" and o.data.type == "SUN")


class Look:
    """Keeps the day light and colour settings so a pass can change them and put them back."""

    def __init__(self, sc):
        self.sc = sc
        n = core.sky_nodes(sc)
        sun = _sun(sc)
        self.strength = (n["bg_view"].inputs[1].default_value, n["bg_light"].inputs[1].default_value)
        self.grey = n["sky_grey"].inputs["Saturation"].default_value
        self.sun = (sun, sun.data.energy, tuple(sun.data.color), sun.get("sun_az", -35.0), sun.get("sun_el", 38.0),
                    sun.data.angle)
        vs = sc.view_settings
        self.view = (vs.view_transform, vs.look, vs.exposure)
        self.samples = sc.cycles.samples
        self.res = (sc.render.resolution_x, sc.render.resolution_y)

    def restore(self):
        sun, e, c, az, el, ang = self.sun
        sun.data.energy, sun.data.color, sun.data.angle = e, c, ang
        core.set_sun(self.sc, az, el)
        core.set_sky_strength(self.sc, *self.strength)
        core.sky_nodes(self.sc)["sky_grey"].inputs["Saturation"].default_value = self.grey
        vs = self.sc.view_settings
        vs.view_transform, vs.look, vs.exposure = self.view
        self.sc.cycles.samples = self.samples
        self.sc.render.resolution_x, self.sc.render.resolution_y = self.res
        import setting
        setting.set_plant_fade(-1, -1)


INSIDE_SUN_EL = 20.0      # degrees: the morning sun of the room pictures, low enough to lay patches on the floor
INSIDE_DAY_LAMPS = 0.35   # the ceiling lights by day, at this part of their power
PANO_EXPOSURE = {"balcony": 0.2, "passage": 0.7, "other": 1.2}
INSIDE_SKY = 3.0          # the sky lights the rooms this many times more strongly than the day stills' walls


def inside_light(sc, exposure=1.2):
    """Day light for pictures taken inside: the sky lights the rooms more strongly through the windows than it lights
    the walls outside, the sun comes in through the clear glass as patches on the floor and walls, and a filmic view
    (AgX) keeps the bright windows from burning out. Not the day stills' colour rule: that is for the outside views."""
    core.set_sky_strength(sc, core.SKY_VIEW, core.SKY_LIGHT * INSIDE_SKY)
    sun = _sun(sc)
    core.set_sun(sc, sun.get("sun_az", -35.0), INSIDE_SUN_EL)     # a lower sun reaches under the sunshades
    sun.data.energy = core.SUN_ENERGY * 2.2
    vs = sc.view_settings
    vs.view_transform = "AgX"
    vs.look = "AgX - Medium High Contrast"
    vs.exposure = exposure


DUSK_SUN_EL = -3.5        # the sun just below the horizon: the sky glows warm low down and deep blue overhead


ROOM_SUN = (35.0, 24.0)    # degrees off the window's outward normal, and up


def room_sun(sc, room):
    """For a room's 360 picture: turn the sun (lamp and sky) so it shines in through the room's widest outside
    window, 35 degrees off square and 24 degrees up, and lays a patch of light on the floor or a wall. Each room's
    picture stands alone, so each may have its own morning sun. Rooms with no window keep the house's sun."""
    ws = list(room.get("windows") or [])
    if not ws:
        return False
    w = max(ws, key=lambda w: w["span"][1] - w["span"][0])
    nx, ny = {"S": (0, -1), "N": (0, 1), "W": (-1, 0), "E": (1, 0)}[w["edge"]]
    az0 = math.degrees(math.atan2(nx, -ny))          # the sun straight out of the window
    # try the sun at either side of the window, at two angles, and keep the one that lights most of the floor
    best = (-1, az0 + ROOM_SUN[0])
    for off in (ROOM_SUN[0], -ROOM_SUN[0], 60.0, -60.0):
        n = _sunlit(sc, room, az0 + off, ROOM_SUN[1])
        if n > best[0]:
            best = (n, az0 + off)
    az = best[1]
    sun = _sun(sc)
    keep = sun.get("sun_az", -35.0)
    core.set_sun(sc, az, ROOM_SUN[1])
    sun["sun_az"] = keep
    return True


def _sunlit(sc, room, az, el, n=24):
    """How many of an n x n grid of points on the room's floor see the sun at (az, el) through a window."""
    a, e = math.radians(az), math.radians(el)
    d = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
    dg = bpy.context.evaluated_depsgraph_get()
    x0, y0, x1, y1 = room["clear"]
    z = room["floor_z"] + 0.03
    k = 0
    for i in range(n):
        for j in range(n):
            p = Vector((x0 + (x1 - x0) * (i + 0.5) / n, y0 + (y1 - y0) * (j + 0.5) / n, z))
            for _ in range(3):                         # through the glass (and the clear inside glass) once or twice
                hit, loc, nrm, idx, ob, mw = sc.ray_cast(dg, p, d)
                if not hit:
                    k += 1
                    break
                if ob.get("kind") != "window":
                    break
                p = loc + d * 0.01
    return k


def dusk_light(sc):
    """Dusk: the sun just set, so the physical sky gives a warm band at the horizon and a deep blue above; a faint
    warm sun lamp still grazes the tops; very little light from the sky, so the lit rooms stand out."""
    sun = _sun(sc)
    az = sun.get("sun_az", -35.0) + 155.0          # the sun has set behind the house: its glow is in the picture
    core.set_sun(sc, az, DUSK_SUN_EL)
    sun.rotation_euler = _low_sun(az, 3.0)
    sun.data.energy = 0.12
    sun.data.color = (1.0, 0.55, 0.3)
    sun.data.angle = math.radians(3.0)
    core.set_sky_strength(sc, 1.6, 0.9)
    core.sky_nodes(sc)["sky_grey"].inputs["Saturation"].default_value = 0.8
    vs = sc.view_settings
    vs.view_transform = "AgX"
    vs.look = "AgX - Medium High Contrast"
    vs.exposure = 0.6


def _low_sun(az, el):
    a, e = math.radians(az), math.radians(el)
    d = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
    return d.to_track_quat("Z", "Y").to_euler()


def _field_dusk():
    """Kept for callers: the far ground follows the sky by itself now (it fades into the sky's own colour)."""
    return None


def _render(sc, path, info):
    t = time.time()
    ok = core.render_still(sc, path, info)
    return ok, round(time.time() - t, 1)


# ---------------------------------------------------------------- turntable
def turntable(sc, a, report, lo, hi, plot_rect):
    w, h, samples, n = TURN.get(a.quality, TURN["draft"])
    from shared import setting as plan
    walls = any(ob.get("setting") and ob.name.startswith("setting_compound_wall") for ob in sc.objects)
    blo, bhi = core.scene_bounds(skip=("ground", "context", "door", "window", "plinth"))     # the walls' box
    cams = views.turntable_cameras(lo, hi, n, w / h, plot=plot_rect, wall_h=plan.WALL_H if walls else 0.0,
                                   body=(blo.x, blo.y, bhi.x, bhi.y))
    tdir = os.path.join(a.out, "turntable")
    os.makedirs(tdir, exist_ok=True)
    keep = (sc.render.resolution_x, sc.render.resolution_y, sc.cycles.samples)
    _res(sc, w, h, samples)
    sc.render.use_persistent_data = True       # the scene stays loaded from one frame to the next
    sc.cycles.max_bounces = 6
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.04
    # a tree the camera would pass through is left out of the whole turn, so the turn stays the same all the way
    # a tree or shrub the camera passes near fades out for that stretch (it still casts its shadow), so the trees
    # stay in the turn and never fill the frame
    import setting
    d = _dist2(cams[0]["location"], lo, hi) if cams else 20.0
    setting.set_plant_fade(0.45 * d, 0.55 * d)
    sc.cycles.transparent_max_bounces = 64       # a faded crown is many layers of leaves: every one must let the ray on
    t0 = time.time()
    only = {int(x) for x in os.environ.get("SHEETZERO_TURN_FRAMES", "").split(",") if x.strip()}   # a quick look
    for i, c in enumerate(cams):
        if only and i not in only:
            continue
        core.progress(70 + int(28 * i / n), "Turntable frame %d of %d" % (i + 1, n))
        core.level_view(sc, c)
        core.render_still(sc, os.path.join(tdir, "f%04d.png" % i), report["render"])
    setting.set_plant_fade(-1, -1)
    sc.render.resolution_x, sc.render.resolution_y, sc.cycles.samples = keep
    mp4 = os.path.join(a.out, "turntable.mp4")
    fps = 12 if n <= 36 else 24
    try:
        subprocess.run([a.ffmpeg, "-y", "-framerate", str(fps), "-i", os.path.join(tdir, "f%04d.png"),
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", mp4], check=True, capture_output=True)
        report["files"]["turntable"] = "turntable.mp4"
    except Exception as e:
        report["turntable_error"] = "ffmpeg could not join the frames: %s" % e
    report.setdefault("times", {})["turntable"] = round(time.time() - t0, 1)
    report["turntable"] = {"frames": n, "fps": fps, "size": [w, h], "distance": round(_dist2(cams[0]["location"], lo, hi), 2) if cams else None,
                           "height": cams[0]["location"][2] if cams else None, "trees_left_out": 0}


def _dist2(p, lo, hi):
    return math.hypot(p[0] - (lo[0] + hi[0]) / 2, p[1] - (lo[1] + hi[1]) / 2)


# ---------------------------------------------------------------- inside: 360 pictures and cutaways
def pano_camera(sc, loc, yaw):
    cam = core.camera(sc)
    cam.data.type = "PANO"
    cam.data.panorama_type = "EQUIRECTANGULAR"
    cam.data.longitude_min, cam.data.longitude_max = -math.pi, math.pi
    cam.data.latitude_min, cam.data.latitude_max = -math.pi / 2, math.pi / 2
    cam.data.shift_x = cam.data.shift_y = 0.0
    cam.data.clip_start = 0.05
    cam.location = loc
    # rotation (90, 0, z) looks along (-sin z, cos z); the picture's middle looks along that
    cam.rotation_euler = (math.pi / 2, 0.0, yaw - math.pi / 2)
    return cam


def panos(sc, a, report, state):
    w, h, samples = PANO.get(a.quality, PANO["draft"])
    look = Look(sc)
    inside_light(sc)
    _quiet(sc)
    _res(sc, w, h, samples)
    inside.set_lights(state, INSIDE_DAY_LAMPS)
    pdir = os.path.join(a.out, "panos")
    os.makedirs(pdir, exist_ok=True)
    files, times = {}, {}
    rooms = [r for r in state["rooms"] if r["pano"]]
    only = [x.strip() for x in os.environ.get("SHEETZERO_PANO_ROOMS", "").split(",") if x.strip()]
    if only:                                           # a quick set: only these rooms (by name)
        rooms = [r for r in rooms if r["name"] in only]
    for k, r in enumerate(rooms):
        core.progress(70 + int(20 * k / max(1, len(rooms))), "360 picture of %s (%s)" % (r["name"], r["storey"]))
        yaw = views.pano_yaw(r)
        # a balcony is mostly sky, and a passage often opens onto it: less exposure there, and no sun aimed in
        sc.view_settings.exposure = PANO_EXPOSURE.get(r["type"], PANO_EXPOSURE["other"])
        if r["type"] != "balcony":
            room_sun(sc, r)
        # a ceiling fixture straight over the camera smears into a white band along the top of a 360 picture
        for _, _, fx in state["lights"]:
            c = fx.matrix_world @ (sum((Vector(b) for b in fx.bound_box), Vector()) / 8)
            fx.visible_camera = math.hypot(c.x - r["stand"][0], c.y - r["stand"][1]) > 0.9
        pano_camera(sc, r["stand"], yaw)
        fn = "pano_%s_%s.jpg" % (r["storey"], _slug(r["name"]))
        png = os.path.join(pdir, fn[:-4] + ".png")
        ok, sec = _render(sc, png, report["render"])
        if ok:
            _to_jpg(a, png, os.path.join(pdir, fn))
            files[r["name"] + "@" + r["storey"]] = "panos/" + fn
            times[fn] = sec
    for _, _, fx in state["lights"]:
        fx.visible_camera = True
    idx = views.panos_index(None, state["rooms"], (w, h), files)
    with open(os.path.join(a.out, "panos.json"), "w", encoding="utf-8") as f:
        json.dump(idx, f, indent=1)
    report["files"]["panos"] = "panos.json"
    report.setdefault("times", {})["panos"] = times
    look.restore()
    return files


def _to_jpg(a, png, jpg):
    try:
        subprocess.run([a.ffmpeg, "-y", "-loglevel", "error", "-i", png, "-q:v", "3", jpg], check=True, capture_output=True)
        os.remove(png)
    except Exception:
        os.replace(png, jpg[:-4] + ".png")


def _slug(s):
    return "".join(c.lower() if c.isalnum() else "_" for c in s).strip("_")


def cutaways(sc, a, report, state, spec):
    """One still per storey from above at an angle, with everything over that storey's walls hidden."""
    w, h, samples = CUT.get(a.quality, CUT["draft"])
    look = Look(sc)
    keep_bounces = sc.cycles.max_bounces
    _quiet(sc)
    _res(sc, w, h, samples)
    inside.set_lights(state, 0.0)        # the sun lights a cut open storey; ceiling lights would glare on the cut walls
    names = [s["name"] for s in sorted(spec["storeys"], key=lambda s: s["elevation"])]
    out, times = [], {}
    for i, st in enumerate(names):
        core.progress(90 + int(8 * i / len(names)), "Cutaway of storey %s" % st)
        above = set(names[i + 1:])
        hide = []
        for ob in sc.objects:
            k = ob.get("kind")
            s = ob.get("storey")
            if (s in above) or (k == "slab" and s == st) or k in ("parapet", "coping", "roof") \
                    or (ob.get("ceiling") and (s == st or s in above)) or (k == "band" and s in above):
                hide.append(ob)
            elif ob.type == "LIGHT" and ob.get("inside") and s in above:
                hide.append(ob)
        for ob in hide:
            ob.hide_render = True
        caps = _wall_caps(spec, st)
        lo, hi = _storey_box(sc, st)
        cam = core.frame_view(sc, (-0.45, -0.75, 1.35), lo, hi, ortho=True, margin=1.08)
        cam.data.clip_start = 0.1
        fn = "cutaway_%s.png" % st
        ok, sec = _render(sc, os.path.join(a.out, fn), report["render"])
        if ok:
            out.append(fn)
            times[fn] = sec
        for ob in hide:
            ob.hide_render = False
        if caps:
            bpy.data.objects.remove(caps, do_unlink=True)
    report["files"]["cutaways"] = out
    report.setdefault("times", {})["cutaways"] = times
    look.restore()
    sc.cycles.max_bounces = keep_bounces


def _wall_caps(spec, st):
    """A thin cap on the cut wall tops of one storey, for the cutaway only. Where two walls meet, their top faces lie
    in one plane, one over the other, and Cycles draws that overlap as a black speck; the walls themselves are not
    changed (they are measured), so a cap a few millimetres above them covers it. Each wall's cap stands at its own
    height, a fraction of a millimetre apart, so no two caps share a plane either. Removed after the picture."""
    import bmesh
    from shared import look
    from shared.rules import wall_t
    sto = {s["name"]: s for s in spec["storeys"]}[st]
    z = sto["elevation"] + sto["height"] - sto.get("slab_thickness", 0.15)
    bm = bmesh.new()
    walls = [w for w in spec.get("walls", []) if w.get("storey") == st]
    for k, w in enumerate(walls):
        a, b = Vector(w["start"]), Vector(w["end"])
        L = (b - a).length
        if L < 1e-6:
            continue
        u = (b - a) / L
        n = Vector((-u.y, u.x))
        t = wall_t(w) / 2
        zc = z + 0.002 + 0.0004 * k
        p = [a - u * t + n * t, b + u * t + n * t, b + u * t - n * t, a - u * t - n * t]
        core.prism(bm, [(q.x, q.y) for q in p], zc, zc + 0.003) if _ccw(p) else \
            core.prism(bm, [(q.x, q.y) for q in reversed(p)], zc, zc + 0.003)
    if not bm.verts:
        bm.free()
        return None
    return core.finish(bm, "cutaway_caps", [core.mat("plaster", look.colour(spec, "wall"))], "context", inside=True)


def _ccw(p):
    return sum(p[i].x * p[(i + 1) % len(p)].y - p[(i + 1) % len(p)].x * p[i].y for i in range(len(p))) > 0


def _storey_box(sc, st):
    lo, hi = Vector((1e9,) * 3), Vector((-1e9,) * 3)
    for ob in sc.objects:
        if ob.type == "MESH" and ob.get("kind") == "wall" and ob.get("storey") == st:
            for c in ob.bound_box:
                p = ob.matrix_world @ Vector(c)
                lo = Vector(map(min, lo, p))
                hi = Vector(map(max, hi, p))
    lo.z = lo.z - 0.5
    return lo, hi


# ---------------------------------------------------------------- dusk
def dusk(sc, a, report, state, cam_spec, spec=None):
    w, h, samples = DUSK.get(a.quality, DUSK["draft"])
    look = Look(sc)
    _quiet(sc)
    sc.cycles.max_bounces = 6
    dusk_light(sc)
    _field_dusk()
    _res(sc, w, h, samples)
    inside.set_lights(state, 0.45, inside.DUSK_LIGHT)     # low enough that a lit room keeps its wall colour
    inside.set_lamps(state, 1.0)
    if cam_spec:
        core.level_view(sc, cam_spec)
    extra = [x for x in [_porch_light(state)] if x] + _pier_lights(spec)
    ok, sec = _render(sc, os.path.join(a.out, "render_dusk.png"), report["render"])
    for x in extra:
        bpy.data.objects.remove(x, do_unlink=True)
    inside.set_lamps(state, 0.0)
    if ok:
        report["files"]["dusk"] = "render_dusk.png"
    report.setdefault("times", {})["dusk"] = sec
    look.restore()
    return ok


def _pier_lights(spec):
    """A small warm lamp on each gate pier, lighting the compound wall a little, for the dusk view."""
    out = []
    if not spec or not spec.get("plot"):
        return out
    from shared import setting as plan
    for t in plan.setting(spec):
        if t["element"].startswith("setting:gate_pier_"):
            ld = bpy.data.lights.new("pier_light", "POINT")
            ld.energy = 6.0
            ld.color = inside.DUSK_LIGHT
            ld.shadow_soft_size = 0.05
            ob = bpy.data.objects.new("pier_light", ld)
            bpy.context.scene.collection.objects.link(ob)
            ob.location = ((t["min"][0] + t["max"][0]) / 2, (t["min"][1] + t["max"][1]) / 2, t["max"][2] + 0.12)
            out.append(ob)
    return out


def _porch_light(state):
    """A warm lamp over the main door, outside, for the dusk view."""
    for r in state["rooms"]:
        for d in r["doors"]:
            if d.get("main") and d.get("to") == "outside":
                n = {"S": (0, -1), "N": (0, 1), "W": (-1, 0), "E": (1, 0)}[d["edge"]]
                ld = bpy.data.lights.new("porch_light", "POINT")
                ld.energy = 20.0
                ld.color = inside.DUSK_LIGHT
                ld.shadow_soft_size = 0.15
                ob = bpy.data.objects.new("porch_light", ld)
                bpy.context.scene.collection.objects.link(ob)
                ob.location = (d["centre"][0] + n[0] * 0.55, d["centre"][1] + n[1] * 0.55, r["floor_z"] + d["height"] + 0.05)
                return ob
    return None


# ---------------------------------------------------------------- walkthrough
def walkthrough(sc, a, report, state, spec):
    w, h, samples, fps = WALK.get(a.quality, WALK["draft"])
    route = views.walk_route(spec, state["rooms"])
    if len(route) < 3:
        report["walkthrough_error"] = "No way in from a main door was found, so there is no walk."
        return
    # the walk lasts about WALK_SECONDS: the pace follows the length of the route, within an easy walking range
    _, length = views.smooth_path(route, 0.5)
    speed = min(WALK_PACE[1], max(WALK_PACE[0], length / WALK_SECONDS))
    pts, length = views.smooth_path(route, speed / fps)
    look = Look(sc)
    inside_light(sc)
    _quiet(sc)
    # A moving camera: the scene stays loaded (persistent data), so a frame's cost is the path tracing and the
    # denoiser. Measured at 1280 x 720, 8 samples, on two processors: the light tree and the accurate denoiser
    # prefilter cost about a third of each frame and buy nothing seen at walking pace, so both are off here.
    sc.cycles.use_light_tree = False
    try:
        sc.cycles.denoising_prefilter = "FAST"
    except (TypeError, AttributeError):
        pass
    _res(sc, w, h, samples)
    inside.set_lights(state, INSIDE_DAY_LAMPS)
    cam = core.camera(sc)
    cam.data.type = "PERSP"
    cam.data.lens = WALK_LENS
    cam.data.sensor_fit = "HORIZONTAL"
    cam.data.sensor_width = 36.0
    cam.data.shift_x = cam.data.shift_y = 0.0
    cam.data.clip_start = 0.05
    wdir = os.path.join(a.out, "walkthrough")
    os.makedirs(wdir, exist_ok=True)
    # The walk passes through doorways: the leaves of the doors it passes close to stand folded out of the way
    # (left out of the walk's frames), so no leaf fills the picture. The camera never tilts: looking up or down a
    # stair is a lens shift.
    near = views.leaves_near(spec, state["rooms"], pts)
    hidden = [ob for ob in sc.objects if ob.name.startswith("inside_leaf_") and ob.name[len("inside_leaf_"):] in near]
    for ob in hidden:
        ob.hide_render = True
    poses = views.walk_poses(spec, pts, fps, speed)
    # outside, the day stills' exposure; inside, the rooms' brighter one, eased over about a second at the door
    from shared.geom import point_in_poly
    ins = [1.0 if point_in_poly(c["location"][0], c["location"][1], spec["footprint"]) else 0.0 for c in poses]
    k = max(1, fps)
    ease = [sum(ins[max(0, j - k):j + 1]) / len(ins[max(0, j - k):j + 1]) for j in range(len(ins))]
    out_ex = 0.0
    t0 = time.time()
    stride = int(os.environ.get("SHEETZERO_WALK_STRIDE", "1"))       # a quick look: every n-th frame only
    only = {int(x) for x in os.environ.get("SHEETZERO_WALK_FRAMES", "").split(",") if x.strip()}   # or these frames
    for i, c in enumerate(poses):
        if i % stride or (only and i not in only):
            continue
        core.progress(70 + int(28 * i / len(poses)), "Walk frame %d of %d" % (i + 1, len(poses)))
        cam.location = c["location"]
        cam.rotation_euler = (math.pi / 2, 0.0, c["yaw"] - math.pi / 2)
        cam.data.shift_y = WALK_LENS * math.tan(math.radians(c["pitch"])) / 36.0
        sc.view_settings.exposure = out_ex + (PANO_EXPOSURE["other"] - out_ex) * ease[i]
        core.render_still(sc, os.path.join(wdir, "f%04d.png" % i), report["render"])
    for ob in hidden:
        ob.hide_render = False
    cam.data.shift_y = 0.0
    report["walkthrough_leaves_folded"] = sorted(near)
    mp4 = os.path.join(a.out, "walkthrough.mp4")
    try:
        subprocess.run([a.ffmpeg, "-y", "-framerate", str(fps), "-i", os.path.join(wdir, "f%04d.png"),
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", mp4], check=True, capture_output=True)
        report["files"]["walkthrough"] = "walkthrough.mp4"
    except Exception as e:
        report["walkthrough_error"] = "ffmpeg could not join the frames: %s" % e
    report.setdefault("times", {})["walkthrough"] = round(time.time() - t0, 1)
    report["walkthrough"] = {"frames": len(pts), "fps": fps, "seconds": round(len(pts) / fps, 1),
                             "metres": round(length, 1), "size": [w, h]}
    look.restore()
