"""The setting round a house (shared/setting.py and web/setting.js): for the picture only, not part of the design.
It stays inside the plot, clear of the house, puts the gate on the road side for every road side, is never counted,
and the browser works out exactly the same solids as Python."""
import copy
import json
import os
import shutil
import subprocess

import pytest

from shared import generate, quantities, rules, setting, solids
from shared.geom import poly_bbox

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EPS = 1e-6


def plotted():
    """Designs with a plot: the 30 x 40 starting point, the house from the brief fixture, and every starting point
    given a plot round it."""
    out = []
    for t in generate.TEMPLATES:
        if t["kind"] != "building":
            continue
        s = generate.generate(t["kind"], t["params"])
        if not s.get("plot"):
            x0, y0, x1, y1 = poly_bbox(rules.outer_footprint(s))
            s["plot"] = {"width": round(x1 - x0 + 3.0, 3), "depth": round(y1 - y0 + 5.0, 3), "origin": [x0 - 1.5, y0 - 2.5],
                         "setbacks": {"front": 2.5, "rear": 2.5, "left": 1.5, "right": 1.5}, "road": "front"}
        out.append((t["id"], s))
    with open(os.path.join(ROOT, "examples", "l-shaped-house.json"), encoding="utf-8") as f:
        s = json.load(f)
    x0, y0, x1, y1 = poly_bbox(rules.outer_footprint(s))
    s["plot"] = {"width": x1 - x0 + 4, "depth": y1 - y0 + 6, "origin": [x0 - 2, y0 - 3], "road": "front"}
    out.append(("l-shape", s))
    return out


def every_side():
    for name, s in plotted():
        for side in setting.SIDES:
            t = copy.deepcopy(s)
            t["plot"]["road"] = side
            yield "%s-%s" % (name, side), t


CASES = list(every_side())


def plot_rect(spec):
    pl = spec["plot"]
    ox, oy = pl["origin"]
    return ox, oy, ox + pl["width"], oy + pl["depth"]


def test_no_plot_no_setting():
    for t in generate.TEMPLATES:
        s = generate.generate(t["kind"], t["params"])
        s.pop("plot", None)
        assert setting.setting(s) == []
        assert setting.hero_camera(s) is None
    assert setting.setting({"kind": "bridge", "plot": {"width": 10, "depth": 10}}) == []


@pytest.mark.parametrize("name,spec", CASES, ids=[c[0] for c in CASES])
def test_kinds_and_elements(name, spec):
    ss = setting.setting(spec)
    assert ss
    assert {s["kind"] for s in ss} <= {"context", "ground"}
    assert all(s["element"].startswith("setting:") and s["shape"] in ("box", "tree") for s in ss)
    assert all(s["min"][k] < s["max"][k] for s in ss for k in range(3))


@pytest.mark.parametrize("name,spec", CASES, ids=[c[0] for c in CASES])
def test_inside_the_plot_and_clear_of_the_house(name, spec):
    px0, py0, px1, py1 = plot_rect(spec)
    hx0, hy0, hx1, hy1 = poly_bbox(rules.outer_footprint(spec))
    for s in setting.setting(spec):
        if s["part"] in ("road", "kerb", "footpath", "tree"):
            continue                                   # outside the plot by design
        lo, hi = s["min"], s["max"]
        if s["part"] == "drive":                       # inside the plot but for the stretch across the footpath
            continue
        assert lo[0] >= px0 - EPS and hi[0] <= px1 + EPS and lo[1] >= py0 - EPS and hi[1] <= py1 + EPS, (s["element"], lo, hi)
        if s["part"] == "paving":
            assert hi[2] <= 0.02 + EPS                 # under the house, not in it
            continue
        overlap = min(hi[0], hx1) - max(lo[0], hx0) > EPS and min(hi[1], hy1) - max(lo[1], hy0) > EPS
        assert not overlap, (s["element"], lo, hi)


@pytest.mark.parametrize("name,spec", CASES, ids=[c[0] for c in CASES])
def test_road_strip_and_drive_are_on_the_road_side(name, spec):
    px0, py0, px1, py1 = plot_rect(spec)
    side = spec["plot"]["road"]
    hx0, hy0, hx1, hy1 = poly_bbox(rules.outer_footprint(spec))

    def outside(s):          # wholly on the road side of the plot boundary
        return {"front": s["max"][1] <= py0 + EPS, "rear": s["min"][1] >= py1 - EPS,
                "left": s["max"][0] <= px0 + EPS, "right": s["min"][0] >= px1 - EPS}[side]

    ss = setting.setting(spec)
    for s in ss:
        if s["part"] in ("road", "kerb", "footpath"):
            assert outside(s), s["element"]
    drive = [s for s in ss if s["part"] == "drive"]
    assert len(drive) == 1
    d = drive[0]
    # the drive starts outside the plot on the road side and stops at the house's road face
    reach = {"front": (d["min"][1] < py0, max(hy0, py0) - 1e-3 <= d["max"][1] <= hy1),
             "rear": (d["max"][1] > py1, hy0 <= d["min"][1] <= min(hy1, py1) + 1e-3),
             "left": (d["min"][0] < px0, max(hx0, px0) - 1e-3 <= d["max"][0] <= hx1),
             "right": (d["max"][0] > px1, hx0 <= d["min"][0] <= min(hx1, px1) + 1e-3)}[side]
    assert reach == (True, True), (side, d)


@pytest.mark.parametrize("name,spec", CASES, ids=[c[0] for c in CASES])
def test_gate_on_the_road_side_in_front_of_the_drive(name, spec):
    px0, py0, px1, py1 = plot_rect(spec)
    g = setting.gate(spec)
    side = spec["plot"]["road"]
    if g is None:                                      # the house stands too near the road for a wall: no gate, no road wall
        assert setting.house_box(spec)[2] < setting.CLOSE
        assert not [s for s in setting.setting(spec) if "gate_pier" in s["element"]]
        return
    assert g["side"] == side
    line = {"front": (1, py0), "rear": (1, py1), "left": (0, px0), "right": (0, px1)}[side]
    k, v = line
    assert abs(g["a"][k] - v) < EPS and abs(g["b"][k] - v) < EPS
    along = 1 - k
    lo, hi = sorted((g["a"][along], g["b"][along]))
    assert hi - lo >= setting.PATH_W - EPS
    d = [s for s in setting.setting(spec) if s["part"] == "drive"][0]
    assert d["min"][along] >= lo - EPS and d["max"][along] <= hi + EPS     # the gate may open wider to clear the steps
    # no compound wall stands in the gate opening
    for s in setting.setting(spec):
        if s["part"] in ("compound_wall", "compound_pier", "railing", "compound_coping"):
            o = min(s["max"][along], hi) - max(s["min"][along], lo)
            near = {"front": s["min"][1] < py0 + 0.5, "rear": s["max"][1] > py1 - 0.5,
                    "left": s["min"][0] < px0 + 0.5, "right": s["max"][0] > px1 - 0.5}[side]
            assert not (near and o > EPS), s["element"]


def _load(name):
    with open(os.path.join(ROOT, "tests", "fixtures", name), encoding="utf-8") as f:
        return json.load(f)


def _arch_porch(side):
    """The typical 30 x 40 ft house: an open car porch (an arch opening 2.48 m wide) and the main door 1.2 m from it,
    on the front wall. The road and the house are turned together, so the porch is on the road side every time."""
    s = _load("setting_typical.json")
    s["plot"]["road"] = side
    if side == "front":
        return s
    turn = {"rear": 2, "left": 3, "right": 1}[side]       # quarter turns, counter-clockwise
    pl = s["plot"]
    ox, oy, W, D = pl["origin"][0], pl["origin"][1], pl["width"], pl["depth"]
    cx, cy = ox + W / 2, oy + D / 2

    def rot(p):
        x, y = p[0] - cx, p[1] - cy
        for _ in range(turn):
            x, y = -y, x
        return [round(x + cx, 6), round(y + cy, 6)]

    s["footprint"] = [rot(p) for p in s["footprint"]]
    for w in s["walls"]:
        w["start"], w["end"] = rot(w["start"]), rot(w["end"])
    for r in s.get("rooms", []):
        r["polygon"] = [rot(p) for p in r["polygon"]]
    for st in s.get("stairs", []):
        st.pop("origin", None)
    s["stairs"] = []
    if turn % 2:
        pl["width"], pl["depth"] = D, W
        pl["origin"] = [cx - D / 2, cy - W / 2]
    return s


@pytest.mark.parametrize("side", setting.SIDES)
def test_arch_porch_takes_the_drive_and_the_main_door_a_wicket(side):
    s = _arch_porch(side)
    F = setting.Frame(s["plot"])
    ops = setting._ground_openings(s, F)
    arch = [o for o in ops if o["kind"] == "arch"][0]
    main = [o for o in ops if o["main"]][0]
    assert arch["faces_road"] and main["faces_road"]
    ways = setting.entries(s, F)
    assert [w["name"] for w in ways] == ["drive", "path"]
    d, p = ways
    # the drive gate is the porch opening plus a little, centred on it
    assert abs((d["g0"] + d["g1"]) / 2 - arch["u"]) < 1e-6
    assert abs((d["g1"] - d["g0"]) - (arch["width"] + setting.GATE_EXTRA)) < 1e-6
    # the main door has its own narrow gate in front of it, clear of the drive gate by two piers at least
    assert p["g0"] <= main["u"] - main["half"] + 1e-6 and p["g1"] >= main["u"] + main["half"] - 1e-6
    assert p["g1"] - p["g0"] <= 1.6
    assert min(abs(d["g0"] - p["g1"]), abs(p["g0"] - d["g1"])) >= 2 * setting.PIER
    ss = setting.setting(s)
    assert {x["part"] for x in ss} >= {"drive", "path"}
    # no wall, pier or railing stands in either gate opening
    for x in ss:
        if x["part"] in ("compound_wall", "compound_pier", "railing", "compound_coping"):
            us = [F.local(a, b)[0] for a in (x["min"][0], x["max"][0]) for b in (x["min"][1], x["max"][1])]
            vs = [F.local(a, b)[1] for a in (x["min"][0], x["max"][0]) for b in (x["min"][1], x["max"][1])]
            if min(vs) > 0.5:
                continue
            for g in ways:
                assert min(max(us), g["g1"]) - max(min(us), g["g0"]) <= 1e-6, (side, x["element"], g)
    assert setting.gate(s) is not None


def test_main_door_next_to_the_porch_shares_the_drive():
    s = _load("setting_house.json")              # parking door 2.48 m wide, main door 0.4 m from it
    F = setting.Frame(s["plot"])
    ways = setting.entries(s, F)
    assert [w["name"] for w in ways] == ["drive"]
    ops = setting._ground_openings(s, F)
    for o in ops:
        if o["faces_road"]:
            assert ways[0]["g0"] <= o["u"] - o["half"] and ways[0]["g1"] >= o["u"] + o["half"]
    # the same with the parking door turned into an open arch
    for o in s["openings"]:
        if o["width"] >= 2 and (o.get("fill") or {}).get("type") == "door":
            o["fill"] = {"type": "arch"}
    assert [w["name"] for w in setting.entries(s, F)] == ["drive"]


def test_no_car_opening_the_drive_is_a_path_to_the_main_door():
    s = _load("setting_typical.json")
    for o in s["openings"]:
        if (o.get("fill") or {}).get("type") == "arch":
            o["width"] = 1.5
    F = setting.Frame(s["plot"])
    ways = setting.entries(s, F)
    main = [o for o in setting._ground_openings(s, F) if o["main"]][0]
    assert len(ways) == 1 and abs((ways[0]["g0"] + ways[0]["g1"]) / 2 - main["u"]) < 1e-6


@pytest.mark.parametrize("name,spec", CASES, ids=[c[0] for c in CASES])
def test_nothing_counted(name, spec):
    """The setting is not in the model's solids, its volumes, its bounds or the quantities."""
    sl = solids.solids(spec)
    assert not any(s["element"].startswith("setting:") for s in sl)
    q1 = quantities.quantities(spec)
    setting.setting(spec)
    assert quantities.quantities(spec) == q1


def test_drawings_and_counts_do_not_use_it():
    for mod in ("quantities", "drawings", "dxf", "elevation", "solids", "rules", "outputs"):
        with open(os.path.join(ROOT, "shared", mod + ".py"), encoding="utf-8") as f:
            assert "setting" not in f.read().replace("settings", ""), mod
    with open(os.path.join(ROOT, "engine", "checks.py"), encoding="utf-8") as f:
        assert "setting" not in f.read()


def test_engine_adds_it_after_the_checks_and_the_export():
    with open(os.path.join(ROOT, "engine", "build.py"), encoding="utf-8") as f:
        src = f.read()
    at = src.index("setting.build(")
    assert src.index("checks.run(") < at and src.index("core.export_glb(") < at and src.index("save_as_mainfile") < at


@pytest.mark.parametrize("name,spec", CASES, ids=[c[0] for c in CASES])
def test_hero_camera(name, spec):
    aspect = 16 / 9
    for view in ("hero", "rear"):
        cam = setting.hero_camera(spec, aspect, view)
        assert cam, view
        lo, hi = solids.bounds(solids.solids(spec))
        for x in (lo[0], hi[0]):
            for y in (lo[1], hi[1]):
                for z in (lo[2], hi[2]):
                    assert setting.in_frame(cam, (x, y, z), aspect), (view, (x, y, z))
        f = setting.horizon_fraction(cam, aspect)
        assert 0.15 < f < 0.85, (view, f)                  # the horizon, and sky above it, are in the picture
        assert abs(cam["look"][0] ** 2 + cam["look"][1] ** 2 - 1) < 1e-6
        assert 1.5 < cam["location"][2] - lo[2] < 1.7 + 0.3 * (hi[2] - lo[2]) + EPS
        assert 24 <= cam["lens"] <= 50
    # the hero camera stands on the road side, outside the plot
    cam = setting.hero_camera(spec, aspect, "hero")
    px0, py0, px1, py1 = plot_rect(spec)
    x, y = cam["location"][:2]
    assert {"front": y < py0, "rear": y > py1, "left": x < px0, "right": x > px1}[spec["plot"]["road"]]


def test_sun_lights_the_road_side():
    import math
    for name, spec in CASES:
        az = math.radians(setting.sun_azimuth(spec))
        d = (math.sin(az), -math.cos(az))                  # towards the sun, in plan
        n = {"front": (0, -1), "rear": (0, 1), "left": (-1, 0), "right": (1, 0)}[spec["plot"]["road"]]
        assert d[0] * n[0] + d[1] * n[1] > 0.7, name


def _node():
    return shutil.which("node")


@pytest.mark.skipif(not _node(), reason="node is not installed")
def test_browser_works_out_the_same_solids(tmp_path):
    with open(os.path.join(ROOT, "web", "setting.js"), encoding="utf-8") as f:
        src = f.read()
    src = src.replace('import * as THREE from "three";', "const THREE = {};")
    (tmp_path / "setting.mjs").write_text(src, encoding="utf-8")
    cases = [(n, s) for n, s in CASES]
    for side in setting.SIDES:
        cases.append(("typical-" + side, _arch_porch(side)))
    cases.append(("fixture", _load("setting_house.json")))
    for side in setting.SIDES:
        cases.append(("tight-" + side, _tight(side)))
        cases.append(("tight-front-" + side, _tight(side, front_only=True)))
    from shared import look
    def box(s):                       # what web/setting.js houseOf() makes from the model's solids
        sl = solids.solids(s)
        lo, hi = solids.bounds(sl, skip=("context", "sill", "sunshade", "steps", "canopy"))
        return {"xy": [lo[0], lo[1], hi[0], hi[1]],
                "out": [[t["min"][0], t["min"][1], t["max"][0], t["max"][1]] for t in sl if t["kind"] in ("steps", "canopy") and t["shape"] == "box"]}
    payload = [{"name": n, "spec": s, "box": box(s), "colours": {"wall": look.colour(s, "wall"), "coping": look.colour(s, "coping")}} for n, s in cases]
    (tmp_path / "cases.json").write_text(json.dumps(payload), encoding="utf-8")
    (tmp_path / "run.mjs").write_text(
        'import { settingSolids } from "./setting.mjs";\nimport fs from "fs";\n'
        'const cases = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));\n'
        'console.log(JSON.stringify(cases.map(c => settingSolids(c.spec, c.colours, c.box))));\n', encoding="utf-8")
    out = subprocess.run([_node(), str(tmp_path / "run.mjs"), str(tmp_path / "cases.json")], capture_output=True, text=True, check=True)
    js = json.loads(out.stdout)
    for (n, s), got in zip(cases, js):
        want = setting.setting(s)
        assert len(got) == len(want), n
        for a, b in zip(want, got):
            assert sorted(a) == sorted(b), n
            for k in a:
                if isinstance(a[k], str):
                    assert a[k] == b[k], (n, k)
                else:
                    fa, fb = json.dumps(a[k]), json.dumps(b[k])
                    xa, xb = json.loads(fa.replace("[", "").replace("]", "").join("[]")), json.loads(fb.replace("[", "").replace("]", "").join("[]"))
                    assert len(xa) == len(xb) and all(abs(x - y) < 1e-5 for x, y in zip(xa, xb)), (n, k, a[k], b[k])


@pytest.mark.parametrize("name,spec", CASES, ids=[c[0] for c in CASES])
def test_trees_stand_outside_and_never_hide_the_house(name, spec):
    px0, py0, px1, py1 = plot_rect(spec)
    aspect = 16 / 9
    lo, hi = solids.bounds(solids.solids(spec))
    house = [(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
    ts = [s for s in setting.setting(spec) if s["part"] == "tree"]
    assert len(ts) == len(setting.TREE_SPOTS)
    for t in ts:
        x, y, _ = t["base"]
        assert not (px0 - 0.5 < x < px1 + 0.5 and py0 - 0.5 < y < py1 + 0.5), (t["element"], x, y)
    for view in ("hero", "rear"):
        cam = setting.hero_camera(spec, aspect, view)
        hp = [setting.project(cam, p) for p in house]
        hx0, hx1 = min(p[0] for p in hp), max(p[0] for p in hp)
        hy0, hy1 = min(p[1] for p in hp), max(p[1] for p in hp)
        mid = (max(p[2] for p in hp) + min(p[2] for p in hp)) / 2
        for t in ts:
            for cx, cy, cz, r in t["crowns"] + [[t["base"][0], t["base"][1], z, t["trunk"][0]] for z in (0.0, t["trunk"][1])]:
                c = setting.project(cam, (cx, cy, cz))
                if c is None:
                    continue
                k = cam["lens"] / c[2]
                over = c[0] + r * k > hx0 and c[0] - r * k < hx1 and c[1] + r * k > hy0 and c[1] - r * k < hy1
                assert not over, (view, t["element"])


def _tight(side, front_only=False):
    """The typical house on a plot that fits it with no setbacks (the house's outer wall face on the plot line on
    every side), or with no front setback only."""
    s = _arch_porch(side)
    x0, y0, x1, y1 = poly_bbox(rules.outer_footprint(s))
    pl = s["plot"]
    if front_only:
        ox, oy = pl["origin"]
        px1, py1 = ox + pl["width"], oy + pl["depth"]
        if side == "front":
            oy = y0
        elif side == "rear":
            py1 = y1
        elif side == "left":
            ox = x0
        else:
            px1 = x1
        pl["origin"], pl["width"], pl["depth"] = [ox, oy], px1 - ox, py1 - oy
    else:
        pl["origin"], pl["width"], pl["depth"] = [x0, y0], x1 - x0, y1 - y0
    pl["setbacks"] = {k: 0.0 for k in ("front", "rear", "left", "right")}
    return s


TIGHT = [("all-" + side, _tight(side)) for side in setting.SIDES] + [("front-" + side, _tight(side, True)) for side in setting.SIDES]


def _house_xy(spec):
    """The house's outer box with its plinth, steps, canopy and floor bands (not the sills and sunshades)."""
    lo, hi = solids.bounds(solids.solids(spec), skip=("context", "sill", "sunshade"))
    return lo[0], lo[1], hi[0], hi[1]


@pytest.mark.parametrize("name,spec", TIGHT, ids=[t[0] for t in TIGHT])
def test_no_setback_nothing_stands_in_the_house_or_in_front_of_its_openings(name, spec):
    x0, y0, x1, y1 = _house_xy(spec)
    F = setting.Frame(spec["plot"])
    ss = setting.setting(spec)
    flat = ("paving", "drive", "path", "road", "kerb", "footpath")
    for t in ss:
        if t["part"] in flat or t["shape"] != "box":
            continue
        over = min(t["max"][0], x1) - max(t["min"][0], x0) > 1e-6 and min(t["max"][1], y1) - max(t["min"][1], y0) > 1e-6
        assert not over, (name, t["element"], t["min"], t["max"])
    # nothing upright between a road-side door, arch or window and the road
    road_ops = [o for o in setting._ground_openings(spec, F) if o["faces_road"]]
    assert road_ops
    for t in ss:
        if t["part"] in flat or t["shape"] != "box":
            continue
        us = [F.local(a, b)[0] for a in (t["min"][0], t["max"][0]) for b in (t["min"][1], t["max"][1])]
        vs = [F.local(a, b)[1] for a in (t["min"][0], t["max"][0]) for b in (t["min"][1], t["max"][1])]
        for o in road_ops:
            in_front = max(vs) <= o["face"] + 1e-6 and min(us) < o["u"] + o["half"] and max(us) > o["u"] - o["half"]
            assert not (in_front and min(vs) > -setting.FOOTPATH), (name, t["element"])
    assert setting.gate(spec) is None
    assert not [t for t in ss if "gate_pier" in t["element"] or "wall_road" in t["element"]]
    if name.startswith("all-"):
        # no setbacks at all: only the footpath, kerb, road, paving, drive and trees
        assert {t["part"] for t in ss} <= {"paving", "drive", "path", "road", "kerb", "footpath", "tree"}, {t["part"] for t in ss}
    else:
        assert any(t["part"] == "compound_wall" for t in ss)       # the sides and rear keep their walls


def test_no_setback_paving_reaches_the_footpath():
    s = _tight("front")
    pav = [t for t in setting.setting(s) if t["part"] == "paving"][0]
    assert abs(pav["min"][1] - s["plot"]["origin"][1]) < 1e-6
