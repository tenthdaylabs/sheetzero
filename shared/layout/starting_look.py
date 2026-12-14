"""The starting look of a house made by "Use this plan": a ready palette, the ground storey of the road side in a mid tone
between the palette's wall and trim colours, sunshades, floor bands on a house of more than one storey, and the door canopy. Every step is one of the app's
own edit operations (shared/edits.py) written to the edit log, so the activity list shows it and Undo takes it back.
A step the app refuses is skipped; the rest still apply."""
from shared import edits, look

# the three plans of one design look different at once
PALETTES = ("green_stone", "slate_white", "sand_charcoal")
SIDE = {"front": "S", "rear": "N", "left": "W", "right": "E"}


def palette_for(plan_id):
    """p1, p2, p3 -> a ready palette id; anything else -> the first."""
    try:
        i = int(str(plan_id).lstrip("p")) - 1
    except ValueError:
        i = 0
    return PALETTES[i % len(PALETTES)] if i >= 0 else PALETTES[0]


MID = 0.45  # the ground storey of the road side: this far from the wall colour towards the trim colour


def mid_tone(wall, trim, t=MID):
    a = [int(wall[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(trim[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join("%02X" % round(x + (y - x) * t) for x, y in zip(a, b))


def operations(spec, palette):
    pal = next(p for p in look.PALETTES if p["id"] == palette)
    first = (spec.get("storeys") or [{"name": "GF"}])[0]["name"]
    road = SIDE.get((spec.get("plot") or {}).get("road", "front"), "S")
    ops = [{"op": "apply_palette", "palette": palette},
           # only the ground storey of the road side, in a mid tone; the storey above keeps the wall colour
           {"op": "set_wall_colour", "wall": "%s_%s" % (first, road), "colour": mid_tone(pal["colours"]["wall"], pal["colours"]["accent"])},
           {"op": "set_sunshades", "on": True}]
    if len(spec.get("storeys") or []) > 1:
        ops.append({"op": "set_bands", "on": True})
    # a canopy 0.2 m past the door at each side stays clear of the sunshade of the window beside it
    # (shared/layout/openings.py keeps that window CANOPY_CLEAR_MM from the door)
    from .openings import CANOPY_SIDE_MM
    ops.append({"op": "set_canopy", "on": True, "side_overhang": CANOPY_SIDE_MM / 1000.0})
    return ops


def apply(spec, log, palette, units="m"):
    """Returns (spec, log, report). report = {palette, name, applied: [descriptions], already: [ops the house had],
    skipped: [{op, reason}]}."""
    rep = {"palette": palette, "name": next(p["name"] for p in look.PALETTES if p["id"] == palette), "applied": [], "already": [], "skipped": []}
    for op in operations(spec, palette):
        new_log, res = edits.log_apply(log, spec, op, units)
        if res["ok"]:
            log, spec = new_log, res["spec"]
            rep["applied"].append(res["description"])
        elif "already" in str(res.get("error", "")):
            rep["already"].append(op["op"])  # the house has it already: nothing to change, nothing to undo
        else:
            rep["skipped"].append({"op": op["op"], "reason": res.get("error", "refused")})
    return spec, log, rep
