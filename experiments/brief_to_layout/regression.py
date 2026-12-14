"""P1 regression set: the typical brief and five cousins, with the standard room list and (with --ai) the model's room
list. Saves the room lists that gave plans to tests/layout_regression.json so the tests replay them without a model.

  python3 regression.py            (standard room list only, no model)
  python3 regression.py --ai --max-usd 0.06
"""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, REPO)
sys.path.insert(0, HERE)
from shared import assist, rules  # noqa: E402
from shared.layout import design  # noqa: E402

OUT = os.path.join(REPO, "tests", "layout_regression.json")


def brief(bid, w, d, fac, beds, pack="telangana", pooja=True, study=False):
    rooms = [{"type": "parking", "cars": 1}] + ([{"type": "pooja"}] if pooja else []) + ([{"type": "study"}] if study else [])
    return {"id": bid, "plot": {"width": w, "depth": d, "unit": "ft"}, "facing": fac, "road_width": "9m", "rules": {"pack": pack},
            "floors": 2, "bedrooms": beds, "toilets": beds, "rooms": rooms, "stair": "inside", "vastu": "none", "min_sizes": "national"}


BRIEFS = [brief("R1", 30, 40, "E", 3), brief("R2", 30, 40, "N", 2), brief("R3", 30, 50, "W", 3), brief("R4", 30, 50, "S", 2, pooja=False),
          brief("R5", 30, 40, "W", 3), brief("R6", 30, 50, "E", 3),
          # big plots: the footprint is sized from the room list, not searched over the whole buildable area
          brief("B40x60", 40, 60, "W", 4, pack="tamil_nadu", study=True), brief("B50x80", 50, 80, "W", 4, pack="tamil_nadu", study=True)]
PACKS = ["telangana", "none", "karnataka_bengaluru", "tamil_nadu", "maharashtra_udcpr"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ai", action="store_true")
    ap.add_argument("--max-usd", type=float, default=0.06)
    a = ap.parse_args()
    saved = json.load(open(OUT)) if os.path.exists(OUT) else {"briefs": [], "room_lists": {}}
    saved["briefs"] = BRIEFS
    client, spent = None, 0.0
    if a.ai:
        from b2l import model_client as mc
        if not os.environ.get("B2L_KEY_FILE") or not os.environ.get("B2L_LEDGER"):
            sys.exit("Set B2L_KEY_FILE (the key file) and B2L_LEDGER (the ledger CSV) first.")
        key = mc.read_key(os.environ["B2L_KEY_FILE"])
        client = assist.Client("https://openrouter.ai/api/v1", "google/gemini-3.5-flash-lite", key, max_tokens=8000, reasoning="low",
                               data_collection="deny")
        orig = client.complete
        replies = saved.setdefault("ai_replies", {})

        def keep(msgs, schema=None, name="answer"):
            r = orig(msgs, schema, name)
            replies.setdefault(cur["id"], []).append(r["content"])
            return r
        client.complete = keep
    cur = {}
    rows = []
    cases = [(b, "standard") for b in BRIEFS] + [(dict(BRIEFS[0], id="R1-" + p, rules={"pack": p}), "standard") for p in PACKS[1:]]
    if a.ai:
        cases += [(b, "ai") for b in BRIEFS]
    for raw, kind in cases:
        if kind == "ai" and spent > a.max_usd - 0.02:
            print("stopped before the cap")
            break
        design.LAST.clear()
        cur["id"] = raw["id"]
        if kind == "ai":
            saved.setdefault("ai_replies", {})[raw["id"]] = []
        t = time.time()
        res, specs = design.run(raw, kind, client if kind == "ai" else None, rules_validate=rules.validate)
        dt = time.time() - t
        spent += res["usd"]
        if res["status"] == "plans" and design.LAST.get("programme"):
            saved["room_lists"]["%s:%s" % (raw["id"], kind)] = design.LAST["programme"]
        row = {"brief": raw["id"], "room_list": kind, "status": res["status"], "plans": len(res["plans"]), "seconds": round(dt, 1),
               "first_s": [p["solver_seconds"] for p in res["plans"]], "calls": res["calls"], "usd": res["usd"], "reasons": res["reasons"][:2]}
        rows.append(row)
        print(row, flush=True)
    json.dump(saved, open(OUT, "w"), indent=1)
    json.dump(rows, open(os.path.join(HERE, "results", "regression_%s.json" % ("ai" if a.ai else "standard")), "w"), indent=1)
    if a.ai and spent:
        mc.ledger_row(os.environ["B2L_LEDGER"], "sheetzero-design-by-brief", "regression-ai", "google/gemini-3.5-flash-lite", 0, 0, spent)
    print("USD %.4f" % spent)


if __name__ == "__main__":
    main()
