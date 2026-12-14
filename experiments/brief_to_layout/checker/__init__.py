"""The independent checker now lives in the product as shared/layout_check. This name points at it."""
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)
from shared.layout_check import check  # noqa: E402,F401
from shared.layout_check import check as _check_module_func  # noqa: E402,F401
import shared.layout_check.check as _cm  # noqa: E402

sys.modules[__name__ + ".check"] = _cm
