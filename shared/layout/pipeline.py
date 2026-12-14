"""Brief + programme -> solved, opened and checked plans. Shared by route A and the solver timing runs."""
import copy

from shared.layout_check import check as independent_check

from . import brief as briefmod, openings, packs, programme as progmod, scores as scoremod, sizing


def site(raw_brief):
    b = briefmod.load(raw_brief)
    sb = packs.setbacks(b)
    bld = packs.buildable(b, sb)
    return b, sb, bld


def finish(plan, raw_brief, b, links, entrance, bld, sb):
    plan = copy.deepcopy(plan)
    plan["entrance"] = entrance
    plan["plot"] = {"w": b["plot_w"], "d": b["plot_d"], "facing": b["facing"]}
    plan["buildable"] = {k: bld[k] for k in ("x", "y", "w", "h")}
    plan["setbacks"] = {"front": sb["front"], "rear": sb["rear"], "left": bld["left"], "right": bld["right"],
                        "pack": sb["pack"], "clause": sb["clause"], "verified": sb["verified"]}
    plan["links"] = [list(l) for l in links]
    openings.place(plan, links, entrance, b["floors"], b["stair"])
    plan["check"] = independent_check(plan, raw_brief)
    plan["scores"] = scoremod.scores(plan)
    return plan


def area_budget(b, prog, bld):
    """Programme issues when a floor's minimum areas (raised to the clear minimums, walls counted) exceed what one floor holds."""
    from .rulesdata import DEFAULTS
    fw = sizing.footprint_width(b, prog, bld)
    lim = sizing.inner_limits(b, bld)
    cap = fw * lim["h"] / 1e6
    spare = DEFAULTS.get("area_spare_min", 0.0)
    out = []
    for f, (lo, hi) in enumerate(sizing.floor_areas(b, prog)):
        if lo > cap * (1 - spare) + 1e-6:
            out.append("area budget: floor %d rooms at their area_min_m2 (raised to the national minimums once walls are counted%s) add up to %.1f m2; "
                       "one floor holds at most %.1f m2 on wall centre lines and at least %d%% must stay spare, so keep them under %.1f m2. "
                       "Lower area_min values, drop a room you added, or move rooms to another floor"
                       % (f, ", stair box included" if b["floors"] == 2 else "", lo, cap, round(spare * 100), cap * (1 - spare)))
    return out


def from_programme(raw_brief, prog_raw, limit_per_floor=10, n_solutions=3):
    """Returns {'programme_issues', 'programme_fixes', 'solve': {...}, 'plans': [...]}"""
    b, sb, bld = site(raw_brief)
    prog, issues, fixes = progmod.check(prog_raw, b)
    if not issues:
        issues = area_budget(b, prog, bld)
    out = {"programme_issues": issues, "programme_fixes": fixes, "programme": prog, "plans": [], "solve": None}
    if issues:
        return out
    from . import solver  # optional library: imported only when a layout is solved
    res = solver.solve(b, prog, bld, limit_per_floor=limit_per_floor, n_solutions=n_solutions)
    out["solve"] = {k: v for k, v in res.items() if k != "plans"}
    links = openings.links_from_programme(prog)
    done = [finish(p, raw_brief, b, links, prog["entrance"], bld, sb) for p in res["plans"]]
    # rank: hard failures first, then the soft scores; keep the best n_solutions
    order = sorted(range(len(done)), key=lambda i: (done[i]["check"]["hard_failures"], done[i]["scores"]["total"], i))
    out["plans"] = [done[i] for i in order[:n_solutions]]
    out["candidates"] = len(done)
    return out
