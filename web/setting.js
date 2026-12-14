// The setting round a house in the live 3D view: paving, drive, compound wall, road, the ground beyond and a sky.
// Setting, for the picture only, not part of the design. The geometry is shared/setting.py's: when the server sends
// it with the model (model.setting) it is drawn as sent; otherwise settingSolids() below works out the same solids
// (tests/test_setting.py runs both and compares them). Setting objects are never picked: they are not in the
// editor's list of pickable meshes and their raycast is turned off.
import * as THREE from "three";

export const NOTE = "Setting, for the picture only, not part of the design.";
const C = {
  WALL_H: 1.5, WALL_T: 0.2, INSET: 0.03, LOW_H: 0.9, PIER: 0.35, PIER_H: 1.65, COPING_T: 0.05, BAR: 0.02, BAR_STEP: 0.125,
  FOOTPATH: 1.5, KERB_W: 0.15, KERB_H: 0.15, ROAD_W: 7.0, ROAD_RUN: 150.0, PAVE_T: 0.02, DRIVE_T: 0.03, PATH_W: 1.2, CLOSE: 0.6, MIN_RUN: 0.3, CAR_OPENING: 2.0, GATE_EXTRA: 0.5, WICKET_GAP: 1.0,
};
export const COLOURS = {
  paving: "#B5B1A7", drive: "#8F918E", road: "#4B4E53", kerb: "#C8C9C4", footpath: "#A6A49D", railing: "#2F3A40", field: "#7E8C66",
  tree: "#4C6A3A", trunk: "#5B5650",
};
// trees: (edge the place is measured from, metres along the road from it, road or rear line, metres from it, size)
const TREE_SPOTS = [["right", 4.5, "road", -0.75, 0.85], ["left", -6.5, "rear", -1.0, 0.9]];
const CROWN = [[0, 0, 0, 1.0], [0.55, 0.2, -0.3, 0.72], [-0.5, 0.3, -0.25, 0.7], [0.1, -0.55, -0.2, 0.74], [-0.05, 0.1, 0.5, 0.62]];
const TREE_H = 5.2, TREE_R = 1.7, TRUNK_R = 0.13;
const SIDES = ["front", "rear", "left", "right"];
const WALL_EXT = 0.23;
const SKY = [[0.0, "#DCE5EC"], [0.12, "#C3D6E6"], [0.45, "#97B8D8"], [1.0, "#7EA4CB"]];   // as engine/core.py SKY_CAMERA

// ---------------------------------------------------------------- geometry, as shared/setting.py
const r6 = x => Math.round((x + 0) * 1e6) / 1e6;
function signedArea(p) {
  let s = 0;
  for (let i = 0; i < p.length; i++) { const a = p[i], b = p[(i + 1) % p.length]; s += a[0] * b[1] - b[0] * a[1]; }
  return s / 2;
}
function offsetPolygon(p, d) {
  if (signedArea(p) < 0) p = [...p].reverse();
  const n = p.length, lines = [];
  for (let i = 0; i < n; i++) {
    const a = p[i], b = p[(i + 1) % n], L = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
    const ux = (b[0] - a[0]) / L, uy = (b[1] - a[1]) / L;
    lines.push([[a[0] + uy * d, a[1] - ux * d], [ux, uy]]);
  }
  const out = [];
  for (let i = 0; i < n; i++) {
    const [p1, d1] = lines[(i - 1 + n) % n], [p2, d2] = lines[i];
    const den = d1[0] * d2[1] - d1[1] * d2[0];
    if (Math.abs(den) < 1e-9) { out.push(p2); continue; }
    const t = ((p2[0] - p1[0]) * d2[1] - (p2[1] - p1[1]) * d2[0]) / den;
    out.push([p1[0] + d1[0] * t, p1[1] + d1[1] * t]);
  }
  return out.map(([x, y]) => [r6(x), r6(y)]);
}
function pointInPoly(x, y, p) {
  let inside = false;
  for (let i = 0; i < p.length; i++) {
    const [x1, y1] = p[i], [x2, y2] = p[(i + 1) % p.length];
    if ((y1 > y) !== (y2 > y)) { const xc = x1 + (y - y1) * (x2 - x1) / (y2 - y1); if (xc > x) inside = !inside; }
  }
  return inside;
}
const wallT = w => Number(w.thickness) || (w.type === "ext" ? WALL_EXT : 0.115);

class Frame {
  constructor(plot) {
    this.side = SIDES.includes(plot.road) ? plot.road : "front";
    [this.ox, this.oy] = (plot.origin || [0, 0]).map(Number);
    this.pw = Number(plot.width); this.pd = Number(plot.depth);
    [this.W, this.D] = ["left", "right"].includes(this.side) ? [this.pd, this.pw] : [this.pw, this.pd];
  }
  worldDir(du, dv) { const a = this.world(du, dv), b = this.world(0, 0); return [a[0] - b[0], a[1] - b[1]]; }
  world(u, v) {
    const { ox, oy, pw, pd } = this;
    return { front: [ox + u, oy + v], rear: [ox + pw - u, oy + pd - v], left: [ox + v, oy + pd - u], right: [ox + pw - v, oy + u] }[this.side];
  }
  local(x, y) {
    const { ox, oy, pw, pd } = this;
    return { front: [x - ox, y - oy], rear: [ox + pw - x, oy + pd - y], left: [oy + pd - y, x - ox], right: [y - oy, ox + pw - x] }[this.side];
  }
  box(u0, u1, v0, v1, z0, z1) {
    const p = this.world(u0, v0), q = this.world(u1, v1);
    return [[Math.min(p[0], q[0]), Math.min(p[1], q[1]), z0], [Math.max(p[0], q[0]), Math.max(p[1], q[1]), z1]];
  }
}

function groundOpenings(spec, F) {
  const storeys = spec.storeys || [];
  if (!storeys.length) return [];
  const low = storeys.reduce((a, b) => ((b.elevation || 0) < (a.elevation || 0) ? b : a)).name;
  const walls = new Map((spec.walls || []).filter(w => w.storey === low && w.type === "ext").map(w => [w.id, w]));
  const fp = spec.footprint || [], out = [];
  for (const o of spec.openings || []) {
    const kind = (o.fill || {}).type || "window";
    if (!["door", "arch"].includes(kind) || !walls.has(o.wall)) continue;
    const w = walls.get(o.wall), [ax, ay] = w.start, [bx, by] = w.end, L = Math.hypot(bx - ax, by - ay);
    if (L < 1e-9) continue;
    const ux = (bx - ax) / L, uy = (by - ay) / L;
    let nx = -uy, ny = ux;
    const m = o.offset + o.width / 2, cx = ax + ux * m, cy = ay + uy * m;
    if (pointInPoly(cx + nx * 0.3, cy + ny * 0.3, fp)) { nx = -nx; ny = -ny; }
    const [u, v] = F.local(cx, cy), [, dv] = F.local(cx + nx, cy + ny);
    out.push({ u, half: o.width / 2, width: o.width, face: v - wallT(w) / 2, faces_road: (dv - v) < -0.99, main: !!(o.fill || {}).main, kind });
  }
  return out;
}

// the ways in from the road, as shared/setting.py entries()
export function entries(spec, F, hu0, hu1, hv0) {
  const W = F.W, loU = 2 * C.PIER, hiU = W - 2 * C.PIER;
  const ops = groundOpenings(spec, F), road = ops.filter(o => o.faces_road);
  const cars = road.filter(o => o.width >= C.CAR_OPENING - 1e-9);
  let car = null;
  for (const o of cars) if (!car || o.width > car.width || (o.width === car.width && -o.u > -car.u)) car = o;
  let mains = road.filter(o => o.main && o !== car);
  if (!mains.length) mains = road.filter(o => o.kind === "door" && o !== car);
  const main = mains.length ? mains[0] : null;
  const span = (c, w) => { w = Math.min(w, hiU - loU); const g0 = Math.min(Math.max(c - w / 2, loU), hiU - w); return [g0, g0 + w]; };
  const out = [];
  if (car) {
    const [g0, g1] = span(car.u, car.width + C.GATE_EXTRA);
    const drive = { name: "drive", g0, g1, end: Math.max(car.face, 0) };
    out.push(drive);
    if (main) {
      const m0 = main.u - main.half, m1 = main.u + main.half, gap = Math.max(m0 - g1, g0 - m1, 0);
      const [p0, p1] = span(main.u, Math.max(main.width + 0.3, C.PATH_W));
      const apart = p1 + 2 * C.PIER + 0.3 <= g0 || g1 + 2 * C.PIER + 0.3 <= p0;
      if (gap > C.WICKET_GAP && apart) out.push({ name: "path", g0: p0, g1: p1, end: Math.max(main.face, 0) });
      else {
        const a = Math.min(g0, m0 - 0.2), b = Math.max(g1, m1 + 0.2);
        [drive.g0, drive.g1] = span((a + b) / 2, b - a);
        drive.end = Math.max(Math.min(car.face, main.face), 0);
      }
    }
  } else if (main) {
    const [g0, g1] = span(main.u, Math.max(main.width + C.GATE_EXTRA, C.PATH_W));
    out.push({ name: "drive", g0, g1, end: Math.max(main.face, 0) });
  } else {
    let c = (hu0 + hu1) / 2;
    for (const o of ops) if (o.main) c = Math.min(Math.max(o.u, hu0 + C.PATH_W / 2), hu1 - C.PATH_W / 2);
    const [g0, g1] = span(c, C.PATH_W);
    out.push({ name: "drive", g0, g1, end: hv0 });
  }
  return out;
}

// colours: { wall, coping } as the look gives them (model.look parts), else the defaults
// house: see below; worked out from the model's solids by houseOf(), or the footprint's outer box when not given
export function settingSolids(spec, colours = {}, house = null) {
  if (!spec || spec.kind !== "building" || !spec.plot) return [];
  let F;
  try { F = new Frame(spec.plot); } catch (e) { return []; }
  if (!(F.W > 2 * C.PIER) || !(F.D > 2 * C.PIER)) return [];
  const { W, D } = F;
  const ts = (spec.walls || []).filter(w => w && w.type === "ext" && w.thickness).map(wallT);
  const ofp = offsetPolygon(spec.footprint, (ts.length ? Math.max(...ts) : WALL_EXT) / 2);
  const xs = ofp.map(p => p[0]), ys = ofp.map(p => p[1]);
  const loc = [];
  for (const x of [Math.min(...xs), Math.max(...xs)]) for (const y of [Math.min(...ys), Math.max(...ys)]) loc.push(F.local(x, y));
  const hu0 = Math.min(...loc.map(p => p[0])), hu1 = Math.max(...loc.map(p => p[0])), hv0 = Math.min(...loc.map(p => p[1]));
  house = house || { xy: [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)], out: [] };
  const wallC = colours.wall || "#E6E9E4", capC = colours.coping || "#4F6D7A";
  const out = [];
  const S = (element, part, colour, u0, u1, v0, v1, z0, z1, kind = "context") => {
    const [lo, hi] = F.box(Math.min(u0, u1), Math.max(u0, u1), Math.min(v0, v1), Math.max(v0, v1), z0, z1);
    out.push({ kind, element: "setting:" + element, part, colour, shape: "box", min: lo.map(r6), max: hi.map(r6) });
  };
  // Each side gets a compound wall only where there is room: where the house's outer box (plinth, steps, canopy and
  // sunshades included) comes within CLOSE of the plot line, that side has no wall beside the house (shared/setting.py).
  // house: { xy: [min x, min y, max x, max y] of the body (walls, plinth, slabs, roof, floor bands), out: the same for
  // each steps and canopy solid }, as shared/setting.py house_box() works them out
  const lb = b => { const q = []; for (const x of [b[0], b[2]]) for (const y of [b[1], b[3]]) q.push(F.local(x, y));
    return [Math.min(...q.map(t => t[0])), Math.max(...q.map(t => t[0])), Math.min(...q.map(t => t[1])), Math.max(...q.map(t => t[1]))]; };
  const [bu0, bu1, bv0, bv1] = lb(house.xy), steps = (house.out || []).map(lb);
  const close = { left: bu0 < C.CLOSE, right: W - bu1 < C.CLOSE, road: bv0 < C.CLOSE, rear: D - bv1 < C.CLOSE };
  const i0 = C.INSET, i1 = C.INSET + C.WALL_T;
  S("paving", "paving", COLOURS.paving, close.left ? 0 : i1, close.right ? W : W - i1, close.road ? 0 : i1, close.rear ? D : D - i1, 0, C.PAVE_T);
  const ways = entries(spec, F, hu0, hu1, Math.max(hv0, 0));
  for (const e of ways) S(e.name, e.name, COLOURS.drive, e.g0, e.g1, e.name === "drive" ? -C.FOOTPATH : 0, e.end, 0, C.DRIVE_T);
  const g0 = ways[0].g0, g1 = ways[0].g1;
  let gates = close.road ? [] : ways.map(e => [e.g0, e.g1]).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const reach = C.PIER + 0.05;              // steps or a canopy this near a wall line would meet the wall or a pier
  for (const [su0, su1, sv0] of steps) {    // a gate in front of them opens wide enough to clear them
    if (sv0 < reach) for (const g of gates) if (su1 > g[0] - 2 * C.PIER - 0.3 && su0 < g[1] + 2 * C.PIER + 0.3) {
      g[0] = Math.max(Math.min(g[0], su0 - 0.05), C.PIER); g[1] = Math.min(Math.max(g[1], su1 + 0.05), W - C.PIER);
    }
  }
  const merged = [];
  for (const g of gates) {
    if (merged.length && g[0] < merged[merged.length - 1][1] + 2 * C.PIER + 0.3) merged[merged.length - 1][1] = Math.max(merged[merged.length - 1][1], g[1]);
    else merged.push(g);
  }
  gates = merged;
  const clear = (runs, spans) => {
    for (const [a, b] of spans) {
      const out = [];
      for (const [x, y] of runs) for (const [p, q] of [[x, Math.min(y, a - 0.05)], [Math.max(x, b + 0.05), y]]) if (q - p >= C.MIN_RUN) out.push([p, q]);
      runs = out;
    }
    return runs;
  };
  const wall = (name, u0, u1, v0, v1, h) => {
    S(name, "compound_wall", wallC, u0, u1, v0, v1, 0, h);
    if (u1 - u0 < v1 - v0) { u0 = Math.max(u0 - 0.02, 0); u1 = Math.min(u1 + 0.02, W); }   // 20 mm proud across the wall
    else { v0 = Math.max(v0 - 0.02, 0); v1 = Math.min(v1 + 0.02, D); }
    S(name + ":coping", "compound_coping", capC, u0, u1, v0, v1, h, h + C.COPING_T);
  };
  const pier = (name, u, v) => S(name, "compound_pier", capC, u - C.PIER / 2, u + C.PIER / 2, v - C.PIER / 2, v + C.PIER / 2, 0, C.PIER_H);
  const runs = (a, b, side) => close[side] ? [] : [[a, b]];
  const left = clear(runs(i1, D - i1, "left"), steps.filter(a => a[0] < reach).map(a => [a[2], a[3]]));
  const right = clear(runs(i1, D - i1, "right"), steps.filter(a => W - a[1] < reach).map(a => [a[2], a[3]]));
  const rear = clear(runs(i0, W - i0, "rear"), steps.filter(a => D - a[3] < reach).map(a => [a[0], a[1]]));
  const road = [];
  if (!close.road) {
    const edges = [C.PIER, ...gates.flatMap(([a, b]) => [a - C.PIER, b + C.PIER]), W - C.PIER];
    for (let k = 0; k < edges.length; k += 2) if (edges[k + 1] - edges[k] >= 0.05) road.push([edges[k], edges[k + 1]]);
  }
  left.forEach(([a, b], k) => wall("wall_left_" + k, i0, i1, a, b, C.WALL_H));
  right.forEach(([a, b], k) => wall("wall_right_" + k, W - i1, W - i0, a, b, C.WALL_H));
  rear.forEach(([a, b], k) => wall("wall_rear_" + k, a, b, D - i1, D - i0, C.WALL_H));
  const p = C.PIER / 2, near = (x, y) => Math.abs(x - y) < 1e-6;
  const corners = [["pier_0", p, p, left.some(([a]) => near(a, i1)) || road.some(([a]) => near(a, C.PIER))],
    ["pier_1", W - p, p, right.some(([a]) => near(a, i1)) || road.some(([, b]) => near(b, W - C.PIER))],
    ["pier_2", p, D - p, left.some(([, b]) => near(b, D - i1)) || rear.some(([a]) => near(a, i0))],
    ["pier_3", W - p, D - p, right.some(([, b]) => near(b, D - i1)) || rear.some(([, b]) => near(b, W - i0))]];
  for (const [name, u, v, on] of corners) if (on) pier(name, u, v);
  gates.forEach(([a, b], k) => { pier(`gate_pier_${k}_a`, a - C.PIER / 2, p); pier(`gate_pier_${k}_b`, b + C.PIER / 2, p); });
  const c = (i0 + i1) / 2;
  road.forEach(([u0, u1], k) => {
    const name = "wall_road_" + k;
    wall(name, u0, u1, i0, i1, C.LOW_H);
    const top = C.LOW_H + C.COPING_T;
    S(name + ":rail", "railing", COLOURS.railing, u0, u1, c - C.BAR, c + C.BAR, C.WALL_H - 0.05, C.WALL_H);
    const n = Math.max(1, Math.trunc((u1 - u0) / C.BAR_STEP));
    for (let i = 1; i < n; i++) {
      const u = u0 + (u1 - u0) * i / n;
      S(`${name}:bar_${i}`, "railing", COLOURS.railing, u - C.BAR / 2, u + C.BAR / 2, c - C.BAR / 2, c + C.BAR / 2, top, C.WALL_H - 0.05);
    }
  });
  const FP = C.FOOTPATH, KW = C.KERB_W, RR = C.ROAD_RUN;
  S("footpath_a", "footpath", COLOURS.footpath, -RR, g0, -FP, 0, 0, 0.1);
  S("footpath_b", "footpath", COLOURS.footpath, g1, W + RR, -FP, 0, 0, 0.1);
  S("kerb_a", "kerb", COLOURS.kerb, -RR, g0, -FP - KW, -FP, 0, C.KERB_H);
  S("kerb_b", "kerb", COLOURS.kerb, g1, W + RR, -FP - KW, -FP, 0, C.KERB_H);
  const r0 = -FP - KW - C.ROAD_W;
  S("road", "road", COLOURS.road, -RR, W + RR, r0, -FP - KW, 0, 0.01);
  S("kerb_far", "kerb", COLOURS.kerb, -RR, W + RR, r0 - KW, r0, 0, C.KERB_H);
  S("footpath_far", "footpath", COLOURS.footpath, -RR, W + RR, r0 - KW - FP, r0 - KW, 0, 0.1);
  TREE_SPOTS.forEach(([edge, du, line, dv, size], k) => {
    const [x, y] = F.world((edge === "right" ? W : 0) + du, (line === "rear" ? D : 0) + dv);
    const h = TREE_H * size, r = TREE_R * size, cz = h - r * 0.8;
    const crowns = CROWN.map(([ox, oy, oz, rr]) => { const [dx, dy] = F.worldDir(ox * r, oy * r); return [r6(x + dx), r6(y + dy), r6(cz + oz * r), r6(rr * r)]; });
    out.push({ kind: "context", element: "setting:tree_" + k, part: "tree", colour: COLOURS.tree, shape: "tree", base: [r6(x), r6(y), 0],
      trunk: [r6(TRUNK_R * size), r6(cz)], crowns, min: [r6(x - r * 1.6), r6(y - r * 1.6), 0], max: [r6(x + r * 1.6), r6(y + r * 1.6), r6(h + r * 0.2)] });
  });
  return out;
}

// ---------------------------------------------------------------- drawing
function lookColours(model) {
  const parts = ((model || {}).look || {}).parts || [];
  const get = n => (parts.find(p => p.name === n) || {}).colour;
  return { wall: get("wall"), coping: get("coping") };
}

const OUT_IN_FRONT = ["steps", "canopy"], NOT_BODY = ["context", "sill", "sunshade", ...OUT_IN_FRONT];
export function houseOf(model) {
  const b = [Infinity, Infinity, -Infinity, -Infinity], out = [];
  for (const s of (model && model.solids) || []) {
    if (OUT_IN_FRONT.includes(s.kind) && s.shape === "box") out.push([s.min[0], s.min[1], s.max[0], s.max[1]]);
    if (NOT_BODY.includes(s.kind)) continue;
    const pts = s.shape === "box" ? [s.min, s.max] : [...s.base, ...s.base.map(q => q.map((v, k) => v + s.extrude[k]))];
    for (const q of pts) { b[0] = Math.min(b[0], q[0]); b[1] = Math.min(b[1], q[1]); b[2] = Math.max(b[2], q[0]); b[3] = Math.max(b[3], q[1]); }
  }
  return isFinite(b[0]) ? { xy: b, out } : null;
}

function skyDome(radius) {
  const g = new THREE.SphereGeometry(radius, 32, 16);
  const stops = SKY.map(([p, c]) => [p, new THREE.Color(c)]);
  const pos = g.attributes.position, col = [];
  for (let i = 0; i < pos.count; i++) {
    const h = Math.max(0, pos.getY(i) / radius);
    let k = 1;
    while (k < stops.length - 1 && h > stops[k][0]) k++;
    const [p0, c0] = stops[k - 1], [p1, c1] = stops[k];
    const c = c0.clone().lerp(c1, Math.min(1, Math.max(0, (h - p0) / (p1 - p0))));
    col.push(c.r, c.g, c.b);
  }
  g.setAttribute("color", new THREE.Float32BufferAttribute(col, 3));
  const m = new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.BackSide, depthWrite: false, fog: false });
  const dome = new THREE.Mesh(g, m);
  dome.renderOrder = -1;
  dome.raycast = () => {};
  return dome;
}

function treeMesh(s) {
  const g = new THREE.Group(), [x, y] = s.base, [tr, th] = s.trunk;
  const trunk = new THREE.Mesh(new THREE.CylinderGeometry(tr * 0.7, tr * 1.3, th, 8), new THREE.MeshStandardMaterial({ color: COLOURS.trunk, roughness: 1 }));
  trunk.rotation.x = Math.PI / 2;                 // the cylinder stands along y; the group is in spec coordinates, z up
  trunk.position.set(x, y, th / 2);
  g.add(trunk);
  const leaf = new THREE.MeshStandardMaterial({ color: new THREE.Color(s.colour), roughness: 0.9 });
  for (const [cx, cy, cz, r] of s.crowns) {
    const b = new THREE.Mesh(new THREE.IcosahedronGeometry(r, 3), leaf);
    b.position.set(cx, cy, cz);
    g.add(b);
  }
  g.traverse(o => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; o.raycast = () => {}; } });
  return g;
}

// One call from the editor after each build: ctx = { el, scene, sun, ground, frame, spec, model }.
// Returns nothing; keeps its own objects on ctx.scene under the name "setting".
export function updateSetting(ctx) {
  const { scene, sun, ground, frame, spec, model } = ctx;
  const old = scene.getObjectByName("setting");
  if (old) { old.traverse(o => { if (o.geometry) o.geometry.dispose(); if (o.material) o.material.dispose(); }); scene.remove(old); }
  if (!frame) return;
  const group = new THREE.Group();
  group.name = "setting";
  scene.add(group);
  const { c, r } = frame;
  // sky, haze and the ground beyond, whether or not there is a plot
  const hz = new THREE.Color(SKY[0][1]);
  const dome = skyDome(r * 50);
  dome.position.set(c.x, 0, c.z);
  group.add(dome);
  scene.fog = new THREE.Fog(hz, r * 9, r * 45);
  if (ground) {
    ground.scale.setScalar(7);
    ground.material.color.set(COLOURS.field);
  }
  for (const L of scene.children) if (L.isHemisphereLight) { L.intensity = 1.9; L.color.set(0xe4eef6); }
  if (sun) sun.intensity = 2.0;
  const solids = (model && Array.isArray(model.setting)) ? model.setting : settingSolids(spec, lookColours(model), houseOf(model));
  if (!solids.length) return;
  // the solids are in spec coordinates, Z up, as the editor's root group
  const root = new THREE.Group();
  root.rotation.x = -Math.PI / 2;
  group.add(root);
  const byColour = new Map();
  let lo = [Infinity, Infinity], hi = [-Infinity, -Infinity];
  for (const s of solids) {
    if (s.shape === "tree") { root.add(treeMesh(s)); continue; }
    const [x0, y0, z0] = s.min, [x1, y1, z1] = s.max;
    const g = new THREE.BoxGeometry(Math.max(x1 - x0, 1e-4), Math.max(y1 - y0, 1e-4), Math.max(z1 - z0, 1e-4));
    g.translate((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2);
    if (!byColour.has(s.colour)) byColour.set(s.colour, new THREE.MeshStandardMaterial({ color: new THREE.Color(s.colour), roughness: s.part === "railing" ? 0.5 : 0.95, metalness: 0 }));
    const m = new THREE.Mesh(g, byColour.get(s.colour));
    m.castShadow = z1 - z0 > 0.2;
    m.receiveShadow = true;
    m.raycast = () => {};
    m.userData = { kind: s.kind, element: s.element, setting: true };
    root.add(m);
    if (s.part !== "road" && s.part !== "kerb" && s.part !== "footpath") {
      lo = [Math.min(lo[0], x0), Math.min(lo[1], y0)]; hi = [Math.max(hi[0], x1), Math.max(hi[1], y1)];
    }
  }
  // the sun's shadow covers the whole plot
  if (sun && isFinite(lo[0])) {
    const half = Math.max(r * 1.4, Math.hypot(hi[0] - lo[0], hi[1] - lo[1]) / 2 + 1);
    const sc = sun.shadow.camera;
    sc.left = sc.bottom = -half; sc.right = sc.top = half; sc.far = Math.max(sc.far, half * 6);
    sc.updateProjectionMatrix();
  }
  if (ctx.el && !ctx.el.querySelector(".settingnote")) {
    const n = document.createElement("div");
    n.className = "settingnote";
    n.textContent = NOTE;
    n.style.cssText = "position:absolute;left:8px;top:6px;font-size:11px;opacity:.75;pointer-events:none;color:#14213D";
    ctx.el.append(n);
  }
}
