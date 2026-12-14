"""The frozen sentence set (tests/layout_sentences.json) through the real sentence-to-brief call, scored field by field.

  python3 run_sentences.py --max-usd 0.03
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, REPO)
sys.path.insert(0, HERE)
from shared import assist  # noqa: E402
from shared.layout import brief as B, understand  # noqa: E402
from b2l import model_client as mc  # noqa: E402

KEY_FILE = os.environ.get("B2L_KEY_FILE")
MODEL = "google/gemini-3.5-flash-lite"


def score(exp, brief):
    b = B.load(brief)
    got, bad = 0, []

    def chk(name, ok):
        nonlocal got
        if ok:
            got += 1
        else:
            bad.append(name)
    p = exp.get("plot")
    if p:
        chk("plot", [brief["plot"]["width"], brief["plot"]["depth"], brief["plot"]["unit"]] == p)
    for k, v in (("facing", "facing"), ("floors", "floors"), ("bedrooms", "bedrooms"), ("vastu", "vastu")):
        if k in exp:
            chk(k, b[v] == exp[k])
    if "toilets" in exp:
        chk("toilets", b["toilets"] == exp["toilets"])
    if "cars" in exp:
        chk("cars", b["cars"] == exp["cars"])
    for t in exp.get("has", []):
        chk("has:" + t, b["requested"].get(t, 0) >= 1)
    if "pack" in exp:
        chk("pack", b["pack"] == exp["pack"])
    if "walls" in exp and exp["walls"][0]:
        chk("walls", b["wall_out"] == exp["walls"][0])
    return got, got + len(bad), bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-usd", type=float, default=0.03)
    a = ap.parse_args()
    sents = json.load(open(os.path.join(REPO, "tests", "layout_sentences.json")))
    if not KEY_FILE or not os.environ.get("B2L_LEDGER"):
        sys.exit("Set B2L_KEY_FILE (the key file) and B2L_LEDGER (the ledger CSV) first.")
    key = mc.read_key(KEY_FILE)
    client = assist.Client("https://openrouter.ai/api/v1", MODEL, key, max_tokens=2500, reasoning="minimal", data_collection="deny")
    spent = 0.0
    toks = {"in": 0, "out": 0}
    orig = client.complete

    def counted(*args, **kw):
        r = orig(*args, **kw)
        toks["in"] += r.get("tokens_in", 0)
        toks["out"] += r.get("tokens_out", 0)
        return r
    client.complete = counted
    rows = []
    for s in sents:
        if spent + 0.004 > a.max_usd:
            print("stopped before the cap")
            break
        try:
            res = understand.understand(s["text"], client)
        except Exception as e:
            rows.append({"text": s["text"], "error": type(e).__name__})
            continue
        spent += res["usd"]
        g, n, bad = score(s["expect"], res["brief"])
        rows.append({"text": s["text"], "fields_right": g, "fields": n, "wrong": bad, "unsure": res["unsure"], "usd": res["usd"],
                     "seconds": res["seconds"], "brief": res["brief"]})
        print("%2d/%2d %s %s" % (g, n, bad, s["text"][:60]), flush=True)
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    json.dump(rows, open(os.path.join(HERE, "results", "sentences_2026-12-14.json"), "w"), indent=1)
    tot = sum(r.get("fields_right", 0) for r in rows), sum(r.get("fields", 0) for r in rows)
    print("fields right %d of %d; USD %.4f; %d calls" % (tot[0], tot[1], spent, len(rows)))
    mc.ledger_row(os.environ["B2L_LEDGER"], "sheetzero-design-by-brief", "sentences-1", MODEL, toks["in"], toks["out"], spent)


if __name__ == "__main__":
    main()
