"""The real SheetZero server with recorded model answers in place of the model service. No network call is made.

  python3 tests/fixtures/design/replay_server.py [--port 8801]

The sentence step answers with a recorded reading of the example sentence (30 by 40 ft, east, ground plus one, 3 bedrooms, parking, pooja room), and
the AI room list answers with the experiment's saved room list from a similar brief (a copy of its trace traces/A-test-1/T21_r0.json, kept here), each after
the time it took when it was recorded. Everything else, including the layout solver and "Use this plan", is the real code.
"""
import json
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path[:0] = [REPO, os.path.join(REPO, "server")]
import server  # noqa: E402
from shared import assist  # noqa: E402

TRACE = os.path.join(HERE, "T21_r0.json")  # a copy of the experiment trace traces/A-test-1/T21_r0.json
READING = {"reasoning": "", "plot_width": 30, "plot_depth": 40, "unit": "ft", "facing": "E", "road_width_m": 0, "floors": 2, "bedrooms": 3,
           "toilets": 3, "parking_cars": 1, "extra_rooms": [{"type": "pooja", "count": 1, "name": "pooja room"}], "stair": "inside",
           "rule_set": "none", "vastu": "none", "min_sizes": "unknown", "wall_outer_mm": 0, "wall_inner_mm": 0,
           "setbacks_m": {"front": -1, "rear": -1, "left": -1, "right": -1}, "notes": "", "unsure": []}


def recorded_room_list():
    with open(TRACE, encoding="utf-8") as f:
        t = json.load(f)
    return t["result"]


class Replay:
    """Answers like the model client, from recordings."""

    def __init__(self):
        self.model = "replay of " + json.load(open(TRACE, encoding="utf-8"))["model"]

    def complete(self, msgs, schema=None, name=None):
        if name == "house_brief":
            time.sleep(1.2)
            return {"content": json.dumps(READING), "tokens_in": 900, "tokens_out": 180, "usd": 0.0004, "seconds": 1.2, "model": self.model}
        r = recorded_room_list()
        time.sleep(r.get("seconds", 3))
        return {"content": r["content"], "tokens_in": r.get("tokens_in"), "tokens_out": r.get("tokens_out"), "usd": r.get("usd", 0.0),
                "seconds": r.get("seconds"), "model": self.model}


def no_service(*a, **k):
    raise assist.AssistError("network", "This replay server makes no model calls.")


def main():
    port = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else 8801
    server.read_key = lambda: "replay-0000000000000000"
    server.make_design_client = lambda key, **kw: Replay()
    server.make_client = no_service
    real_status = server.assist_status
    # the replay key is not a key: the AI options panel shows the usual "no key" form, so no key line is ever on screen
    server.assist_status = lambda: dict(real_status(), key=False, ends="")
    os.makedirs(server.PROJECTS, exist_ok=True)
    srv = server.make_server(port)
    print("SheetZero with recorded model answers at http://127.0.0.1:%d" % port)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
