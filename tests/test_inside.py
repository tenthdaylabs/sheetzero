"""Stepping inside the rooms in the live 3D view (shared/inside.py) and the furniture sent with the live model. For the
picture only, not part of the design: the solids, volumes and quantities stay exactly as they were."""
import json
import math
import os
import shutil
import subprocess

import pytest

from shared import furnish, generate, inside, quantities, rules, solids
from shared.geom import point_in_poly

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def houses():
    out = []
    for t in generate.TEMPLATES:
        if t["kind"] == "building":
            out.append((t["id"], generate.generate(t["kind"], t["params"])))
    with open(os.path.join(ROOT, "tests", "fixtures", "design", "specs.json"), encoding="utf-8") as f:
        for k, s in json.load(f).items():
            out.append(("designed-" + k, s))
    with open(os.path.join(ROOT, "tests", "fixtures", "inside", "film_house_spec.json"), encoding="utf-8") as f:
        out.append(("film", json.load(f)))
    return out


CASES = houses()


@pytest.mark.parametrize("name,spec", CASES, ids=[c[0] for c in CASES])
def test_every_room_has_a_standing_point_inside_it(name, spec):
    rs = inside.rooms(spec, furnish.furnish(spec))
    assert len(rs) == len([r for r in spec.get("rooms") or []])
    levels = {s["name"]: s for s in spec["storeys"]}
    for r in rs:
        x0, y0, x1, y1 = r["box"]
        ex, ey, ez = r["eye"]
        assert x0 < ex < x1 and y0 < ey < y1, (r["name"], r["eye"], r["box"])
        assert point_in_poly(ex, ey, r["clear"])
        st = levels[r["storey"]]
        assert r["floor"] == st["elevation"]
        assert 1.4 < ez - st["elevation"] < 1.7
        assert r["floor"] < ez < r["ceiling"]
        assert r["size"][0] > 0 and r["size"][1] > 0


@pytest.mark.parametrize("name,spec", CASES, ids=[c[0] for c in CASES])
def test_doors_lead_both_ways(name, spec):
    rs = {r["index"]: r for r in inside.rooms(spec, furnish.furnish(spec))}
    for r in rs.values():
        for w in r["ways"]:
            assert w["kind"] in ("door", "outside", "up", "down")
            if w["kind"] == "outside":
                assert w["to"] is None
                continue
            other = rs[w["to"]]
            back = [v for v in other["ways"] if v["to"] == r["index"]]
            assert back, (r["name"], w)
            if w["kind"] == "door":
                assert any(v["opening"] == w["opening"] for v in back)
                assert other["storey"] == r["storey"]
            else:
                assert {w["kind"], back[0]["kind"]} == {"up", "down"}


def test_film_house_ways():
    spec = dict(CASES[-1][1])
    rs = {r["name"]: r for r in inside.rooms(spec, furnish.furnish(spec))}
    living = rs["Living room"]
    kinds = {(w["kind"], w["to_name"]) for w in living["ways"]}
    assert ("outside", "Outside") in kinds and ("door", "Kitchen") in kinds and ("up", "Upper passage") in kinds
    # the way up goes through the living room's door into the stair hall
    up = [w for w in living["ways"] if w["kind"] == "up"][0]
    assert abs(up["at"][0] - 2.3) < 1e-6
    assert ("down", "Living room") in {(w["kind"], w["to_name"]) for w in rs["Upper passage"]["ways"]}
    bed = rs["Bedroom 1"]
    assert {w["to_name"] for w in bed["ways"]} == {"Attached toilet", "Upper passage"}


def test_standing_point_keeps_clear_of_furniture():
    spec = CASES[-1][1]
    furn = furnish.furnish(spec)
    rs = inside.rooms(spec, furn)
    assert len(rs) == len(furn)
    for r, f in zip(rs, furn):
        assert r["name"] == f["name"]
        if f["stand"]:
            assert r["eye"] == [round(v, 4) for v in f["stand"]]     # the live view stands where the 360 picture is taken
        for p in f["pieces"]:
            x0, y0, x1, y1 = p["rect"]
            assert not (x0 < r["eye"][0] < x1 and y0 < r["eye"][1] < y1), (r["name"], p["name"])


def test_no_rooms_no_ways():
    assert inside.rooms({"kind": "bridge"}) == []
    s = generate.generate("building", generate.TEMPLATES[0]["params"])
    s["rooms"] = []
    assert inside.rooms(s, furnish.furnish(s)) == []


def test_same_input_same_output():
    spec = CASES[-1][1]
    assert inside.rooms(spec, furnish.furnish(spec)) == inside.rooms(json.loads(json.dumps(spec)), furnish.furnish(spec))


def test_live_model_keeps_the_design_apart_from_the_picture():
    from server import server as srv
    for _, spec in CASES:
        m = srv.model_of(spec)
        sl = solids.solids(spec)
        assert m["solids"] == sl and m["volumes"] == solids.volumes(sl) and m["bounds"] == solids.bounds(sl)
        assert all(s["kind"] == "context" for s in m["furniture"])
        assert not any(str(s.get("element", "")).startswith("furnish:") for s in m["solids"])
        assert m["furniture_note"].lower().rstrip(".") == furnish.NOTE.lower().rstrip(".")
        assert "for the picture only, not part of the design" in m["furniture_note"]
        assert len(m["rooms"]) == len(spec.get("rooms") or [])
        if not rules.errors(spec):
            q0 = quantities.quantities(spec)
            srv.model_of(spec)
            assert quantities.quantities(spec) == q0


def _engine_uv(cam, yaw_deg, p):
    """The engine's convention for where a point shows in a room picture (engine/views.py pano_uv): u from the left
    edge (0) to the right (1), the middle looking yaw_deg; v from the top (0) to the bottom (1)."""
    dx, dy, dz = p[0] - cam[0], p[1] - cam[1], p[2] - cam[2]
    rel = (math.atan2(dy, dx) - math.radians(yaw_deg) + math.pi) % (2 * math.pi) - math.pi
    return 0.5 - rel / (2 * math.pi), 0.5 - math.atan2(dz, math.hypot(dx, dy)) / math.pi


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_viewer_puts_door_marks_where_the_picture_shows_the_door(tmp_path):
    """web/pano.js: a door mark worked out from the picture's u and v points the same way as one worked out from the
    door's place in plan, and the marks lead to the right pictures (the next room, the other storey by the stair)."""
    spec = CASES[-1][1]
    rs = inside.rooms(spec, furnish.furnish(spec))
    rooms, checks = [], []
    for k, r in enumerate(x for x in rs if x["ways"]):
        yaw = (30 + 47 * k) % 360
        doors = []
        for w in r["ways"]:
            u, v = _engine_uv(r["eye"], yaw, w["at"])
            to = {"outside": "outside", "up": "Stair", "down": "Stair"}.get(w["kind"], w["to_name"])
            doors.append({"id": w["opening"], "to": to, "u": u, "v": v})
            checks.append({"room": r["name"], "storey": r["storey"], "u": u, "v": v, "at": w["at"], "camera": r["eye"], "yaw": yaw})
        rooms.append({"room": r["name"], "storey": r["storey"], "file": "x.jpg", "camera": r["eye"], "yaw_deg": yaw, "doors": doors})
    with open(os.path.join(ROOT, "web", "pano.js"), encoding="utf-8") as f:
        src = f.read()
    src = src.replace('import * as THREE from "three";', "const THREE = { Vector3: class { constructor(x, y, z) { this.x = x; this.y = y; this.z = z; } }, "
                      "MathUtils: { degToRad: d => d * Math.PI / 180 } };")
    src = src.replace('import { placeAll } from "./editor.js";', "")
    src = src.replace('import { roomName } from "./inside.js";', "const roomName = n => (n ? String(n)[0].toUpperCase() + String(n).slice(1) : '');")
    (tmp_path / "pano.mjs").write_text(src, encoding="utf-8")
    (tmp_path / "in.json").write_text(json.dumps({"rooms": rooms, "checks": checks}), encoding="utf-8")
    (tmp_path / "run.mjs").write_text(
        'import { normalise, uvDir, viewDir } from "./pano.mjs";\nimport fs from "fs";\n'
        'const d = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));\n'
        'const dots = d.checks.map(c => { const a = uvDir(c.u, c.v), b = viewDir(c.camera, c.at, c.yaw); return a.x * b.x + a.y * b.y + a.z * b.z; });\n'
        'const n = normalise(d).map(q => ({ id: q.id, room: q.room, storey: q.storey, doors: q.doors.map(x => [x.label, x.target && x.target.id]) }));\n'
        'console.log(JSON.stringify({ dots, n }));\n', encoding="utf-8")
    out = json.loads(subprocess.run([shutil.which("node"), str(tmp_path / "run.mjs"), str(tmp_path / "in.json")],
                                    capture_output=True, text=True, check=True).stdout)
    assert len(out["dots"]) == len(checks) > 10
    assert min(out["dots"]) > 0.9999
    by = {q["room"]: q for q in out["n"]}
    living = dict(by["Living room"]["doors"])
    assert living["Kitchen"] == "GF:Kitchen"
    assert living["Outside"] is None
    assert living["Up the stair: Upper passage"] == "F1:Upper passage"
    assert dict(by["Upper passage"]["doors"])["Down the stair: Living room"] == "GF:Living room"


def _designed():
    with open(os.path.join(ROOT, "tests", "fixtures", "design", "specs.json"), encoding="utf-8") as f:
        d = json.load(f)
    with open(os.path.join(ROOT, "tests", "fixtures", "inside", "film_house_spec.json"), encoding="utf-8") as f:
        film = json.load(f)
    return [("film", film), ("designed-p1", d["p1"]), ("designed-p2", d["p2"])]


VIEW_CASES = _designed()


def _pieces(spec):
    out = {}
    for r, f in zip([r for r in spec["rooms"] if isinstance(r, dict)], furnish.furnish(spec)):
        out[f["name"], f["storey"]] = inside.furniture_boxes(f)
    return out


@pytest.mark.parametrize("name,spec", VIEW_CASES, ids=[c[0] for c in VIEW_CASES])
def test_first_view_in_every_room_is_level_clear_and_long(name, spec):
    """Stepping into a room: level (at most 5 degrees down), at eye height, at least 0.4 m from every wall and piece of furniture, and the clear
    line of sight straight ahead at least half the room's longer side (furniture higher than 1 m stops it; a bed, a
    table or a sofa is seen over)."""
    pieces = _pieces(spec)
    for r in inside.rooms(spec, furnish.furnish(spec)):
        v = r["view"]
        assert -5.0 <= v["pitch"] <= 0.0 and len(v["dir"]) == 2 and abs(math.hypot(*v["dir"]) - 1) < 1e-5, r["name"]
        x, y, z = v["eye"]
        assert abs(z - (r["floor"] + inside.EYE)) < 1e-6
        box, ps = r["box"], pieces[r["name"], r["storey"]]
        in_box = box[0] <= x <= box[2] and box[1] <= y <= box[3]
        if in_box:
            assert min(x - box[0], box[2] - x, y - box[1], box[3] - y) >= 0.4 - 1e-6, (name, r["name"], v)
        else:                                 # a parking room open to the road is seen from outside its opening
            assert any(w["kind"] == "outside" and w["width"] >= 2.0 for w in r["ways"]), (name, r["name"])
        for p in ps:
            assert inside._dist_box(x, y, p) >= 0.4 - 1e-6, (name, r["name"], p)
        ahead = inside.ray(box, ps, (x, y), v["dir"])
        assert abs(ahead - v["ahead"]) < 1e-3
        assert ahead >= max(r["size"]) / 2 - 1e-6, (name, r["name"], ahead, r["size"])


@pytest.mark.parametrize("name,spec", VIEW_CASES, ids=[c[0] for c in VIEW_CASES])
def test_arriving_through_a_door_stands_inside_it_looking_in(name, spec):
    rs = {r["index"]: r for r in inside.rooms(spec, furnish.furnish(spec))}
    n = 0
    for r in rs.values():
        for w in r["ways"]:
            if w["to"] is None:
                continue
            there, v = rs[w["to"]], w["arrive"]
            x, y, _ = v["eye"]
            b = there["box"]
            assert -5.0 <= v["pitch"] <= 0.0 and b[0] < x < b[2] and b[1] < y < b[3], (r["name"], there["name"])
            back = [u for u in there["ways"] if u["to"] == r["index"]][0]["at"]
            d = math.hypot(x - back[0], y - back[1])
            assert d < 2.5, (r["name"], there["name"], d)
            # looking on into the room, not back at the door
            assert ((x - back[0]) * v["dir"][0] + (y - back[1]) * v["dir"][1]) / max(d, 1e-9) > 0.1
            n += 1
    assert n > 10


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_door_marks_are_spread_by_the_least_amount(tmp_path):
    with open(os.path.join(ROOT, "web", "editor.js"), encoding="utf-8") as f:
        src = f.read()
    i = src.index("export function spreadMarks")
    j = src.index("export function placeAll")
    (tmp_path / "s.mjs").write_text(src[i:j] + "\nconst a = [{x: 100, y: 100, w: 120, h: 30}, {x: 110, y: 104, w: 120, h: 30}, "
                                    "{x: 105, y: 98, w: 100, h: 30}, {x: 400, y: 100, w: 80, h: 30}];\n"
                                    "console.log(JSON.stringify(spreadMarks(a.map(o => ({...o})))));\n", encoding="utf-8")
    got = json.loads(subprocess.run([shutil.which("node"), str(tmp_path / "s.mjs")], capture_output=True, text=True, check=True).stdout)
    for k, p in enumerate(got):
        for q in got[k + 1:]:
            assert abs(p["x"] - q["x"]) >= (p["w"] + q["w"]) / 2 + 3.9 or abs(p["y"] - q["y"]) >= (p["h"] + q["h"]) / 2 + 3.9
    assert got[3] == {"x": 400, "y": 100, "w": 80, "h": 30}        # a mark clear of the others does not move
    assert all(abs(g["y"] - 100) < 40 and abs(g["x"] - 105) < 10 for g in got[:3])   # the three stay near their doors
