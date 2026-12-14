"""The SheetZero server with the /api/design/ endpoints answered from saved fixtures. No model call, no solver.

  python3 tests/fixtures/design/fixture_server.py [--port 8790]

Everything outside /api/design/ is the real server. Switches (environment):
  FIXTURE_KEY=0        the page sees no access key
  FIXTURE_SOLVER=0     the page sees no solver library
  FIXTURE_SPEED=4      stages run four times faster
  FIXTURE_SCENARIO=refused|conflict|undecided|plans   force one answer for every brief
Without FIXTURE_SCENARIO the answer follows the brief: vastu strict gives a conflict, 5 or more bedrooms gives
"undecided", rooms that cannot fit the plot give a refusal, anything else gives the three saved plans.
"""
import copy
import json
import os
import re
import sys
import threading
import time
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, os.path.join(REPO, "server"))
import server  # noqa: E402

FX = json.load(open(os.path.join(HERE, "design.json"), encoding="utf-8"))
SPECS = json.load(open(os.path.join(HERE, "specs.json"), encoding="utf-8"))
JOBS = {}
STAGES = [("reading", "Reading your brief"), ("fit", "Checking it can fit"), ("room_list", "Writing the room list"),
          ("placing", "Placing the rooms"), ("checking", "Checking every plan"), ("drawing", "Drawing")]
SPEED = float(os.environ.get("FIXTURE_SPEED") or 1)
FT = 0.3048


def flag(name):
    return os.environ.get(name, "1") != "0"


def metres(v, unit="m"):
    if isinstance(v, dict):
        return metres(v.get("value"), v.get("unit", unit))
    if isinstance(v, str):
        m = re.match(r"\s*([\d.]+)\s*(m|ft|feet)?", v)
        return metres(float(m.group(1)), m.group(2) or unit) if m else None
    if v is None:
        return None
    return float(v) * (FT if unit in ("ft", "feet") else 1)


def scenario(brief):
    forced = os.environ.get("FIXTURE_SCENARIO")
    if forced:
        return forced
    if brief.get("vastu") == "strict":
        return "conflict"
    if (brief.get("bedrooms") or 0) >= 5:
        return "undecided"
    plot = brief.get("plot") or {}
    w, d = metres(plot.get("width"), plot.get("unit", "m")) or 0, metres(plot.get("depth"), plot.get("unit", "m")) or 0
    need = 24 + 12 * (brief.get("bedrooms") or 0) + 3.5 * (brief.get("toilets") or 1) + 6 * len(brief.get("rooms") or [])
    floors = brief.get("floors") or 1
    have = max(w - 1.5, 0) * max(d - 3, 0) * floors - (7.4 * floors if floors > 1 else 0)
    if brief.get("min_sizes") == "off":
        need *= 0.8
    return "refused" if need > have else "plans"


def understand(text):
    """A crude reading of the sentence, enough to fill the fields while the real endpoint is not there."""
    t = text.lower()
    out = copy.deepcopy(FX["understand"])
    b = out["brief"]
    m = re.search(r"(\d+)\s*(?:by|x|\*)\s*(\d+)\s*(ft|feet|foot|m|metre|meter)?", t)
    if m:
        unit = "m" if (m.group(3) or "ft").startswith("m") else "ft"
        b["plot"] = {"width": int(m.group(1)), "depth": int(m.group(2)), "unit": unit}
    for word, side in (("north", "N"), ("east", "E"), ("south", "S"), ("west", "W")):
        if "facing " + word in t or word + " facing" in t:
            b["facing"] = side
    if "ground plus one" in t or "g+1" in t or "two floor" in t:
        b["floors"], b["stair"] = 2, "inside"
    elif "ground floor only" in t or "single floor" in t:
        b["floors"], b["stair"] = 1, "none"
    m = re.search(r"(\d)\s*(?:bed|bhk)", t)
    if m:
        b["bedrooms"] = int(m.group(1))
        b["toilets"] = max(1, min(int(m.group(1)), 4))
    rooms = []
    m = re.search(r"parking for (\w+) car", t)
    if m or "parking" in t:
        rooms.append({"type": "parking", "cars": 2 if m and m.group(1) in ("two", "2") else 1})
    for r in ("pooja", "study", "sitout", "utility", "store", "office", "guest"):
        if r in t:
            rooms.append({"type": r})
    b["rooms"] = rooms
    if "strict vastu" in t or "vastu strict" in t:
        b["vastu"] = "strict"
    elif "vastu" in t:
        b["vastu"] = "prefer"
    p = b["plot"]
    out["understood"] = [
        {"field": "plot", "label": "Plot", "value": "%s x %s %s" % (p["width"], p["depth"], p["unit"])},
        {"field": "facing", "label": "Road on the", "value": {"N": "North", "E": "East", "S": "South", "W": "West"}[b["facing"]]},
        {"field": "floors", "label": "Floors", "value": "Ground plus one" if b["floors"] == 2 else "Ground only"},
        {"field": "bedrooms", "label": "Bedrooms", "value": str(b["bedrooms"])},
        {"field": "rooms", "label": "Also", "value": ", ".join(r["type"] for r in rooms) or "nothing else"}]
    return out


def job_view(j):
    fx = FX[j["scenario"]]
    times = list(fx["times"])
    if j["room_list"] == "standard" and len(times) > 2:
        times[2] = 0.0
    el = (time.time() - j["t0"]) * SPEED
    stages, acc, stage, done_all = [], 0.0, None, True
    for (sid, label), t in zip(STAGES, times):
        if el >= acc + t:
            stages.append({"id": sid, "label": label, "seconds": round(t, 1), "done": True})
        else:
            stages.append({"id": sid, "label": label, "seconds": round(max(el - acc, 0), 1), "done": False})
            stage, done_all = sid, False
            break
        acc += t
    if not done_all:
        return {"stage": stage, "stages": stages, "result": None}
    res = copy.deepcopy(fx)
    res.pop("times")
    res["seconds"] = round(sum(times), 1)
    res["brief"] = j["brief"]
    res["room_list"] = j["room_list"]
    if j["room_list"] == "standard":
        res.update(model=None, usd=0, calls=0)
    final = "done" if res["status"] == "plans" else res["status"]
    return {"stage": final, "stages": stages, "result": res}


class H(server.H):
    def route(self, method):
        parts = [p for p in self.path.split("?")[0].split("/") if p]
        if parts[:2] != ["api", "design"]:
            return super().route(method)
        try:
            return self.design(method, parts[2:])
        except (ValueError, KeyError) as e:
            return self.send(400, {"error": str(e)})

    def design(self, method, parts):
        if parts == ["options"]:
            # the real answer when the server has it, with the two switches applied
            o = server.design_options() if hasattr(server, "design_options") else copy.deepcopy(FX["options"])
            o["key"], o["solver"] = flag("FIXTURE_KEY"), flag("FIXTURE_SOLVER")
            if not o["solver"]:
                o["install_hint"] = o.get("install_hint") or "python -m pip install -r requirements-design.txt"
            return self.send(200, o)
        if parts == ["understand"] and method == "POST":
            if not flag("FIXTURE_KEY"):
                return self.send(403, {"error": "Reading a sentence needs an access key. Fill in the fields instead."})
            text = str(self.body().get("text") or "").strip()
            if not text:
                return self.send(400, {"error": "Write a sentence about your house first."})
            time.sleep(1.2 / SPEED)
            return self.send(200, understand(text))
        if parts == ["start"] and method == "POST":
            if not flag("FIXTURE_SOLVER"):
                return self.send(409, {"error": "The layout library is not installed on this computer."})
            b = self.body()
            brief, rl = b.get("brief"), b.get("room_list", "standard")
            if not isinstance(brief, dict):
                return self.send(400, {"error": "The brief is missing."})
            if rl == "ai" and not flag("FIXTURE_KEY"):
                return self.send(403, {"error": "The AI room list needs an access key. Use the standard room list."})
            jid = uuid.uuid4().hex[:10]
            JOBS[jid] = {"t0": time.time(), "brief": brief, "room_list": rl, "scenario": scenario(brief)}
            return self.send(200, {"job": jid})
        if len(parts) == 2 and parts[0] == "job":
            if parts[1] not in JOBS:
                return self.send(404, {"error": "That design job does not exist. It may have ended when the app restarted."})
            return self.send(200, job_view(JOBS[parts[1]]))
        if parts == ["use"] and method == "POST":
            b = self.body()
            spec = copy.deepcopy(SPECS[b["plan"]])
            with server.LOCK:
                pid = server.create_project(spec, str(b.get("name") or spec["name"])[:80])
            return self.send(200, {"project": pid})
        return self.send(404, {"error": "Not found"})


def main():
    port = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else 8790
    os.makedirs(server.PROJECTS, exist_ok=True)
    srv = server.ThreadingHTTPServer(("127.0.0.1", port), H)
    print("SheetZero with design fixtures at http://127.0.0.1:%d" % port)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
