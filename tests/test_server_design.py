"""The /api/design endpoints, with a fake model client. No model calls."""
import json
import os
import threading
import time
import urllib.request

import pytest

from server import server
from shared import assist

HAVE_SOLVER = __import__("shared.layout", fromlist=["solver_available"]).solver_available()
BRIEF = {"id": "t", "plot": {"width": 30, "depth": 40, "unit": "ft"}, "facing": "E", "road_width": "9m", "rules": {"pack": "telangana"},
         "floors": 1, "bedrooms": 2, "toilets": 2, "rooms": [{"type": "parking", "cars": 1}], "vastu": "none"}


@pytest.fixture()
def srv(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "PROJECTS", str(tmp_path / "projects"))
    monkeypatch.setattr(server, "KEY_FILE", str(tmp_path / "assist.key"))
    s = server.make_server(0)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s.server_address[1]
    s.shutdown()


def call(port, m, path, body=None):
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), data=json.dumps(body).encode() if body is not None else None,
                                 method=m, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def wait(port, jid, limit=120):
    t = time.time()
    while time.time() - t < limit:
        c, s = call(port, "GET", "/api/design/job/" + jid)
        if s["result"]:
            return s
        time.sleep(0.3)
    raise AssertionError("job did not end")


def test_options(srv):
    c, o = call(srv, "GET", "/api/design/options")
    assert c == 200 and {r["id"] for r in o["rule_sets"]} >= {"telangana", "custom", "none"}
    assert all(r["verified"] is False for r in o["rule_sets"]) and o["walls_mm"] == {"outer": 230, "inner": 115}
    assert o["key"] is False and o["solver"] == HAVE_SOLVER and ("install_hint" in o) == (not HAVE_SOLVER)


def test_understand_needs_a_key(srv):
    c, o = call(srv, "POST", "/api/design/understand", {"text": "a house"})
    assert c == 400 and "access key" in o["error"]


def test_understand_with_recorded_answer(srv, tmp_path, monkeypatch):
    server.write_key("sk-test-0123456789abcdef")
    a = {"reasoning": "", "plot_width": 20, "plot_depth": 30, "unit": "ft", "facing": "N", "road_width_m": 6, "floors": 1, "bedrooms": 2,
         "toilets": 1, "parking_cars": 0, "extra_rooms": [], "stair": "unknown", "rule_set": "none", "vastu": "none", "min_sizes": "unknown",
         "wall_outer_mm": 0, "wall_inner_mm": 0, "setbacks_m": {"front": -1, "rear": -1, "left": -1, "right": -1}, "notes": "", "unsure": []}
    monkeypatch.setattr(server, "make_design_client", lambda key, **kw: assist.FakeClient([a]))
    c, o = call(srv, "POST", "/api/design/understand", {"text": "2BHK on a 20x30 plot, road on the north side"})
    assert c == 200 and o["brief"]["bedrooms"] == 2 and o["brief"]["rules"] == {"pack": "none"} and "usd" in o


def test_start_refused_brief_has_ways_out(srv):
    small = dict(BRIEF, plot={"width": 20, "depth": 30, "unit": "ft"}, rooms=[{"type": "parking", "cars": 1}, {"type": "pooja"}])
    c, j = call(srv, "POST", "/api/design/start", {"brief": small, "room_list": "standard"})
    s = wait(srv, j["job"])
    assert s["stage"] == "refused" and s["result"]["ways_out"] and s["result"]["plans"] == []


def test_start_ai_without_key(srv):
    c, o = call(srv, "POST", "/api/design/start", {"brief": BRIEF, "room_list": "ai"})
    assert c == 400


@pytest.mark.skipif(not HAVE_SOLVER, reason="the optional layout solver is not installed")
def test_design_and_use_this_plan(srv):
    c, j = call(srv, "POST", "/api/design/start", {"brief": BRIEF, "room_list": "standard"})
    s = wait(srv, j["job"])
    assert s["stage"] == "done" and all(x["done"] for x in s["stages"])
    r = s["result"]
    p = r["plans"][0]
    assert set(p) >= {"id", "title", "floors", "facts", "checks", "relaxed", "solver_seconds", "footprint_m", "built_up_m2"}
    assert p["checks"]["failures"] == 0
    c, u = call(srv, "POST", "/api/design/use", {"job": j["job"], "plan": p["id"], "name": "My house"})
    assert c == 200
    c, d = call(srv, "GET", "/api/projects/" + u["project"])
    assert c == 200 and not [i for i in d["issues"] if i["level"] == "error"]
