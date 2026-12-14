"""The room programme: what the model writes. Nothing geometric. Checked here before the solver sees it."""
from .rulesdata import forbidden_pair

ROOM_TYPES = ["living", "dining", "kitchen", "bedroom", "toilet", "pooja", "sitout", "parking", "study", "office",
              "utility", "store", "passage", "family", "guest", "terrace"]
ZONES = ["public", "private", "service"]
SIDES = ["front", "rear", "left", "right", "any"]
ENTRANCE_TYPES = ("sitout", "living", "passage", "family")

ROOM_SCHEMA = {
    "type": "object",
    "properties": {
        "id": {"type": "string", "description": "short unique id, e.g. bed1"},
        "type": {"type": "string", "enum": ROOM_TYPES},
        "name": {"type": "string"},
        "floor": {"type": "integer", "description": "0 = ground, 1 = first"},
        "area_min_m2": {"type": "number"},
        "area_max_m2": {"type": "number"},
        "adjacent_to": {"type": "array", "items": {"type": "string"},
                        "description": "ids of rooms on the same floor this room must share a wall and a door with; 'stair' for the stair"},
        "zone": {"type": "string", "enum": ZONES},
        "outside_wall": {"type": "boolean"},
        "preferred_side": {"type": "string", "enum": SIDES},
    },
    "required": ["id", "type", "name", "floor", "area_min_m2", "area_max_m2", "adjacent_to", "zone", "outside_wall",
                 "preferred_side"],
    "additionalProperties": False,
}

SCHEMA = {
    "type": "object",
    "properties": {
        "reasoning": {"type": "string", "description": "a few short sentences of planning before the rooms"},
        "entrance": {"type": "string", "description": "id of the ground floor room the main door opens into"},
        "rooms": {"type": "array", "items": ROOM_SCHEMA},
        "notes": {"type": "string"},
    },
    "required": ["reasoning", "entrance", "rooms", "notes"],
    "additionalProperties": False,
}


def check(prog, brief):
    """Returns (programme, issues, fixes). issues are problems the model must repair; fixes were made by code."""
    issues, fixes = [], []
    rooms = prog.get("rooms") if isinstance(prog, dict) else None
    if not isinstance(rooms, list) or not rooms:
        return prog, ["the programme has no rooms"], fixes
    ids, clean = set(), []
    has_stair = brief["floors"] == 2 and brief["stair"] != "none"
    stair_like = set()
    for r in rooms:
        if isinstance(r, dict) and "stair" in (str(r.get("id", "")) + " " + str(r.get("name", ""))).lower() and r.get("type") not in ("bedroom", "toilet", "kitchen", "living"):
            stair_like.add(str(r.get("id", "")))
    if stair_like:
        fixes.append("rooms standing for the stair removed (the stair box is placed by code): %s" % ", ".join(sorted(stair_like)))
        for r in rooms:
            if isinstance(r, dict) and isinstance(r.get("adjacent_to"), list):
                r["adjacent_to"] = ["stair" if str(o) in stair_like else o for o in r["adjacent_to"]]
        rooms = [r for r in rooms if not (isinstance(r, dict) and str(r.get("id", "")) in stair_like)]
    for r in rooms:
        if not isinstance(r, dict) or r.get("type") not in ROOM_TYPES:
            issues.append("room %r has no valid type" % (r.get("id") if isinstance(r, dict) else r))
            continue
        rid = str(r.get("id", "")).strip()
        if not rid or rid in ids or rid in ("stair", "shaft", "outside"):
            issues.append("room id %r is empty, repeated or reserved" % rid)
            continue
        ids.add(rid)
        r = dict(r, id=rid)
        if r.get("floor") not in range(brief["floors"]):
            issues.append("%s is on floor %r; this house has floors %s" % (rid, r.get("floor"), list(range(brief["floors"]))))
            continue
        try:
            lo, hi = float(r["area_min_m2"]), float(r["area_max_m2"])
        except (KeyError, TypeError, ValueError):
            issues.append("%s has no area range" % rid)
            continue
        if lo <= 0 or hi <= 0:
            issues.append("%s has a zero or negative area" % rid)
            continue
        if lo > hi:
            lo, hi = hi, lo
            fixes.append("%s: area range swapped" % rid)
        r["area_min_m2"], r["area_max_m2"] = round(lo, 2), round(hi, 2)
        r.setdefault("adjacent_to", [])
        r.setdefault("preferred_side", "any")
        r.setdefault("outside_wall", False)
        clean.append(r)
    by_id = {r["id"]: r for r in clean}
    # requested rooms present
    have = {}
    for r in clean:
        have[r["type"]] = have.get(r["type"], 0) + 1
    for t, n in brief["requested"].items():
        if have.get(t, 0) < n:
            issues.append("missing requested room: the brief asks for %d %s, the programme has %d" % (n, t, have.get(t, 0)))
    for r in clean:
        if r["type"] == "parking" and r["floor"] != 0:
            issues.append("%s: parking must be on the ground floor" % r["id"])
    # adjacency
    edges = set()
    for r in clean:
        keep = []
        for o in r.get("adjacent_to") or []:
            o = str(o)
            if o == r["id"]:
                continue
            if o == "stair":
                if not has_stair:
                    fixes.append("%s: stair link dropped (no stair)" % r["id"])
                    continue
                keep.append(o)
                continue
            if o not in by_id:
                issues.append("%s is linked to unknown room %r" % (r["id"], o))
                continue
            if by_id[o]["floor"] != r["floor"]:
                issues.append("%s (floor %d) is linked to %s (floor %d); links must be on one floor" % (r["id"], r["floor"], o, by_id[o]["floor"]))
                continue
            if forbidden_pair(r["type"], by_id[o]["type"]):
                issues.append("%s and %s may not share a door (%s to %s)" % (r["id"], o, r["type"], by_id[o]["type"]))
                continue
            keep.append(o)
            edges.add(tuple(sorted((r["id"], o))))
        r["adjacent_to"] = sorted(set(keep))
    # make links two-way
    for a, b in edges:
        if b not in by_id[a]["adjacent_to"]:
            by_id[a]["adjacent_to"].append(b)
        if a not in by_id[b]["adjacent_to"]:
            by_id[b]["adjacent_to"].append(a)
    ent = prog.get("entrance")
    if ent not in by_id or by_id[ent]["floor"] != 0 or by_id[ent]["type"] not in ENTRANCE_TYPES:
        cands = [r["id"] for r in clean if r["floor"] == 0 and r["type"] in ENTRANCE_TYPES]
        if cands:
            pick = next((c for c in cands if by_id[c]["type"] == "sitout"), cands[0])
            fixes.append("entrance %r replaced by %s" % (ent, pick))
            ent = pick
        else:
            issues.append("no ground floor room of type %s for the main door" % "/".join(ENTRANCE_TYPES))
            ent = None
    # reachability through the links
    if ent:
        adj = {r["id"]: set(x for x in r["adjacent_to"]) for r in clean}
        for r in clean:  # a room that may attach to any of a few rooms counts as reached through any of them on its floor
            for o in r.get("attach_any") or []:
                for q in clean:
                    if q["type"] == o and q["floor"] == r["floor"]:
                        adj[r["id"]].add(q["id"])
                        adj[q["id"]].add(r["id"])
        adj["stair"] = set(r["id"] for r in clean if "stair" in r["adjacent_to"])
        start = {ent}
        if brief["stair"] == "outside":
            start.add("stair")
        seen, todo = set(), list(start)
        while todo:
            n = todo.pop()
            if n in seen:
                continue
            seen.add(n)
            todo.extend(adj.get(n, ()))
        for r in clean:
            if r["id"] not in seen and r["type"] not in ("parking", "terrace"):
                issues.append("%s cannot be reached from the main door through the links" % r["id"])
        if has_stair:
            for f in range(brief["floors"]):
                if f == 0 and brief["stair"] == "outside":
                    continue
                if not any(r["floor"] == f and "stair" in r["adjacent_to"] for r in clean):
                    issues.append("no room on floor %d is linked to the stair" % f)
    if brief["floors"] == 2:
        up = [r for r in clean if r["type"] == "toilet" and r["floor"] == 1]
        down = [r for r in clean if r["type"] == "toilet" and r["floor"] == 0]
        if up and not down:
            issues.append("floor 1 has toilets but floor 0 has none to stack them on")
    out = {"entrance": ent, "rooms": clean, "notes": str(prog.get("notes", ""))[:400]}
    return out, issues, fixes
