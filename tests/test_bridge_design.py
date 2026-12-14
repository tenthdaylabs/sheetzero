"""From a checked plan to a project: nothing dropped, every room that can have a window has one, the main door on the road."""
import copy
import glob
import json
import os

import pytest

from shared import rules
from shared.layout.bridge import to_spec

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = os.path.join(ROOT, "tests", "fixtures", "design", "plans_standard.json")
RESULTS = os.path.join(ROOT, "experiments", "brief_to_layout", "results")
SIDE = {"front": "S", "rear": "N", "left": "W", "right": "E"}


def saved_plans():
    out = [("standard %d" % i, p) for i, p in enumerate(json.load(open(FIX, encoding="utf-8")))]
    for f in sorted(glob.glob(os.path.join(RESULTS, "*", "*.json"))):
        try:
            d = json.load(open(f, encoding="utf-8"))
        except ValueError:
            continue
        if isinstance(d, dict):
            for i, p in enumerate(d.get("plans") or []):
                if isinstance(p, dict) and "setbacks" in p and "floors" in p:
                    out.append(("%s plan %d" % (os.path.relpath(f, RESULTS), i + 1), p))
    return out


PLANS = saved_plans()


def counts(plan, spec):
    """(doors, windows) in the plan and in the project. A parking's vehicle door and a balcony's open side become arches."""
    doors = sum(len(fl.get("doors", [])) for fl in plan["floors"])
    wins = sum(len(fl.get("windows", [])) for fl in plan["floors"])
    sd = sum(1 for o in spec["openings"] if o["fill"]["type"] == "door" or (o["fill"]["type"] == "arch" and o["sill"] == 0))
    return (doors, wins), (sd, len(spec["openings"]) - sd)


def windowless(spec):
    """Habitable rooms and kitchens with 0.3 m or more on an outside wall but no window on it."""
    out = []
    ext = [w for w in spec["walls"] if w["type"] == "ext"]
    for r in spec["rooms"]:
        if r["usage"] not in ("habitable", "kitchen"):
            continue
        xs, ys = [p[0] for p in r["polygon"]], [p[1] for p in r["polygon"]]
        box = (min(xs), max(xs), min(ys), max(ys))
        touches = has = False
        for w in ext:
            if w["storey"] != r["storey"]:
                continue
            (ax, ay), (bx, by) = w["start"], w["end"]
            if abs(ay - by) < 1e-6 and min(abs(ay - box[2]), abs(ay - box[3])) < 1e-3:
                k, lo, hi = 0, box[0], box[1]
            elif abs(ax - bx) < 1e-6 and min(abs(ax - box[0]), abs(ax - box[1])) < 1e-3:
                k, lo, hi = 1, box[2], box[3]
            else:
                continue
            wl, wh = sorted([w["start"][k], w["end"][k]])
            if min(hi, wh) - max(lo, wl) < 0.3:
                continue
            touches = True
            length = ((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5
            for o in spec["openings"]:
                if o["wall"] != w["id"] or o["fill"]["type"] != "window":
                    continue
                t0, t1 = o["offset"] / length, (o["offset"] + o["width"]) / length
                ol, oh = sorted([w["start"][k] + (w["end"][k] - w["start"][k]) * t0, w["start"][k] + (w["end"][k] - w["start"][k]) * t1])
                if min(oh, hi) - max(ol, lo) > 0.2:
                    has = True
        if touches and not has:
            out.append("%s %s" % (r["storey"], r["name"]))
    return out


def test_there_are_saved_plans():
    assert len(PLANS) >= 4


@pytest.mark.parametrize("name,plan", PLANS, ids=[n for n, _ in PLANS])
def test_nothing_dropped_and_windows(name, plan):
    spec = to_spec(plan, "t", None)
    want, got = counts(plan, spec)
    assert got == want, "doors and windows in the plan %s, in the project %s" % (want, got)
    ids = {w["id"] for w in spec["walls"]}
    assert all(o["wall"] in ids for o in spec["openings"])
    assert windowless(spec) == []
    main = [o for o in spec["openings"] if o["fill"].get("main")]
    assert len(main) == 1 and main[0]["wall"].endswith("_" + SIDE[spec["plot"]["road"]])


def test_a_door_on_a_short_shared_piece_keeps_its_own_wall():
    plan = copy.deepcopy(json.load(open(FIX, encoding="utf-8"))[0])
    fl = plan["floors"][0]
    before = sum(len(f["doors"]) for f in plan["floors"])
    # a door on a line where no wall was made: it must still arrive, on a wall of its own
    r = fl["rooms"][0]
    x = r["x"] + r["w"] // 2
    fl["doors"].append({"a": r["id"], "b": "x", "x1": x, "y1": r["y"] + 10, "x2": x, "y2": r["y"] + 210, "width": 200})
    spec = to_spec(plan, "t", None)
    (doors, _), (sd, _) = counts(plan, spec)
    assert doors == before + 1 == sd
    assert not [i for i in rules.validate(to_spec(json.load(open(FIX, encoding="utf-8"))[0], "t", None)) if i["level"] == "error"]


# The app's own rules on a designed house: no errors; no door under the guideline width; enough window glass unless the plan
# names the room as short (the outside wall is too short). The rest is plan-side and goes on the plan card.
PLAN_SIDE = {"stair_tread", "room_area"}


@pytest.mark.parametrize("i", range(len(json.load(open(FIX, encoding="utf-8")))))
def test_the_apps_rules_agree_with_the_plan(i):
    plan = json.load(open(FIX, encoding="utf-8"))[i]
    spec = to_spec(plan, "t", None)
    issues = rules.validate(spec)
    assert not [x for x in issues if x["level"] == "error"]
    short = set(plan.get("window_short") or [])
    left = [x for x in issues if x["code"] not in PLAN_SIDE and not (x["code"] == "window_area" and x["where"].split(" (")[0] in short)]
    assert left == [], left
    stair = spec["stairs"][0] if spec["stairs"] else None
    if stair:  # the clear box, inside the wall faces
        st = plan["stair"]
        assert stair["size"][0] < st["w"] / 1000 and stair["size"][1] < st["h"] / 1000


@pytest.mark.parametrize("i", range(len(json.load(open(FIX, encoding="utf-8")))))
def test_the_front_of_the_house(i):
    plan = json.load(open(FIX, encoding="utf-8"))[i]
    spec = to_spec(plan, "t", None)
    fp = plan["footprint"]
    for fl in plan["floors"]:
        name = "GF" if fl["level"] == 0 else "F%d" % fl["level"]
        front = [o for o in spec["openings"] if o["wall"] == name + "_S"]
        for r in fl["rooms"]:
            on_front = r["y"] == fp["y"] and r["w"] >= 1500
            if r["type"] in ("bedroom", "living", "kitchen", "study", "dining") and on_front and fl["level"] > 0:
                # a room at the front upstairs looks out at the front
                x0, x1 = (r["x"] - fp["x"]) / 1000, (r["x"] + r["w"] - fp["x"]) / 1000
                assert any(o["fill"]["type"] == "window" and x0 <= o["offset"] and o["offset"] + o["width"] <= x1 for o in front), r["name"]
            if r["type"] == "terrace" and fl["level"] > 0:
                outer = sum(1 for k in ("y", "x") if r[k] == fp[k]) + (r["x"] + r["w"] == fp["x"] + fp["w"]) + (r["y"] + r["h"] == fp["y"] + fp["h"])
                arches = [o for o in spec["openings"] if o["fill"]["type"] == "arch" and o["wall"].startswith(name + "_") and o["sill"] == 1.0]
                assert len(arches) >= outer >= 1
    assert all(o["fill"]["type"] != "door" or o["width"] < 2.0 for o in spec["openings"])  # the parking is an open porch


@pytest.mark.parametrize("i", range(len(json.load(open(FIX, encoding="utf-8")))))
def test_the_stair_door_is_where_the_stair_starts(i):
    """Road-side edge of the stair box anywhere; the right side wall with the far jamb within 1.2 m of that end (every
    floor); the left side wall there on the ground floor only."""
    from shared.layout.openings import STAIR_SIDE_MM
    plan = json.load(open(FIX, encoding="utf-8"))[i]
    for fl in plan["floors"]:
        st = next((r for r in fl["rooms"] if r["type"] == "stair"), None)
        if not st:
            continue
        doors = [d for d in fl["doors"] if "stair" in (d["a"], d["b"]) and d["b"] != "outside"]
        assert doors, "floor %d has no door into the stair" % fl["level"]
        for d in doors:
            if d["y1"] == d["y2"]:
                assert d["y1"] == st["y"]
            else:
                assert d["x1"] in (st["x"] + st["w"],) + ((st["x"],) if fl["level"] == 0 else ())
                assert max(d["y1"], d["y2"]) <= st["y"] + STAIR_SIDE_MM
