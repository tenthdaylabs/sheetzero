"""Plan card pictures are the app's own plan drawing of the project spec, in the brief's units, plus the site plan."""
import json
import os

from server import server
from shared.layout.bridge import to_spec

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "design", "plans_standard.json")


def test_cards_use_the_apps_drawings():
    plan = json.load(open(FIX, encoding="utf-8"))[0]
    spec = to_spec(plan, "t", None)
    res = {"plans": [{"id": "p1", "title": "Plan 1", "floors": [{"level": 0, "svg": "old"}, {"level": 1, "svg": "old"}]}]}
    server.card_pictures(res, {"p1": spec}, {"plot": {"width": 30, "depth": 40, "unit": "ft"}})
    p = res["plans"][0]
    assert all(f["svg"].startswith("<svg") for f in p["floors"])
    names = {r["name"] for r in spec["rooms"] if r["storey"] == "GF"}
    assert all(n in p["floors"][0]["svg"] for n in names)
    assert "Plan 1" in p["floors"][0]["svg"] and "'" in p["floors"][0]["svg"]  # the title, and feet and inches
    assert p["plot_svg"].startswith("<svg")


def test_a_plan_without_a_spec_keeps_its_picture():
    res = {"plans": [{"id": "p9", "title": "Plan 9", "floors": [{"level": 0, "svg": "old"}]}]}
    server.card_pictures(res, {}, {})
    assert res["plans"][0]["floors"][0]["svg"] == "old" and "plot_svg" not in res["plans"][0]
