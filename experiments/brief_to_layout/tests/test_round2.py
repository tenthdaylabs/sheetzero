import copy

import pytest

pytest.importorskip("ortools", reason="the optional layout solver is not installed (requirements-design.txt)", exc_type=ImportError)

from b2l import brief as B, feasibility, pipeline, solver
from b2l.model_client import FakeClient
from b2l.routes import route_a
from b2l.scores import scores
from checker import check
from shared.layout_check.check import clear_dims
from test_solver_checker import RAW, PROG


def _plan():
    out = pipeline.from_programme(RAW, copy.deepcopy(PROG), limit_per_floor=10, n_solutions=1)
    assert out["plans"], out
    return out["plans"][0]


# 1. walls
def test_brief_reads_its_own_walls():
    raw = dict(RAW, walls={"outer": "200mm", "inner": "100mm"})
    b = B.load(raw)
    assert (b["wall_out"], b["wall_in"]) == (200, 100)
    assert (B.load(RAW)["wall_out"], B.load(RAW)["wall_in"]) == (230, 115)


def test_clear_sizes_take_half_walls():
    fp = {"x": 0, "y": 0, "w": 6000, "h": 8000}
    corner = {"x": 0, "y": 0, "w": 3000, "h": 3000}
    inner = {"x": 3000, "y": 3000, "w": 2000, "h": 2000}
    assert clear_dims(corner, fp, 230, 115) == (3000 - 115 - 57.5, 3000 - 115 - 57.5)
    assert clear_dims(inner, fp, 230, 115) == (2000 - 115, 2000 - 115)


def test_plan_keeps_outer_faces_inside_and_passes():
    p = _plan()
    assert p["walls"]["outer"] == 230 and p["check"]["hard_failures"] == 0
    assert p["footprint"]["x"] - 115 >= p["buildable"]["x"]


def test_checker_fails_outer_face_in_the_setback():
    p = _plan()
    p.pop("check")
    shift = p["footprint"]["y"] - p["buildable"]["y"]  # move the centre line onto the setback line
    p["footprint"]["y"] -= shift
    for fl in p["floors"]:
        for r in fl["rooms"]:
            r["y"] -= shift
        for o in fl["doors"] + fl["windows"]:
            o["y1"] -= shift
            o["y2"] -= shift
    res = {c["id"]: c for c in check(p, RAW)["checks"]}
    assert not res["inside_buildable"]["pass"]


def test_checker_wants_the_wall_convention_of_the_brief():
    p = _plan()
    p.pop("check")
    res = {c["id"]: c for c in check(p, dict(RAW, walls={"outer": "200mm", "inner": "100mm"}))["checks"]}
    assert not res["wall_convention"]["pass"]


def test_block_walls_brief_draws():
    raw = dict(RAW, walls={"outer": "200mm", "inner": "100mm"})
    out = pipeline.from_programme(raw, copy.deepcopy(PROG), limit_per_floor=10, n_solutions=1)
    assert out["plans"] and out["plans"][0]["check"]["hard_failures"] == 0
    assert out["plans"][0]["walls"]["outer"] == 200


# 2. feasibility before any model call
SMALL = {"id": "s", "plot": {"width": 20, "depth": 30, "unit": "ft"}, "facing": "N", "road_width": "9m", "rules": {"pack": "telangana"},
         "floors": 1, "bedrooms": 2, "toilets": 2, "rooms": [{"type": "parking", "cars": 1}, {"type": "pooja"}]}


def test_too_small_plot_is_answered_without_a_model_call(tmp_path):
    b, sb, bld = pipeline.site(SMALL)
    fz = feasibility.check(b, bld)
    assert fz and fz["numbers"]["need_m2"] > fz["numbers"]["available_m2"]
    assert any(w.startswith("add a first floor") for w in fz["ways_out"])
    assert any("minimum sizes off" in w for w in fz["ways_out"])
    fake = FakeClient([])
    out = route_a(SMALL, fake, str(tmp_path))
    assert out["status"] == "conflict" and not fake.calls and out["conflicts"][0]["name"] == "brief:too_small"


def test_roomy_plot_passes_the_feasibility_check():
    b, sb, bld = pipeline.site(dict(SMALL, plot={"width": 40, "depth": 60, "unit": "ft"}))
    assert feasibility.check(b, bld) is None


# 4. short plain conflicts
def test_conflicts_are_short_and_plain():
    prog = copy.deepcopy(PROG)
    for r in prog["rooms"]:
        if r["id"] == "kitchen":
            r["area_min_m2"], r["area_max_m2"] = 3.0, 4.0
    s = pipeline.from_programme(RAW, prog, limit_per_floor=10, n_solutions=1)["solve"]
    assert s["status"] == "conflict" and 1 <= len(s["plain"]) <= 4
    assert any("kitchen" in x for x in s["plain"])
    long = solver.explain(["area:a", "area:b", "link:a|b", "aspect:a", "outside:b", "min_size:a"], {}, {"rooms": []})
    assert len(long) == 4


# 5. never nothing
def test_a_timeout_still_says_something():
    b, sb, bld = pipeline.site(RAW)
    from b2l import programme as P
    prog, issues, _ = P.check(copy.deepcopy(PROG), b)
    s = solver.solve(b, prog, bld, limit_per_floor=0.001, n_solutions=1, core_check=False)
    assert s["status"] in ("ok", "conflict", "timeout")
    assert s["plans"] or s.get("plain")


# 6. openings
def test_checker_catches_overlapping_openings():
    p = _plan()
    p.pop("check")
    fl = p["floors"][0]
    main = next(d for d in fl["doors"] if d.get("main"))
    fl["windows"].append(dict(main, room=main["a"], side="front"))
    res = {c["id"]: c for c in check(p, RAW)["checks"]}
    assert not res["openings_fit"]["pass"]


# 7. soft scores
def test_bedroom_through_bedroom_is_scored():
    plan = {"entrance": "liv", "floors": [{"level": 0, "rooms": [
        {"id": "liv", "type": "living", "x": 0, "y": 0, "w": 4000, "h": 4000},
        {"id": "b1", "type": "bedroom", "x": 4000, "y": 0, "w": 3000, "h": 4000},
        {"id": "b2", "type": "bedroom", "x": 7000, "y": 0, "w": 3000, "h": 4000}],
        "doors": [{"a": "liv", "b": "b1"}, {"a": "b1", "b": "b2"}, {"a": "liv", "b": "outside"}]}]}
    sc = scores(plan)
    assert sc["bedrooms_through_bedroom_or_kitchen"] == ["0:b2"] and sc["living_at_entrance"]
