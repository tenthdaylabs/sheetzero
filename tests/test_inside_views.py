"""Cameras and paths for the inside pictures (engine/views.py, pure Python) and, where bpy is installed, the proof that
adding the inside for the pictures changes nothing measured."""
import importlib.util
import json
import math
import os
import subprocess
import sys

import pytest

from shared import furnish
from shared import setting as setting_plan

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "engine"))
import views  # noqa: E402

FILM = os.path.join(ROOT, "tests", "fixtures", "inside", "film_house_spec.json")


def film():
    return json.load(open(FILM, encoding="utf-8"))


def with_setbacks():
    from shared.layout.bridge import to_spec
    p = json.load(open(os.path.join(ROOT, "tests", "fixtures", "design", "plans_standard.json"), encoding="utf-8"))[0]
    s = to_spec(p, "s0", {})
    assert s["plot"]["setbacks"]["front"] > 0
    return s


def _box(spec):
    return setting_plan._house_box(spec)


@pytest.mark.parametrize("make", [film, with_setbacks], ids=["no setbacks", "setbacks"])
def test_turntable_keeps_the_house_and_some_plot_in_frame_all_the_way_round(make):
    spec = make()
    lo, hi = _box(spec)
    cams = views.turntable_cameras(lo, hi, 36, 16 / 9)
    assert len(cams) == 36
    d0 = math.hypot(cams[0]["location"][0] - (lo[0] + hi[0]) / 2, cams[0]["location"][1] - (lo[1] + hi[1]) / 2)
    H = hi[2] - lo[2]
    for c in cams:
        # one circle, one height, one lens and shift: the turn is smooth and the house keeps its size
        d = math.hypot(c["location"][0] - (lo[0] + hi[0]) / 2, c["location"][1] - (lo[1] + hi[1]) / 2)
        assert abs(d - d0) < 1e-3
        assert c["location"][2] == cams[0]["location"][2] and c["shift_y"] == cams[0]["shift_y"]
        assert lo[2] + 1.7 < c["location"][2] < lo[2] + 1.7 + 0.5 * H        # a little above eye level
        for p in [(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]:
            assert setting_plan.in_frame(c, p, 16 / 9), (c, p)
        # the ground round the house, 2 m out, is in frame: some of the plot shows all the way round
        for x in (lo[0] - 2.0, hi[0] + 2.0):
            for y in (lo[1] - 2.0, hi[1] + 2.0):
                assert setting_plan.in_frame(c, (x, y, 0.0), 16 / 9), (c, x, y)
    # looks at the middle of the house
    c = cams[9]
    mx, my = (lo[0] + hi[0]) / 2 - c["location"][0], (lo[1] + hi[1]) / 2 - c["location"][1]
    assert abs(math.atan2(my, mx) - math.atan2(c["look"][1], c["look"][0])) < 1e-3


def test_pano_marks_land_where_the_picture_shows_them():
    cam = (0.0, 0.0, 1.5)
    yaw = math.radians(90)                     # the middle looks along +y
    assert views.pano_uv(cam, yaw, (0, 5, 1.5)) == (0.5, 0.5)
    u, v = views.pano_uv(cam, yaw, (-5, 0, 1.5))   # -x is on the left when looking +y
    assert abs(u - 0.25) < 1e-3
    u, v = views.pano_uv(cam, yaw, (5, 0, 1.5))
    assert abs(u - 0.75) < 1e-3
    u, v = views.pano_uv(cam, yaw, (0, 5, 6.5))    # 45 degrees up
    assert abs(v - 0.25) < 1e-3


def test_panos_index_names_rooms_doors_and_where_they_lead():
    spec = film()
    rooms = furnish.furnish(spec)
    files = {r["name"] + "@" + r["storey"]: "panos/x.jpg" for r in rooms if r["pano"]}
    idx = views.panos_index(spec, rooms, (2048, 1024), files)
    names = {r["room"] for r in idx["rooms"]}
    assert {"Living room", "Kitchen", "Bedroom 1", "Bedroom 2", "Bedroom 3", "Upper passage", "Balcony"} <= names
    assert not {"Common toilet", "Parking", "pooja room"} & names
    for r in idx["rooms"]:
        assert r["storey"] in ("GF", "F1") and len(r["camera"]) == 3 and r["doors"]
        for d in r["doors"]:
            assert 0 <= d["u"] <= 1 and 0.5 < d["v"] < 0.8      # door centres, below eye height
    living = next(r for r in idx["rooms"] if r["room"] == "Living room")
    assert {"outside", "Kitchen", "Stair"} <= {d["to"] for d in living["doors"]}


def test_walk_goes_from_the_road_through_the_main_door_and_up_to_a_bedroom_window():
    spec = film()
    rooms = furnish.furnish(spec)
    route = views.walk_route(spec, rooms)
    assert len(route) > 8
    living = next(r for r in rooms if r["name"] == "Living room")
    main = next(d for d in living["doors"] if d["main"])
    assert route[0][1] < main["centre"][1] - 3              # starts out on the road side
    ups = [p for p in route if p[2] > 3.45 + 1.0]
    assert ups, "the walk goes upstairs"
    end = route[-1]
    bed = [r for r in rooms if r["storey"] == "F1" and r["type"] in ("bedroom", "balcony")]
    assert any(r["clear"][0] <= end[0] <= r["clear"][2] and r["clear"][1] <= end[1] <= r["clear"][3] for r in bed)
    pts, length = views.smooth_path(route, 0.1)
    assert 20 < length < 80
    # every step is short: the camera never jumps
    assert max(views._dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)) < 0.11


def test_walk_never_passes_through_a_wall_away_from_a_door():
    """Sampled along the smoothed walk: wherever the camera crosses a wall's centre line on a storey, it is within an
    opening of that wall."""
    spec = film()
    rooms = furnish.furnish(spec)
    pts, _ = views.smooth_path(views.walk_route(spec, rooms), 0.05)
    st = sorted(spec["storeys"], key=lambda s: s["elevation"])
    ops = {}
    for o in spec["openings"]:
        ops.setdefault(o["wall"], []).append(o)
    for a, b in zip(pts, pts[1:]):
        z = (a[2] + b[2]) / 2 - furnish.EYE
        storey = None
        for s in st:
            if s["elevation"] - 0.3 <= z < s["elevation"] + s["height"] - 0.3:
                storey = s["name"]
        for w in spec["walls"]:
            if w["storey"] != storey:
                continue
            (x1, y1), (x2, y2) = w["start"], w["end"]
            # segment intersection with the wall's centre line
            d = (b[0] - a[0]) * (y2 - y1) - (b[1] - a[1]) * (x2 - x1)
            if abs(d) < 1e-12:
                continue
            t = ((x1 - a[0]) * (y2 - y1) - (y1 - a[1]) * (x2 - x1)) / d
            u = ((x1 - a[0]) * (b[1] - a[1]) - (y1 - a[1]) * (b[0] - a[0])) / d
            if 0 <= t <= 1 and 0 <= u <= 1:
                L = math.hypot(x2 - x1, y2 - y1)
                at = u * L
                hit = [o for o in ops.get(w["id"], []) if o["offset"] + 0.1 <= at <= o["offset"] + o["width"] - 0.1
                       and o.get("sill", 0) < 0.3]
                assert hit, (w["id"], a, b)


@pytest.mark.skipif(importlib.util.find_spec("bpy") is None, reason="bpy is not installed in this Python")
@pytest.mark.parametrize("which", ["film", "setbacks"])
def test_adding_the_inside_changes_nothing_measured(which, tmp_path):
    """Build the house, take the three volume checks, add the furniture, finishes, lights, clear glass and open doors,
    take them again: equal. And every object added is kind "context", flagged inside."""
    spec = film() if which == "film" else with_setbacks()
    p = tmp_path / "spec.json"
    p.write_text(json.dumps(spec))
    code = r'''
import sys, json
sys.path[:0] = [%r, %r]
import core, checks, building, inside
spec = json.load(open(%r))
core.reset_scene(); building.build(spec)
before, _ = checks.run(spec)
names = {o.name for o in __import__("bpy").context.scene.objects}
st = inside.add(spec)
after, _ = checks.run(spec)
bpy = __import__("bpy")
new = [o for o in bpy.context.scene.objects if o.name not in names]
bad = [o.name for o in new if o.type == "MESH" and (o.get("kind") != "context" or not o.get("inside"))]
print("RESULT", json.dumps({"before": [c["got"] for c in before if "volume" in c["name"]],
                            "after": [c["got"] for c in after if "volume" in c["name"]],
                            "ok": [c["ok"] for c in after], "bad": bad, "n": len(new), "lights": len(st["lights"]),
                            "painted": st["painted_faces"], "opened": st["doors_opened"]}))
''' % (os.path.join(ROOT, "engine"), ROOT, str(p))
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=600)
    line = [x for x in r.stdout.splitlines() if x.startswith("RESULT ")]
    assert line, r.stdout[-2000:] + r.stderr[-2000:]
    res = json.loads(line[0][7:])
    # walls and slabs always; the floor band check only when the house has floor bands (the film house does)
    assert len(res["before"]) == (3 if which == "film" else 2) and res["before"] == res["after"]
    assert all(res["ok"]) and not res["bad"]
    assert res["n"] > 20 and res["lights"] >= 9 and res["painted"] > 50 and res["opened"] > 5
