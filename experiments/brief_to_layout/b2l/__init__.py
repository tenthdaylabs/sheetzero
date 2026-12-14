"""The experiment's code now lives in the product: shared/layout (and shared/layout_check for the checker).
This package keeps the experiment-only parts (the model client with spend caps and traces, the two routes) and
makes the old module names point at the product modules, so the scripts and saved runs here keep working."""
import importlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(ROOT))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from shared.layout import DATA  # noqa: E402,F401

for _m in ("units", "brief", "packs", "rulesdata", "programme", "sizing", "solver", "openings", "scores", "feasibility", "draw",
           "prompts", "pipeline", "standard", "bridge", "design", "understand"):
    try:
        _mod = importlib.import_module("shared.layout." + _m)
    except ImportError:  # the solver needs the optional library
        continue
    sys.modules[__name__ + "." + _m] = _mod
    globals()[_m] = _mod
