"""Write the saved answers the design page is built and tested against (the /api/design/ contract).

  python3 tests/fixtures/design/make_fixtures.py

Plans come from the brief-to-layout experiment's saved results (no model call): each plan goes through the experiment's
bridge to a SheetZero spec, and the app's own plan drawing makes the picture. Output: JSON files next to this script.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
EXP = os.path.join(REPO, "experiments", "brief_to_layout")
sys.path[:0] = [REPO, EXP]

from bridge_spec import to_spec  # noqa: E402
from shared import drawings, rules  # noqa: E402

CHECK_LABELS = {
    "wall_convention": "Walls drawn at the thickness asked for", "rooms_present": "Every room asked for is there",
    "no_overlap": "No rooms overlap", "no_gap": "Rooms fill the floor", "inside_buildable": "Building stays inside the setbacks",
    "reachable": "Every room can be reached from the main door", "doors_on_walls": "Every door sits on a shared wall",
    "toilet_door": "No toilet opens into the kitchen or dining room", "outside_wall": "Living rooms, kitchen and toilets touch an outside wall",
    "min_sizes": "Rooms at or above the minimum sizes listed", "stair": "Stair risers and treads in range",
    "toilets_stacked": "Upper toilets sit over lower toilets", "parking_road_side": "Parking on the road side",
    "no_sliver": "No long thin rooms", "openings_fit": "Every door and window fits its wall",
}
FLOOR = {0: "Ground floor", 1: "First floor"}


def clear_rooms(plan, level):
    fp, wl = plan["footprint"], plan.get("walls") or {"outer": 230, "inner": 115}
    out = []
    for r in next(f for f in plan["floors"] if f["level"] == level)["rooms"]:
        def half(on_edge):
            return (wl["outer"] if on_edge else wl["inner"]) / 2
        w = r["w"] - half(r["x"] == fp["x"]) - half(r["x"] + r["w"] == fp["x"] + fp["w"])
        d = r["h"] - half(r["y"] == fp["y"]) - half(r["y"] + r["h"] == fp["y"] + fp["h"])
        out.append({"name": r["name"], "type": r["type"], "clear_w_mm": round(w), "clear_d_mm": round(d), "clear_area_m2": round(w * d / 1e6, 2)})
    return out


def facts(plan):
    s, checks = plan["scores"], {c["id"]: c for c in plan["check"]["checks"]}
    f = ["Passage %d%% of the floor" % round(100 * s["passage_share"])]
    if checks.get("outside_wall", {}).get("pass"):
        f.append("Every bedroom has an outside window")
    if s.get("living_at_entrance"):
        f.append("The main door opens into the living room")
    if checks.get("toilets_stacked", {}).get("stacked", checks.get("toilets_stacked", {}).get("pass") and not checks.get("toilets_stacked", {}).get("note")) and len(plan["floors"]) > 1:
        f.append("The upstairs toilet sits over the one below")
    for b in s.get("bedrooms_through_bedroom_or_kitchen") or []:
        name = next((r["name"] for fl in plan["floors"] for r in fl["rooms"] if r["id"] == b.split(":")[-1]), "A bedroom")
        f.append("%s is reached through another room" % name)
    return f


def plan_entry(run, bid, i, title):
    r = json.load(open(os.path.join(EXP, "results", run, bid + ".json")))
    p = r["plans"][i]
    spec = to_spec(p, bid, None)
    spec["name"] = title
    errs = [x for x in rules.validate(spec) if x["level"] == "error"]
    assert not errs, errs
    floors = []
    for fl in p["floors"]:
        name = "GF" if fl["level"] == 0 else "F%d" % fl["level"]
        svg = drawings.plan_svg(spec, name)
        floors.append({"level": fl["level"], "label": FLOOR.get(fl["level"], "Floor %d" % fl["level"]),
                       "svg": svg if isinstance(svg, str) else svg[0], "rooms": clear_rooms(p, fl["level"])})
    checks = [{"id": c["id"], "label": CHECK_LABELS.get(c["id"], c["id"].replace("_", " ")), "pass": c["pass"], "detail": c["detail"]}
              for c in p["check"]["checks"]]
    fp = p["footprint"]
    built = sum(fp["w"] * fp["h"] for _ in p["floors"]) / 1e6
    return {"id": "p%d" % (i + 1), "title": title, "floors": floors, "facts": facts(p),
            "checks": {"count": len(checks), "failures": sum(not c["pass"] for c in checks), "list": checks},
            "relaxed": False, "solver_seconds": round(p["solve_seconds"], 1),
            "footprint_m": [fp["w"] / 1000, fp["h"] / 1000], "built_up_m2": round(built, 1)}, spec


def stages(times, upto=None):
    ids = [("reading", "Reading your brief"), ("fit", "Checking it can fit"), ("room_list", "Writing the room list"),
           ("placing", "Placing the rooms"), ("checking", "Checking every plan"), ("drawing", "Drawing")]
    return [{"id": k, "label": l, "seconds": t, "done": True} for (k, l), t in zip(ids, times)][:upto]


def main():
    brief = {"plot": {"width": 30, "depth": 50, "unit": "ft"}, "facing": "S", "road_width": {"value": 18, "unit": "m"},
             "rules": {"pack": "telangana"}, "floors": 2, "bedrooms": 2, "toilets": 2,
             "rooms": [{"type": "parking", "cars": 1}, {"type": "pooja"}], "stair": "inside", "vastu": "none",
             "min_sizes": "national", "walls": {"outer": 230, "inner": 115, "unit": "mm"}, "notes": ""}
    plans, specs = [], {}
    for i, t in enumerate(["Plan 1, wide living room", "Plan 2, short passage", "Plan 3, kitchen at the back"]):
        pl, sp = plan_entry("A-test-1-r3", "T21", i, t)
        plans.append(pl)
        specs[pl["id"]] = sp
    res = json.load(open(os.path.join(EXP, "results", "A-test-1-r3", "T21.json")))
    out = {
        "options": {
            "rule_sets": [{"id": p, "name": n, "status": "not verified against the official text", "note": "Setbacks by plot size and road width."}
                          for p, n in [("telangana", "Telangana"), ("karnataka_bengaluru", "Karnataka, Bengaluru"),
                                       ("tamil_nadu", "Tamil Nadu"), ("maharashtra_udcpr", "Maharashtra, UDCPR")]]
                         + [{"id": "custom", "name": "My own setbacks", "status": "values you type", "note": "Type the four setbacks from your plot papers."},
                            {"id": "none", "name": "None", "status": "no setbacks", "note": "The whole plot may be built on."}],
            "walls": {"outer_mm": 230, "inner_mm": 115},
            "min_sizes": {"name": "National minimum room sizes", "note": "Bedrooms, kitchen and toilets at or above the listed minimum clear sizes."},
            "room_types": ["parking", "pooja", "sitout", "study", "office", "utility", "store", "dining", "family", "guest"],
            "vastu": [{"id": "none", "name": "Off"}, {"id": "prefer", "name": "Prefer"}, {"id": "strict", "name": "Strict"}],
            "key": True, "solver": True, "install_hint": None, "model": res["model"]},
        "understand": {
            "brief": brief,
            "understood": [{"field": "plot", "label": "Plot", "value": "30 x 50 ft"}, {"field": "facing", "label": "Road on the", "value": "South"},
                           {"field": "floors", "label": "Floors", "value": "Ground plus one"}, {"field": "bedrooms", "label": "Bedrooms", "value": "2"},
                           {"field": "rooms", "label": "Also", "value": "parking for 1 car, pooja room"}],
            "unsure": ["Road width was not given, so 18 m is used. Change it if your road is narrower."],
            "usd": 0.00041, "seconds": 1.4, "model": res["model"]},
        "plans": {"status": "plans", "plans": plans, "reasons": [], "ways_out": [], "brief": brief, "room_list": "ai",
                  "model": res["model"], "usd": round(sum(c["usd"] for c in res["calls"]), 4), "seconds": 0, "calls": len(res["calls"]),
                  "times": [0.1, 0.3, round(res["model_seconds"], 1), 13.7, 0.9, 1.2]},
        "refused": {"status": "refused", "plans": [],
                    "reasons": ["The rooms asked for need at least 55.3 m² at their smallest sizes.",
                                "After the setbacks and outside walls, one floor of this plot holds 41.6 m²."],
                    "ways_out": [{"label": "Add a floor", "change": {"floors": 2, "stair": "inside"}},
                                 {"label": "Drop the sitout", "change": {"rooms": [{"type": "parking", "cars": 1}, {"type": "pooja"}]}},
                                 {"label": "Use my own setbacks", "change": {"rules": {"pack": "custom", "setbacks": {"front": 1, "rear": 0.5, "left": 0.5, "right": 0.5, "unit": "m"}}}},
                                 {"label": "Switch minimum sizes off", "change": {"min_sizes": "off"}}],
                    "brief": None, "room_list": "standard", "model": None, "usd": 0, "seconds": 0, "calls": 0, "times": [0.1, 0.2]},
        "conflict": {"status": "conflict", "plans": [],
                     "reasons": ["The kitchen must share a wall with the living room and with the pooja room, and the stair must too. On a 20 ft wide floor there is not room for all four side by side."],
                     "ways_out": [{"label": "Drop the pooja room", "change": {"rooms": [{"type": "parking", "cars": 1}]}},
                                  {"label": "Set Vastu to prefer", "change": {"vastu": "prefer"}}],
                     "brief": None, "room_list": "standard", "model": None, "usd": 0, "seconds": 0, "calls": 0, "times": [0.1, 0.3, 0.1, 4.8]},
        "undecided": {"status": "undecided", "plans": [], "reasons": ["No plan was found or ruled out in 60 seconds."],
                      "ways_out": [{"label": "Try again with relaxed preferences", "change": {"vastu": "none"}}],
                      "brief": None, "room_list": "standard", "model": None, "usd": 0, "seconds": 0, "calls": 0, "times": [0.1, 0.3, 0.1, 60.0]},
    }
    json.dump(out, open(os.path.join(HERE, "design.json"), "w"), indent=1)
    json.dump(specs, open(os.path.join(HERE, "specs.json"), "w"), indent=1)
    print("wrote", len(plans), "plans")


if __name__ == "__main__":
    main()
