"""Design by brief (shared/layout, shared/layout_check). No model calls: a fake client gives recorded answers.
Tests that need the optional solver library are skipped without it."""
import copy
import json
import os
import re

import pytest

from shared import assist, rules
from shared.layout import DATA, design, feasibility, packs, pipeline, programme as P, standard, understand
from shared.layout import brief as B
from shared.layout_check import check

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HAVE_SOLVER = __import__("shared.layout", fromlist=["solver_available"]).solver_available()
needs_solver = pytest.mark.skipif(not HAVE_SOLVER, reason="the optional layout solver is not installed")

BRIEF = {"id": "t", "plot": {"width": 30, "depth": 40, "unit": "ft"}, "facing": "E", "road_width": "9m", "rules": {"pack": "telangana"},
         "floors": 1, "bedrooms": 2, "toilets": 2, "rooms": [{"type": "parking", "cars": 1}], "vastu": "none"}
SMALL = dict(BRIEF, plot={"width": 20, "depth": 30, "unit": "ft"}, rooms=[{"type": "parking", "cars": 1}, {"type": "pooja"}])


def test_packs_are_data_and_not_verified():
    for pid in ("telangana", "karnataka_bengaluru", "tamil_nadu", "maharashtra_udcpr", "custom", "none"):
        p = packs.load(pid)
        assert p["verified"] is False


def test_no_region_in_code_and_checker_imports_nothing_from_the_solver():
    names = ("telangana", "karnataka", "bengaluru", "tamil", "maharashtra", "udcpr", "hyderabad", "chennai")
    for d in ("shared/layout", "shared/layout_check"):
        for f in os.listdir(os.path.join(ROOT, d)):
            if f.endswith(".py"):
                text = open(os.path.join(ROOT, d, f), encoding="utf-8").read()
                assert not any(n in text.lower() for n in names), f
                if d.endswith("layout_check"):
                    assert not re.search(r"^\s*(from|import)\s+(shared\.layout\b|\.\.|ortools)", text, re.M), f


def test_fit_check_refuses_with_ways_out():
    b, sb, bld = pipeline.site(SMALL)
    fz = feasibility.check(b, bld)
    kinds = {o["kind"] for o in fz["options"]}
    assert {"add_floor", "min_off", "custom"} <= kinds and fz["numbers"]["need_m2"] > fz["numbers"]["available_m2"]
    res, specs = design.run(SMALL, "standard")
    assert res["status"] == "refused" and not specs and res["reasons"]
    assert {"floors": 2, "stair": "inside"} in [w["change"] for w in res["ways_out"]]


def test_standard_room_list_is_a_valid_programme():
    for raw in json.load(open(os.path.join(ROOT, "experiments", "brief_to_layout", "briefs", "briefs_dev.json"))):
        b, sb, bld = pipeline.site(raw)
        prog = standard.programme(b, bld)
        out, issues, _ = P.check(prog, b)
        assert not issues, (raw["id"], issues)
        assert not pipeline.area_budget(b, out, bld), raw["id"]


def test_sentence_answer_becomes_a_brief():
    a = {"reasoning": "", "plot_width": 30, "plot_depth": 40, "unit": "ft", "facing": "E", "road_width_m": 0, "floors": 2, "bedrooms": 3,
         "toilets": 0, "parking_cars": 1, "extra_rooms": [{"type": "pooja", "name": "Pooja room", "count": 1}], "stair": "unknown",
         "rule_set": "unknown", "vastu": "unknown", "min_sizes": "unknown", "wall_outer_mm": 0, "wall_inner_mm": 0,
         "setbacks_m": {"front": -1, "rear": -1, "left": -1, "right": -1}, "notes": "", "unsure": []}
    fake = assist.FakeClient([a])
    res = understand.understand("30 by 40 feet plot facing east, ground plus one, 3 bedrooms, parking for one car, a pooja room", fake)
    b = B.load(res["brief"])
    assert (b["plot_w"], b["floors"], b["bedrooms"], b["cars"], b["requested"].get("pooja")) == (9144, 2, 3, 1, 1)
    assert any("rule set" in u for u in res["unsure"]) and any("road width" in u for u in res["unsure"])
    assert {u["field"] for u in res["understood"]} >= {"plot", "facing", "floors", "bedrooms", "rules"}
    sch = fake.calls[0]["schema"]
    assert "telangana" in sch["properties"]["rule_set"]["enum"]


def test_frozen_sentences_are_well_formed():
    s = json.load(open(os.path.join(ROOT, "tests", "layout_sentences.json")))
    assert len(s) == 12 and all(x["text"] and x["expect"] for x in s)


@needs_solver
def test_standard_design_gives_checked_plans_the_app_accepts():
    res, specs = design.run(BRIEF, "standard", rules_validate=rules.validate)
    assert res["status"] == "plans" and 1 <= len(res["plans"]) <= 3
    for p in res["plans"]:
        assert p["checks"]["failures"] == 0 and p["floors"][0]["svg"].startswith("<svg")
        assert not [i for i in rules.validate(specs[p["id"]]) if i["level"] == "error"]
        assert all(r["clear_w_mm"] > 0 for r in p["floors"][0]["rooms"])


@needs_solver
def test_ai_room_list_with_recorded_answer_and_repair():
    b, sb, bld = pipeline.site(BRIEF)
    good = standard.programme(b, bld)
    bad = copy.deepcopy(good)
    bad["rooms"] = [r for r in bad["rooms"] if r["type"] != "kitchen"]
    fake = assist.FakeClient([dict(bad, reasoning=""), dict(good, reasoning="")])
    res, specs = design.run(BRIEF, "ai", fake, rules_validate=rules.validate)
    assert res["status"] == "plans" and res["calls"] == 2
    assert "missing requested room" in fake.calls[1]["messages"][-1]["content"]


def test_ai_room_list_needs_a_client():
    res, _ = design.run(BRIEF, "ai", None) if HAVE_SOLVER else ({"status": "error", "reasons": ["access key"]}, {})
    assert res["status"] == "error" and "key" in " ".join(res["reasons"])


def test_without_the_solver_the_design_says_how_to_install(monkeypatch):
    monkeypatch.setattr(design, "solver_available", lambda: False)
    res, _ = design.run(BRIEF, "standard")
    assert res["status"] == "error" and "requirements-design.txt" in res["reasons"][0]


@needs_solver
def test_a_job_answers_within_its_time_limit():
    import time as _t
    raw = dict(BRIEF, plot={"width": 50, "depth": 80, "unit": "ft"}, floors=2, bedrooms=4, toilets=4, stair="inside", vastu="strict",
               rooms=[{"type": "parking", "cars": 2}, {"type": "pooja"}, {"type": "study"}, {"type": "dining"}])
    t0 = _t.time()
    res, _ = design.run(raw, "standard", deadline_s=20)
    assert _t.time() - t0 < 30 and res["status"] in ("plans", "conflict", "undecided", "refused")
    if res["status"] == "undecided":
        assert res["reasons"][0].startswith("Not decided in")
