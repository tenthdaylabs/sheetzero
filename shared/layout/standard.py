"""The standard room list: a room programme written by code from the brief's fields, with no model.

Rooms go to floors by a fixed habit (living, kitchen, parking and the pooja room on the ground floor; on two floors most
bedrooms upstairs), sizes start from typical ranges and are lowered toward the wall-aware minimums until each floor
leaves the spare area asked for in the data, and doors follow a simple pattern (a passage serves bedrooms and toilets).
"""
import math

from .rulesdata import DEFAULTS
from .sizing import floor_areas, footprint_width, gross_min_m2, inner_limits

# typical centre-line ranges (m2); working choices, not rules
TYPICAL = {"living": (11, 30), "kitchen": (6, 15), "dining": (7, 16), "bedroom": (9, 20), "master": (10.5, 22), "toilet": (3.3, 6.5),
           "pooja": (1.8, 5), "sitout": (2.5, 8), "passage": (2, 12), "utility": (3, 7), "store": (2, 6), "study": (8.5, 15),
           "office": (8.5, 15), "family": (10, 20), "guest": (9, 18), "terrace": (1.5, 60)}
NAMES = {"living": "Living room", "kitchen": "Kitchen", "dining": "Dining", "bedroom": "Bedroom", "toilet": "Toilet", "pooja": "Pooja room",
         "sitout": "Sit-out", "passage": "Passage", "utility": "Utility", "store": "Store", "study": "Study", "office": "Office",
         "family": "Family room", "guest": "Guest room", "terrace": "Balcony", "parking": "Parking"}
GROUND_ONLY = ("living", "kitchen", "dining", "parking", "sitout", "pooja", "utility")


def _room(rid, rtype, name, floor, lo, hi, side="any", zone="public", links=()):  # noqa: E302
    return {"id": rid, "type": rtype, "name": name, "floor": floor, "area_min_m2": round(lo, 1), "area_max_m2": round(hi, 1),
            "adjacent_to": list(links), "zone": zone, "outside_wall": False, "preferred_side": side}


def programme(b, bld):
    """A programme (same shape as the model writes) for brief b on buildable area bld."""
    if b["floors"] == 2:
        return fit(b, _two_floors(b), bld)
    return fit(b, _one_floor(b), bld)


def _namer(b):
    names = {t: list(v) for t, v in b.get("names", {}).items()}

    def name_of(t, i=None):
        if names.get(t):
            return names[t].pop(0)
        return NAMES[t] + ("" if i is None else " %d" % i)
    return name_of


def _common_ground(b, rooms, name_of, q):
    """Rooms that live on the ground floor: sit-out, living, parking, dining, kitchen, pooja, utility. Returns the entrance id."""
    cars = max(1, b["cars"]) if q.get("parking") else 0
    entrance = "sitout" if q.get("sitout") else "living"
    if q.get("sitout"):
        rooms.append(_room("sitout", "sitout", name_of("sitout"), 0, *TYPICAL["sitout"], side="front", links=["living"]))
    rooms.append(_room("living", "living", name_of("living"), 0, *TYPICAL["living"], side="front"))
    if q.get("parking"):
        rooms.append(_room("parking", "parking", name_of("parking"), 0, 13.5 * cars, 18 * cars, "front", zone="service"))
    if q.get("dining"):
        rooms.append(_room("dining", "dining", name_of("dining"), 0, *TYPICAL["dining"], links=["living"]))
    rooms.append(_room("kitchen", "kitchen", name_of("kitchen"), 0, *TYPICAL["kitchen"], side="rear", zone="service",
                       links=["dining" if q.get("dining") else "living"]))
    if q.get("pooja"):
        rooms.append(_room("pooja", "pooja", name_of("pooja"), 0, *TYPICAL["pooja"]))
        rooms[-1]["attach_any"] = list(DEFAULTS.get("attach_any", {}).get("pooja", ["living"]))
    for i in range(q.get("utility", 0)):
        rooms.append(_room("utility%d" % (i + 1), "utility", name_of("utility"), 0, *TYPICAL["utility"], side="rear", zone="service"))
        rooms[-1]["attach_any"] = list(DEFAULTS.get("attach_any", {}).get("utility", ["kitchen"]))
    return entrance


def _two_floors(b):
    """Ground: the day rooms, parking, the pooja room and one common toilet (a guest bedroom only from four bedrooms up).
    First: the bedrooms off one passage, the master with its own toilet, the other toilets, a family room or study if asked,
    and an open terrace that takes up the area the ground floor needs more of. This is the arrangement the model's
    passing two-floor room lists used most."""
    q = dict(b["requested"])
    name_of = _namer(b)
    rooms = []
    beds = q.pop("bedroom", 0)
    toilets = q.pop("toilet", 1)
    entrance = _common_ground(b, rooms, name_of, q)
    living = rooms[[r["id"] for r in rooms].index("living")]
    if b["stair"] == "inside":
        living["adjacent_to"].append("stair")
    rooms.append(_room("toilet1", "toilet", "Common toilet", 0, *TYPICAL["toilet"], zone="service", links=["living"]))
    ground_beds = 1 if beds >= 4 else 0
    n_toilet = 1
    up_toilets = max(0, toilets - 1)
    for i in range(ground_beds):
        rooms.append(_room("bed%d" % beds, "bedroom", name_of("guest") if q.get("guest") else "Bedroom %d" % beds, 0, *TYPICAL["bedroom"],
                           side="rear", zone="private", links=["living"]))
        if toilets >= beds:
            # four bedrooms or more: the ground bedroom has its own toilet, which also gives the floor above a second
            # toilet to sit over
            n_toilet += 1
            rooms.append(_room("toilet%d" % n_toilet, "toilet", "Attached toilet", 0, *TYPICAL["toilet"], zone="service", links=["bed%d" % beds]))
            up_toilets -= 1
    for t in ("office", "store", "guest"):
        for i in range(q.get(t, 0) - (1 if (t == "guest" and ground_beds) else 0)):
            rooms.append(_room("%s%d" % (t, i + 1), t, name_of(t), 0, *TYPICAL[t], links=["living"]))
    up_beds = beds - ground_beds
    up = ["stair"] + ["bed%d" % (i + 1) for i in range(up_beds)]
    rooms.append(_room("passage1", "passage", "Upper passage", 1, *TYPICAL["passage"], links=up))
    for i in range(up_beds):
        key = "master" if i == 0 else "bedroom"
        rid = "bed%d" % (i + 1)
        rooms.append(_room(rid, "bedroom", name_of("bedroom", i + 1), 1, *TYPICAL[key], side="rear", zone="private"))
        # the master has its own toilet; from four bedrooms up the other bedrooms get theirs too, so the passage needs fewer doors
        if (i == 0 or ground_beds) and up_toilets:
            n_toilet += 1
            rooms.append(_room("toilet%d" % n_toilet, "toilet", "Attached toilet", 1, *TYPICAL["toilet"], zone="service", links=[rid]))
            up_toilets -= 1
    for _ in range(up_toilets):
        n_toilet += 1
        rooms.append(_room("toilet%d" % n_toilet, "toilet", "Toilet %d" % n_toilet, 1, *TYPICAL["toilet"], zone="service", links=["passage1"]))
    for t in ("family", "study"):
        for i in range(q.get(t, 0)):
            rooms.append(_room("%s%d" % (t, i + 1), t, name_of(t), 1, *TYPICAL[t], links=["passage1"]))
    rooms.append(_room("terrace", "terrace", "Balcony", 1, *TYPICAL["terrace"], side="front", links=["passage1"]))
    return {"entrance": entrance, "rooms": rooms, "notes": "standard room list written by code"}


def _one_floor(b):
    """One floor: the day rooms at the front, bedrooms and toilets off a passage at the back."""
    q = dict(b["requested"])
    name_of = _namer(b)
    rooms = []
    beds = q.pop("bedroom", 0)
    toilets = q.pop("toilet", 1)
    entrance = _common_ground(b, rooms, name_of, q)
    need_passage = beds + toilets > 2
    hub = "passage0" if need_passage else "living"
    if need_passage:
        rooms.append(_room("passage0", "passage", name_of("passage"), 0, *TYPICAL["passage"], links=["living"]))
    for t in ("office", "study", "family", "guest", "store"):
        for i in range(q.get(t, 0)):
            rooms.append(_room("%s%d" % (t, i + 1), t, name_of(t), 0, *TYPICAL[t], links=["living" if t in ("office", "family") else hub]))
    n_toilet = 0
    for i in range(beds):
        rid = "bed%d" % (i + 1)
        rooms.append(_room(rid, "bedroom", name_of("bedroom", i + 1), 0, *TYPICAL["master" if i == 0 else "bedroom"], side="rear",
                           zone="private", links=[hub]))
        if i == 0 and toilets > 1:
            n_toilet += 1
            rooms.append(_room("toilet%d" % n_toilet, "toilet", "Attached toilet", 0, *TYPICAL["toilet"], zone="service", links=[rid]))
    while n_toilet < toilets:
        n_toilet += 1
        rooms.append(_room("toilet%d" % n_toilet, "toilet", "Toilet %d" % n_toilet if n_toilet > 1 else "Common toilet", 0,
                           *TYPICAL["toilet"], zone="service", links=[hub]))
    return {"entrance": entrance, "rooms": rooms, "notes": "standard room list written by code"}


def fit(b, prog, bld):
    """Lower minimums (toward the wall-aware minimums) and raise maximums until each floor leaves the target spare and the
    floors can share one footprint."""
    spare = DEFAULTS.get("area_spare_target", 0.15)
    fw = footprint_width(b, prog, bld)
    cap = fw * inner_limits(b, bld)["h"] / 1e6
    for f, (lo, hi) in enumerate(floor_areas(b, prog)):
        target = (1 - spare) * cap
        rooms = [r for r in prog["rooms"] if r["floor"] == f]
        if lo > target:
            gm = {r["id"]: gross_min_m2(r["type"], b, max(1, b["cars"])) for r in rooms}
            slack = sum(max(0.0, r["area_min_m2"] - gm[r["id"]]) for r in rooms)
            k = min(1.0, (lo - target) / slack) if slack > 0 else 0
            for r in rooms:
                r["area_min_m2"] = round(r["area_min_m2"] - k * max(0.0, r["area_min_m2"] - gm[r["id"]]), 1)
        # maximums: the floor must be able to fill at least the smallest footprint
        lo2, hi2 = floor_areas(b, prog)[f]
        if hi2 < fw * 3000 / 1e6 or hi2 < lo2 * 1.3:
            for r in rooms:
                r["area_max_m2"] = round(max(r["area_max_m2"], r["area_min_m2"] * 1.6), 1)
    for r in prog["rooms"]:
        r["area_max_m2"] = max(r["area_max_m2"], round(r["area_min_m2"] + 1.0, 1))
    return prog


def describe(prog):
    return ", ".join("%s (floor %d, %.0f-%.0f m2)" % (r["name"], r["floor"], r["area_min_m2"], r["area_max_m2"]) for r in prog["rooms"])


def rebalance(b, prog, bld, ground_max=0.72, upper_max=0.85):
    """For a model's two-floor room list: move ground floor bedrooms (with a toilet that serves only them) upstairs while
    the ground floor is too full at its smallest sizes and the upper floor has space, and widen tight upper area limits.
    Returns (programme, notes). Plain code; the model is not asked again."""
    import copy
    prog = copy.deepcopy(prog)
    notes = []
    for r in prog["rooms"]:
        if r["area_max_m2"] < r["area_min_m2"] * 1.6:
            r["area_max_m2"] = round(r["area_min_m2"] * 1.6, 1)
    if b["floors"] != 2:
        return prog, notes
    fw = footprint_width(b, prog, bld)
    cap = fw * inner_limits(b, bld)["h"] / 1e6
    by_id = {r["id"]: r for r in prog["rooms"]}
    while True:
        lo0, lo1 = (x[0] for x in floor_areas(b, prog))
        if lo0 <= ground_max * cap:
            break
        beds = [r for r in prog["rooms"] if r["floor"] == 0 and r["type"] == "bedroom"]
        if not beds:
            break
        bed = max(beds, key=lambda r: r["area_min_m2"])
        own = [by_id[o] for o in bed["adjacent_to"] if o in by_id and by_id[o]["type"] == "toilet"
               and set(by_id[o]["adjacent_to"]) <= {bed["id"]}]
        ground_toilets = [r for r in prog["rooms"] if r["floor"] == 0 and r["type"] == "toilet"]
        if len(own) >= len(ground_toilets):
            own = own[:max(0, len(ground_toilets) - 1)]  # keep one toilet downstairs
        add = gross_min_m2("bedroom", b) + sum(gross_min_m2("toilet", b) for _ in own)
        if lo1 + add > upper_max * cap:
            break
        hub = next((r for r in prog["rooms"] if r["floor"] == 1 and r["type"] == "passage"), None)
        if hub is None:
            hub = _room("passage_up", "passage", "Upper passage", 1, *TYPICAL["passage"], links=["stair"])
            prog["rooms"].append(hub)
            by_id[hub["id"]] = hub
        for r in [bed] + own:
            for o in prog["rooms"]:
                if o is not r and r["id"] in o["adjacent_to"] and o not in own and o is not bed:
                    o["adjacent_to"].remove(r["id"])
            r["adjacent_to"] = [x for x in r["adjacent_to"] if x in [y["id"] for y in [bed] + own]]
            r["floor"] = 1
        bed["adjacent_to"].append(hub["id"])
        for t in [x for x in ground_toilets if x not in own and bed["id"] in x["adjacent_to"]]:
            t["adjacent_to"].remove(bed["id"])
        notes.append("%s moved upstairs (the ground floor was too full)" % bed.get("name", bed["id"]))
    return prog, notes
