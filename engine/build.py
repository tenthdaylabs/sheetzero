"""Entry point. Run as:  blender -b --factory-startup -P engine/build.py -- spec.json out_dir [options]
or, where the bpy Python module is installed:  python engine/build.py -- spec.json out_dir [options]

Options: --quality draft|standard|final   --outputs stills,glb,turntable,blend,drawings,inside,dusk,walkthrough   --no-gpu
inside = the 360 room pictures (panos/, panos.json) and a cutaway of each storey; dusk = render_dusk.png;
walkthrough = walkthrough.mp4. These and the turntable are for the picture only and are added after the checks.
Writes report.json into out_dir. Exit code 0 means the build ran, report["ok"] says whether checks passed.
"""
import argparse
import json
import math
import os
import subprocess
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402
import core  # noqa: E402
import pictures  # noqa: E402
import checks  # noqa: E402
from shared.rules import validate  # noqa: E402
from shared.quantities import quantities  # noqa: E402
from shared.outputs import write_drawings  # noqa: E402


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("spec")
    ap.add_argument("out")
    ap.add_argument("--quality", default="draft")
    ap.add_argument("--outputs", default="stills,glb")
    ap.add_argument("--no-gpu", action="store_true")
    ap.add_argument("--ffmpeg", default="ffmpeg")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    report = {"ok": False, "started": time.time(), "files": {}, "quality": a.quality,
              "blender": bpy.app.version_string}
    try:
        run(a, report)
    except Exception as e:
        report["error"] = "%s: %s" % (type(e).__name__, e)
        report["trace"] = traceback.format_exc()
        print(report["trace"], flush=True)
    report["seconds"] = round(time.time() - report["started"], 1)
    with open(os.path.join(a.out, "report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1)
    core.progress(100, "Finished" if "error" not in report else "Failed: " + report["error"])


def run(a, report):
    with open(a.spec, encoding="utf-8") as f:
        spec = json.load(f)
    issues = validate(spec)
    report["issues"] = issues
    if any(i["level"] == "error" for i in issues):
        raise ValueError("The design has errors. Fix them before building.")
    outputs = set(a.outputs.split(","))
    report["quantities"] = quantities(spec)
    if "drawings" in outputs:
        report["files"]["drawings"] = write_drawings(spec, a.out)
    core.progress(5, "Starting a clean scene")
    sc = core.reset_scene()
    if spec["kind"] == "building":
        import building
        building.build(spec)
    else:
        import bridge
        bridge.build(spec)
    core.progress(60, "Checking the model against the spec")
    report["checks"], report["stats"] = checks.run(spec)
    report["ok"] = all(c["ok"] for c in report["checks"])
    lo, hi = core.scene_bounds()
    if "glb" in outputs:
        core.progress(64, "Exporting the 3D model")
        core.export_glb(os.path.join(a.out, "model.glb"))
        report["files"]["glb"] = "model.glb"
    if "blend" in outputs:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(a.out, "model.blend"))
        report["files"]["blend"] = "model.blend"
    cams = {}
    picture_outputs = {"stills", "turntable", "inside", "dusk", "walkthrough"}
    plot_rect = None
    if outputs & picture_outputs:
        sun_az = -35.0
        if spec["kind"] == "building":
            # finishes, a floor over every enclosed floor and door handles, for the picture only (engine/dress.py)
            import dress
            dress.outside(spec, a.quality)
        if spec["kind"] == "building" and spec.get("plot"):
            # The setting is added only now, after the checks, the 3D model export and the .blend file: it is for the
            # picture only, not part of the design, and is never measured or exported.
            import setting
            from shared import setting as setting_plan
            made = setting.build(spec, core.HORIZON)
            if made:
                report["setting"] = setting_plan.NOTE
                sun_az = setting_plan.sun_azimuth(spec)
                aspect = {"draft": 960 / 540, "standard": 1600 / 900, "final": 1920 / 1080}.get(a.quality, 960 / 540)
                for v in ("hero", "rear"):
                    c = setting_plan.hero_camera(spec, aspect, v)
                    if c:
                        cams[v] = c
                F = setting_plan.Frame(spec["plot"])
                (px0, py0), (px1, py1) = F.world(0, 0), F.world(F.W, F.D)
                plot_rect = (min(px0, px1), min(py0, py1), max(px0, px1), max(py0, py1))
        core.setup_light(sc, sun_az)
        report["render"] = core.setup_render(sc, a.quality, {"gpu": not a.no_gpu})
    if "stills" in outputs:
        if spec["kind"] == "building":
            views = [("hero", (-0.75, -1.0, 0.42), False), ("rear", (0.8, 1.0, 0.5), False),
                     ("front", (0, -1, 0), True), ("top", (0, -0.001, 1), True)]
        else:
            views = [("hero", (-0.55, -1.0, 0.28), False), ("elevation", (0, -1, 0), True),
                     ("deck", None, False), ("top", (0, -0.001, 1), True)]
        stills = []
        for i, (name, d, ortho) in enumerate(views):
            core.progress(68 + int(24 * i / len(views)), "Rendering the %s view" % name)
            if d is None:      # driver's-eye view along the deck
                cam = core.camera(sc)
                cam.data.type, cam.data.lens = "PERSP", 24
                dk = checks._bounds(("deck",))[1].z
                cam.location = (lo.x - 14, -1.8, dk + 1.7)
                tgt = Vector(((lo.x + hi.x) / 2, 0, dk + 1.5))
                cam.rotation_euler = (tgt - cam.location).to_track_quat("-Z", "Y").to_euler()
            elif name in cams:
                core.level_view(sc, cams[name])
            else:
                core.frame_view(sc, d, lo, hi, ortho=ortho)
            fn = "render_%s.png" % name
            # Side views look exactly level, like a drawing. The ground and the very wide river or road
            # planes would otherwise rise behind the structure as a band, so they are hidden for these views,
            # and so is the setting (its front wall would stand in front of the house).
            hidden = [ob for ob in sc.objects if name in ("front", "elevation")
                      and (ob.get("kind") == "ground" or ob.get("wide") or ob.get("setting"))]
            for ob in hidden:
                ob.hide_render = True
            if core.render_still(sc, os.path.join(a.out, fn), report["render"]):
                stills.append(fn)
            for ob in hidden:
                ob.hide_render = False
        report["files"]["stills"] = stills
    if "turntable" in outputs:
        pictures.turntable(sc, a, report, tuple(lo), tuple(hi), plot_rect)
    if spec["kind"] == "building" and outputs & {"inside", "dusk", "walkthrough"}:
        inside_pictures(spec, sc, a, report, outputs, cams)


def inside_pictures(spec, sc, a, report, outputs, cams):
    """Furniture, finishes and lights for the pictures only, then the dusk view, the 360 room pictures, the cutaways and
    the walk. Added after the checks, the model file, the .blend and the day stills; the three volume checks are taken
    again at the end and must come out the same."""
    import inside
    from shared import furnish
    before = {c["name"]: c["got"] for c in report["checks"] if "volume" in c["name"]}
    core.progress(66, "Furnishing the rooms for the pictures")
    t = time.time()
    state = inside.add(spec)
    report["inside"] = {"note": furnish.NOTE, "rooms": len(state["rooms"]),
                        "pieces": sum(len(r["pieces"]) for r in state["rooms"]),
                        "lights": len(state["lights"]), "seconds_to_add": round(time.time() - t, 1)}
    if "dusk" in outputs:
        pictures.dusk(sc, a, report, state, cams.get("hero"), spec)
    if "inside" in outputs:
        pictures.panos(sc, a, report, state)
        if not os.environ.get("SHEETZERO_NO_CUTAWAYS"):          # a quick set of 360 pictures only
            pictures.cutaways(sc, a, report, state, spec)
    if "walkthrough" in outputs:
        pictures.walkthrough(sc, a, report, state, spec)
    after_checks, _ = checks.run(spec)
    after = {c["name"]: c["got"] for c in after_checks if "volume" in c["name"]}
    report["volumes_after_pictures"] = {"before": before, "after": after, "equal": before == after}


if __name__ == "__main__":
    main()
