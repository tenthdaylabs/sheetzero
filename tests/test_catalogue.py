"""The catalogue of procedural objects (shared/catalogue.py), for the picture only, not part of the design.
The data-level acceptance gate lives here too: the solids, volumes, bounds, quantities, rules and DXF of a spec are
the same with and without spec["placed"]. The engine build proves the same for the model file and the day stills."""
import copy
import json
import os

import pytest

from shared import catalogue as cat
from shared import dxf, generate, quantities, rules, solids

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _film():
    return json.load(open(os.path.join(ROOT, "tests", "fixtures", "inside", "film_house_spec.json"), encoding="utf-8"))


def _box_house():
    return generate.generate("building", {})


HOUSES = [("film", _film()), ("generated", _box_house())]
ITEMS = cat.catalogue()
IDS = [it["id"] for it in ITEMS]


def test_catalogue_shape():
    assert ITEMS and len(IDS) == len(set(IDS))            # ids are unique
    cats = set(cat.categories())
    for it in ITEMS:
        assert set(it) == {"id", "name", "category", "tags", "size", "footprint"}
        assert it["category"] in cats
        assert it["name"] and isinstance(it["tags"], list) and it["tags"]
        w, d, h = it["size"]
        assert w > 0 and d > 0 and h > 0
        assert it["footprint"] == [w, d]


def test_categories_present():
    # the India-relevant pieces the brief asked for are all there
    for need in ("ceiling_fan", "split_ac", "shoe_rack", "water_dispenser"):
        assert need in IDS
    for c in ("seating", "tables", "beds", "storage", "kitchen", "bath", "lighting", "appliances", "decor", "plants"):
        assert any(it["category"] == c for it in ITEMS)


@pytest.mark.parametrize("iid", IDS)
def test_solids_local_and_centred(iid):
    ss = cat.solids(iid)
    assert ss
    xs = [c for b in ss for c in (b["min"][0], b["max"][0])]
    ys = [c for b in ss for c in (b["min"][1], b["max"][1])]
    zs = [c for b in ss for c in (b["min"][2], b["max"][2])]
    for b in ss:
        assert b["kind"] == "context" and b["shape"] == "box"
        assert all(b["min"][k] <= b["max"][k] for k in range(3))
    assert abs(min(xs) + max(xs)) < 1e-3 and abs(min(ys) + max(ys)) < 1e-3     # footprint centred on the origin
    assert abs(min(zs)) < 1e-3                                                  # sits on the floor


def test_bad_id_is_empty():
    assert cat.solids("no_such_object") == []
    assert cat.icon("no_such_object")                 # still returns a (fallback) svg


def test_icon_is_svg():
    assert cat.icon("sofa_3seat").startswith("<svg")


def _placed_spec(spec):
    s = copy.deepcopy(spec)
    st = s["storeys"][0]["name"]
    s["placed"] = [{"id": "sofa_3seat", "storey": st, "pos": [3.0, 2.0], "yaw": 90},
                   {"id": "ceiling_fan", "storey": st, "pos": [2.0, 2.5], "yaw": 0},
                   {"id": "floor_plant", "storey": st, "pos": [1.0, 1.0], "yaw": 45}]
    return s


def test_placed_solids_carry_transform():
    spec = _placed_spec(_film())
    ps = cat.placed_solids(spec)
    assert ps
    assert {p["element"].split(":")[0] for p in ps} == {"placed"}
    first = ps[0]
    for k in ("pos", "yaw", "base_z", "storey", "index"):
        assert k in first
    assert first["element"] == "placed:0:sofa_3seat"
    base = spec["storeys"][0]["elevation"] + 0.01            # floor finish
    assert abs(first["base_z"] - base) < 1e-6


def test_placed_solids_skips_bad_entries():
    spec = _film()
    st = spec["storeys"][0]["name"]
    spec["placed"] = ["notadict", {"id": "nope", "storey": st, "pos": [0, 0]},
                      {"id": "sofa_3seat", "storey": "NOPE", "pos": [0, 0]},
                      {"id": "sofa_3seat", "storey": st, "pos": [0]},
                      {"id": "sofa_3seat", "storey": st, "pos": [1, 1], "yaw": 10}]
    ps = cat.placed_solids(spec)
    assert ps and {p["index"] for p in ps} == {4}           # only the one good entry, at its original index


def test_no_placed_is_empty():
    assert cat.placed_solids(_film()) == []
    assert cat.placed_solids({}) == []


# ---------------------------------------------------------------- the acceptance gate, at the Python level
@pytest.mark.parametrize("name,spec", HOUSES, ids=[h[0] for h in HOUSES])
def test_placed_changes_no_measured_number(name, spec):
    """Adding spec["placed"] must not change the solids, volumes, bounds, quantities, rules or DXF of the design."""
    plain = copy.deepcopy(spec)
    withp = _placed_spec(spec)
    assert cat.placed_solids(withp)                         # there really are placed objects

    sl0 = solids.solids(plain)
    sl1 = solids.solids(withp)
    assert sl0 == sl1
    assert solids.volumes(sl0) == solids.volumes(sl1)
    assert solids.bounds(sl0) == solids.bounds(sl1)
    assert rules.validate(plain) == rules.validate(withp)
    assert quantities.quantities(plain) == quantities.quantities(withp)
    assert dxf.dxf(plain, None) == dxf.dxf(withp, None)
