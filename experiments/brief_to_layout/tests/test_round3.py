import copy

import pytest

pytest.importorskip("ortools", reason="the optional layout solver is not installed (requirements-design.txt)", exc_type=ImportError)

from b2l import pipeline, solver
from b2l.rulesdata import DEFAULTS
from test_solver_checker import RAW, PROG


def test_speed_bounds_are_on_and_sound():
    assert solver.OPTS["gross_bound"] and solver.OPTS["gross_width"]
    # the redundant bounds must not cut off a plan the exact rules allow: the fixture still draws
    out = pipeline.from_programme(RAW, copy.deepcopy(PROG), limit_per_floor=10, n_solutions=1)
    assert out["plans"] and out["plans"][0]["check"]["hard_failures"] == 0


def test_area_budget_keeps_the_minimum_spare():
    b, sb, bld = pipeline.site(RAW)
    prog = copy.deepcopy(PROG)
    fw = solver.footprint_width(b, prog, bld)
    cap = fw * solver.inner_limits(b, bld)["h"] / 1e6
    lo = solver.floor_areas(b, prog)[0][0]
    # push the floor minimums to 95% of capacity: under the cap, but over the spare rule
    extra = 0.95 * cap - lo
    prog["rooms"][2]["area_min_m2"] += extra
    prog["rooms"][2]["area_max_m2"] += extra
    out = pipeline.from_programme(RAW, prog, n_solutions=1)
    assert DEFAULTS["area_spare_min"] > 0
    assert any(i.startswith("area budget") and "spare" in i for i in out["programme_issues"])


def test_prompt_states_the_spare_target():
    from b2l import prompts
    b, sb, bld = pipeline.site(RAW)
    text = prompts.site_text(b, bld, sb, bld["w"])
    assert "%d%% spare" % round(100 * DEFAULTS["area_spare_target"]) in text
