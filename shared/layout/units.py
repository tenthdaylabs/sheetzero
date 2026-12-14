"""Lengths in feet and inches or metres in, millimetres out."""
import re

MM = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "ft": 304.8, "in": 25.4}
_FT_IN = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(?:'|ft|feet)\s*(?:(\d+(?:\.\d+)?)\s*(?:\"|in|inch|inches)?)?\s*$", re.I)
_PLAIN = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(mm|cm|m|ft|feet|in|inch|inches|'|\")\s*$", re.I)


class UnitError(ValueError):
    pass


def to_mm(value, unit=None):
    """30, 'ft' -> 9144. Also '30ft', "30'6\"", '9.14 m', '9140mm'. Returns an int number of millimetres."""
    if isinstance(value, bool):
        raise UnitError("a length cannot be true or false")
    if isinstance(value, (int, float)):
        if unit is None:
            raise UnitError("a bare number needs a unit (mm, cm, m, ft or in)")
        u = unit.lower().strip()
        u = {"feet": "ft", "'": "ft", "inch": "in", "inches": "in", '"': "in"}.get(u, u)
        if u not in MM:
            raise UnitError("unknown unit %r" % unit)
        if value < 0:
            raise UnitError("a length cannot be negative")
        return int(round(value * MM[u]))
    if not isinstance(value, str):
        raise UnitError("a length must be a number with a unit or a text like 30ft or 9.14m")
    m = _FT_IN.match(value)
    if m:
        ft = float(m.group(1))
        inch = float(m.group(2)) if m.group(2) else 0.0
        return int(round(ft * MM["ft"] + inch * MM["in"]))
    m = _PLAIN.match(value)
    if m:
        return to_mm(float(m.group(1)), m.group(2))
    raise UnitError("cannot read the length %r" % value)


def m(mm):
    return round(mm / 1000.0, 2)
