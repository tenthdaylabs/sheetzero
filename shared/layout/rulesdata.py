"""Readers for the data files: national minimum sizes, defaults, Vastu preferences."""
import json
import math
import os

from . import DATA


def _load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


DEFAULTS = _load("defaults.json")
MIN_SIZES = _load("min_sizes_national.json")
VASTU = _load("vastu.json")
GRID = DEFAULTS["grid_mm"]


def forbidden_pair(t1, t2):
    for a, b in DEFAULTS["forbidden_door_pairs"]:
        if (t1, t2) in ((a, b), (b, a)):
            return True
    return False


def min_size(rtype, brief, cars=1):
    """(min_area_m2, min_width_mm, min_length_mm) a room of this type must have; national values only if the brief keeps them on."""
    small = DEFAULTS["small_room_min_width_mm"].get(rtype, 900)
    area, width, length = 0.0, small, 0
    if rtype == "parking":
        ps = MIN_SIZES["rooms"]["parking"]
        return (0.0, int(ps["stall_width_m"] * 1000) * max(1, cars), int(ps["stall_length_m"] * 1000))
    if brief["min_sizes"] == "national":
        r = MIN_SIZES["rooms"]
        if rtype in MIN_SIZES["habitable_types"]:
            area, width = r["habitable"]["other_area_m2"], max(width, int(r["habitable"]["min_width_m"] * 1000))
        elif rtype in ("kitchen", "toilet"):
            area, width = r[rtype]["area_m2"], max(width, int(r[rtype]["min_width_m"] * 1000))
    return (area, width, length)


def stair_box(floor_h_mm):
    """Dog-leg stair: (short_mm, long_mm, info) for the floor height, from the national stair limits."""
    s = MIN_SIZES["stair"]
    riser_max, tread, width = s["riser_max_m"] * 1000, s["tread_min_m"] * 1000, s["width_min_m"] * 1000
    risers = math.ceil(floor_h_mm / riser_max - 1e-9)
    if risers % 2:
        risers += 1
    treads_per_flight = risers // 2 - 1
    run = treads_per_flight * tread
    long_side = int(math.ceil((run + width) / GRID) * GRID)
    short_side = int(math.ceil((2 * width + 100) / GRID) * GRID)
    return short_side, long_side, {"risers": risers, "riser_mm": round(floor_h_mm / risers, 1), "tread_mm": tread,
                                   "flight_width_mm": width, "treads_per_flight": treads_per_flight, "type": "dogleg"}
