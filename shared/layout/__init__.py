"""Design by brief: a written brief becomes room rectangles, doors and windows, checked against the rules listed.

The solver needs the optional library in requirements-design.txt; everything else here runs without it.
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")


def solver_available():
    try:
        import ortools.sat.python.cp_model  # noqa: F401
        return True
    except Exception:
        return False


INSTALL_HINT = "Install the layout solver with:  python -m pip install -r requirements-design.txt  (then restart SheetZero)."
