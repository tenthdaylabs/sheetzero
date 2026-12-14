"""Run one route over a brief set. Resumable: briefs that already have a result in results/<run>/ are skipped.

  python3 run_batch.py --route A --set test --run A-test-1 --max-usd 0.40
  python3 run_batch.py --route B --set test --run B-test-1 --max-usd 0.30
  python3 run_batch.py --route A --set test --run A-test-1 --replay     (no model calls: answers from the saved traces)

Stops before the batch cap, the day cap or the whole-experiment cap, and on HTTP 402 or 429.
One ledger row is written per batch.
"""
import argparse
import glob
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from b2l import model_client as mc  # noqa: E402
from b2l.routes import route_a, route_b  # noqa: E402

KEY_FILE = os.environ.get("B2L_KEY_FILE")  # the file holding the OPENROUTER_API_KEY line; read at run time
LEDGER = os.environ.get("B2L_LEDGER")  # the spend ledger CSV, one row per batch
MODELS = {"A": "google/gemini-3.5-flash-lite", "B": "google/gemini-3.8-flash"}
REASONING = {"A": "low", "B": 3000}  # route B: reasoning capped at 3000 tokens (uncapped "medium" used 15k and was cut off)
MAX_TOKENS = {"A": 8000, "B": 9000}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--route", choices=["A", "B"], required=True)
    ap.add_argument("--set", default="test", choices=["test", "test2", "dev"])
    ap.add_argument("--run", required=True)
    ap.add_argument("--max-usd", type=float, default=0.10)
    ap.add_argument("--day-cap", type=float, default=float(os.environ.get("B2L_DAY_CAP", "0.95")))
    ap.add_argument("--total-cap", type=float, default=4.60)
    ap.add_argument("--model")
    ap.add_argument("--limit", type=float, default=10, help="solver seconds per floor")
    ap.add_argument("--only", help="comma separated brief ids")
    ap.add_argument("--first", type=int, help="only the first N briefs of the set")
    ap.add_argument("--replay", action="store_true")
    ap.add_argument("--replay-into", help="with --replay: write results to results/<name>/ instead of _replay_ files")
    ap.add_argument("--ledger", default=LEDGER)
    a = ap.parse_args(argv)

    briefs = json.load(open(os.path.join(HERE, "briefs", "briefs_%s.json" % a.set), encoding="utf-8"))
    if a.only:
        keep = set(a.only.split(","))
        briefs = [b for b in briefs if b["id"] in keep]
    if a.first:
        briefs = briefs[:a.first]
    rdir = os.path.join(HERE, "results", a.run)
    tdir = os.path.join(HERE, "traces", a.run)
    os.makedirs(rdir, exist_ok=True)
    model = a.model or MODELS[a.route]
    meta_p = os.path.join(rdir, "_run.json")
    if os.path.exists(meta_p):
        meta = json.load(open(meta_p))
        if meta["model"] != model or meta["route"] != a.route:
            sys.exit("run %s was started with route %s and model %s" % (a.run, meta["route"], meta["model"]))
    else:
        meta = {"route": a.route, "model": model, "set": a.set, "limit_per_floor": a.limit, "started": mc.today_ist()}
        json.dump(meta, open(meta_p, "w"), indent=1)

    budget = mc.Budget(os.path.join(HERE, "results", "spend_state.json"), a.day_cap, a.total_cap, a.max_usd)
    client = None
    if not a.replay:
        if not KEY_FILE or not a.ledger:
            sys.exit("Set B2L_KEY_FILE (the key file) and B2L_LEDGER (the ledger CSV) before a run that calls the model.")
        pr = mc.prices(os.path.join(HERE, "results", "prices.json"))["prices"]
        if model not in pr:
            sys.exit("model %s is not in the live model list" % model)
        client = mc.OpenRouterClient(model, KEY_FILE, budget, pr[model], max_tokens=MAX_TOKENS[a.route], reasoning=REASONING[a.route])
    tin = tout = 0
    usd = 0.0
    done = stopped = 0
    reason = ""
    for raw in briefs:
        out_p = os.path.join(rdir, raw["id"] + ".json")
        if os.path.exists(out_p) and not a.replay:
            continue
        cl = client
        if a.replay:
            files = sorted(glob.glob(os.path.join(tdir, raw["id"] + "_r*.json")), key=lambda p: int(p.rsplit("_r", 1)[1][:-5]))
            cl = mc.ReplayClient(files)
            cl.model = model
        try:
            if a.route == "A":
                res = route_a(raw, cl, tdir if not a.replay else os.path.join(HERE, "traces", "_replay"), limit_per_floor=a.limit)
            else:
                res = route_b(raw, cl, tdir if not a.replay else os.path.join(HERE, "traces", "_replay"))
        except mc.StopBatch as e:
            reason = str(e)
            stopped = 1
            break
        except Exception as e:  # keep the ledger right even when something breaks
            reason = "error at %s: %s: %s" % (raw["id"], type(e).__name__, str(e)[:200])
            stopped = 1
            break
        res["limit_per_floor"] = a.limit
        if a.replay and a.replay_into:
            od = os.path.join(HERE, "results", a.replay_into)
            os.makedirs(od, exist_ok=True)
            out_p = os.path.join(od, raw["id"] + ".json")
            res["replay_of"] = a.run
        elif a.replay:
            out_p = os.path.join(rdir, "_replay_" + raw["id"] + ".json")
        with open(out_p, "w", encoding="utf-8") as f:
            json.dump(res, f)
        if not a.replay:
            tin += res["tokens_in"]
            tout += res["tokens_out"]
            usd += res["usd"]
        done += 1
        best = res.get("best")
        hf = res["plans"][best]["check"]["hard_failures"] if res["plans"] and best is not None else None
        print("%s %s %-8s calls=%d usd=%.4f hard_failures=%s total_s=%.0f" % (
            raw["id"], a.route, res["status"], len(res["calls"]), res["usd"], hf, res["seconds_total"]), flush=True)
    if not a.replay and budget.batch_usd > 0:
        mc.ledger_row(a.ledger, "sheetzero-brief-to-layout", a.run, model, client.tokens_in, client.tokens_out, budget.batch_usd)
        usd = budget.batch_usd
    print("batch: %d briefs, USD %.4f this batch, USD %.4f today, USD %.4f in total%s" % (
        done, usd, budget.day(), budget.state["total_usd"], ("; stopped: " + reason) if stopped else ""))
    return 2 if stopped else 0


if __name__ == "__main__":
    sys.exit(main())
