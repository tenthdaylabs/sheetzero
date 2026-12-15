"""Cameras and paths for the pictures: the turntable round the house, the room 360 pictures and the walk through the
house. Pure Python (no bpy), so the tests can run it without Blender. Metres, Z up, spec coordinates."""
import math

from shared import furnish as plan
from shared import setting as setting_plan
from shared.rules import stair_geometry

SENSOR = 36.0
LEAF_KEEP = 0.5         # the walk keeps this far from an open door leaf, where the room allows


# ---------------------------------------------------------------- turntable
def turntable_cameras(lo, hi, n, aspect, lens=30.0, margin=0.1, ring=2.0, plot=None, wall_h=0.0, body=None):
    """See _turntable_ring. With a compound wall (wall_h > 0 round the plot), the camera rises until the line from it
    to the ground floor sills of the house's nearest side clears the wall top on every frame, so the wall never hides the ground
    floor."""
    H = hi[2] - lo[2]
    h = lo[2] + 1.8 + 0.15 * H        # a little above eye level; a compound wall may raise it (below)
    while True:
        cams = _turntable_ring(lo, hi, n, aspect, lens, margin, ring, plot, h)
        if not cams or not plot or wall_h <= 0 or h > lo[2] + H + 4.0 or _clears_wall(cams, body or (lo[0], lo[1], hi[0], hi[1]), lo[2], plot, wall_h):
            return cams
        h += 0.25


def _clears_wall(cams, body, z0, plot, wall_h):
    x0, y0, x1, y1 = plot
    for c in cams:
        px, py, pz = c["location"]
        if x0 < px < x1 and y0 < py < y1:
            continue
        qx, qy = min(max(px, body[0]), body[2]), min(max(py, body[1]), body[3])
        qz = z0 + 1.4           # about the ground floor window sills: the wall may hide the plinth, not the floor
        # where the line from the camera to the house's foot crosses the plot line
        best = None
        for k in range(1, 200):
            t = k / 200
            x, y = px + (qx - px) * t, py + (qy - py) * t
            if x0 <= x <= x1 and y0 <= y <= y1:
                best = t
                break
        if best is None:
            continue
        wx, wy = px + (qx - px) * best, py + (qy - py) * best
        if math.hypot(qx - wx, qy - wy) < 0.8:          # a wall this close to the house hides only its plinth
            continue
        if pz + (qz - pz) * best < wall_h + 0.1:
            return False
    return True


def _turntable_ring(lo, hi, n, aspect, lens, margin, ring, plot, h):
    """n level cameras on one circle round the house, all at the same height and distance, each looking at the middle
    of the house, with the same lens shift, so the house turns smoothly and stays the same size. The house's box (lo,
    hi) and a ring of ground ring metres round it (kept inside the plot when there is one) are in frame for every
    camera. The height is a little above eye level, as for the hero still."""
    cx, cy = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2
    pts = [(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
    gx0, gy0, gx1, gy1 = lo[0] - ring, lo[1] - ring, hi[0] + ring, hi[1] + ring
    if plot:
        gx0, gy0, gx1, gy1 = max(gx0, plot[0]), max(gy0, plot[1]), min(gx1, plot[2]), min(gy1, plot[3])
    pts += [(x, y, 0.0) for x in (gx0, (gx0 + gx1) / 2, gx1) for y in (gy0, (gy0 + gy1) / 2, gy1)]
    hw, hh = SENSOR / 2 * (1 - margin), SENSOR / 2 / aspect * (1 - margin)
    angs = [2 * math.pi * i / n for i in range(n)]
    dist = 4.0
    while dist < 600:
        ys, ok = [], True
        for a in angs:
            dx, dy = -math.sin(a), -math.cos(a)            # from the house to the camera; frame 0 from the front (-y)
            cam = {"location": [cx + dx * dist, cy + dy * dist, h], "look": [-dx, -dy], "lens": lens}
            for p in pts:
                s = setting_plan.project(cam, p)
                if s is None or abs(s[0]) > hw:
                    ok = False
                    break
                ys.append(s[1])
            if not ok:
                break
        if ok and max(ys) - min(ys) <= 2 * hh:
            shift_y = (max(ys) + min(ys)) / 2 / SENSOR
            out = []
            for a in angs:
                dx, dy = -math.sin(a), -math.cos(a)
                out.append({"location": [round(cx + dx * dist, 4), round(cy + dy * dist, 4), round(h, 4)],
                            "look": [round(-dx, 6), round(-dy, 6)], "lens": lens, "sensor": SENSOR,
                            "shift_x": 0.0, "shift_y": round(shift_y, 4)})
            return out
        dist += 0.25
    return []


# ---------------------------------------------------------------- 360 room pictures
def pano_yaw(room):
    """The direction (radians, from +x anticlockwise) the middle of the 360 picture looks: from the standing point
    towards the far end of the room's longer side."""
    x0, y0, x1, y1 = room["clear"]
    sx, sy, _ = room["stand"]
    far = max(((x0, sy), (x1, sy), (sx, y0), (sx, y1)), key=lambda p: (p[0] - sx) ** 2 + (p[1] - sy) ** 2)
    return math.atan2(far[1] - sy, far[0] - sx)


def pano_uv(cam, yaw, p):
    """Where the world point p shows in an equirectangular picture taken at cam looking yaw in its middle: u from the
    left edge (0) to the right (1), v from the top (0) to the bottom (1)."""
    dx, dy, dz = p[0] - cam[0], p[1] - cam[1], p[2] - cam[2]
    az = math.atan2(dy, dx)
    rel = (az - yaw + math.pi) % (2 * math.pi) - math.pi        # 0 in the middle, positive to the left
    u = 0.5 - rel / (2 * math.pi)
    el = math.atan2(dz, math.hypot(dx, dy))
    v = 0.5 - el / math.pi
    return round(u, 4), round(v, 4)


def panos_index(spec, rooms, size, files):
    """The panos.json content: per room with a picture, its storey, the camera point, the picture's middle direction,
    and its doors with where they lead and where they show in the picture."""
    out = []
    for r in rooms:
        if r["name"] + "@" + r["storey"] not in files:
            continue
        yaw = pano_yaw(r)
        doors = []
        for d in r["doors"]:
            u, v = pano_uv(r["stand"], yaw, (d["centre"][0], d["centre"][1], r["floor_z"] + 1.05))
            doors.append({"id": d["id"], "to": d["to"], "u": u, "v": v, "width": d["width"]})
        out.append({"room": r["name"], "storey": r["storey"], "type": r["type"],
                    "file": files[r["name"] + "@" + r["storey"]], "camera": r["stand"],
                    "yaw_deg": round(math.degrees(yaw), 2), "doors": doors})
    return {"note": plan.NOTE, "projection": "equirectangular", "size": list(size),
            "how": "u runs left to right over 360 degrees, the middle (u 0.5) looking yaw_deg from +x anticlockwise; "
                   "v runs from straight up (0) to straight down (1).", "rooms": out}


# ---------------------------------------------------------------- walkthrough
def _lerp(a, b, t):
    return [a[i] + (b[i] - a[i]) * t for i in range(len(a))]


def _dist(a, b):
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(len(a))))


def _through(d, floor_z, eye):
    """Points 0.7 m either side of a door's centre, along its normal, at eye height: (outside the room, inside)."""
    n = {"S": (0, 1), "N": (0, -1), "W": (1, 0), "E": (-1, 0)}[d["edge"]]
    cx, cy = d["centre"]
    z = floor_z + plan.FINISH_T + eye
    return [cx - n[0] * 0.7, cy - n[1] * 0.7, z], [cx + n[0] * 0.7, cy + n[1] * 0.7, z]


def walk_route(spec, rooms):
    """Key points of the walk, at eye height: the road, the gate, the main door, the living room, the kitchen, back,
    up a dog-leg stair when there is one, through the upper passage to a bedroom window (or the balcony). Each step
    from one room to the next goes through a door's centre. Returns a list of [x, y, z] (a straight line between
    two points never cuts a wall: every turn is at a door, a standing point or a stair corner)."""
    by = {(r["storey"], r["name"]): r for r in rooms}
    eye = plan.EYE
    living = next((r for r in rooms if r["type"] == "living" and r["stand"] and any(d["main"] for d in r["doors"])), None)
    if not living:
        living = next((r for r in rooms if any(d["main"] for d in r["doors"]) and r["stand"]), None)
    if not living:
        return []
    main = next(d for d in living["doors"] if d["main"])
    out_pt, in_pt = _through(main, living["floor_z"], eye)
    n = {"S": (0, 1), "N": (0, -1), "W": (1, 0), "E": (-1, 0)}[main["edge"]]
    ground = eye
    road = [main["centre"][0] - n[0] * 9.0, main["centre"][1] - n[1] * 9.0, ground]
    gate_pt = None
    g = setting_plan.gate(spec) if spec.get("plot") else None
    if g:
        gx, gy = (g["a"][0] + g["b"][0]) / 2, (g["a"][1] + g["b"][1]) / 2
        gate_pt = [gx, gy, ground]
        road = [gx - n[0] * 5.0, gy - n[1] * 5.0, ground]
    steps_out = [out_pt[0] - n[0] * 1.6, out_pt[1] - n[1] * 1.6, ground + 0.15]
    pts = [road] + ([gate_pt] if gate_pt else []) + [steps_out, out_pt, in_pt]
    pts += route_in(spec, living, in_pt, living["stand"])
    cur = living
    # the kitchen, and back
    kd = next((d for d in living["doors"] if d["to"] and by.get((living["storey"], d["to"]), {}).get("type") == "kitchen"), None)
    if kd:
        kit = by[(living["storey"], kd["to"])]
        a, b = _through(kd, living["floor_z"], eye)       # a in the kitchen's side? b is in the living room
        pts += route_in(spec, living, pts[-1], b) + [a]
        kd2 = next((d for d in kit["doors"] if d["id"] == kd["id"]), None)
        if kit["stand"] and kd2:
            ka, kb = _through(kd2, kit["floor_z"], eye)
            pts += route_in(spec, kit, kb, kit["stand"])
            pts += route_in(spec, kit, kit["stand"], kb) + [ka]
    # up the stair
    sd = next((d for d in cur["doors"] if d["to"] == "Stair"), None)
    stairs = [s for s in spec.get("stairs") or [] if s.get("storey") == cur["storey"] and s.get("type", "dogleg") == "dogleg"]
    if sd and stairs:
        s = stairs[0]
        st = {x["name"]: x for x in spec["storeys"]}[s["storey"]]
        up = [x for x in sorted(spec["storeys"], key=lambda q: q["elevation"]) if x["elevation"] > st["elevation"]]
        if up:
            up = up[0]
            a, b = _through(sd, cur["floor_z"], eye)
            pts += route_in(spec, cur, pts[-1], b)
            pts += _stair_points(s, st, up, eye, a)
            top = pts[-1]
            # the upper room the stair comes out into: the one with a door to the "Stair" nearest the stair top
            cands = [(r, d) for r in rooms if r["storey"] == up["name"] for d in r["doors"] if d["to"] == "Stair" and r["stand"]]
            if cands:
                r2, d2 = min(cands, key=lambda rd: _dist(rd[1]["centre"], top[:2]))
                a2, b2 = _through(d2, r2["floor_z"], eye)
                pts += [a2, b2]
                pts += route_in(spec, r2, b2, r2["stand"])
                # on to a bedroom with a window (or the balcony), and to the window
                goal = None
                for typ in ("bedroom", "balcony"):
                    for d3 in r2["doors"]:
                        r3 = by.get((r2["storey"], d3["to"]))
                        if r3 and r3["type"] == typ and r3["stand"] and r3["windows"]:
                            goal = (d3, r3)
                            break
                    if goal:
                        break
                if goal:
                    d3, r3 = goal
                    a3, b3 = _through(d3, r2["floor_z"], eye)
                    pts += route_in(spec, r2, r2["stand"], b3) + [a3]
                    d3b = next(d for d in r3["doors"] if d["id"] == d3["id"])
                    a4, b4 = _through(d3b, r3["floor_z"], eye)
                    w = max(r3["windows"], key=lambda w: w["span"][1] - w["span"][0])
                    wp = _window_point(r3, w, eye)
                    pts += route_in(spec, r3, b4, r3["stand"])
                    pts += route_in(spec, r3, r3["stand"], wp)
    # drop points that repeat
    clean = []
    for p in pts:
        if not clean or _dist(clean[-1], p) > 0.05:
            clean.append([round(c, 4) for c in p])
    return clean


def _window_point(r, w, eye):
    m = (w["span"][0] + w["span"][1]) / 2
    x0, y0, x1, y1 = r["clear"]
    d = 0.9
    z = r["floor_z"] + plan.FINISH_T + eye
    return {"S": [m, y0 + d, z], "N": [m, y1 - d, z], "W": [x0 + d, m, z], "E": [x1 - d, m, z]}[w["edge"]]


def _stair_points(s, st, up, eye, enter):
    """A dog-leg stair as the engine builds it: the first flight up +y at the low x side, a landing at the far end, the
    second flight back down -y at the high x side. Points on the flights' centre lines at eye height over the treads."""
    g = stair_geometry(s, st["height"])
    ox, oy = s["origin"]
    w, d = s["size"]
    fw, tr, rs, per, run = g["flight_width"], g["tread"], g["riser"], g["per_flight"], g["run"]
    z0 = st["elevation"]
    x1, x2 = ox + fw / 2, ox + w - fw / 2
    land = z0 + per * rs
    pts = [[x1, oy + 0.1, z0 + eye + rs]]
    pts.append([x1, oy + run - 0.1, land + eye])
    pts.append([x1, oy + run + (d - run) / 2, land + eye])
    pts.append([x2, oy + run + (d - run) / 2, land + eye])
    pts.append([x2, oy + run - 0.1, land + eye + rs])
    pts.append([x2, oy + 0.25, up["elevation"] + eye])
    first = [enter[0], enter[1], z0 + plan.FINISH_T + eye]
    return [first] + pts


def route_in(spec, room, p, q):
    """A path inside one room from p to q (both [x, y, z]) round the furniture: the shortest way on furnish.py's grid
    with 0.35 m clear each side, made straight where it can be. Returns the points after p, ending with q."""
    if not room.get("clear"):
        return [list(q)]
    R = plan.Room(spec, next(r for r in spec["rooms"] if r.get("name") == room["name"] and r.get("storey") == room["storey"]))
    R.pieces = [{"rect": tuple(pc["rect"])} for pc in room["pieces"]]
    for lf in plan.door_leaves(spec):                 # the open leaves stand in the room too; keep 0.5 m from them
        if lf["room"] == room["name"] and lf["storey"] == room["storey"]:
            k = LEAF_KEEP - 0.35
            R.pieces.append({"rect": (lf["min"][0] - k, lf["min"][1] - k, lf["max"][0] + k, lf["max"][1] + k)})
    for pad in (0.35, plan.PATH / 2, 0.2):
        free, nx, ny = R._grid(R.pieces, pad)
        a, b = R._cell(p), R._cell(q)
        a = _nearest_free(free, nx, ny, a)
        b = _nearest_free(free, nx, ny, b)
        if a is None or b is None:
            continue
        path = _bfs(free, nx, ny, a, b)
        if path:
            x0, y0 = R.clear[0], R.clear[1]
            pts = [(x0 + (i + 0.5) * plan.STEP, y0 + (j + 0.5) * plan.STEP) for i, j in path]
            keep = _straighten(free, nx, ny, path)
            z = q[2]
            out = [[pts[k][0], pts[k][1], z] for k in keep[1:-1]]
            return out + [list(q)]
    return [list(q)]


def _nearest_free(free, nx, ny, c):
    i, j = c
    best = None
    for r in range(0, 30):
        for a in range(i - r, i + r + 1):
            for b in range(j - r, j + r + 1):
                if 0 <= a < nx and 0 <= b < ny and free[a][b]:
                    d = (a - i) ** 2 + (b - j) ** 2
                    if best is None or d < best[0]:
                        best = (d, (a, b))
        if best:
            return best[1]
    return None


def _bfs(free, nx, ny, a, b):
    prev = {a: None}
    todo = [a]
    k = 0
    while k < len(todo):
        c = todo[k]
        k += 1
        if c == b:
            break
        i, j = c
        for q in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1), (i + 1, j + 1), (i - 1, j - 1), (i + 1, j - 1), (i - 1, j + 1)):
            if 0 <= q[0] < nx and 0 <= q[1] < ny and free[q[0]][q[1]] and q not in prev:
                prev[q] = c
                todo.append(q)
    if b not in prev:
        return None
    path = [b]
    while prev[path[-1]] is not None:
        path.append(prev[path[-1]])
    return path[::-1]


def _clear_line(free, a, b):
    n = max(abs(b[0] - a[0]), abs(b[1] - a[1]), 1) * 2
    for k in range(n + 1):
        t = k / n
        i, j = int(round(a[0] + (b[0] - a[0]) * t)), int(round(a[1] + (b[1] - a[1]) * t))
        if not free[i][j]:
            return False
    return True


def _straighten(free, nx, ny, path):
    keep = [0]
    k = 0
    while k < len(path) - 1:
        nxt = k + 1
        for m in range(len(path) - 1, k, -1):
            if _clear_line(free, path[k], path[m]):
                nxt = m
                break
        keep.append(nxt)
        k = nxt
    return keep


def smooth_path(pts, step):
    """Points every step metres along the route, with the corners rounded (a Chaikin pass, three times), so the
    camera turns gently. The first and last points stay."""
    p = [list(x) for x in pts]
    for _ in range(3):
        if len(p) < 3:
            break
        q = [p[0]]
        for i in range(len(p) - 1):
            a, b = p[i], p[i + 1]
            if i > 0:
                q.append(_lerp(a, b, 0.25))
            if i < len(p) - 2:
                q.append(_lerp(a, b, 0.75))
        q.append(p[-1])
        p = q
    L = [0.0]
    for i in range(1, len(p)):
        L.append(L[-1] + _dist(p[i - 1], p[i]))
    total = L[-1]
    if total <= 0:
        return p, 0.0
    n = max(2, int(total / step) + 1)
    out, k = [], 0
    for m in range(n):
        s = total * m / (n - 1)
        while k < len(L) - 2 and L[k + 1] < s:
            k += 1
        seg = L[k + 1] - L[k]
        t = 0 if seg <= 0 else (s - L[k]) / seg
        out.append(_lerp(p[k], p[k + 1], t))
    return out, total


# ---------------------------------------------------------------- the walk's camera, frame by frame
WALK_TURN = (72.0, 160.0)    # most degrees a second the head turns, on the level and on a stair
WALK_PITCH = 12.0            # the view looks up or down at most this much (by lens shift: the camera never tilts)
WALK_AHEAD = (1.2, 2.2)      # metres ahead the head looks, on the level and on a stair


def walk_poses(spec, pts, fps, speed):
    """For each point of the smoothed walk: {"location", "yaw" (radians from +x), "pitch" (degrees, + up)}. The
    camera stays level (no roll and no tilt: looking up a stair is done by shifting the lens, so upright lines stay
    upright); the head turns smoothly towards a point a little ahead on the path."""
    stairs = [(st["origin"][0], st["origin"][1], st["origin"][0] + st["size"][0], st["origin"][1] + st["size"][1])
              for st in spec.get("stairs") or []]

    def on_stair(p):
        return any(x0 - 0.3 <= p[0] <= x1 + 0.3 and y0 - 0.3 <= p[1] <= y1 + 0.3 for x0, y0, x1, y1 in stairs)
    step = speed / fps
    ahead = max(1, int(WALK_AHEAD[0] / step))
    ahead_stair = max(1, int(WALK_AHEAD[1] / step))
    out = []
    yaw_prev, pitch_prev = None, 0.0
    for i, p in enumerate(pts):
        st_ = on_stair(p)
        q = pts[min(len(pts) - 1, i + (ahead_stair if st_ else ahead))]
        if math.hypot(q[0] - p[0], q[1] - p[1]) < 0.05 and yaw_prev is not None:
            yaw = yaw_prev
        else:
            yaw = math.atan2(q[1] - p[1], q[0] - p[0])
        turn = math.radians(WALK_TURN[1 if st_ else 0] / fps)
        if yaw_prev is not None:
            d = (yaw - yaw_prev + math.pi) % (2 * math.pi) - math.pi
            yaw = yaw_prev + max(-turn, min(turn, d))
        yaw_prev = yaw
        run = max(0.05, math.hypot(q[0] - p[0], q[1] - p[1]))
        pitch = max(-WALK_PITCH, min(WALK_PITCH, math.degrees(math.atan2(q[2] - p[2], run)) - 3.0))
        pitch_prev = pitch if i == 0 else pitch_prev + max(-1.0, min(1.0, pitch - pitch_prev))
        out.append({"location": list(p), "yaw": yaw, "pitch": pitch_prev})
    return out


def leaves_near(spec, rooms, pts, keep=LEAF_KEEP + 0.1):
    """Ids of the door leaves the walk passes closer than keep metres to (in plan, on the leaf's own storey)."""
    out = set()
    for lf in plan.door_leaves(spec, rooms):
        x0, y0, z0 = lf["min"]
        x1, y1, z1 = lf["max"]
        for p in pts:
            if not (z0 - 1.0 <= p[2] <= z1 + 1.0):
                continue
            dx = max(x0 - p[0], 0.0, p[0] - x1)
            dy = max(y0 - p[1], 0.0, p[1] - y1)
            if math.hypot(dx, dy) < keep:
                out.add(lf["id"])
                break
    return out
