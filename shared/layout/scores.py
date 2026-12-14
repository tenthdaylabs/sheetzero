"""Soft scores among valid plans (lower is better). Not hard checks: they only pick which plans to return."""


def _area(r):
    return r["w"] * r["h"]


def scores(plan):
    fl_share, toilet_aspect, bad_bed, living_ok = [], 1.0, [], True
    ent = plan.get("entrance")
    for fl in plan["floors"]:
        rooms = {r["id"]: r for r in fl["rooms"]}
        tot = sum(_area(r) for r in fl["rooms"] if r["type"] != "stair")
        pas = sum(_area(r) for r in fl["rooms"] if r["type"] == "passage")
        fl_share.append(pas / tot if tot else 0.0)
        for r in fl["rooms"]:
            if r["type"] == "toilet":
                toilet_aspect = max(toilet_aspect, max(r["w"], r["h"]) / max(1, min(r["w"], r["h"])))
        adj = {}
        for d in fl.get("doors", []):
            if d["b"] != "outside":
                adj.setdefault(d["a"], set()).add(d["b"])
                adj.setdefault(d["b"], set()).add(d["a"])
        starts = [ent] if fl["level"] == 0 and ent in rooms else []
        if "stair" in rooms:
            starts.append("stair")
        for bed in [r["id"] for r in fl["rooms"] if r["type"] == "bedroom"]:
            # can we reach this bedroom without walking through another bedroom or the kitchen?
            seen, todo, ok = set(), list(starts), False
            while todo:
                n = todo.pop()
                if n in seen:
                    continue
                seen.add(n)
                if n == bed:
                    ok = True
                    break
                if n in rooms and rooms[n]["type"] in ("bedroom", "kitchen") and n not in starts:
                    continue
                todo.extend(adj.get(n, ()))
            if not ok:
                bad_bed.append("%d:%s" % (fl["level"], bed))
        if fl["level"] == 0 and ent in rooms:
            liv = [r["id"] for r in fl["rooms"] if r["type"] == "living"]
            if liv and ent not in liv and not any(l in adj.get(ent, ()) for l in liv):
                living_ok = False
    passage_share = max(fl_share) if fl_share else 0.0
    # the living room's clear width against the preferred width in the data file (soft)
    import json, os
    pref, cap = 3000, 1.7
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "defaults.json"), encoding="utf-8") as f:
            pr = json.load(f).get("preferences", {})
        pref = pr.get("clear_width_min_mm", {}).get("living", 3000)
        cap = pr.get("aspect_max", {}).get("living", 1.7)
    except (OSError, ValueError):
        pass
    walls = plan.get("walls") or {"outer": 0, "inner": 0}
    fp = plan.get("footprint")
    living_w, living_aspect, living_wd = None, 1.0, None
    for fl in plan["floors"]:
        for r in fl["rooms"]:
            if r["type"] == "living" and fp:
                def h(on):
                    return walls["outer"] / 2 if on else walls["inner"] / 2
                cw = r["w"] - h(r["x"] == fp["x"]) - h(r["x"] + r["w"] == fp["x"] + fp["w"])
                cd = r["h"] - h(r["y"] == fp["y"]) - h(r["y"] + r["h"] == fp["y"] + fp["h"])
                living_w = min(cw, cd)
                living_wd = [round(cw), round(cd)]
                living_aspect = max(cw, cd) / max(1.0, min(cw, cd))
    short = max(0.0, (pref - living_w) / 1000.0) if living_w is not None else 0.0
    # the living room by width and proportion together: narrower than preferred costs most, longer than the proportion
    # limit costs next, and width beyond the preferred counts a little in its favour
    long_ = max(0.0, living_aspect - cap) if living_w is not None else 0.0
    extra = min(1.5, max(0.0, (living_w - pref) / 1000.0)) if living_w is not None else 0.0
    total = (10 * passage_share + 2 * max(0.0, toilet_aspect - 1.6) + 3 * len(bad_bed) + (0 if living_ok else 2) + 6 * short
             + 3 * long_ - 0.5 * extra)
    return {"passage_share": round(passage_share, 3), "toilet_aspect": round(toilet_aspect, 2), "bedrooms_through_bedroom_or_kitchen": bad_bed,
            "living_at_entrance": living_ok, "living_clear_width_mm": round(living_w) if living_w else None, "living_clear_mm": living_wd, "total": round(total, 2)}
