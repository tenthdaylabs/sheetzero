"""P1 regression set: the typical brief (30 x 40 ft facing east, ground plus one, 3 bedrooms, parking for one car, a pooja
room) and five close cousins, from saved room lists. Each must give at least one plan with no hard failure, no error and
no stair warning from the app's own rules, inside the job's time. No model calls."""
import json
import os
import time

import pytest

from shared import rules
from shared.layout import pipeline, programme as P, solver_available
from shared.layout.bridge import to_spec

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REG = json.load(open(os.path.join(ROOT, "tests", "layout_regression.json")))
pytestmark = pytest.mark.skipif(not solver_available(), reason="the optional layout solver is not installed")


def _brief(key):
    bid = key.split(":")[0]
    base = next(b for b in REG["briefs"] if b["id"] == bid.split("-")[0])
    if "-" in bid:
        base = dict(base, id=bid, rules={"pack": bid.split("-", 1)[1]})
    return base


@pytest.mark.parametrize("key", sorted(REG["room_lists"]))
def test_saved_room_list_draws(key):
    from shared.layout import solver
    raw = _brief(key)
    b, sb, bld = pipeline.site(raw)
    prog, issues, _ = P.check(REG["room_lists"][key], b)
    assert not issues
    t = time.time()
    s = solver.solve(b, prog, bld, limit_per_floor=10, n_solutions=1, deadline=time.time() + 57)
    assert s["status"] == "ok", s.get("plain")
    assert time.time() - t < 60
    links = __import__("shared.layout.openings", fromlist=["x"]).links_from_programme(prog)
    p = pipeline.finish(s["plans"][0], raw, b, links, prog["entrance"], bld, sb)
    assert p["check"]["hard_failures"] == 0, [c for c in p["check"]["checks"] if not c["pass"]]
    issues = rules.validate(to_spec(p, raw["id"], b))
    assert not [i for i in issues if i["level"] == "error"]
    assert not [i for i in issues if "stair" in i.get("code", "")]
    st = next(r for r in p["floors"][0]["rooms"] if r["type"] == "stair")
    assert st["h"] > st["w"]  # the long side runs along y, as the app draws a dog-leg stair
