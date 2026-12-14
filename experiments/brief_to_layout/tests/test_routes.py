import copy

import pytest

pytest.importorskip("ortools", reason="the optional layout solver is not installed (requirements-design.txt)", exc_type=ImportError)
import json

from b2l.model_client import FakeClient, _scrub, Budget, StopBatch
from b2l.routes import route_a, route_b
from test_solver_checker import RAW, PROG

import pytest


def test_route_a_repairs_after_named_conflict(tmp_path):
    bad = copy.deepcopy(PROG)
    for r in bad["rooms"]:
        if r["id"] == "kitchen":
            r["area_min_m2"], r["area_max_m2"] = 3.0, 4.0
    good = copy.deepcopy(PROG)
    fake = FakeClient([dict(bad, reasoning="first", notes=""), dict(good, reasoning="fixed kitchen", notes="")])
    out = route_a(RAW, fake, str(tmp_path), n_solutions=1)
    assert out["status"] == "pass" and len(out["calls"]) == 2
    repair = fake.calls[1][-1]["content"]
    assert "min_size:kitchen" in repair and "area:kitchen" in repair
    assert len(list(tmp_path.iterdir())) == 2


def test_route_b_sends_checker_failures_back(tmp_path):
    drawing = {"reasoning": "", "entrance": "living", "notes": "", "links": [],
               "footprint": {"x": 1000, "y": 1500, "w": 7100, "h": 9600},
               "floors": [{"level": 0, "rooms": [{"id": "living", "type": "living", "name": "Living", "x": 1000, "y": 1500, "w": 7100, "h": 9600}]}]}
    fake = FakeClient([drawing, drawing])
    out = route_b(RAW, fake, str(tmp_path), max_repairs=1)
    assert out["status"] == "fail" and len(out["calls"]) == 2
    assert "rooms_present" in fake.calls[1][-1]["content"]


def test_scrub_removes_key_pieces():
    key = "sk-or-v1-abcdefghijklmnopqrstuvwxyz0123456789"
    assert key[-12:] not in _scrub("x" + key[-12:] + "y", key)


def test_budget_stops_before_cap(tmp_path):
    b = Budget(str(tmp_path / "s.json"), day_cap=0.10, total_cap=1.0, batch_cap=0.05)
    b.allow(0.01)
    b.add(0.045)
    with pytest.raises(StopBatch):
        b.allow(0.01)
