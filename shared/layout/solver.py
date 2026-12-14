"""CP-SAT layout solver. Rooms are rectangles on a 100 mm grid that tile one footprint per floor.

Every requirement is a named switch (an assumption literal). When a brief cannot be drawn, the solver
returns the names of the requirements that conflict, shrinks that list, and checks it again on its own.
"""
import math
import threading
import time

from ortools.sat.python import cp_model

from .rulesdata import DEFAULTS, GRID, VASTU, MIN_SIZES, min_size, stair_box
from .sizing import inner_limits, stair_gross, gross_min_m2, footprint_width, floor_areas, footprint_sizes  # noqa: F401

U = GRID  # mm per grid unit
CUMULATIVE = True
# speed options with real walls (round 3); measured by bench_speed.py
OPTS = {"gross_bound": True, "gross_width": True, "total_s": 60, "hint": False, "hint_limit": 4.0, "workers": 2, "symmetry": False}
CANDIDATE_S = 6  # seconds for each further, different plan
VARIANT_ORDER = [0, 3, 1, 2]  # the cheapest different arrangement first
LINEAR_CLEAR = False  # tried 13 Dec: faster on some briefs, a new timeout on another; the exact product is kept
M2 = (1000 // U) ** 2  # grid cells per m2


def _g(mm):
    return int(round(mm / U))


def _gu(mm):
    return int(math.ceil(mm / U - 1e-9))


class Req:
    """The named requirements of one model."""

    def __init__(self, model):
        self.model, self.lits, self.text = model, {}, {}

    def __call__(self, name, text):
        if name not in self.lits:
            self.lits[name] = self.model.NewBoolVar("req:" + name)
            self.text[name] = text
        elif text and not self.text[name]:
            self.text[name] = text
        return self.lits[name]


class Build:
    """One CP-SAT model for a whole house (both floors at once, with the stair and shaft shared)."""

    def __init__(self, brief, prog, bld, avoid=(), fixed_w=None, relaxed=False, clear=True, variant=0, depth=None):
        self.brief, self.prog, self.bld = brief, prog, bld
        self.relaxed = relaxed
        self.t_out, self.t_in = brief.get("wall_out", 230), brief.get("wall_in", 115)
        self.use_clear = clear  # False: sizes on centre lines (a quick first pass used only for hints)
        bld = inner_limits(brief, bld)
        self.ox, self.oy = bld["x"], bld["y"]  # grid origin in plot millimetres
        self.m = m = cp_model.CpModel()
        self.req = Req(m)
        self.pen = []  # (weight, expr)
        self.floors = brief["floors"]
        bx, by, bw, bh = 0, 0, bld["w"] // U, bld["h"] // U
        self.bx, self.by, self.bw, self.bh = bx, by, bw, bh
        # footprint: front edge on the front building line, width and depth free inside the buildable area
        # the footprint width is chosen by code (fixed); its depth is a variable, so its area stays linear
        fwg = min(bw, (fixed_w or bld["w"]) // U)
        self.fwg = fwg
        self.fw = fwg
        if depth:  # a footprint sized from the room list sits centred across the plot: its place is not searched
            c = bx + (bw - fwg) // 2
            self.fx = m.NewIntVar(c, c, "fx")
        else:
            self.fx = m.NewIntVar(bx, bx + bw - fwg, "fx")
        self.fy = by
        if depth:  # a footprint sized from the room list: its depth kept near the target
            self.fh = m.NewIntVar(min(bh, depth[0] // U), min(bh, depth[1] // U), "fh")
        else:
            self.fh = m.NewIntVar(min(bh, 30), bh, "fh")
        self.fa = fwg * self.fh
        cov = bld.get("coverage_max")
        if cov:
            lit = self.req("coverage", "footprint at most %.0f%% of the plot" % (cov * 100))
            m.Add(self.fa * 100 <= int(cov * 100 * brief["plot_w"] * brief["plot_d"] / U / U)).OnlyEnforceIf(lit)
        self.rooms = {}  # key (floor, id) -> dict of vars
        self._make_rooms()
        self._tiling()
        if OPTS["symmetry"]:
            self._symmetry()
        self._requirements()
        self.variant = variant
        if not relaxed:
            self._vastu()
            self._variant()
            self._objective()
        elif brief["vastu"] == "strict":
            pass  # strict Vastu rules are relaxed too
        for prev in avoid:
            self._differ(prev)

    # ------------------------------------------------------------------ variables
    def _rect(self, name, wmin, hmin, shared=None):
        m = self.m
        if shared is not None:
            return shared
        x = m.NewIntVar(self.bx, self.bx + self.bw, name + ".x")
        y = m.NewIntVar(self.by, self.by + self.bh, name + ".y")
        w = m.NewIntVar(max(1, wmin), self.fw, name + ".w")
        h = m.NewIntVar(max(1, hmin), self.bh, name + ".h")
        a = m.NewIntVar(0, self.bw * self.bh, name + ".a")
        m.AddMultiplicationEquality(a, [w, h])
        m.Add(x >= self.fx)
        m.Add(y >= self.fy)
        m.Add(x + w <= self.fx + self.fw)
        m.Add(y + h <= self.fy + self.fh)
        return {"x": x, "y": y, "w": w, "h": h, "a": a}

    def _oriented(self, name, s, l):
        """A fixed-size box that may turn: s x l or l x s grid units."""
        m = self.m
        o = m.NewBoolVar(name + ".turned")
        x = m.NewIntVar(self.bx, self.bx + self.bw, name + ".x")
        y = m.NewIntVar(self.by, self.by + self.bh, name + ".y")
        w = m.NewIntVar(min(s, l), max(s, l), name + ".w")
        h = m.NewIntVar(min(s, l), max(s, l), name + ".h")
        m.Add(w == s).OnlyEnforceIf(o.Not())
        m.Add(h == l).OnlyEnforceIf(o.Not())
        m.Add(w == l).OnlyEnforceIf(o)
        m.Add(h == s).OnlyEnforceIf(o)
        m.Add(x >= self.fx)
        m.Add(y >= self.fy)
        m.Add(x + w <= self.fx + self.fw)
        m.Add(y + h <= self.fy + self.fh)
        return {"x": x, "y": y, "w": w, "h": h, "a": s * l, "turned": o}

    def _make_rooms(self):
        b = self.brief
        self.has_stair = b["floors"] == 2 and b["stair"] != "none"
        self.stair = self.shaft = None
        if self.has_stair:
            s, l, self.stair_info = stair_gross(b)
            if DEFAULTS.get("stair_rules", {}).get("long_side") == "y":
                # long side along y, as the app draws a dog-leg stair; its size follows from the clear size it needs,
                # so it is smaller where it sits between inside walls than where it meets the outline
                from .sizing import stair_clear_min
                cw, cd = stair_clear_min(b)
                m = self.m
                lo_w, lo_h = _gu(cw + self.t_in), _gu(cd + self.t_in)
                hi_w, hi_h = _gu(cw + self.t_out), _gu(cd + self.t_out)
                x = m.NewIntVar(self.bx, self.bx + self.bw, "stair.x")
                y = m.NewIntVar(self.by, self.by + self.bh, "stair.y")
                w = m.NewIntVar(lo_w, hi_w, "stair.w")
                h = m.NewIntVar(lo_h, hi_h, "stair.h")
                a = m.NewIntVar(lo_w * lo_h, hi_w * hi_h, "stair.a")
                m.AddMultiplicationEquality(a, [w, h])
                m.Add(x >= self.fx)
                m.Add(y >= self.fy)
                m.Add(x + w <= self.fx + self.fw)
                m.Add(y + h <= self.fy + self.fh)
                self.stair = {"x": x, "y": y, "w": w, "h": h, "a": a}
                cw2, ch2 = self.clear(self.stair)
                m.Add(cw2 >= 2 * cw)
                m.Add(ch2 >= 2 * cd)
            else:
                self.stair = self._oriented("stair", _gu(s), _gu(l))
        if b["floors"] == 2:
            # the wet shaft is a duct inside a toilet on every floor, at the same place on both floors (not a tile)
            s, l = DEFAULTS["shaft_mm"]
            m = self.m
            self.shaft = {"x": m.NewIntVar(self.bx, self.bx + self.bw, "shaft.x"), "y": m.NewIntVar(self.by, self.by + self.bh, "shaft.y"),
                          "w": _gu(s), "h": _gu(l)}
        for r in self.prog["rooms"]:
            v = self._rect("%d.%s" % (r["floor"], r["id"]), _gu(600), _gu(600))
            v["room"] = r
            self.rooms[(r["floor"], r["id"])] = v
        for f in range(self.floors):
            if self.stair:
                self.rooms[(f, "stair")] = dict(self.stair, room={"id": "stair", "type": "stair", "floor": f, "name": "Stair"})

    def _symmetry(self):
        """Rooms of one type with the same ranges and links are interchangeable: order them along the plan."""
        groups = {}
        for (f, rid), v in self.rooms.items():
            r = v["room"]
            if rid in ("stair",):
                continue
            key = (f, r["type"], r["area_min_m2"], r["area_max_m2"], tuple(sorted(r["adjacent_to"])), r.get("preferred_side"))
            groups.setdefault(key, []).append(v)
        for vs in groups.values():
            for a, b in zip(vs, vs[1:]):
                self.m.Add(a["y"] * 1000 + a["x"] <= b["y"] * 1000 + b["x"])

    def floor_rooms(self, f):
        return [(k, v) for k, v in self.rooms.items() if k[0] == f]

    def _tiling(self):
        m = self.m
        for f in range(self.floors):
            xs, ys, areas = [], [], []
            for (ff, rid), v in self.floor_rooms(f):
                if "x2" not in v:
                    v["x2"] = m.NewIntVar(self.bx, self.bx + self.bw, "x2")
                    v["y2"] = m.NewIntVar(self.by, self.by + self.bh, "y2")
                    m.Add(v["x2"] == v["x"] + v["w"])
                    m.Add(v["y2"] == v["y"] + v["h"])
                    if rid in ("stair", "shaft"):
                        core = self.stair if rid == "stair" else self.shaft
                        core["x2"], core["y2"] = v["x2"], v["y2"]
                xi = m.NewIntervalVar(v["x"], v["w"], v["x2"], "ix%d.%s" % (f, rid))
                yi = m.NewIntervalVar(v["y"], v["h"], v["y2"], "iy%d.%s" % (f, rid))
                xs.append(xi)
                ys.append(yi)
                areas.append(v["a"])
            m.AddNoOverlap2D(xs, ys)
            m.Add(sum(areas) == self.fa)  # no overlap + inside + same total area = no gap
            if CUMULATIVE:
                # redundant: across any vertical line the rooms stack up to the full depth, and the other way round
                fl = [v for _, v in self.floor_rooms(f)]
                m.AddCumulative(xs, [v["h"] for v in fl], self.fh)
                m.AddCumulative(ys, [v["w"] for v in fl], self.fw)

    # ------------------------------------------------------------------ helpers
    def touch(self, a, b, length, lit):
        """a and b share a wall segment of at least `length` grid units, when lit is true."""
        m = self.m
        cases = []
        for kind in ("ab_x", "ba_x", "ab_y", "ba_y"):
            c = m.NewBoolVar("t")
            if kind == "ab_x":
                m.Add(a["x"] + a["w"] == b["x"]).OnlyEnforceIf(c)
            elif kind == "ba_x":
                m.Add(b["x"] + b["w"] == a["x"]).OnlyEnforceIf(c)
            elif kind == "ab_y":
                m.Add(a["y"] + a["h"] == b["y"]).OnlyEnforceIf(c)
            else:
                m.Add(b["y"] + b["h"] == a["y"]).OnlyEnforceIf(c)
            if kind.endswith("x"):
                m.Add(a["y"] + a["h"] >= b["y"] + length).OnlyEnforceIf(c)
                m.Add(b["y"] + b["h"] >= a["y"] + length).OnlyEnforceIf(c)
            else:
                m.Add(a["x"] + a["w"] >= b["x"] + length).OnlyEnforceIf(c)
                m.Add(b["x"] + b["w"] >= a["x"] + length).OnlyEnforceIf(c)
            cases.append(c)
        m.AddBoolOr(cases + [lit.Not()])
        return cases

    def clear(self, v):
        """Clear width and depth (half-millimetres) of room v: the rectangle less half a wall on each side,
        half the outside wall where the side lies on the outline. The outline flags are exact both ways."""
        if "clear" in v:
            return v["clear"]
        m = self.m
        on = {}
        for side in ("left", "right", "front", "rear"):
            c = m.NewBoolVar("on_" + side)
            if side == "left":
                m.Add(v["x"] == self.fx).OnlyEnforceIf(c)
                m.Add(v["x"] >= self.fx + 1).OnlyEnforceIf(c.Not())
            elif side == "right":
                m.Add(v["x"] + v["w"] == self.fx + self.fw).OnlyEnforceIf(c)
                m.Add(v["x"] + v["w"] <= self.fx + self.fw - 1).OnlyEnforceIf(c.Not())
            elif side == "front":
                m.Add(v["y"] == self.fy).OnlyEnforceIf(c)
                m.Add(v["y"] >= self.fy + 1).OnlyEnforceIf(c.Not())
            else:
                m.Add(v["y"] + v["h"] == self.fy + self.fh).OnlyEnforceIf(c)
                m.Add(v["y"] + v["h"] <= self.fy + self.fh - 1).OnlyEnforceIf(c.Not())
            on[side] = c
        t_out, t_in = (self.t_out, self.t_in) if self.use_clear else (0, 0)
        d = t_out - t_in
        cw2 = 2 * U * v["w"] - 2 * t_in - d * (on["left"] + on["right"])
        ch2 = 2 * U * v["h"] - 2 * t_in - d * (on["front"] + on["rear"])
        v["clear"] = (cw2, ch2)
        v["on"] = on
        return cw2, ch2

    def side_bools(self, v, length):
        """Bools for: touches left, right, front, rear edge of the footprint with at least `length`."""
        m = self.m
        out = {}
        for side in ("left", "right", "front", "rear"):
            c = m.NewBoolVar("s")
            if side == "left":
                m.Add(v["x"] == self.fx).OnlyEnforceIf(c)
                m.Add(v["h"] >= length).OnlyEnforceIf(c)
            elif side == "right":
                m.Add(v["x"] + v["w"] == self.fx + self.fw).OnlyEnforceIf(c)
                m.Add(v["h"] >= length).OnlyEnforceIf(c)
            elif side == "front":
                m.Add(v["y"] == self.fy).OnlyEnforceIf(c)
                m.Add(v["w"] >= length).OnlyEnforceIf(c)
            else:
                m.Add(v["y"] + v["h"] == self.fy + self.fh).OnlyEnforceIf(c)
                m.Add(v["w"] >= length).OnlyEnforceIf(c)
            out[side] = c
        return out

    # ------------------------------------------------------------------ requirements
    def _requirements(self):
        m, b, req = self.m, self.brief, self.req
        door = _gu(DEFAULTS["door_contact_mm"])
        win = _gu(DEFAULTS["window_contact_mm"])
        cap = DEFAULTS["aspect_max"]
        hab = MIN_SIZES["habitable_types"]
        prog = self.prog
        living_done = False
        for (f, rid), v in list(self.rooms.items()):
            r = v["room"]
            t = r["type"]
            if rid in ("stair", "shaft"):
                continue
            name = r.get("name") or rid
            lo, hi = r["area_min_m2"], r["area_max_m2"]
            lit = req("area:%s" % rid, "%s (%s) area between %.1f and %.1f m2" % (name, rid, lo, hi))
            m.Add(v["a"] >= int(math.floor(lo * M2))).OnlyEnforceIf(lit)
            m.Add(v["a"] <= int(math.ceil(hi * (1.25 if self.relaxed else 1.0) * M2))).OnlyEnforceIf(lit)
            cars = max(1, b["cars"]) if t == "parking" else 1
            amin, wmin, lmin = min_size(t, b, cars)
            if t == "living" and b["min_sizes"] == "national" and not living_done:
                amin = MIN_SIZES["rooms"]["habitable"]["first_area_m2"]
                living_done = True
            cw2, ch2 = self.clear(v)  # clear width and depth in half-millimetres
            if OPTS.get("gross_width") and self.use_clear:
                # redundant: a side loses at least half an inside wall at each end, so the centre-line size is at least this
                gw = int(math.ceil((wmin + self.t_in) / U - 1e-9))
                gl = int(math.ceil((lmin + self.t_in) / U - 1e-9)) if t == "parking" else gw
                lit_r = req("min_size:%s" % rid, "")
                m.Add(v["w"] >= gw).OnlyEnforceIf(lit_r)
                m.Add(v["h"] >= gl).OnlyEnforceIf(lit_r)
            if t == "parking":
                lit = req("min_size:%s" % rid, "%s holds %d car stall(s): at least %.1f m along the road and %.1f m deep, clear of the walls" % (
                    name, cars, wmin / 1000, lmin / 1000))
                m.Add(cw2 >= 2 * wmin).OnlyEnforceIf(lit)
                m.Add(ch2 >= 2 * lmin).OnlyEnforceIf(lit)
                lit = req("road_side:%s" % rid, "%s on the road side of the house" % name)
                m.Add(v["y"] == self.fy).OnlyEnforceIf(lit)
            else:
                text = "%s at least %.2f m wide%s, clear of the walls" % (name, wmin / 1000, (" and %.1f m2" % amin) if amin else "")
                lit = req("min_size:%s" % rid, text)
                m.Add(cw2 >= 2 * wmin).OnlyEnforceIf(lit)
                m.Add(ch2 >= 2 * wmin).OnlyEnforceIf(lit)
                if amin and LINEAR_CLEAR:
                    # safe linear bound: clear area >= gross area - (w + h) x half the walls actually on each side
                    # (the small corner term is dropped, so the bound never overstates the clear area)
                    on = v["on"]
                    d = self.t_out - self.t_in
                    # deductions in mm: width loses t_in + d/2*(onL+onR) over the depth h, depth loses likewise over w
                    dw = m.NewIntVar(0, 2 * self.t_out * self.bh * U, rid + ".dw")
                    dh = m.NewIntVar(0, 2 * self.t_out * self.bw * U, rid + ".dh")
                    for k1 in (0, 1):
                        for k2 in (0, 1):
                            c1 = on["left"] if k1 else on["left"].Not()
                            c2 = on["right"] if k2 else on["right"].Not()
                            m.Add(2 * dw == (2 * self.t_in + d * (k1 + k2)) * U * v["h"]).OnlyEnforceIf([c1, c2])
                            c1 = on["front"] if k1 else on["front"].Not()
                            c2 = on["rear"] if k2 else on["rear"].Not()
                            m.Add(2 * dh == (2 * self.t_in + d * (k1 + k2)) * U * v["w"]).OnlyEnforceIf([c1, c2])
                    m.Add(U * U * v["a"] - dw - dh >= int(math.ceil(amin * 1e6))).OnlyEnforceIf(lit)
                elif amin and not self.use_clear:
                    m.Add(v["a"] >= int(math.ceil(amin * M2 - 1e-9))).OnlyEnforceIf(lit)
                elif amin:
                    if OPTS["gross_bound"]:
                        # redundant: no room can meet its clear minimums on less centre-line area than this
                        tt = self.t_in
                        cw = max(wmin, math.sqrt(amin * 1e6))
                        ch = max(wmin, amin * 1e6 / cw)
                        m.Add(v["a"] * U * U >= int((cw + tt) * (ch + tt))).OnlyEnforceIf(lit)
                    ca = m.NewIntVar(0, (200 * self.bw) * (200 * self.bh), rid + ".clear_a")
                    cwv = m.NewIntVar(0, 200 * self.bw, rid + ".cw2")
                    chv = m.NewIntVar(0, 200 * self.bh, rid + ".ch2")
                    m.Add(cwv == cw2)
                    m.Add(chv == ch2)
                    m.AddMultiplicationEquality(ca, [cwv, chv])
                    m.Add(ca >= int(math.ceil(amin * 4e6))).OnlyEnforceIf(lit)
            if t not in DEFAULTS["aspect_exempt"]:
                lit = req("aspect:%s" % rid, "%s no longer than %.1f times its width" % (name, cap))
                m.Add(2 * v["w"] <= int(cap * 2) * v["h"]).OnlyEnforceIf(lit)
                m.Add(2 * v["h"] <= int(cap * 2) * v["w"]).OnlyEnforceIf(lit)
            elif t == "parking":
                pc = DEFAULTS["parking_aspect_max"]
                lit = req("aspect:%s" % rid, "%s no longer than %.1f times its width" % (name, pc))
                m.Add(2 * v["w"] <= int(pc * 2) * v["h"]).OnlyEnforceIf(lit)
                m.Add(2 * v["h"] <= int(pc * 2) * v["w"]).OnlyEnforceIf(lit)
            needs_out = r.get("outside_wall") or t in DEFAULTS["needs_outside_wall"] or t == "terrace"
            sides = self.side_bools(v, win)
            v["sides"] = sides
            if needs_out:
                lit = req("outside:%s" % rid, "%s on an outside wall (at least %.1f m of it)" % (name, win * U / 1000))
                m.AddBoolOr(list(sides.values()) + [lit.Not()])
            if rid == prog["entrance"]:
                ent = self.side_bools(v, _gu(DEFAULTS["entrance_contact_mm"]))["front"]
                lit = req("entrance:%s" % rid, "main door: %s on the road side with at least %.1f m of front wall" % (name, DEFAULTS["entrance_contact_mm"] / 1000))
                m.AddImplication(lit, ent)
            # a small room with a door to any one of a few kinds of room
            if r.get("attach_any"):
                cands = [(k2, w2) for k2, w2 in self.rooms.items() if k2[0] == f and k2[1] != rid and w2["room"]["type"] in r["attach_any"]]
                if cands:
                    lit = req("attach:%s" % rid, "%s opens off one of: %s" % (name, ", ".join(r["attach_any"])))
                    ors = []
                    for k2, w2 in cands:
                        c = m.NewBoolVar("att")
                        self.touch(v, w2, door, c)
                        ors.append(c)
                    m.AddBoolOr(ors + [lit.Not()])
            # links
            for o in r["adjacent_to"]:
                if o == "stair":
                    if self.stair is None:
                        continue
                    lit = req("link:%s|stair:f%d" % (rid, f), "%s shares a wall with the stair on floor %d (door)" % (name, f))
                    front_access = DEFAULTS.get("stair_rules", {}).get("access_from_front_edge") and not (f == 0 and self.brief["stair"] == "outside")
                    if front_access:
                        # the room meets the stair where the flights start and arrive: the road-side edge; or the right
                        # side wall near the road-side end (every floor); or the left side wall there (ground floor only)
                        st_ = self.stair
                        near = _gu(DEFAULTS["stair_rules"].get("side_access_mm", 0))
                        ways = []
                        c = m.NewBoolVar("st_front")
                        m.Add(v["y"] + v["h"] == st_["y"]).OnlyEnforceIf(c)
                        m.Add(v["x"] + v["w"] >= st_["x"] + door).OnlyEnforceIf(c)
                        m.Add(st_["x"] + st_["w"] >= v["x"] + door).OnlyEnforceIf(c)
                        ways.append(c)
                        if near >= door:
                            sides_ok = ["right"] + (["left"] if f == 0 else [])
                            for sd in sides_ok:
                                c = m.NewBoolVar("st_" + sd)
                                if sd == "right":
                                    m.Add(v["x"] == st_["x"] + st_["w"]).OnlyEnforceIf(c)
                                else:
                                    m.Add(v["x"] + v["w"] == st_["x"]).OnlyEnforceIf(c)
                                # a shared stretch of at least a door's width inside the first `near` of the stair's side
                                m.Add(v["y"] + door <= st_["y"] + near).OnlyEnforceIf(c)
                                m.Add(st_["y"] + door <= v["y"] + v["h"]).OnlyEnforceIf(c)
                                m.Add(v["y"] + v["h"] >= st_["y"] + door).OnlyEnforceIf(c)
                                ways.append(c)
                        m.AddBoolOr(ways + [lit.Not()])
                    else:
                        self.touch(v, self.stair, door, lit)
                elif rid < o and (f, o) in self.rooms:
                    on = self.rooms[(f, o)]["room"]
                    lit = req("link:%s|%s" % (rid, o), "%s shares a wall of at least %.1f m with %s (door)" % (
                        name, door * U / 1000, on.get("name") or o))
                    self.touch(v, self.rooms[(f, o)], door, lit)
            pref = r.get("preferred_side", "any")
            if t == "terrace":
                pref = "front"  # the balcony on the road side reads best from the street (scored, not required)
                self.pen.append((1500, 1 - sides["front"]))
            elif pref in sides:
                self.pen.append((250, 1 - sides[pref]))
            if r.get("zone") == "private" and f == 0:
                self.pen.append((80, sides["front"]))
        # stair: an outside wall for the landing window, and the outside door for an outside stair
        if self.stair is not None:
            sb = self.side_bools(self.stair, 10)
            lit = req("stair_wall", "the stair box on an outside wall (landing window%s)" % (
                ", outside door" if self.brief["stair"] == "outside" else ""))
            m.AddBoolOr(list(sb.values()) + [lit.Not()])
            if self.brief["stair"] == "outside":
                self.pen.append((150, sb["front"]))
        # two floors: the shaft inside a toilet on each floor, toilets above toilets, none above the pooja room
        if self.shaft is not None:
            sh = self.shaft
            for f in range(self.floors):
                ts = [v for k, v in self.rooms.items() if k[0] == f and v["room"]["type"] == "toilet"]
                lit = req("shaft:f%d" % f, "the wet shaft (%.1f x %.1f m, same place on both floors) inside a toilet on floor %d" % (
                    sh["w"] * U / 1000, sh["h"] * U / 1000, f))
                cs = []
                for v in ts:
                    c = m.NewBoolVar("in")
                    m.Add(sh["x"] >= v["x"]).OnlyEnforceIf(c)
                    m.Add(sh["y"] >= v["y"]).OnlyEnforceIf(c)
                    m.Add(sh["x"] + sh["w"] <= v["x"] + v["w"]).OnlyEnforceIf(c)
                    m.Add(sh["y"] + sh["h"] <= v["y"] + v["h"]).OnlyEnforceIf(c)
                    cs.append(c)
                m.AddBoolOr(cs + [lit.Not()])
        if self.floors == 2:
            L = _gu(DEFAULTS["stack_overlap_mm"])
            down = [(k, v) for k, v in self.rooms.items() if k[0] == 0 and v["room"]["type"] == "toilet"]
            pooja = [(k, v) for k, v in self.rooms.items() if k[0] == 0 and v["room"]["type"] == "pooja"]
            for (f, rid), u in self.rooms.items():
                if f != 1 or u["room"]["type"] != "toilet":
                    continue
                name = u["room"].get("name") or rid
                # stacking is good practice, not a rule: every toilet already has an outside wall, so an upper toilet
                # that is not stacked takes its own pipe shaft down that wall; scored, not required
                cs = []
                for (_, gid), g in down:
                    c = m.NewBoolVar("st")
                    m.Add(u["x"] + L <= g["x"] + g["w"]).OnlyEnforceIf(c)
                    m.Add(g["x"] + L <= u["x"] + u["w"]).OnlyEnforceIf(c)
                    m.Add(u["y"] + L <= g["y"] + g["h"]).OnlyEnforceIf(c)
                    m.Add(g["y"] + L <= u["y"] + u["h"]).OnlyEnforceIf(c)
                    cs.append(c)
                stacked = m.NewBoolVar("stacked")
                m.AddBoolOr(cs + [stacked.Not()])
                self.pen.append((int((DEFAULTS.get("preferences") or {}).get("weights", {}).get("toilet_stack", 1000)), stacked.Not()))
                for (_, pid), p in pooja:
                    lit = req("not_over_pooja:%s" % rid, "%s not above the pooja room" % name)
                    sep = [m.NewBoolVar("sp") for _ in range(4)]
                    m.Add(u["x"] + u["w"] <= p["x"]).OnlyEnforceIf(sep[0])
                    m.Add(p["x"] + p["w"] <= u["x"]).OnlyEnforceIf(sep[1])
                    m.Add(u["y"] + u["h"] <= p["y"]).OnlyEnforceIf(sep[2])
                    m.Add(p["y"] + p["h"] <= u["y"]).OnlyEnforceIf(sep[3])
                    m.AddBoolOr(sep + [lit.Not()])

    # ------------------------------------------------------------------ Vastu (soft, or hard at strict)
    def _compass(self, v):
        """Bools (north, east) for the room centre against the footprint centre, from the road side."""
        m = self.m
        cx = 2 * v["x"] + v["w"] - 2 * self.fx - self.fw
        cy = 2 * v["y"] + v["h"] - 2 * self.fy - self.fh
        # (expr whose negative means north, expr whose negative means east)
        f = self.brief["facing"]
        north_neg, east_neg = {"N": (cy, cx), "E": (-cx, cy), "S": (-cy, -cx), "W": (cx, -cy)}[f]
        n, e = m.NewBoolVar("n"), m.NewBoolVar("e")
        m.Add(north_neg < 0).OnlyEnforceIf(n)
        m.Add(north_neg >= 0).OnlyEnforceIf(n.Not())
        m.Add(east_neg < 0).OnlyEnforceIf(e)
        m.Add(east_neg >= 0).OnlyEnforceIf(e.Not())
        return n, e

    def _zone(self, v, zone):
        m = self.m
        n, e = self._compass(v)
        a = n if zone[0] == "N" else n.Not()
        b = e if zone[1] == "E" else e.Not()
        q = m.NewBoolVar("q" + zone)
        m.AddBoolAnd([a, b]).OnlyEnforceIf(q)
        m.AddBoolOr([a.Not(), b.Not()]).OnlyEnforceIf(q.Not())
        return q

    def _vastu(self):
        lvl = self.brief["vastu"]
        if lvl == "none":
            return
        def targets(row):
            rs = [(k, v) for k, v in self.rooms.items() if v["room"]["type"] == row["type"] and (row["type"] != "stair" or k[0] == 0)]
            if row["which"] == "largest" and rs:
                rs = [max(rs, key=lambda kv: kv[1]["room"].get("area_max_m2", 0))]
            return rs

        for row in VASTU["prefer"]:
            for k, v in targets(row):
                q = self._zone(v, row["zone"])
                self.pen.append((row["weight"] * 150, 1 - q))
        for row in VASTU["avoid"]:
            for k, v in targets(row):
                q = self._zone(v, row["zone"])
                if lvl == "strict" and row.get("strict_hard"):
                    lit = self.req("vastu:%s_not_%s:%s" % (row["type"], row["zone"], k[1]),
                                   "Vastu (strict): %s not in the %s quarter" % (v["room"].get("name") or k[1], row["zone"]))
                    self.m.AddImplication(lit, q.Not())
                else:
                    self.pen.append((row["weight"] * 150, q))

    # ------------------------------------------------------------------ objective and variety
    def _variant(self):
        """Conditions that differ between candidates, so each search looks for a different arrangement on the road side:
        1: no toilet or store on the road side; 2: no bedroom on the road side of the upper floor (the family room or
        terrace takes it); 3: the stair in the middle third of the depth; 4: the living room at least its preferred clear width both ways and within its proportion limit. A candidate whose condition cannot hold is
        proved so quickly and skipped."""
        k = self.variant
        if not k:
            return
        m = self.m
        for (f, rid), v in self.rooms.items():
            if rid in ("stair", "shaft"):
                continue
            t = v["room"]["type"]
            if (k == 1 and t in ("toilet", "store")) or (k == 2 and f == 1 and t == "bedroom"):
                m.Add(v["y"] >= self.fy + 1)
        if k == 4:  # the living room at least its preferred clear width both ways (a wide front room)
            want = ((DEFAULTS.get("preferences") or {}).get("clear_width_min_mm") or {}).get("living", 3000)
            for (f, rid), v in self.rooms.items():
                if v["room"]["type"] == "living" and "clear" in v:
                    m.Add(v["clear"][0] >= 2 * want)
                    m.Add(v["clear"][1] >= 2 * want)
                    cap = ((DEFAULTS.get("preferences") or {}).get("aspect_max") or {}).get("living")
                    if cap:  # and within the living room's proportion limit, so it is not just a long room
                        k10 = int(round(cap * 10))
                        m.Add(10 * v["w"] <= k10 * v["h"])
                        m.Add(10 * v["h"] <= k10 * v["w"])
        if k == 3 and self.stair is not None:
            cy = 6 * (self.stair["y"] - self.fy) + 3 * self.stair["h"]
            m.Add(cy >= 2 * self.fh)
            m.Add(cy < 4 * self.fh)

    def _preferences(self, terms):
        """Room preferences from the data file, all soft: wider clear rooms, squarer living rooms and bedrooms,
        toilets of a usable shape, and passages that take little of the floor."""
        pr = DEFAULTS.get("preferences") or {}
        if not pr:
            return
        m = self.m
        wt = pr.get("weights", {})
        for (f, rid), v in self.rooms.items():
            if rid in ("stair", "shaft"):
                continue
            t = v["room"]["type"]
            if "clear" not in v:
                continue
            cw2, ch2 = v["clear"]
            want = pr.get("clear_width_min_mm", {}).get(t)
            if t == "toilet":
                want = pr.get("toilet_clear_width_mm", [None])[0]
            if want:
                short = m.NewBoolVar("narrow")
                m.Add(cw2 >= 2 * want).OnlyEnforceIf(short.Not())
                m.Add(ch2 >= 2 * want).OnlyEnforceIf(short.Not())
                terms.append(wt.get("width_" + t, wt.get("width", 600)) * short)
            cap = pr.get("aspect_max", {}).get(t) or (pr.get("toilet_aspect_max") if t == "toilet" else None)
            if cap:
                long_ = m.NewBoolVar("long")
                k = int(round(cap * 10))
                m.Add(10 * v["w"] <= k * v["h"]).OnlyEnforceIf(long_.Not())
                m.Add(10 * v["h"] <= k * v["w"]).OnlyEnforceIf(long_.Not())
                terms.append(wt.get("aspect" if t != "toilet" else "toilet", 500) * long_)
        pw = pr.get("parking_extra_depth_weight")
        if pw:
            for (f, rid), v in self.rooms.items():
                if v["room"]["type"] == "parking":
                    terms.append(pw * v["h"])  # parking keeps to its minimum depth when it can
        share = pr.get("passage_share_max")
        if share:
            for f in range(self.floors):
                pas = [v["a"] for (ff, rid), v in self.rooms.items() if ff == f and v["room"]["type"] == "passage"]
                if pas:
                    over = m.NewIntVar(0, self.bw * self.bh, "pass_over")
                    m.Add(100 * over >= 100 * sum(pas) - int(round(share * 100)) * self.fa)
                    terms.append(wt.get("passage", 40) * over)

    def _objective(self):
        m = self.m
        terms = []
        self._preferences(terms)
        share = (DEFAULTS.get("preferences") or {}).get("area_target_share", 0.5)
        for (f, rid), v in self.rooms.items():
            if rid in ("stair", "shaft"):
                continue
            r = v["room"]
            hi = min(r["area_max_m2"], r["area_min_m2"] * 2.2) if r["type"] != "terrace" else r["area_min_m2"] * 1.5
            tgt = int((r["area_min_m2"] + share * (hi - r["area_min_m2"])) * M2)
            d = m.NewIntVar(0, self.bw * self.bh, "dev")
            m.Add(d >= v["a"] - tgt)
            m.Add(d >= tgt - v["a"])
            terms.append(d)
            sq = m.NewIntVar(0, max(self.bw, self.bh), "sq")
            m.Add(sq >= v["w"] - v["h"])
            m.Add(sq >= v["h"] - v["w"])
            terms.append(4 * sq)
        for w, e in self.pen:
            terms.append(w * e)
        m.Minimize(sum(terms))

    def _differ(self, prev, moved_rooms=3, dist_mm=1500):
        """Ask for a clearly different arrangement than `prev`, not a mirror image: a different set of rooms on the road
        side of some floor, or the stair moved along the depth by at least dist_mm."""
        m = self.m
        D = _gu(dist_mm)
        changes = []
        fy_prev = prev.get("_fy", 0)
        for key, v in self.rooms.items():
            if key[1] in ("stair", "shaft"):
                continue
            p = prev.get("%d.%s" % key)
            if not p:
                continue
            was_front = p["y"] == fy_prev
            on_front = m.NewBoolVar("front")
            m.Add(v["y"] == self.fy).OnlyEnforceIf(on_front)
            m.Add(v["y"] >= self.fy + 1).OnlyEnforceIf(on_front.Not())
            changes.append(on_front.Not() if was_front else on_front)
        if self.stair is not None:
            p = prev.get("0.stair")
            if p:
                a, b2 = m.NewBoolVar("stair_back"), m.NewBoolVar("stair_fwd")
                m.Add(self.stair["y"] - p["y"] >= D).OnlyEnforceIf(a)
                m.Add(p["y"] - self.stair["y"] >= D).OnlyEnforceIf(b2)
                changes += [a, b2]
        if changes:
            m.AddBoolOr(changes)

    # ------------------------------------------------------------------ read back
    def add_hint(self, snap):
        for (f, rid), v in self.rooms.items():
            p = snap.get("%d.%s" % (f, rid))
            if p:
                for k in ("x", "y", "w", "h"):
                    if not isinstance(v[k], int):
                        self.m.AddHint(v[k], p[k])
        if "_fh" in snap:
            self.m.AddHint(self.fh, snap["_fh"])
            self.m.AddHint(self.fx, snap["_fx"])

    def snapshot(self, s):
        out = {}
        for (f, rid), v in self.rooms.items():
            out["%d.%s" % (f, rid)] = {k: s.Value(v[k]) for k in ("x", "y", "w", "h")}
        out["_fh"], out["_fx"], out["_fy"] = s.Value(self.fh), s.Value(self.fx), self.fy
        return out

    def plan(self, s):
        fx, fw, fh = s.Value(self.fx), self.fw, s.Value(self.fh)
        floors = []
        for f in range(self.floors):
            rooms = []
            for (ff, rid), v in self.floor_rooms(f):
                r = v["room"]
                rooms.append({"id": rid, "type": r["type"], "name": r.get("name") or rid,
                              "x": self.ox + s.Value(v["x"]) * U, "y": self.oy + s.Value(v["y"]) * U, "w": s.Value(v["w"]) * U, "h": s.Value(v["h"]) * U})
            floors.append({"level": f, "rooms": sorted(rooms, key=lambda r: (r["y"], r["x"]))})
        plan = {"footprint": {"x": self.ox + fx * U, "y": self.oy + self.fy * U, "w": fw * U, "h": fh * U}, "floors": floors,
                "buildable": {"w": self.bld["w"], "h": self.bld["h"]},
                "walls": {"outer": self.t_out, "inner": self.t_in, "convention": DEFAULTS["convention"]},
                "floor_height_mm": self.brief["floor_h"]}
        if self.shaft is not None:
            plan["shaft"] = {"x": self.ox + s.Value(self.shaft["x"]) * U, "y": self.oy + s.Value(self.shaft["y"]) * U, "w": self.shaft["w"] * U, "h": self.shaft["h"] * U}
        if self.stair is not None:
            plan["stair"] = dict(self.stair_info, x=self.ox + s.Value(self.stair["x"]) * U, y=self.oy + s.Value(self.stair["y"]) * U,
                                 w=s.Value(self.stair["w"]) * U, h=s.Value(self.stair["h"]) * U, position=self.brief["stair"])
        return plan


class _Stopper(cp_model.CpSolverSolutionCallback):
    """Stops the search a few seconds after the first plan, so time goes to finding plans, not polishing them."""

    def __init__(self, solver, polish_s, t0):
        super().__init__()
        self.solver, self.polish_s, self.t0, self.first, self.timer = solver, polish_s, t0, None, None

    def on_solution_callback(self):
        if self.first is None:
            self.first = time.time() - self.t0
            self.timer = threading.Timer(self.polish_s, self.solver.StopSearch)
            self.timer.daemon = True
            self.timer.start()


def signature(plan):
    """What makes two plans clearly different: the rooms on the road side of each floor and where the stair sits along
    the depth (thirds). A mirror image has the same signature."""
    fp = plan["footprint"]
    front = tuple(tuple(sorted(r["id"] for r in fl["rooms"] if r["y"] == fp["y"] and r["type"] != "stair")) for fl in plan["floors"])
    st = plan.get("stair")
    band = None if not st else int(3 * ((st["y"] + st["h"] / 2.0) - fp["y"]) / max(1, fp["h"]))
    return front, band


def _params(s, limit, workers, seed=7):
    s.parameters.max_time_in_seconds = float(limit)
    s.parameters.num_workers = OPTS.get("workers", workers)
    s.parameters.random_seed = seed


def capacity_conflicts(brief, prog, bld, fw=None):
    """Plain arithmetic before the solver: the smallest rooms of each floor must fit, and every floor must fill the same footprint."""
    out = []
    lim = inner_limits(brief, bld)
    fw = fw or lim["w"]
    area = fw * lim["h"] / 1e6
    ranges = floor_areas(brief, prog)
    for f, (lo, hi) in enumerate(ranges):
        if lo > area + 1e-6:
            out.append({"name": "capacity:floor%d" % f,
                        "text": "the rooms of floor %d need at least %.1f m2 (walls included) but at most %.1f m2 fits (%.2f x %.2f m)" % (
                            f, lo, area, fw / 1000, lim["h"] / 1000)})
    if not out and len(ranges) == 2:
        lo, hi = max(r[0] for r in ranges), min(r[1] for r in ranges)
        if lo > hi + 1e-6:
            out.append({"name": "floors_same_area",
                        "text": "both floors share one footprint, but floor 0 rooms add up to %.1f-%.1f m2 and floor 1 rooms to %.1f-%.1f m2; "
                                "the ranges do not meet (a terrace on floor 1 can take up the difference)" % (
                                    ranges[0][0], ranges[0][1], ranges[1][0], ranges[1][1])})
    if not out:
        hi = min(r[1] for r in ranges)
        if hi < fw * 3000 / 1e6 - 1e-6:
            out.append({"name": "too_small_for_width",
                        "text": "the rooms add up to at most %.1f m2 per floor, too little to fill a footprint %.2f m wide and at least 3 m deep" % (hi, fw / 1000)})
    return out


# ---------------------------------------------------------------------- plain words for conflicts
def _room_name(prog, rid):
    for r in prog["rooms"]:
        if r["id"] == rid:
            return r.get("name") or rid
    return rid


def plain(name, text, prog):
    """A requirement name in words a house owner understands."""
    kind, _, rest = name.partition(":")
    rn = _room_name(prog, rest.split(":")[0]) if rest else ""
    if kind == "area":
        lo_hi = text.split("between", 1)[-1].strip()
        return "the %s sized between %s" % (rn, lo_hi)
    if kind == "min_size":
        return "the %s at least its minimum size (%s)" % (rn, text.split(" at least ", 1)[-1])
    if kind == "link":
        a, _, b = rest.partition("|")
        return "a door between the %s and the %s" % (_room_name(prog, a), "stair" if b.startswith("stair") else _room_name(prog, b))
    if kind == "outside":
        return "a window wall for the %s" % rn
    if kind == "aspect":
        return "the %s not long and narrow" % rn
    if kind == "road_side":
        return "the %s on the road side" % rn
    if kind == "entrance":
        return "the main door on the road side, into the %s" % rn
    if kind == "stack":
        return "the upstairs %s over a ground floor toilet" % rn
    if kind == "not_over_pooja":
        return "the upstairs %s not over the pooja room" % rn
    if kind == "shaft":
        return "the wet shaft inside a toilet on both floors"
    if kind == "stair_wall":
        return "the stair on an outside wall"
    if kind.startswith("vastu"):
        return text
    return text


def explain(core, texts, prog, limit=4):
    """At most four plain items. Longer cores are summed up by the rooms they touch."""
    items = [plain(n, texts.get(n, n), prog) for n in core]
    if len(items) <= limit:
        return items
    rooms = []
    for n in core:
        rest = n.partition(":")[2]
        for rid in rest.replace("|", ":").split(":"):
            if rid and not rid.startswith("f") and rid not in rooms:
                rooms.append(rid)
    names = [_room_name(prog, r) for r in rooms]
    return items[:limit - 1] + ["and %d more size, door and window needs of: %s" % (len(items) - (limit - 1), ", ".join(names[:6]) + (" ..." if len(names) > 6 else ""))]


ORDER = ("link", "aspect", "outside", "entrance", "road_side", "stair_wall", "shaft", "stack", "not_over_pooja", "vastu", "area", "min_size", "coverage")


def _order(names):
    def key(n):
        k = n.split(":")[0]
        return ORDER.index(k) if k in ORDER else len(ORDER)
    return sorted(names, key=key)


def _left(deadline, cap=None):
    """Seconds left before the deadline (no deadline: cap or a large number)."""
    if deadline is None:
        return cap if cap is not None else 1e9
    left = max(0.0, deadline - time.time())
    return min(cap, left) if cap is not None else left


def solve(brief, prog, bld, limit_per_floor=10, workers=2, n_solutions=3, polish_s=3.0, core_check=True, n_candidates=None, deadline=None):
    """On a plot far larger than the rooms need, the footprint is sized from the room list first (a few sizes near the
    target, each given a share of the time); only when none of them gives a plan is the whole buildable area searched."""
    sizes = footprint_sizes(brief, prog, bld)
    if not sizes:
        return _solve(brief, prog, bld, limit_per_floor, workers, n_solutions, polish_s, core_check, n_candidates, deadline)
    t_start = time.time()
    end = deadline if deadline is not None else t_start + OPTS.get("total_s", 60)
    tried = []
    for i, sz in enumerate(sizes):
        share = (end - time.time()) * (0.55 if i == 0 else 0.6)
        if share < 4:
            break
        r = _solve(brief, prog, bld, limit_per_floor, workers, n_solutions, polish_s, False, n_candidates,
                   min(end, time.time() + share), size=dict(sz, end=end))
        tried.append("%.1f x %.1f-%.1f m" % (sz["w"] / 1000, sz["d_lo"] / 1000, sz["d_hi"] / 1000))
        if r["status"] == "ok":
            for p in r["plans"]:
                p["sized"] = {"target_m2": sz["target_m2"], "tried": tried}
            r["total_seconds"] = round(time.time() - t_start, 2)
            return r
    r = _solve(brief, prog, bld, limit_per_floor, workers, n_solutions, polish_s, core_check, n_candidates, end)
    r["big_plot"] = {"target_m2": sizes[0]["target_m2"], "tried": tried}
    if r["status"] != "ok":
        lim = inner_limits(brief, bld)
        r["plain"] = ["the plot is far larger than these rooms need (about %.0f m2 a floor of %.0f m2 buildable); footprints of %s "
                      "near that size found no plan in time" % (sizes[0]["target_m2"], lim["w"] * lim["h"] / 1e6, ", ".join(tried) or "none")] + [
            x for x in (r.get("plain") or []) if "full at the smallest" not in x][:3]
    r["total_seconds"] = round(time.time() - t_start, 2)
    return r


def _solve(brief, prog, bld, limit_per_floor=10, workers=2, n_solutions=3, polish_s=3.0, core_check=True, n_candidates=None, deadline=None,
           size=None):
    """One footprint search. size: a footprint sized from the room list ({'w','d_lo','d_hi'}); then a failure returns
    at once, without explanations or a relaxed retry, so the caller can try the next size.
    Returns {'status': 'ok'|'conflict'|'timeout', 'plans': [...], 'conflicts': [...], 'plain': [...], 'seconds': [...], ...}
    Up to n_candidates clearly different plans are returned (default n_solutions + 1), so the caller can rank them."""
    t_start = time.time()
    n_candidates = n_candidates or (n_solutions + 1 if n_solutions > 1 else 1)
    fw = size["w"] if size else footprint_width(brief, prog, bld)
    depth = (size["d_lo"], size["d_hi"]) if size else None
    cap = [] if size else capacity_conflicts(brief, prog, bld, fw)
    if cap:
        return {"status": "conflict", "plans": [], "conflicts": cap, "plain": [c["text"] for c in cap][:4], "conflict_true": True,
                "conflict_proof": "arithmetic", "seconds": [round(time.time() - t_start, 3)], "first_seconds": None}
    limit = limit_per_floor * brief["floors"]
    if size:
        limit = max(limit, _left(deadline))  # a sized footprint has its own share of the time
    plans, snaps, secs, firsts = [], [], [], []
    hint, hint_s = None, 0.0
    if OPTS["hint"]:
        hint, hint_s = _centre_line_hint(brief, prog, bld, fw, min(OPTS["hint_limit"], limit), workers)
    sigs = []
    # a short try for a wide living room (the arrangement people ask for most), only when the usual first plan's living
    # room is narrower than preferred or too long for its width; a plan the later searches repeat is not offered twice
    pr_ = DEFAULTS.get("preferences") or {}
    wide_s = float(pr_.get("wide_living_try_s", 0) or 0)
    want_w = (pr_.get("clear_width_min_mm") or {}).get("living", 3000)

    cap_l = (pr_.get("aspect_max") or {}).get("living", 99)

    def narrow_living(bb, ss):
        """The first plan's living room is narrower than preferred, or longer than its proportion limit."""
        for v in bb.rooms.values():
            if v["room"]["type"] == "living" and "clear" in v:
                a, c = ss.Value(v["clear"][0]), ss.Value(v["clear"][1])
                if min(a, c) < 2 * want_w or max(a, c) > cap_l * max(1, min(a, c)):
                    return True
        return False

    def wide_try():
        bw_ = Build(brief, prog, bld, fixed_w=fw, variant=4, depth=depth)
        bw_.m.AddAssumptions([bw_.req.lits[n] for n in bw_.req.lits])
        sw = cp_model.CpSolver()
        _params(sw, wide_s, workers, seed=11)
        t0 = time.time()
        cbw = _Stopper(sw, min(polish_s, 2.0), t0)
        stw = sw.Solve(bw_.m, cbw)
        if cbw.timer:
            cbw.timer.cancel()
        if stw in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            p = bw_.plan(sw)
            if signature(p) in sigs:
                return
            sigs.append(signature(p))
            dtw = time.time() - t0
            p["solve_seconds"] = round(dtw, 2)
            p["first_seconds"] = round(cbw.first if cbw.first is not None else dtw, 2)
            p["objective"] = sw.ObjectiveValue()
            plans.append(p)
            snaps.append(bw_.snapshot(sw))
            secs.append(round(dtw, 2))
            firsts.append(p["first_seconds"])

    for k in range(n_candidates):
        b = Build(brief, prog, bld, fixed_w=fw, variant=VARIANT_ORDER[k % len(VARIANT_ORDER)], depth=depth)
        if k == 0 and hint:
            b.add_hint(hint)
        names = list(b.req.lits)
        b.m.AddAssumptions([b.req.lits[n] for n in names])
        s = cp_model.CpSolver()
        if k > 0 and _left(deadline) < 3:
            break  # out of time: keep the plans found so far
        _params(s, max(0.5, _left(deadline, limit if k == 0 else CANDIDATE_S * (1.5 if size else 1))), workers, seed=7 + 31 * k)
        t0 = time.time()
        cb = _Stopper(s, polish_s, t0)
        st = s.Solve(b.m, cb)
        if cb.timer:
            cb.timer.cancel()
        dt = time.time() - t0
        if k == 0:
            dt += hint_s
            if cb.first is not None:
                cb.first += hint_s
        if st in (cp_model.OPTIMAL, cp_model.FEASIBLE) and sigs and signature(b.plan(s)) in sigs:
            continue  # the same arrangement again (or its mirror image): not offered twice
        if st in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            p = b.plan(s)
            sigs.append(signature(p))
            p["solve_seconds"] = round(dt, 2)
            p["first_seconds"] = round(cb.first if cb.first is not None else dt, 2)
            p["objective"] = s.ObjectiveValue()
            plans.append(p)
            snaps.append(b.snapshot(s))
            secs.append(round(dt, 2))
            firsts.append(p["first_seconds"])
            if size and k == 0:
                deadline = size.get("end", deadline)  # further plans may use the time left for the whole brief
            if k == 0 and wide_s and n_candidates > 1 and _left(deadline) > 3 * wide_s and narrow_living(b, s):
                wide_try()
            continue
        if k > 0 or plans:
            continue  # this variant found nothing in its time (or a plan is already in hand); try the next
        if size:
            return {"status": "conflict" if st == cp_model.INFEASIBLE else "timeout", "plans": [], "conflicts": [], "plain": [],
                    "seconds": [round(dt, 2)], "first_seconds": None, "total_seconds": round(time.time() - t_start, 2)}
        if st == cp_model.INFEASIBLE and OPTS.get("no_explain"):
            return {"status": "conflict", "plans": [], "conflicts": [], "plain": ["(not explained in benchmark mode)"],
                    "seconds": [round(dt, 2)], "first_seconds": None, "total_seconds": round(time.time() - t_start, 2)}
        if st == cp_model.INFEASIBLE:
            if _left(deadline) < 8:
                return {"status": "conflict", "plans": [], "conflicts": [], "conflict_true": True, "conflict_proof": "solver proof",
                        "plain": ["These requirements cannot all hold at once; there was no time left to say which."],
                        "seconds": [round(dt, 2)], "first_seconds": None, "total_seconds": round(time.time() - t_start, 2)}
            core = _core(b, s, names, brief, prog, bld, limit, workers, budget_s=_left(deadline, 30) * 0.5)
            plain = explain(core, b.req.text, prog) if len(core) <= 4 else (
                diagnose(brief, prog, bld, names, workers, per_try=min(4, max(1, _left(deadline) / 8))) if _left(deadline) > 10
                else ["These requirements cannot all hold at once; there was no time left to say which."] + tightest(brief, prog, bld, fw)[:3])
            res = {"status": "conflict", "plans": [], "conflicts": [{"name": n, "text": b.req.text[n]} for n in core],
                   "plain": plain, "seconds": [round(dt, 2)], "first_seconds": None}
            if core_check and _left(deadline) > 5:
                ok, how = verify_conflict(brief, prog, bld, core, _left(deadline, limit))
                res["conflict_true"], res["conflict_proof"] = ok, how
            res["total_seconds"] = round(time.time() - t_start, 2)
            return res
        # not decided in time: name the tightest requirements, then try once with the soft limits relaxed
        tight = tightest(brief, prog, bld, fw)
        b2 = Build(brief, prog, bld, fixed_w=fw, relaxed=True)
        b2.m.AddAssumptions([b2.req.lits[n] for n in b2.req.lits])
        s2 = cp_model.CpSolver()
        # the retry may use what is left of a 60 s total for the brief (what a user waits), and at least `limit`
        if _left(deadline) < 3:
            return {"status": "timeout", "plans": [], "conflicts": [], "seconds": [round(dt, 2)], "first_seconds": None,
                    "plain": ["not decided in %d s" % round(time.time() - t_start)] + tight[:3], "tightest": tight,
                    "total_seconds": round(time.time() - t_start, 2)}
        _params(s2, _left(deadline, max(limit, OPTS.get("total_s", 60) - dt)), workers)
        t1 = time.time()
        st2 = s2.Solve(b2.m)
        dt2 = time.time() - t1
        if st2 in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            p = b2.plan(s2)
            p["relaxed"] = RELAXED
            p["solve_seconds"] = round(dt + dt2, 2)
            p["first_seconds"] = round(dt + dt2, 2)
            return {"status": "ok", "plans": [p], "conflicts": [], "seconds": [round(dt, 2), round(dt2, 2)], "first_seconds": p["first_seconds"],
                    "not_decided": "not decided in %d s; found after relaxing: %s" % (limit, ", ".join(RELAXED)), "tightest": tight,
                    "total_seconds": round(time.time() - t_start, 2)}
        if st2 == cp_model.INFEASIBLE and OPTS.get("no_explain"):
            return {"status": "conflict", "plans": [], "conflicts": [], "plain": ["(not explained in benchmark mode)"],
                    "seconds": [round(dt, 2), round(dt2, 2)], "first_seconds": None, "total_seconds": round(time.time() - t_start, 2)}
        if st2 == cp_model.INFEASIBLE:
            names2 = list(b2.req.lits)
            core = _core(b2, s2, names2, brief, prog, bld, limit, workers, relaxed=True, budget_s=_left(deadline, 30) * 0.5)
            return {"status": "conflict", "plans": [], "conflicts": [{"name": n, "text": b2.req.text[n]} for n in core],
                    "plain": explain(core, b2.req.text, prog), "conflict_true": True, "conflict_proof": "solver proof (soft limits relaxed)",
                    "seconds": [round(dt, 2), round(dt2, 2)], "first_seconds": None, "tightest": tight,
                    "total_seconds": round(time.time() - t_start, 2)}
        return {"status": "timeout", "plans": [], "conflicts": [], "seconds": [round(dt, 2), round(dt2, 2)], "first_seconds": None,
                "plain": ["not decided in %d seconds, even with the soft limits relaxed" % round(time.time() - t_start)] + tight[:3],
                "tightest": tight, "total_seconds": round(time.time() - t_start, 2)}
    return {"status": "ok", "plans": plans, "conflicts": [], "seconds": secs, "first_seconds": firsts[0] if firsts else None,
            "total_seconds": round(time.time() - t_start, 2)}


def _centre_line_hint(brief, prog, bld, fw, limit, workers):
    """A quick first plan with sizes on centre lines (no clear-size products), used only as a hint."""
    t0 = time.time()
    b = Build(brief, prog, bld, fixed_w=fw, clear=False)
    b.m.AddAssumptions([b.req.lits[n] for n in b.req.lits])
    s = cp_model.CpSolver()
    _params(s, limit, workers)
    cb = _Stopper(s, 0.3, t0)
    st = s.Solve(b.m, cb)
    if cb.timer:
        cb.timer.cancel()
    snap = b.snapshot(s) if st in (cp_model.OPTIMAL, cp_model.FEASIBLE) else None
    return snap, time.time() - t0


RELAXED = ["Vastu preferences and the strict Vastu rules", "the upper ends of the area ranges (up to 25% more)", "the layout preferences (sides, squareness)"]


def tightest(brief, prog, bld, fw):
    """The requirements most likely to make a search hard, in words: how full each floor is, and the rooms with most doors."""
    lim = inner_limits(brief, bld)
    out = []
    for f, (lo, hi) in enumerate(floor_areas(brief, prog)):
        out.append("floor %d is %.0f%% full at the smallest room sizes (%.1f of %.1f m2)" % (f, 100 * lo / (fw * lim["h"] / 1e6), lo, fw * lim["h"] / 1e6))
    deg = sorted(((len(r["adjacent_to"]), r.get("name") or r["id"]) for r in prog["rooms"]), reverse=True)
    if deg and deg[0][0] >= 4:
        out.append("the %s needs %d doors" % (deg[0][1], deg[0][0]))
    if brief["vastu"] == "strict":
        out.append("strict Vastu rules")
    if brief["stair"] == "outside":
        out.append("an outside stair on an outside wall")
    return out


def _run_with(brief, prog, bld, enabled, limit, workers=2, relaxed=False):
    b = Build(brief, prog, bld, fixed_w=footprint_width(brief, prog, bld), relaxed=relaxed)
    b.m.AddAssumptions([b.req.lits[n] for n in enabled if n in b.req.lits])
    s = cp_model.CpSolver()
    _params(s, limit, workers)
    st = s.Solve(b.m)
    return st, b, s


def _core(b, s, names, brief, prog, bld, limit, workers, relaxed=False, budget_s=30):
    idx = s.SufficientAssumptionsForInfeasibility()
    lits = {b.req.lits[n].Index(): n for n in names}
    core = [lits[i] for i in idx if i in lits]
    if not core:
        st, b1, s1 = _run_with(brief, prog, bld, names, limit, workers=1, relaxed=relaxed)
        if st == cp_model.INFEASIBLE:
            lits = {b1.req.lits[n].Index(): n for n in names}
            core = [lits[i] for i in s1.SufficientAssumptionsForInfeasibility() if i in lits]
    if not core:
        core = list(names)
    # shrink: drop requirements one at a time (doors and shapes first, sizes last), within a time budget;
    # halves first when the list is long
    core = _order(core)
    t_end = time.time() + budget_s
    if len(core) > 8:
        chunk = len(core) // 2
        while chunk > 1 and time.time() < t_end:
            i = 0
            while i < len(core) and time.time() < t_end:
                trial = core[:i] + core[i + chunk:]
                st, _, _ = _run_with(brief, prog, bld, trial, 2, workers, relaxed) if trial else (None, None, None)
                if st == cp_model.INFEASIBLE:
                    core = trial
                    continue
                i += chunk
            chunk //= 2
    for n in list(core):
        if time.time() > t_end or len(core) <= 4:
            break
        trial = [c for c in core if c != n]
        if not trial:
            continue
        st, _, _ = _run_with(brief, prog, bld, trial, 2, workers, relaxed)
        if st == cp_model.INFEASIBLE:
            core = trial
    if len(core) > 4:
        small = _grow(brief, prog, bld, core, workers, relaxed, time.time() + min(25, budget_s))
        if small and len(small) < len(core):
            core = small
    return core


GROW_ORDER = ("min_size", "area", "road_side", "entrance", "stair_wall", "stack", "shaft", "outside", "link", "aspect", "not_over_pooja", "vastu", "coverage")


def _grow(brief, prog, bld, names, workers, relaxed, t_end, most=6):
    """Find a small conflict by adding requirements until the solver proves the set impossible: the last one added
    belongs to the conflict; start again with it switched on first (sizes before doors and shapes)."""
    def key(n):
        k = n.split(":")[0]
        return GROW_ORDER.index(k) if k in GROW_ORDER else len(GROW_ORDER)
    pool = sorted(names, key=key)
    found = []
    while len(found) < most and time.time() < t_end:
        st, _, _ = _run_with(brief, prog, bld, found, 2, workers, relaxed) if found else (None, None, None)
        if st == cp_model.INFEASIBLE:
            return found
        trial, culprit = list(found), None
        for n in pool:
            if n in found:
                continue
            if time.time() > t_end:
                return None
            trial.append(n)
            st, _, _ = _run_with(brief, prog, bld, trial, 2, workers, relaxed)
            if st == cp_model.INFEASIBLE:
                culprit = n
                break
        if culprit is None:
            return None
        found.append(culprit)
    st, _, _ = _run_with(brief, prog, bld, found, 3, workers, relaxed)
    return found if st == cp_model.INFEASIBLE else None


def verify_conflict(brief, prog, bld, core, limit):
    """Solve again with only the named requirements switched on. Proven impossible = the conflict is true."""
    st, _, _ = _run_with(brief, prog, bld, core, limit)
    if st == cp_model.INFEASIBLE:
        return True, "solver proof with only these requirements on"
    if st in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return False, "a plan exists with only these requirements on"
    return None, "not proven within the time limit"


KINDS = [("link", ("link",), "the doors asked for between rooms"),
         ("outside", ("outside",), "a window wall for every habitable room, kitchen and toilet"),
         ("aspect", ("aspect",), "rooms no longer than 2.5 times their width"),
         ("stack", ("stack", "shaft", "not_over_pooja"), "toilets above toilets and the shared wet shaft"),
         ("front", ("entrance", "road_side", "stair_wall"), "the main door, parking and stair on the walls asked for"),
         ("vastu", ("vastu",), "the strict Vastu rules"),
         ("area", ("area",), "the area ranges of the programme")]


def diagnose(brief, prog, bld, names, workers=2, per_try=4):
    """For a conflict too large to list: switch off one kind of requirement at a time. Every kind whose removal lets
    the solver find a plan is named, in plain words (each statement is backed by a plan found)."""
    out, unknown = [], 0
    for key, prefixes, words in KINDS:
        rest = [n for n in names if n.split(":")[0] not in prefixes]
        if len(rest) == len(names):
            continue
        st, _, _ = _run_with(brief, prog, bld, rest, per_try, workers)
        if st in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            out.append("a plan exists without %s" % words)
        elif st != cp_model.INFEASIBLE:
            unknown += 1
    if not out:
        fw = footprint_width(brief, prog, bld)
        tight = tightest(brief, prog, bld, fw)
        if unknown == 0:
            out.append("no single kind of requirement is to blame: even without any one kind there is no plan")
        else:
            out.append("the solver proved there is no plan, but could not single out one kind of requirement in %d s each" % per_try)
        out += tight[:3]
    return out[:4]
