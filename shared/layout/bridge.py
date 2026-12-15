"""A checked plan becomes a SheetZero spec.json: walls on the plan's centre lines with their thickness, doors and
windows as openings, rooms, the dog-leg stair, and the plot with its setbacks."""

USAGE = {"bedroom": "habitable", "living": "habitable", "study": "habitable", "office": "habitable", "guest": "habitable", "family": "habitable",
         "dining": "habitable", "kitchen": "kitchen", "toilet": "wet", "passage": "circulation", "sitout": "other", "parking": "other",
         "pooja": "other", "utility": "other", "store": "other", "terrace": "other", "stair": "circulation"}


def m(mm):
    return round(mm / 1000.0, 3)


def to_spec(plan, brief_id, brief):
    fp = plan["footprint"]
    ox, oy = fp["x"], fp["y"]

    def P(x, y):
        return [m(x - ox), m(y - oy)]

    W, H = fp["w"], fp["h"]
    wl = plan.get("walls") or {"outer": 230, "inner": 115}
    storeys, walls, openings, rooms = [], [], [], []
    fh = plan.get("floor_height_mm", 3000)
    for fl in plan["floors"]:
        name = "GF" if fl["level"] == 0 else "F%d" % fl["level"]
        storeys.append({"name": name, "elevation": round(0.45 + fl["level"] * fh / 1000, 3), "height": fh / 1000, "slab_thickness": 0.15})
        ext = [("S", (ox, oy), (ox + W, oy)), ("E", (ox + W, oy), (ox + W, oy + H)), ("N", (ox + W, oy + H), (ox, oy + H)), ("W", (ox, oy + H), (ox, oy))]
        wid = {}
        for k, a, b in ext:
            walls.append({"id": "%s_%s" % (name, k), "storey": name, "start": P(*a), "end": P(*b), "type": "ext", "thickness": m(wl["outer"])})
            wid[k] = (a, b)
        rs = fl["rooms"]
        # every wall piece two rooms share, then pieces on one line joined into whole walls
        pieces = {}
        for i in range(len(rs)):
            for j in range(i + 1, len(rs)):
                a, b = rs[i], rs[j]
                if a["x"] + a["w"] == b["x"] or b["x"] + b["w"] == a["x"]:
                    x = b["x"] if a["x"] + a["w"] == b["x"] else a["x"]
                    y0, y1 = max(a["y"], b["y"]), min(a["y"] + a["h"], b["y"] + b["h"])
                    if y1 > y0:
                        pieces.setdefault(("v", x), []).append((y0, y1))
                elif a["y"] + a["h"] == b["y"] or b["y"] + b["h"] == a["y"]:
                    y = b["y"] if a["y"] + a["h"] == b["y"] else a["y"]
                    x0, x1 = max(a["x"], b["x"]), min(a["x"] + a["w"], b["x"] + b["w"])
                    if x1 > x0:
                        pieces.setdefault(("h", y), []).append((x0, x1))
        line_walls = []  # (orientation, fixed coordinate, start, end, wall id)
        n = 0
        for (o, c), ivs in sorted(pieces.items()):
            ivs.sort()
            merged = [list(ivs[0])]
            for lo, hi in ivs[1:]:
                if lo <= merged[-1][1]:
                    merged[-1][1] = max(merged[-1][1], hi)
                else:
                    merged.append([lo, hi])
            for lo, hi in merged:
                if hi - lo < 300:
                    continue  # a sliver of wall at a corner; the app needs walls of 0.3 m or more
                n += 1
                wname = "%s_p%d" % (name, n)
                a_, b_ = ((c, lo), (c, hi)) if o == "v" else ((lo, c), (hi, c))
                walls.append({"id": wname, "storey": name, "start": P(*a_), "end": P(*b_), "type": "int", "thickness": m(wl["inner"])})
                line_walls.append((o, c, lo, hi, wname))
        for d in fl.get("doors", []):
            if d["b"] == "outside":
                if d["y1"] == d["y2"] == oy:
                    wall, start = "%s_S" % name, (ox, oy)
                    off = min(d["x1"], d["x2"]) - start[0]
                elif d["y1"] == d["y2"] == oy + H:
                    wall, start = "%s_N" % name, (ox + W, oy + H)
                    off = start[0] - max(d["x1"], d["x2"])
                elif d["x1"] == d["x2"] == ox + W:
                    wall, start = "%s_E" % name, (ox + W, oy)
                    off = min(d["y1"], d["y2"]) - start[1]
                else:
                    wall, start = "%s_W" % name, (ox, oy + H)
                    off = start[1] - max(d["y1"], d["y2"])
            else:
                o = "h" if d["y1"] == d["y2"] else "v"
                c = d["y1"] if o == "h" else d["x1"]
                lo_d = min(d["x1"], d["x2"]) if o == "h" else min(d["y1"], d["y2"])
                hi_d = max(d["x1"], d["x2"]) if o == "h" else max(d["y1"], d["y2"])
                hit = [w for w in line_walls if w[0] == o and abs(w[1] - c) < 1 and w[2] <= lo_d + 1 and w[3] >= hi_d - 1]
                if not hit:
                    # No whole wall holds this door (its shared piece was too short to be a wall of its own): give it a
                    # wall of its own around the door, so nothing in the plan is dropped on the way to the project.
                    pad = max(50, (300 - (hi_d - lo_d)) / 2 + 1)
                    n += 1
                    wname = "%s_p%d" % (name, n)
                    lo_w, hi_w = lo_d - pad, hi_d + pad
                    a_, b_ = ((c, lo_w), (c, hi_w)) if o == "v" else ((lo_w, c), (hi_w, c))
                    walls.append({"id": wname, "storey": name, "start": P(*a_), "end": P(*b_), "type": "int", "thickness": m(wl["inner"])})
                    hit = [(o, c, lo_w, hi_w, wname)]
                    line_walls.append(hit[0])
                wall = hit[0][4]
                off = lo_d - hit[0][2]
            ht = 2.1
            if d.get("vehicle"):
                # the parking is an open car porch: an opening with no shutter
                openings.append({"wall": wall, "offset": m(off), "width": m(d["width"]), "height": ht, "sill": 0, "fill": {"type": "arch"}})
                continue
            openings.append({"wall": wall, "offset": m(off), "width": m(d["width"]), "height": ht, "sill": 0,
                             "fill": {"type": "door", **({"main": True} if d.get("main") else {})}})
        for wd in fl.get("windows", []):
            side = {"front": "S", "rear": "N", "right": "E", "left": "W"}[wd["side"]]
            a, b = wid[side]
            if side == "S":
                off = min(wd["x1"], wd["x2"]) - a[0]
            elif side == "N":
                off = a[0] - max(wd["x1"], wd["x2"])
            elif side == "E":
                off = min(wd["y1"], wd["y2"]) - a[1]
            else:
                off = a[1] - max(wd["y1"], wd["y2"])
            if wd.get("kind") == "arch":
                # a covered balcony's open side: the wall below is the parapet, the head about 2.4 m up
                openings.append({"wall": "%s_%s" % (name, side), "offset": m(off), "width": m(wd["width"]), "height": 1.4,
                                 "sill": 1.0, "fill": {"type": "arch"}})
                continue
            vent = wd["width"] <= 600
            hgt = 0.6 if vent else (wd.get("height_mm") or 1200) / 1000.0
            openings.append({"wall": "%s_%s" % (name, side), "offset": m(off), "width": m(wd["width"]), "height": hgt,
                             "sill": round(2.1 - hgt, 3), "fill": {"type": "vent" if vent else "window"}})
        for r in rs:
            if r["type"] == "stair":
                continue
            rooms.append({"storey": name, "name": r["name"], "usage": USAGE.get(r["type"], "other"), "type": r["type"],
                          "polygon": [P(r["x"], r["y"]), P(r["x"] + r["w"], r["y"]), P(r["x"] + r["w"], r["y"] + r["h"]), P(r["x"], r["y"] + r["h"])]})
    stairs = []
    if plan.get("stair"):
        st = plan["stair"]
        # the app's stair box is the clear space inside the wall faces, not the box on the wall centre lines

        def half(on_edge):
            return (wl["outer"] if on_edge else wl["inner"]) / 2
        x0 = st["x"] + half(st["x"] == ox)
        x1 = st["x"] + st["w"] - half(st["x"] + st["w"] == ox + W)
        y0 = st["y"] + half(st["y"] == oy)
        y1 = st["y"] + st["h"] - half(st["y"] + st["h"] == oy + H)
        stairs.append({"storey": "GF", "type": "dogleg", "origin": P(x0, y0), "size": [m(x1 - x0), m(y1 - y0)], "riser": round(st["riser_mm"] / 1000, 4)})
    sb = plan["setbacks"]
    spec = {"kind": "building", "name": "Designed house %s" % brief_id, "units": "m",
            "footprint": [P(ox, oy), P(ox + W, oy), P(ox + W, oy + H), P(ox, oy + H)], "storeys": storeys, "walls": walls,
            "openings": openings, "rooms": rooms, "stairs": stairs,
            "roof": {"type": "flat", "parapet_height": 1.0},
            "plot": {"width": m(plan["plot"]["w"]), "depth": m(plan["plot"]["d"]), "origin": [m(-ox), m(-oy)],
                     "setbacks": {"front": m(sb["front"]), "rear": m(sb["rear"]), "left": m(sb["left"]), "right": m(sb["right"])},
                     "road": "front", "limits": {"coverage": None, "fsi": None}}}
    return spec
