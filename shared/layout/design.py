"""One design job: brief -> fit check -> room list (standard or model) -> rooms placed -> plans checked -> drawings.

run() reports each stage as it starts and ends, and always ends in one of: plans, refused, conflict, undecided, error.
No stage waits without a limit: the model client has its own timeout and the solver its own time limits.
"""
import copy
import json
import math
import time

from . import brief as briefmod, draw, feasibility, openings, packs, programme as progmod, prompts, scores as scoremod, solver_available, standard
from .bridge import to_spec
from .packs import PackError
from .sizing import footprint_width, inner_limits

STAGES = [("reading", "Reading your brief"), ("fit", "Checking it can fit"), ("room_list", "Writing the room list"),
          ("placing", "Placing the rooms"), ("checking", "Checking every plan"), ("drawing", "Drawing")]
CHECK_LABELS = {"wall_convention": "Wall thickness as the brief asks", "rooms_present": "Every room asked for is there",
                "no_overlap": "No rooms overlap", "no_gap": "Rooms fill the footprint", "inside_buildable": "Inside the setbacks",
                "reachable": "Every room reached from the main door", "doors_on_walls": "Doors on shared walls",
                "toilet_door": "No toilet opens into the kitchen or dining", "outside_wall": "Rooms that need light are on an outside wall",
                "min_sizes": "Minimum sizes (clear of walls)", "stair": "Stair fits for the floor height", "toilet_not_over_pooja": "No toilet above the pooja room",
                "parking_road_side": "Parking on the road side", "no_sliver": "No long narrow rooms", "openings_fit": "Doors and windows fit their walls"}
MAX_REPAIRS = 3
LAST = {}  # the room list behind the last plans (for saving regression fixtures)


class Stages:
    def __init__(self, report=None):
        self.list = [{"id": i, "label": l, "seconds": 0.0, "done": False} for i, l in STAGES]
        self.report = report or (lambda stage, stages: None)
        self.current, self.t0 = None, None

    def start(self, sid):
        self.stop()
        self.current, self.t0 = sid, time.time()
        self.report(sid, self.list)

    def stop(self, done=True):
        if self.current:
            for s in self.list:
                if s["id"] == self.current:
                    s["seconds"] = round(s["seconds"] + time.time() - self.t0, 2)
                    s["done"] = done or s["done"]
            self.current = None


def _change_for(option, raw):
    k = option["kind"]
    if k == "add_floor":
        return {"floors": 2, "stair": "inside"}
    if k == "min_off":
        return {"min_sizes": "off"}
    if k == "custom":
        return {"rules": {"pack": "custom", "setbacks": {"front": "1m", "rear": "0.5m", "left": "0m", "right": "0m"}}}
    if k == "vastu_none":
        return {"vastu": "none"}
    if k == "drop":
        t = option["type"]
        if t == "bedroom":
            return {"bedrooms": max(0, raw.get("bedrooms", 1) - 1)}
        if t == "toilet":
            return {"toilets": max(1, raw.get("toilets", 1) - 1)}
        return {"rooms": [r for r in raw.get("rooms", []) if r.get("type") != t]}
    return {}


def _ways(options, raw):
    return [{"label": o["label"], "change": _change_for(o, raw)} for o in options]


def _general_ways(b, raw, big_plot=False):
    """Ways out of a failed search. On a plot far larger than the rooms need, dropping a room only makes it worse, so
    none is offered then."""
    opts = []
    if b["floors"] == 1:
        opts.append({"kind": "add_floor", "label": "Add a floor"})
    for t in ([] if big_plot else sorted(t for t, n in b["requested"].items() if n and t not in ("living", "kitchen", "bedroom", "toilet"))):
        opts.append({"kind": "drop", "type": t, "label": "Drop the " + standard.NAMES.get(t, t).lower()})
    if b["vastu"] != "none":
        opts.append({"kind": "vastu_none", "label": "Try again without Vastu preferences"})
    if b["min_sizes"] == "national":
        opts.append({"kind": "min_off", "label": "Switch minimum sizes off"})
    return _ways(opts[:5], raw)


def _clear(r, fp, walls):
    def h(on):
        return walls["outer"] / 2 if on else walls["inner"] / 2
    cw = r["w"] - h(r["x"] == fp["x"]) - h(r["x"] + r["w"] == fp["x"] + fp["w"])
    cd = r["h"] - h(r["y"] == fp["y"]) - h(r["y"] + r["h"] == fp["y"] + fp["h"])
    return cw, cd


def _facts(plan, b):
    sc = plan["scores"]
    chk = {c["id"]: c for c in plan["check"]["checks"]}
    out = ["Passage %d%% of the floor" % round(100 * sc["passage_share"])]
    if chk.get("outside_wall", {}).get("pass"):
        out.append("Every bedroom, the living room, kitchen and toilets have an outside wall for a window")
    st = chk.get("toilets_stacked")
    if b["floors"] == 2 and st:
        if st.get("stacked"):
            out.append("Upstairs toilets sit over the toilet below")
        else:
            for n in st.get("not_stacked", []):
                out.append("Upstairs %s is not over a toilet: it needs its own pipe shaft on the outside wall" % n)
    if sc["living_at_entrance"]:
        out.append("The main door opens into the living area")
    if sc["bedrooms_through_bedroom_or_kitchen"]:
        out.append("%d bedroom(s) reached through another room" % len(sc["bedrooms_through_bedroom_or_kitchen"]))
    if b["cars"]:
        out.append("Parking for %d car%s on the road side" % (b["cars"], "s" if b["cars"] > 1 else ""))
    bd, fp = plan.get("buildable"), plan.get("footprint")
    if bd and fp and bd["w"] * bd["h"] > 0:
        wo, do = (fp["w"] + plan["walls"]["outer"]) / 1000.0, (fp["h"] + plan["walls"]["outer"]) / 1000.0
        out.append("The house is %.1f x %.1f m and uses %d%% of the buildable area (%.0f of %.0f m2)%s" % (
            wo, do, round(100 * wo * do / (bd["w"] * bd["h"] / 1e6)), wo * do, bd["w"] * bd["h"] / 1e6,
            "; it is sized from the room list, the rest stays open" if plan.get("sized") else ""))
    if any(r["type"] == "terrace" for fl in plan["floors"] for r in fl["rooms"]):
        out.append("The balcony is covered. Open terraces are not drawn yet.")
    return out


def card(plan, b, idx, spec_issues):
    walls = plan["walls"]
    fp = plan["footprint"]
    floors = []
    for fl in plan["floors"]:
        one = dict(plan, floors=[fl])
        title = "Plan %d, %s" % (idx + 1, "ground floor" if fl["level"] == 0 else "first floor")
        rooms = []
        for r in fl["rooms"]:
            cw, cd = _clear(r, fp, walls)
            rooms.append({"name": r["name"], "type": r["type"], "clear_w_mm": int(round(cw)), "clear_d_mm": int(round(cd)),
                          "clear_area_m2": round(cw * cd / 1e6, 2)})
        floors.append({"level": fl["level"], "label": "Ground floor" if fl["level"] == 0 else "First floor",
                       "svg": draw.plan_svg(one, title, ""), "rooms": rooms})
    checks = [{"id": c["id"], "label": CHECK_LABELS.get(c["id"], c["id"]), "pass": c["pass"], "detail": c["detail"]} for c in plan["check"]["checks"] if not c.get("note")]
    w_out = (fp["w"] + walls["outer"]) / 1000.0
    d_out = (fp["h"] + walls["outer"]) / 1000.0
    return {"id": "p%d" % (idx + 1), "title": "Plan %d" % (idx + 1), "floors": floors, "facts": _facts(plan, b),
            "checks": {"count": len(checks), "failures": sum(1 for c in checks if not c["pass"]), "list": checks},
            "relaxed": ("; ".join(plan["relaxed"]) if plan.get("relaxed") else False),
            "solver_seconds": plan.get("first_seconds"), "footprint_m": [round(w_out, 2), round(d_out, 2)],
            "built_up_m2": round(w_out * d_out * len(plan["floors"]), 1),
            "window_short": list(plan.get("window_short") or []),
            "warnings": [{"where": i.get("where", ""), "msg": i.get("msg", "")} for i in spec_issues if i.get("level") == "warn"]}


def _model_programme(client, msgs):
    res = client.complete(msgs, progmod.SCHEMA, "programme")
    try:
        return json.loads(res["content"]), res
    except ValueError:
        return None, res


JOB_SECONDS = 60  # the default answer time for a design job; the server reads its own setting


FALLBACK_S = 25  # seconds kept for the standard room list when the AI room list gives no plan


def run(raw, room_list="standard", client=None, report=None, limit_per_floor=10, rules_validate=None, deadline_s=None):
    """Returns (RESULT, specs) where specs maps plan id -> spec.json for "Use this plan".
    With the AI room list, the job keeps the last FALLBACK_S seconds for the standard room list: if the model's list
    gives no plan, the standard list is laid out and the result says so."""
    deadline_s = deadline_s or JOB_SECONDS
    if room_list != "ai" or client is None:
        return _run(raw, room_list, client, report, limit_per_floor, rules_validate, deadline_s)
    t0 = time.time()
    res, specs = _run(raw, "ai", client, report, limit_per_floor, rules_validate, max(15, deadline_s - FALLBACK_S))
    if res["status"] in ("plans", "refused", "error"):
        return res, specs
    left = deadline_s - (time.time() - t0)
    if left < 10:
        return res, specs
    res2, specs2 = _run(raw, "standard", None, report, limit_per_floor, rules_validate, left)
    if res2["status"] != "plans":
        return res, specs
    res2["reasons"] = ["The AI room list could not be laid out in time (%s); these plans use the standard room list." % (
        (res["reasons"] or ["no plan"])[0].rstrip("."))]
    res2.update(model=res["model"], usd=res["usd"], calls=res["calls"], seconds=round(time.time() - t0, 1))
    return res2, specs2


def _run(raw, room_list="standard", client=None, report=None, limit_per_floor=10, rules_validate=None, deadline_s=None):
    t_start = time.time()
    deadline_s = deadline_s or JOB_SECONDS
    deadline = t_start + deadline_s - 3  # leave a few seconds to check and draw
    st = Stages(report)
    meter = {"usd": 0.0, "calls": 0, "model": None}

    def result(status, plans=(), reasons=(), ways=(), brief=None):
        st.stop()
        st.report(None, st.list)
        return {"status": status, "plans": list(plans), "reasons": list(reasons), "ways_out": list(ways), "brief": brief or raw,
                "room_list": room_list, "model": meter["model"], "usd": round(meter["usd"], 5), "seconds": round(time.time() - t_start, 1),
                "calls": meter["calls"]}

    # reading
    st.start("reading")
    try:
        b = briefmod.load(raw)
    except briefmod.BriefError as e:
        return result("error", reasons=["The brief needs a fix: " + p for p in e.problems]), {}
    try:
        sb = packs.setbacks(b)
    except PackError as e:
        return result("refused", reasons=["The rule set has no row for this plot: %s" % e],
                      ways=_ways([{"kind": "custom", "label": "Use my own setbacks"}], raw) + [{"label": "Use no setbacks", "change": {"rules": {"pack": "none"}}}]), {}
    bld = packs.buildable(b, sb)
    # fit
    st.start("fit")
    fz = feasibility.check(b, bld)
    if fz:
        return result("refused", reasons=[fz["text"]], ways=_ways(fz["options"], raw)), {}
    if not solver_available():
        from . import INSTALL_HINT
        return result("error", reasons=["The layout solver is not installed. " + INSTALL_HINT]), {}
    from . import pipeline, solver

    # room list, placing; with a model, repair rounds go back to the room list
    msgs = None
    if room_list == "ai":
        if client is None:
            return result("error", reasons=["The AI room list needs an access key. The standard room list works without one."]), {}
        fw = bld["w"] if bld["w"] <= 12000 else None
        site = prompts.site_text(b, bld, sb, fw)
        msgs = [{"role": "system", "content": prompts.A_SYSTEM}, {"role": "user", "content": site}]
    last_reasons, last_status, solved, big = [], "error", None, False
    for rnd in range(MAX_REPAIRS + 1 if room_list == "ai" else 1):
        if time.time() > deadline - (12 if room_list == "ai" else 3):
            why = ["Not decided in %d seconds." % round(time.time() - t_start)] + [r for r in last_reasons[:2]]
            return result("undecided", reasons=why, ways=_general_ways(b, raw)), {}
        st.start("room_list")
        if room_list == "ai":
            prog_raw, res = _model_programme(client, msgs)
            meter["usd"] += float(res.get("usd") or 0)
            meter["calls"] += 1
            meter["model"] = res.get("model")
            if prog_raw is None:
                problems = ["the reply was not valid JSON"]
                msgs = msgs[:2] + [{"role": "assistant", "content": res.get("content") or ""},
                                   {"role": "user", "content": prompts.A_REPAIR + "\n\nProblems:\n- " + "\n- ".join(problems)}]
                continue
        else:
            prog_raw = standard.programme(b, bld)
        if room_list == "ai" and isinstance(prog_raw, dict) and isinstance(prog_raw.get("rooms"), list):
            try:
                p0, iss0, _ = progmod.check(prog_raw, b)
                if not iss0:
                    prog_raw, _notes = standard.rebalance(b, p0, bld)
            except Exception:
                pass
        prog, issues, fixes = progmod.check(prog_raw, b)
        for r in prog.get("rooms") or []:
            if r.get("type") == "terrace":
                r["name"] = "Balcony"  # the app draws it as a covered balcony; open terraces are not drawn yet
        if not issues:
            issues = pipeline.area_budget(b, prog, bld)
        if issues and room_list != "ai" and all(i.startswith("area budget") for i in issues):
            # the standard list is already at its smallest sizes: the plot cannot hold these rooms with room to lay them out
            fw = footprint_width(b, prog, bld)
            cap = fw * inner_limits(b, bld)["h"] / 1e6
            return result("refused", reasons=[
                "These rooms need more of each floor than this plot leaves after setbacks and walls: one floor holds %.1f m2, "
                "and a floor that is more than 90%% full at its smallest room sizes cannot be laid out." % cap],
                ways=_general_ways(b, raw)), {}
        if issues:
            last_status, last_reasons = "conflict", ["The room list does not fit: " + i for i in issues[:3]]
            if room_list == "ai":
                msgs = msgs[:2] + [{"role": "assistant", "content": json.dumps(prog_raw)},
                                   {"role": "user", "content": prompts.A_REPAIR + "\n\nProblems:\n- programme: " + "\n- programme: ".join(issues)}]
                continue
            break
        st.start("placing")
        s = solver.solve(b, prog, bld, limit_per_floor=limit_per_floor, n_solutions=3, deadline=deadline)
        if s["status"] == "ok":
            solved = (prog, s)
            break
        last_status = "conflict" if s["status"] == "conflict" else "undecided"
        last_reasons = list(s.get("plain") or [])
        big = bool(s.get("big_plot"))
        if time.time() > deadline - 12:
            break  # no time for another repair round
        if room_list != "ai":
            break
        problems = ["conflict: " + x for x in last_reasons] + ["These requirements cannot all hold at once; change the programme so at least one of them goes."]
        msgs = msgs[:2] + [{"role": "assistant", "content": json.dumps(prog_raw)},
                           {"role": "user", "content": prompts.A_REPAIR + "\n\nProblems:\n- " + "\n- ".join(problems)}]
    if not solved:
        if last_status == "undecided" or time.time() > deadline - 12:
            reasons = ["Not decided in %d seconds." % round(time.time() - t_start)] + [r for r in last_reasons if not r.startswith("not decided")][:3]
            return result("undecided" if last_status == "undecided" else last_status, reasons=reasons if last_status == "undecided" else
                          (last_reasons or ["No plan was found."]), ways=_general_ways(b, raw, big)), {}
        return result(last_status, reasons=last_reasons or ["No plan was found."], ways=_general_ways(b, raw, big)), {}
    prog, s = solved
    LAST["programme"] = prog
    # checking
    st.start("checking")
    links = openings.links_from_programme(prog)
    done = []
    for p in s["plans"]:
        p = pipeline.finish(p, raw, b, links, prog["entrance"], bld, sb)
        if p["check"]["hard_failures"]:
            continue
        spec = to_spec(p, b["id"], b)
        spec["name"] = "Designed house"
        issues = rules_validate(spec) if rules_validate else []
        if any(i.get("level") == "error" for i in issues):
            continue  # a plan the app's own rules would not take is not offered
        done.append((p, spec, issues))
    done.sort(key=lambda t: t[0]["scores"]["total"])
    done = done[:3]
    if not done:
        return result("conflict", reasons=["Plans were found but none passed every check; try again or change the brief."],
                      ways=_general_ways(b, raw)), {}
    # drawing
    st.start("drawing")
    cards, specs = [], {}
    for i, (p, spec, issues) in enumerate(done):
        c = card(p, b, i, issues)
        cards.append(c)
        specs[c["id"]] = spec
    return result("plans", plans=cards), specs
