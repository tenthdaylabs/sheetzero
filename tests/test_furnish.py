"""Furniture and finishes (shared/furnish.py), for the picture only: the rules over a spread of designed houses.
The path check here is written apart from the one in furnish.py, on its own grid."""
import copy
import json
import os

import pytest

from shared import furnish as F
from shared.layout.bridge import to_spec

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = os.path.join(ROOT, "tests", "fixtures", "design")


def _houses():
    out = []
    for i, p in enumerate(json.load(open(os.path.join(FIX, "plans_standard.json"), encoding="utf-8"))):
        out.append(("standard %d" % i, to_spec(p, "s%d" % i, {})))
    for k, s in sorted(json.load(open(os.path.join(FIX, "specs.json"), encoding="utf-8")).items()):
        out.append(("fixture " + k, s))
    out.append(("l-shaped example", json.load(open(os.path.join(ROOT, "examples", "l-shaped-house.json"), encoding="utf-8"))))
    # the launch film's house, and a ground-only house made from it
    film = _film()
    out.append(("film house", film))
    out.append(("ground only", ground_only(film)))
    return out


def _film():
    """The house of the launch film: 30 x 40 ft, ground plus one, 12 rooms."""
    return json.load(open(os.path.join(ROOT, "tests", "fixtures", "inside", "film_house_spec.json"), encoding="utf-8"))


def ground_only(spec):
    s = copy.deepcopy(spec)
    low = min(s["storeys"], key=lambda st: st["elevation"])["name"]
    s["storeys"] = [st for st in s["storeys"] if st["name"] == low]
    keep = {w["id"] for w in s["walls"] if w["storey"] == low}
    s["walls"] = [w for w in s["walls"] if w["id"] in keep]
    s["openings"] = [o for o in s["openings"] if o["wall"] in keep]
    s["rooms"] = [r for r in s["rooms"] if r["storey"] == low]
    s["stairs"] = []
    return s


HOUSES = _houses()
IDS = [h[0] for h in HOUSES]
FURNISHED = {name: F.furnish(spec) for name, spec in HOUSES}


def _ov(a, b, eps=1e-6):
    return a[0] < b[2] - eps and b[0] < a[2] - eps and a[1] < b[3] - eps and b[1] < a[3] - eps


def _xy(s):
    return (s["min"][0], s["min"][1], s["max"][0], s["max"][1])


def _zone(clear, edge, a, b, depth):
    x0, y0, x1, y1 = clear
    return {"S": (a, y0, b, y0 + depth), "N": (a, y1 - depth, b, y1), "W": (x0, a, x0 + depth, b),
            "E": (x1 - depth, a, x1, b)}[edge]


def _along(d):
    return d["centre"][0] if d["edge"] in ("S", "N") else d["centre"][1]


def test_room_types_from_names_and_types():
    t = F.room_type
    assert t({"name": "Living room"}) == "living"
    assert t({"name": "Bedroom 2"}) == "bedroom"
    assert t({"name": "Master Bedroom"}) == "bedroom"
    assert t({"name": "Kitchen"}) == "kitchen"
    assert t({"name": "Common toilet"}) == "toilet"
    assert t({"name": "Parking"}) == "parking"
    assert t({"name": "pooja room"}) == "pooja"
    assert t({"name": "Balcony"}) == "balcony"
    assert t({"name": "Open Terrace"}) == "balcony"
    assert t({"name": "Upper passage"}) == "passage"
    assert t({"name": "Hall"}) == "living"
    assert t({"name": "Room A", "usage": "wet"}) == "toilet"
    assert t({"name": "Room A", "usage": "habitable"}) == "other"
    assert t({"name": "Odd name", "type": "bedroom"}) == "bedroom"   # the bridge's own type wins


def test_the_bridge_writes_a_room_type():
    s = dict(HOUSES)["standard 2"]
    assert all(r.get("type") for r in s["rooms"])
    assert {F.room_type(r) for r in s["rooms"]} >= {"living", "bedroom", "kitchen", "toilet", "parking", "pooja",
                                                    "balcony", "passage"}


@pytest.mark.parametrize("name", IDS)
def test_every_solid_is_context_and_inside_its_room(name):
    for r in FURNISHED[name]:
        for s in r["solids"]:
            assert s["kind"] == "context" and s["shape"] == "box" and s["part"] and s["element"].startswith("furnish:")
            assert all(s["min"][i] < s["max"][i] for i in range(3)), s
        if not r["clear"]:
            assert not r["pieces"]
            continue
        for p in r["pieces"]:
            x0, y0, x1, y1 = p["rect"]
            c = r["clear"]
            assert x0 >= c[0] - 1e-6 and y0 >= c[1] - 1e-6 and x1 <= c[2] + 1e-6 and y1 <= c[3] + 1e-6, (r["name"], p["name"])
            for s in p["solids"]:
                assert s["min"][0] >= x0 - 1e-6 and s["max"][0] <= x1 + 1e-6, (r["name"], s["part"])
                assert s["min"][1] >= y0 - 1e-6 and s["max"][1] <= y1 + 1e-6, (r["name"], s["part"])
                assert r["floor_z"] <= s["min"][2] and s["max"][2] <= r["ceiling_z"] - 0.05, (r["name"], s["part"])


@pytest.mark.parametrize("name", IDS)
def test_no_piece_overlaps_another(name):
    for r in FURNISHED[name]:
        ps = r["pieces"]
        for i in range(len(ps)):
            for j in range(i + 1, len(ps)):
                assert not _ov(ps[i]["rect"], ps[j]["rect"]), (name, r["name"], ps[i]["name"], ps[j]["name"])


@pytest.mark.parametrize("name", IDS)
def test_clear_in_front_of_every_door_both_sides(name):
    rooms = FURNISHED[name]
    n = 0
    for r in rooms:
        for d in r["doors"]:
            depth = 0.3 if d["kind"] == "car" else 0.9
            m = _along(d)
            z = _zone(r["clear"], d["edge"], m - d["width"] / 2, m + d["width"] / 2, depth)
            for p in r["pieces"]:
                assert not _ov(p["rect"], z), (name, r["name"], d["id"], p["name"])
            n += 1
    # a door between two rooms is checked from both rooms
    ids = [d["id"] for r in rooms for d in r["doors"] if d["to"] not in (None, "outside", "Stair")]
    assert all(ids.count(i) == 2 for i in ids), name
    assert n


@pytest.mark.parametrize("name", IDS)
def test_nothing_in_front_of_a_window_above_its_sill_but_a_counter(name):
    for r in FURNISHED[name]:
        for w in r["windows"]:
            z = _zone(r["clear"], w["edge"], w["span"][0], w["span"][1], 0.6)
            for p in r["pieces"]:
                for s in p["solids"]:
                    top = s["max"][2] - r["floor_z"] - F.FINISH_T
                    if _ov(_xy(s), z) and top > w["sill"]:
                        assert p["name"] == "counter" and top <= 1.2, (name, r["name"], w["id"], p["name"], s["part"])


def _walk(r):
    """Own grid, 0.05 m: the cells a 0.6 m wide person can stand in, and the cells reached from the first door."""
    x0, y0, x1, y1 = r["clear"]
    st = 0.05
    nx, ny = int((x1 - x0) / st), int((y1 - y0) / st)
    half = 0.3

    def ok(i, j):
        cx, cy = x0 + (i + 0.5) * st, y0 + (j + 0.5) * st
        if min(cx - x0, x1 - cx, cy - y0, y1 - cy) < half:
            return False
        for p in r["pieces"]:
            a, b, c, d = p["rect"]
            if a - half < cx < c + half and b - half < cy < d + half:
                return False
        return True
    free = {(i, j) for i in range(nx) for j in range(ny) if ok(i, j)}

    def cell(x, y):
        return int((x - x0) / st), int((y - y0) / st)
    return free, cell


@pytest.mark.parametrize("name", IDS)
def test_a_walking_path_from_every_door_to_the_standing_point(name):
    for r in FURNISHED[name]:
        if not r["clear"] or not r["stand"]:
            continue
        free, cell = _walk(r)
        goal = cell(r["stand"][0], r["stand"][1])
        assert goal in free, (name, r["name"])
        seen, todo = {goal}, [goal]
        while todo:
            i, j = todo.pop()
            for q in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
                if q in free and q not in seen:
                    seen.add(q)
                    todo.append(q)
        for d in r["doors"]:
            n = {"S": (0, 1), "N": (0, -1), "W": (1, 0), "E": (-1, 0)}[d["edge"]]
            k = 0.35 if d["kind"] == "car" else 0.45
            e = cell(d["centre"][0] + n[0] * k, d["centre"][1] + n[1] * k)
            assert e in seen, (name, r["name"], d["id"])


def test_rooms_a_person_stands_in_get_a_standing_point():
    for name, rooms in FURNISHED.items():
        for r in rooms:
            if r["type"] in F.PANO_TYPES and r["clear"] and r["doors"] and name != "l-shaped example":
                assert r["stand"] and r["pano"], (name, r["name"])
            if r["stand"]:
                x, y, z = r["stand"]
                assert abs(z - (r["floor_z"] + F.FINISH_T + F.EYE)) < 1e-6
                for p in r["pieces"]:
                    a, b, c, d = p["rect"]
                    gap = max(a - x, x - c, b - y, y - d)
                    assert gap >= 0.3 - 1e-6, (name, r["name"], p["name"])


def test_what_each_room_gets_over_the_standard_plans():
    """Not a rule of the brief but a floor under it: no room type ends up empty where it has room."""
    got = {}
    for name, rooms in FURNISHED.items():
        if not name.startswith("standard"):
            continue
        for r in rooms:
            got.setdefault(r["type"], []).append({p["name"] for p in r["pieces"]})
    assert all("bed" in s for s in got["bedroom"])
    assert all("wardrobe" in s for s in got["bedroom"])
    assert all("counter" in s for s in got["kitchen"])
    assert all("wc" in s for s in got["toilet"])
    assert all("sofa" in s for s in got["living"])
    assert all("car" in s for s in got["parking"])
    assert all("pooja_shelf" in s for s in got["pooja"])
    assert all(not s for s in got["passage"])


def test_a_room_too_small_gets_nothing_too_big():
    s = _film()
    tiny = {"storey": "GF", "name": "Bedroom 9", "usage": "habitable", "polygon": [[20, 20], [21.6, 20], [21.6, 22], [20, 22]]}
    s["rooms"].append(tiny)
    r = [x for x in F.furnish(s) if x["name"] == "Bedroom 9"][0]
    assert r["clear"] and "bed" not in {p["name"] for p in r["pieces"]}      # 1.6 x 2.0 m: no room for a bed
    small_wc = {"storey": "GF", "name": "Toilet 9", "usage": "wet", "polygon": [[30, 30], [30.9, 30], [30.9, 31.2], [30, 31.2]]}
    s["rooms"].append(small_wc)
    r = [x for x in F.furnish(s) if x["name"] == "Toilet 9"][0]
    assert "shower" not in {p["name"] for p in r["pieces"]}


def test_same_input_same_output():
    s = _film()
    assert F.furnish(s) == F.furnish(copy.deepcopy(s))
    assert F.door_leaves(s) == F.door_leaves(copy.deepcopy(s))


@pytest.mark.parametrize("name", ["film house", "standard 0", "fixture p1"])
def test_door_leaves_stay_in_their_door_zone(name):
    spec = dict(HOUSES)[name]
    rooms = FURNISHED[name]
    by = {(r["storey"], r["name"]): r for r in rooms}
    leaves = F.door_leaves(spec, rooms)
    assert leaves
    for lf in leaves:
        r = by[(lf["storey"], lf["room"])]
        d = next(d for d in r["doors"] if d["id"] == lf["id"])
        m = _along(d)
        z = _zone(r["clear"], d["edge"], m - d["width"] / 2 - 0.08, m + d["width"] / 2 + 0.08, 0.9)
        assert _xy(lf)[0] >= z[0] - 1e-6 and _xy(lf)[2] <= z[2] + 1e-6 and _xy(lf)[1] >= z[1] - 1e-6 and _xy(lf)[3] <= z[3] + 1e-6
        for p in r["pieces"]:
            assert not _ov(p["rect"], _xy(lf))


def test_floor_finish_leaves_the_stair_hole_open():
    s = _film()
    st = s["stairs"][0]
    hole = (st["origin"][0], st["origin"][1], st["origin"][0] + st["size"][0], st["origin"][1] + st["size"][1])
    for r in F.furnish(s):
        for x in r["solids"]:
            if x["part"] in ("floor_finish", "ceiling") and x["storey"] != st["storey"] and x["part"] == "floor_finish":
                assert not _ov(_xy(x), hole), r["name"]
            if x["part"] == "ceiling" and x["storey"] == st["storey"]:
                assert not _ov(_xy(x), hole), r["name"]


def test_panos_doors_lead_somewhere():
    rooms = FURNISHED["film house"]
    names = {r["name"] for r in rooms}
    for r in rooms:
        for d in r["doors"]:
            assert d["to"] in names | {"outside", "Stair"}, (r["name"], d)
    living = next(r for r in rooms if r["type"] == "living")
    assert any(d["to"] == "outside" and d["main"] for d in living["doors"])


def test_no_red_or_yellow_in_furniture_colours():
    from tests.test_palette import warm
    cols = set(F.C.values()) | {c for _, c, j in F.FLOORS.values()} | {j for _, c, j in F.FLOORS.values()} | {F.CEILING}
    assert not [c for c in cols if warm(c.lstrip("#"))]


def test_no_house_no_rooms():
    assert F.furnish({"kind": "bridge"}) == []
    assert F.furnish(None) == []
    assert F.solids({"kind": "building", "rooms": []}) == []


@pytest.mark.parametrize("name", IDS)
def test_decor_stays_in_the_room_clear_of_doors_windows_and_furniture(name):
    """Curtains, rugs, pictures, pendants, wall cabinets, splash-backs and toilet wall tiles: inside the room, nothing
    low in front of a door, nothing over a window opening but the curtain rod above it, nothing through furniture."""
    n = 0
    for r in FURNISHED[name]:
        dec = [s for s in r["solids"] if s["piece"] == "decor"]
        if not r["clear"]:
            assert not dec
            continue
        c = r["clear"]
        for s in dec:
            n += 1
            x0, y0, x1, y1 = _xy(s)
            assert x0 >= c[0] - 1e-6 and y0 >= c[1] - 1e-6 and x1 <= c[2] + 1e-6 and y1 <= c[3] + 1e-6, (r["name"], s["part"])
            assert r["floor_z"] <= s["min"][2] and s["max"][2] <= r["ceiling_z"] + 1e-6, (r["name"], s["part"])
            for d in r["doors"]:
                depth = 0.3 if d["kind"] == "car" else 0.9
                m = _along(d)
                z = _zone(c, d["edge"], m - d["width"] / 2, m + d["width"] / 2, depth)
                if s["min"][2] - r["floor_z"] < 2.0:
                    assert not _ov(_xy(s), z), (name, r["name"], d["id"], s["part"])
            for w in r["windows"]:
                z = _zone(c, w["edge"], w["span"][0], w["span"][1], 0.3)
                lo, hi = s["min"][2] - r["floor_z"] - F.FINISH_T, s["max"][2] - r["floor_z"] - F.FINISH_T
                if _ov(_xy(s), z) and lo < w["top"] and hi > w["sill"] + 1e-6:
                    assert s["part"] in ("rug", "splash", "wall_tile", "pendant", "pendant_cord"), (name, r["name"], w["id"], s["part"])
            if s["part"] in ("rug", "splash", "wall_tile"):
                continue
            for p in r["pieces"]:
                for q in p["solids"]:
                    if _ov(_xy(s), _xy(q)):
                        assert s["min"][2] >= q["max"][2] - 1e-6 or s["max"][2] <= q["min"][2] + 1e-6, (name, r["name"], s["part"], q["part"])
    if name == "film house":
        parts = {s["part"] for r in FURNISHED[name] for s in r["solids"]}
        assert {"curtain", "rug", "picture", "pendant", "wall_cabinet", "splash", "wall_tile"} <= parts
