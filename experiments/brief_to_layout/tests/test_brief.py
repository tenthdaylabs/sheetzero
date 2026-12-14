import pytest

from b2l import brief as B
from b2l.units import to_mm, UnitError
from b2l import programme as P


def test_lengths():
    assert to_mm(30, "ft") == 9144
    assert to_mm("30'6\"") == 9296
    assert to_mm("9.14 m") == 9140
    assert to_mm("9140mm") == 9140
    with pytest.raises(UnitError):
        to_mm(30)


def test_brief_in_feet_and_metres_agree():
    a = B.load({"plot": {"width": "30ft", "depth": "40ft"}, "facing": "N", "rules": {"pack": "none"}, "bedrooms": 2})
    b = B.load({"plot": {"width": 9.144, "depth": 12.192, "unit": "m"}, "facing": "N", "rules": {"pack": "none"}, "bedrooms": 2})
    assert (a["plot_w"], a["plot_d"]) == (b["plot_w"], b["plot_d"])


def test_brief_problems_are_listed():
    with pytest.raises(B.BriefError) as e:
        B.load({"plot": {"width": 30}, "facing": "Q", "floors": 3, "bedrooms": -1, "vastu": "maybe"})
    assert len(e.value.problems) >= 5


def test_requested_rooms_and_cars():
    b = B.load({"plot": {"width": 30, "depth": 40, "unit": "ft"}, "facing": "E", "rules": {"pack": "none"}, "bedrooms": 3, "toilets": 2,
                "rooms": [{"type": "parking", "cars": 2}, {"type": "office", "name": "Home office"}]})
    assert b["requested"] == {"living": 1, "kitchen": 1, "bedroom": 3, "toilet": 2, "parking": 1, "office": 1}
    assert b["cars"] == 2 and b["names"]["office"] == ["Home office"]


def _room(i, t, f=0, adj=(), lo=8, hi=12):
    return {"id": i, "type": t, "name": i, "floor": f, "area_min_m2": lo, "area_max_m2": hi, "adjacent_to": list(adj), "zone": "public",
            "outside_wall": False, "preferred_side": "any"}


def test_programme_missing_room_and_bad_door_are_reported():
    b = B.load({"plot": {"width": 30, "depth": 40, "unit": "ft"}, "facing": "E", "rules": {"pack": "none"}, "bedrooms": 2})
    prog = {"entrance": "living", "rooms": [_room("living", "living", adj=["kitchen", "bed1"]), _room("kitchen", "kitchen", adj=["t1"]),
                                             _room("bed1", "bedroom"), _room("t1", "toilet", adj=["bed1"])]}
    _, issues, _ = P.check(prog, b)
    text = " ".join(issues)
    assert "missing requested room" in text and "bedroom" in text
    assert "may not share a door" in text


def test_programme_reachability_and_stair_rooms():
    b = B.load({"plot": {"width": 30, "depth": 40, "unit": "ft"}, "facing": "E", "rules": {"pack": "none"}, "bedrooms": 1, "floors": 2})
    prog = {"entrance": "living", "rooms": [_room("living", "living", adj=["kitchen", "stair1"]), _room("kitchen", "kitchen"),
                                             _room("stair1", "passage", 0), _room("t0", "toilet", adj=["living"]),
                                             _room("bed1", "bedroom", 1), _room("t1", "toilet", 1, adj=["bed1"])]}
    out, issues, fixes = P.check(prog, b)
    assert any("stair" in f for f in fixes)
    assert "stair" in [r for r in out["rooms"] if r["id"] == "living"][0]["adjacent_to"]
    assert any("bed1 cannot be reached" in i for i in issues)
