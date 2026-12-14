"""Route A: model writes a programme, the solver places rooms, named conflicts go back to the model.
Route B: model writes the rectangles directly, the checker's failures go back to it."""
import json
import os
import time

from . import pipeline, prompts, programme as progmod
from .model_client import CallFailed, save_trace
from .rulesdata import stair_box
from .packs import PackError
from . import feasibility


def _parse(content):
    s = content.strip()
    if s.startswith("```"):
        s = s.strip("`")
        s = s[s.find("{"):]
    try:
        return json.loads(s), None
    except ValueError:
        i, j = s.find("{"), s.rfind("}")
        if i >= 0 and j > i:
            try:
                return json.loads(s[i:j + 1]), None
            except ValueError:
                pass
    return None, "the reply was not valid JSON"


def _fails(plan):
    return [c for c in plan["check"]["checks"] if not c["pass"]]


def _best(plans):
    if not plans:
        return None
    return min(range(len(plans)), key=lambda i: (plans[i]["check"]["hard_failures"], i))


def _rec(res, path):
    save_trace(path, res)
    return {"usd": res["usd"], "tokens_in": res["tokens_in"], "tokens_out": res["tokens_out"], "seconds": res["seconds"],
            "cost_from": res["cost_from"], "finish": res.get("finish")}


def no_rule(raw, route, model, err):
    """The rule pack has no row for this plot: a named conflict straight from the data, no model call."""
    return {"brief": raw.get("id"), "route": route, "model": model, "prompt": prompts.PROMPT_VERSION, "calls": [], "rounds": [],
            "status": "conflict", "plans": [], "conflict_true": True, "conflict_proof": "rule pack data",
            "conflicts": [{"name": "pack:no_row", "text": str(err)}], "usd": 0.0, "tokens_in": 0, "tokens_out": 0,
            "seconds_total": 0.0, "model_seconds": 0.0}


def too_small(raw, route, model, fz):
    """The plot cannot hold the rooms asked for: answered by arithmetic, no model call."""
    r = no_rule(raw, route, model, fz["text"])
    r["conflicts"] = [{"name": fz["name"], "text": fz["text"]}]
    r["plain"] = [fz["text"]] + ["Ways out: " + "; ".join(fz["ways_out"])]
    r["conflict_proof"] = "arithmetic on the brief"
    r["status"] = "conflict"
    r["feasibility"] = fz
    return r


def precheck(raw, route, model):
    try:
        b, sb, bld = pipeline.site(raw)
    except PackError as e:
        return None, no_rule(raw, route, model, e)
    fz = feasibility.check(b, bld)
    if fz:
        return None, too_small(raw, route, model, fz)
    return (b, sb, bld), None


def route_a(raw, client, trace_dir, limit_per_floor=10, max_repairs=3, n_solutions=3):
    t0 = time.time()
    site_, early = precheck(raw, "A", client.model)
    if early:
        return early
    b, sb, bld = site_
    fw = bld["w"] if bld["w"] <= 12000 else None
    site = prompts.site_text(b, bld, sb, fw)
    if not fw:
        site += "\nThe footprint width will be chosen between 8 m and %.1f m from your areas." % (bld["w"] / 1000)
    sys_msg = {"role": "system", "content": prompts.A_SYSTEM}
    msgs = [sys_msg, {"role": "user", "content": site}]
    out = {"brief": b["id"], "route": "A", "model": client.model, "prompt": prompts.PROMPT_VERSION, "calls": [], "rounds": [],
           "status": "fail", "plans": [], "conflicts": [], "conflict_true": None}
    last = None
    for rnd in range(max_repairs + 1):
        try:
            res = client.complete(msgs, progmod.SCHEMA, "programme")
        except CallFailed as e:
            out["rounds"].append({"round": rnd, "error": str(e)})
            out["status"] = "error"
            break
        out["calls"].append(_rec(res, os.path.join(trace_dir, "%s_r%d.json" % (b["id"], rnd))))
        prog, err = _parse(res["content"])
        rinfo = {"round": rnd}
        problems = []
        if err:
            problems = [err]
            rinfo["parse_error"] = True
        else:
            r = pipeline.from_programme(raw, prog, limit_per_floor=limit_per_floor, n_solutions=n_solutions)
            rinfo["programme_issues"] = r["programme_issues"]
            rinfo["programme_fixes"] = r["programme_fixes"]
            rinfo["rooms"] = len(r["programme"]["rooms"]) if isinstance(r.get("programme"), dict) else None
            if r["programme_issues"]:
                problems = ["programme: " + i for i in r["programme_issues"]]
            else:
                s = r["solve"]
                rinfo["solve"] = s
                if s["status"] == "conflict":
                    out["conflicts"], out["conflict_true"] = s["conflicts"], s.get("conflict_true")
                    rinfo["conflicts"] = s["conflicts"]
                    out["plain"] = s.get("plain")
                    if len(s["conflicts"]) <= 4:
                        problems = ["conflict %s: %s" % (c["name"], c["text"]) for c in s["conflicts"]]
                    else:
                        problems = ["conflict: " + x for x in s.get("plain") or []]
                    problems.append("These requirements cannot all hold at once; change the programme so at least one of them goes.")
                elif s["status"] == "timeout":
                    out["plain"] = s.get("plain")
                    problems = ["the solver did not decide within %d s; tightest: %s; widen area ranges or remove links" % (
                        limit_per_floor * b["floors"], "; ".join(s.get("tightest") or []))]
                else:
                    out["plans"] = r["plans"]
                    out["conflicts"], out["conflict_true"] = [], None
                    out["not_decided"] = s.get("not_decided")
                    bi = _best(r["plans"])
                    rinfo["hard_failures"] = [p["check"]["hard_failures"] for p in r["plans"]]
                    if r["plans"][bi]["check"]["hard_failures"] == 0:
                        out["status"] = "pass"
                        out["best"] = bi
                        out["rounds"].append(rinfo)
                        break
                    out["best"] = bi
                    problems = ["check %s failed: %s" % (c["id"], c["detail"]) for c in _fails(r["plans"][bi])]
        rinfo["problems"] = problems
        out["rounds"].append(rinfo)
        last = res["content"]
        if rnd == max_repairs:
            break
        msgs = [sys_msg, {"role": "user", "content": site}, {"role": "assistant", "content": last},
                {"role": "user", "content": prompts.A_REPAIR + "\n\nProblems:\n- " + "\n- ".join(problems)}]
    if out["status"] != "pass" and out["conflicts"] and not out["plans"]:
        out["status"] = "conflict"
    out["usd"] = round(sum(c["usd"] for c in out["calls"]), 6)
    out["tokens_in"] = sum(c["tokens_in"] for c in out["calls"])
    out["tokens_out"] = sum(c["tokens_out"] for c in out["calls"])
    out["seconds_total"] = round(time.time() - t0, 1)
    out["model_seconds"] = round(sum(c["seconds"] for c in out["calls"]), 1)
    return out


def plan_from_drawing(d, b):
    """The model's rectangles as a plan the pipeline can open and check. Returns (plan, links, entrance, problems)."""
    probs = []
    fp = d.get("footprint") or {}
    try:
        fpi = {k: int(fp[k]) for k in ("x", "y", "w", "h")}
    except (KeyError, TypeError, ValueError):
        return None, [], None, ["no readable footprint"]
    floors = []
    for fl in d.get("floors") or []:
        rooms, seen = [], set()
        for r in fl.get("rooms") or []:
            try:
                rr = {"id": str(r["id"]), "type": r["type"], "name": str(r.get("name") or r["id"]),
                      "x": int(r["x"]), "y": int(r["y"]), "w": int(r["w"]), "h": int(r["h"])}
            except (KeyError, TypeError, ValueError):
                probs.append("a room on floor %s is unreadable" % fl.get("level"))
                continue
            if rr["type"] == "stair":
                rr["id"] = "stair"
            if rr["id"] in seen:
                probs.append("room id %s repeated on floor %s" % (rr["id"], fl.get("level")))
                continue
            seen.add(rr["id"])
            rooms.append(rr)
        floors.append({"level": int(fl.get("level", len(floors))), "rooms": rooms})
    floors.sort(key=lambda f: f["level"])
    from .rulesdata import DEFAULTS
    plan = {"footprint": fpi, "floors": floors, "floor_height_mm": b["floor_h"],
            "walls": {"outer": b.get("wall_out", 230), "inner": b.get("wall_in", 115), "convention": DEFAULTS["convention"]}}
    st = [r for f in floors for r in f["rooms"] if r["type"] == "stair"]
    if st:
        _, _, info = stair_box(b["floor_h"])
        plan["stair"] = dict(info, x=st[0]["x"], y=st[0]["y"], w=st[0]["w"], h=st[0]["h"], position=b["stair"])
    links = []
    for l in d.get("links") or []:
        try:
            links.append((int(l["floor"]), str(l["a"]), str(l["b"])))
        except (KeyError, TypeError, ValueError):
            continue
    return plan, links, str(d.get("entrance") or ""), probs


def route_b(raw, client, trace_dir, max_repairs=3):
    t0 = time.time()
    site_, early = precheck(raw, "B", client.model)
    if early:
        return early
    b, sb, bld = site_
    s, l, _ = stair_box(b["floor_h"])
    site = prompts.site_text(b, bld, sb)
    sys_msg = {"role": "system", "content": prompts.B_SYSTEM}
    msgs = [sys_msg, {"role": "user", "content": site}]
    out = {"brief": b["id"], "route": "B", "model": client.model, "prompt": prompts.PROMPT_VERSION, "calls": [], "rounds": [],
           "status": "fail", "plans": [], "conflicts": [], "conflict_true": None}
    for rnd in range(max_repairs + 1):
        try:
            res = client.complete(msgs, prompts.B_SCHEMA, "plan")
        except CallFailed as e:
            out["rounds"].append({"round": rnd, "error": str(e)})
            out["status"] = "error"
            break
        out["calls"].append(_rec(res, os.path.join(trace_dir, "%s_r%d.json" % (b["id"], rnd))))
        d, err = _parse(res["content"])
        rinfo = {"round": rnd}
        if err:
            problems = [err]
        else:
            plan, links, ent, probs = plan_from_drawing(d, b)
            if plan is None:
                problems = probs
            else:
                plan = pipeline.finish(plan, raw, b, links, ent, bld, sb)
                out["plans"] = [plan]
                out["best"] = 0
                rinfo["hard_failures"] = [plan["check"]["hard_failures"]]
                rinfo["failed"] = [c["id"] for c in _fails(plan)]
                if plan["check"]["hard_failures"] == 0 and not probs:
                    out["status"] = "pass"
                    out["rounds"].append(rinfo)
                    break
                problems = probs + ["check %s failed: %s" % (c["id"], c["detail"]) for c in _fails(plan)]
        rinfo["problems"] = problems
        out["rounds"].append(rinfo)
        if rnd == max_repairs:
            break
        msgs = [sys_msg, {"role": "user", "content": site}, {"role": "assistant", "content": res["content"]},
                {"role": "user", "content": prompts.B_REPAIR + "\n\nFailures:\n- " + "\n- ".join(problems)}]
    out["usd"] = round(sum(c["usd"] for c in out["calls"]), 6)
    out["tokens_in"] = sum(c["tokens_in"] for c in out["calls"])
    out["tokens_out"] = sum(c["tokens_out"] for c in out["calls"])
    out["seconds_total"] = round(time.time() - t0, 1)
    out["model_seconds"] = round(sum(c["seconds"] for c in out["calls"]), 1)
    return out
