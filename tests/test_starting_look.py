"""The starting look of a designed house: app edit operations in the log, one undo step each, three palettes for three plans."""
import json
import os
import threading
import urllib.request

import pytest

from server import server
from shared import edits, look, rules
from shared.layout import starting_look
from shared.layout.bridge import to_spec

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "design", "plans_standard.json")


def spec_of(i=0):
    return to_spec(json.load(open(FIX, encoding="utf-8"))[i], "t", None)


def test_three_plans_three_palettes():
    assert [starting_look.palette_for(p) for p in ("p1", "p2", "p3")] == ["green_stone", "slate_white", "sand_charcoal"]
    assert starting_look.palette_for("odd") in starting_look.PALETTES


def test_every_step_applies_and_undoes():
    spec = spec_of()
    assert len(spec["storeys"]) == 2
    log = edits.sync(edits.new_log(), spec)
    new, log, rep = starting_look.apply(spec, log, "green_stone")
    assert rep["skipped"] == [] and len(rep["applied"]) + len(rep["already"]) == 5 and rep["name"] == "Deep green and stone"
    L = look.summary(new)
    cols = {p["name"]: p["colour"] for p in L["parts"]}
    pal = next(p for p in look.PALETTES if p["id"] == "green_stone")
    assert all(cols[k] == v for k, v in pal["colours"].items())
    assert L["sunshades"]["on"] and L["bands"]["on"] and L["canopy"]["on"]
    assert not [i for i in rules.validate(new) if i["level"] == "error"]
    s = new
    for _ in rep["applied"]:
        r = edits.undo(log, s)
        assert r["ok"]
        log, s = r["log"], r["spec"]
    assert edits.stable_dump(s) == edits.stable_dump(spec)


def test_a_refused_step_is_skipped_and_the_rest_apply():
    spec = spec_of()
    spec["storeys"] = spec["storeys"][:1]
    spec["walls"] = [w for w in spec["walls"] if w["storey"] == "GF"]
    spec["rooms"] = [r for r in spec["rooms"] if r["storey"] == "GF"]
    ids = {w["id"] for w in spec["walls"]}
    spec["openings"] = [o for o in spec["openings"] if o["wall"] in ids]
    spec["stairs"] = []
    ops = starting_look.operations(spec, "slate_white")
    assert "set_bands" not in [o["op"] for o in ops]
    spec["openings"] = [o for o in spec["openings"] if not o["fill"].get("main")]  # no main door: the canopy is refused
    new, log, rep = starting_look.apply(spec, edits.sync(edits.new_log(), spec), "slate_white")
    assert [s["op"] for s in rep["skipped"]] == ["set_canopy"] and len(rep["applied"]) + len(rep["already"]) == 3


@pytest.fixture()
def srv(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "PROJECTS", str(tmp_path / "projects"))
    monkeypatch.setattr(server, "KEY_FILE", str(tmp_path / "assist.key"))
    s = server.make_server(0)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s.server_address[1]
    s.shutdown()


def test_use_this_plan_applies_the_look_in_the_log(srv):
    server.DESIGN_JOBS["t1"] = {"id": "t1", "created": 9e18, "specs": {"p2": spec_of(1)}}
    req = urllib.request.Request("http://127.0.0.1:%d/api/design/use" % srv, data=json.dumps({"job": "t1", "plan": "p2", "name": "My house"}).encode(),
                                 method="POST", headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        out = json.loads(r.read())
    assert out["look"]["palette"] == "slate_white" and not out["look"]["skipped"]
    with urllib.request.urlopen("http://127.0.0.1:%d/api/projects/%s/edits" % (srv, out["project"])) as r:
        log = json.loads(r.read())
    assert [e["op"]["op"] for e in log["entries"] if e["kind"] == "edit"][:2] == ["apply_palette", "set_wall_colour"]
    assert log["can_undo"]


@pytest.mark.parametrize("i", range(len(json.load(open(FIX, encoding="utf-8")))))
def test_canopy_clear_of_the_sunshades(i):
    spec = spec_of(i)
    new, log, rep = starting_look.apply(spec, edits.sync(edits.new_log(), spec), "green_stone")
    L = look.summary(new)
    side = L["canopy"]["side_overhang"]
    main = next(o for o in new["openings"] if o["fill"].get("main"))
    lo, hi = main["offset"] - side, main["offset"] + main["width"] + side
    for o in new["openings"]:
        if o["wall"] == main["wall"] and o["fill"]["type"] == "window":
            a, b = o["offset"] - 0.15, o["offset"] + o["width"] + 0.15
            assert b <= lo or a >= hi, "a sunshade runs into the canopy"
