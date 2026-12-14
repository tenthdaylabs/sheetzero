import copy

import pytest

pytest.importorskip("ortools", reason="the optional layout solver is not installed (requirements-design.txt)", exc_type=ImportError)
import os
import re

from b2l import pipeline
from checker import check

RAW = {"id": "t", "plot": {"width": 30, "depth": 40, "unit": "ft"}, "facing": "E", "road_width": "9m", "rules": {"pack": "telangana"},
       "floors": 1, "bedrooms": 2, "toilets": 2, "rooms": [{"type": "parking", "cars": 1}, {"type": "sitout"}], "vastu": "prefer"}


def R(i, t, f, lo, hi, adj, side="any"):
    return dict(id=i, type=t, name=i, floor=f, area_min_m2=lo, area_max_m2=hi, adjacent_to=adj, zone="public", outside_wall=False, preferred_side=side)


PROG = {"entrance": "sitout", "rooms": [
    R("sitout", "sitout", 0, 1.8, 5, ["living"]), R("park", "parking", 0, 13.4, 16, [], "front"),
    R("living", "living", 0, 10.5, 16, ["sitout", "kitchen", "pass"]), R("kitchen", "kitchen", 0, 5.6, 8, ["living"]),
    R("pass", "passage", 0, 1.4, 5, ["living", "bed1", "bed2", "t2"]), R("bed1", "bedroom", 0, 8.5, 13, ["pass", "t1"]),
    R("t1", "toilet", 0, 3.3, 4.5, ["bed1"]), R("bed2", "bedroom", 0, 8.5, 11, ["pass"]), R("t2", "toilet", 0, 3.3, 4.5, ["pass"])]}


def test_solver_draws_a_plan_that_the_checker_passes():
    out = pipeline.from_programme(RAW, copy.deepcopy(PROG), limit_per_floor=10, n_solutions=2)
    assert out["solve"]["status"] == "ok"
    assert out["plans"][0]["check"]["hard_failures"] == 0, [c for c in out["plans"][0]["check"]["checks"] if not c["pass"]]
    if len(out["plans"]) > 1:
        a, b = out["plans"][0], out["plans"][1]
        assert [(r["x"], r["y"]) for r in a["floors"][0]["rooms"]] != [(r["x"], r["y"]) for r in b["floors"][0]["rooms"]]


def test_impossible_brief_returns_true_named_conflicts():
    prog = copy.deepcopy(PROG)
    for r in prog["rooms"]:
        if r["id"] == "kitchen":
            r["area_min_m2"], r["area_max_m2"] = 3.0, 4.0  # below the national 5.0 m2
    out = pipeline.from_programme(RAW, prog, limit_per_floor=10, n_solutions=1)
    s = out["solve"]
    assert s["status"] == "conflict"
    names = {c["name"] for c in s["conflicts"]}
    assert {"area:kitchen", "min_size:kitchen"} <= names and len(names) <= 4
    assert s["conflict_true"] is True


def test_too_big_programme_is_refused_by_the_area_budget():
    prog = copy.deepcopy(PROG)
    prog["rooms"][2]["area_min_m2"], prog["rooms"][2]["area_max_m2"] = 60, 70
    out = pipeline.from_programme(RAW, prog, n_solutions=1)
    assert out["solve"] is None and any(i.startswith("area budget: floor 0") for i in out["programme_issues"])


def _plan():
    out = pipeline.from_programme(RAW, copy.deepcopy(PROG), limit_per_floor=10, n_solutions=1)
    p = out["plans"][0]
    p.pop("check")
    return p


def test_checker_catches_overlap_gap_missing_room_and_toilet_door():
    p = _plan()
    rooms = p["floors"][0]["rooms"]
    bad = copy.deepcopy(p)
    bad["floors"][0]["rooms"] = [r for r in rooms if r["type"] != "kitchen"]
    res = {c["id"]: c for c in check(bad, RAW)["checks"]}
    assert not res["rooms_present"]["pass"] and not res["no_gap"]["pass"]
    bad = copy.deepcopy(p)
    bad["floors"][0]["rooms"][0]["w"] += 500
    res = {c["id"]: c for c in check(bad, RAW)["checks"]}
    assert not res["no_overlap"]["pass"] or not res["no_gap"]["pass"]
    bad = copy.deepcopy(p)
    t = next(r for r in bad["floors"][0]["rooms"] if r["type"] == "toilet")
    k = next(r for r in bad["floors"][0]["rooms"] if r["type"] == "kitchen")
    bad["floors"][0]["doors"].append({"a": t["id"], "b": k["id"], "x1": 0, "y1": 0, "x2": 1, "y2": 0, "width": 750})
    res = {c["id"]: c for c in check(bad, RAW)["checks"]}
    assert not res["toilet_door"]["pass"]


def test_checker_moves_footprint_into_setback():
    p = _plan()
    p["footprint"]["y"] -= 500
    for r in p["floors"][0]["rooms"]:
        r["y"] -= 500
    res = {c["id"]: c for c in check(p, RAW)["checks"]}
    assert not res["inside_buildable"]["pass"]


def test_checker_shares_no_code_with_the_solver():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for f in os.listdir(os.path.join(root, "checker")):
        if f.endswith(".py"):
            text = open(os.path.join(root, "checker", f), encoding="utf-8").read()
            assert not re.search(r"^\s*(from|import)\s+(b2l|ortools)", text, re.M), f
            assert "from .." not in text
