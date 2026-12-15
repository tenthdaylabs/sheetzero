// Live 3D view of a building, drawn from the server's solids (shared/solids.py). No Blender build needed.
// Click or tap to pick a part. A picked wall can be dragged square to itself, a picked door or window
// along its wall. The drag only moves a light preview; the caller sends one edit operation on release
// and gives the view the new model when the server answers.
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { updateSetting } from "./setting.js";
import { furnitureGroup, disposeGroup, wayWords } from "./inside.js";
// Placed objects from the catalogue, for the picture only, not part of the design. The web draws them from their
// local-frame solids under one pivot per object, so move and rotate are smooth.

// Brand colours for the selection. The model's own colours come with each solid (shared/solids.py works them out
// from the spec), so this file knows no colour rules. No red and no yellow.
const INK = 0x14213D, MINT = 0x3DDC97;
const FALLBACK = "#E6E9E4";
const PICKABLE = new Set(["wall", "door", "window", "slab", "stair", "parapet", "coping", "plinth", "roof", "sill", "sunshade", "canopy", "steps", "band"]);
const OPENING_PARTS = new Set(["door", "window", "sill", "sunshade", "canopy", "steps"]);

// ---------------------------------------------------------------- spec helpers, shared with the panel
export function openingIds(spec) {
  const out = [], count = {};
  for (const o of spec.openings || []) {
    count[o.wall] = (count[o.wall] || 0) + 1;
    out.push(typeof o.id === "string" && o.id ? o.id : `${o.wall}.o${count[o.wall]}`);
  }
  return out;
}
const len2 = (a, b) => Math.hypot(b[0] - a[0], b[1] - a[1]);
function signedArea(p) {
  let s = 0;
  for (let i = 0; i < p.length; i++) { const a = p[i], b = p[(i + 1) % p.length]; s += a[0] * b[1] - b[0] * a[1]; }
  return s / 2;
}
function onSeg(p, a, b, tol = 1e-3) {
  const L = len2(a, b);
  if (L < 1e-9) return len2(p, a) <= tol;
  const ux = (b[0] - a[0]) / L, uy = (b[1] - a[1]) / L, dx = p[0] - a[0], dy = p[1] - a[1];
  const t = dx * ux + dy * uy, d = Math.abs(dx * uy - dy * ux);
  return d <= tol && t >= -tol && t <= L + tol;
}
// The direction a positive move_wall distance goes, as shared/edits.py works it out, and the words for it.
export function wallMove(spec, w) {
  const L = len2(w.start, w.end), u = [(w.end[0] - w.start[0]) / L, (w.end[1] - w.start[1]) / L];
  if (w.type === "ext") {
    const fp = spec.footprint || [];
    for (let i = 0; i < fp.length; i++) {
      const p0 = fp[i], p1 = fp[(i + 1) % fp.length];
      if (onSeg(w.start, p0, p1) && onSeg(w.end, p0, p1)) {
        const ud = [(p1[0] - p0[0]) / len2(p0, p1), (p1[1] - p0[1]) / len2(p0, p1)];
        const n = signedArea(fp) > 0 ? [ud[1], -ud[0]] : [-ud[1], ud[0]];
        return { n, u, plus: "outward", minus: "inward" };
      }
    }
    return { n: null, u, plus: "outward", minus: "inward" };
  }
  let n = [-u[1], u[0]];
  const alongX = Math.abs(n[0]) > Math.abs(n[1]) + 1e-9;
  if ((alongX ? n[0] : n[1]) < 0) n = [-n[0], -n[1]];
  // plain words, as seen standing at the front of the building
  return alongX ? { n, u, plus: "to the right", minus: "to the left" } : { n, u, plus: "towards the back", minus: "towards the front" };
}

// ---------------------------------------------------------------- geometry
// Edges of the union of a part's boxes (the cells a wall or a slab is cut into), as line segment end points. Only the
// outline of the union is kept: a box edge that lies inside a flat face of the union (a seam between two cells) is left
// out, so a wall shows its outline and its openings, not its cells. Every box face is cut on a grid of all the box
// sides in its plane; a grid cell is on the surface when boxes face it from one side only; an edge is kept where a
// surface cell meets a cell that is not on the surface of the same side.
export function unionEdges(boxes) {
  const r = v => Math.round(v * 1e6) / 1e6;
  const planes = new Map();
  for (const b of boxes) {
    for (let k = 0; k < 3; k++) {
      const [a, c] = [0, 1, 2].filter(i => i !== k);
      for (const [side, v] of [[-1, b.min[k]], [1, b.max[k]]]) {
        const key = k + "|" + r(v);
        if (!planes.has(key)) planes.set(key, { k, a, c, v, rects: [] });
        planes.get(key).rects.push({ side, a0: b.min[a], a1: b.max[a], c0: b.min[c], c1: b.max[c] });
      }
    }
  }
  const out = [];
  const pt = (P, x, y) => { const p = [0, 0, 0]; p[P.k] = P.v; p[P.a] = x; p[P.c] = y; return p; };
  for (const P of planes.values()) {
    const as = [...new Set(P.rects.flatMap(q => [r(q.a0), r(q.a1)]))].sort((x, y) => x - y);
    const cs = [...new Set(P.rects.flatMap(q => [r(q.c0), r(q.c1)]))].sort((x, y) => x - y);
    // state of each grid cell: +1 a box faces out on the high side only, -1 on the low side only, 0 none or both
    const st = [];
    for (let i = 0; i < as.length - 1; i++) {
      st.push([]);
      for (let j = 0; j < cs.length - 1; j++) {
        const ma = (as[i] + as[i + 1]) / 2, mc = (cs[j] + cs[j + 1]) / 2;
        let hi = false, lo = false;
        for (const q of P.rects) if (q.a0 < ma && ma < q.a1 && q.c0 < mc && mc < q.c1) { if (q.side > 0) hi = true; else lo = true; }
        st[i].push(hi === lo ? 0 : (hi ? 1 : -1));
      }
    }
    const at = (i, j) => (i < 0 || j < 0 || i >= st.length || j >= st[0].length) ? 0 : st[i][j];
    for (let i = 0; i < st.length; i++) for (let j = 0; j < st[i].length; j++) {
      const s0 = st[i][j];
      if (!s0) continue;
      if (at(i - 1, j) !== s0) out.push(pt(P, as[i], cs[j]), pt(P, as[i], cs[j + 1]));
      if (at(i + 1, j) !== s0) out.push(pt(P, as[i + 1], cs[j]), pt(P, as[i + 1], cs[j + 1]));
      if (at(i, j - 1) !== s0) out.push(pt(P, as[i], cs[j]), pt(P, as[i + 1], cs[j]));
      if (at(i, j + 1) !== s0) out.push(pt(P, as[i], cs[j + 1]), pt(P, as[i + 1], cs[j + 1]));
    }
  }
  return new Float32Array(out.flat());
}
function boxGeom(s) {
  const [x0, y0, z0] = s.min, [x1, y1, z1] = s.max;
  const g = new THREE.BoxGeometry(Math.max(x1 - x0, 1e-4), Math.max(y1 - y0, 1e-4), Math.max(z1 - z0, 1e-4));
  g.translate((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2);
  return g;
}
function prismGeom(s) {
  const base = s.base.map(p => new THREE.Vector3(...p)), e = new THREE.Vector3(...s.extrude), n = base.length;
  // Newell normal, then drop the largest axis to triangulate the flat base in 2D
  const nn = new THREE.Vector3();
  for (let i = 0; i < n; i++) {
    const a = base[i], b = base[(i + 1) % n];
    nn.x += (a.y - b.y) * (a.z + b.z); nn.y += (a.z - b.z) * (a.x + b.x); nn.z += (a.x - b.x) * (a.y + b.y);
  }
  const ax = Math.abs(nn.x) >= Math.abs(nn.y) && Math.abs(nn.x) >= Math.abs(nn.z) ? "x" : Math.abs(nn.y) >= Math.abs(nn.z) ? "y" : "z";
  const flat = base.map(p => ax === "x" ? new THREE.Vector2(p.y, p.z) : ax === "y" ? new THREE.Vector2(p.z, p.x) : new THREE.Vector2(p.x, p.y));
  const tris = THREE.ShapeUtils.triangulateShape(flat, []);
  const top = base.map(p => p.clone().add(e));
  const pos = [];
  const push = (...ps) => { for (const p of ps) pos.push(p.x, p.y, p.z); };
  for (const [a, b, c] of tris) { push(base[a], base[b], base[c]); push(top[a], top[c], top[b]); }
  for (let i = 0; i < n; i++) {
    const j = (i + 1) % n;
    push(base[i], base[j], top[j]); push(base[i], top[j], top[i]);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.computeVertexNormals();
  return g;
}

// ---------------------------------------------------------------- the view
// Door marks on screen, each centred on its door. Marks that would cover each other are moved apart by the least
// amount, each pair sharing the move along the shorter way out, so every mark stays as near its own door as it can.
export function spreadMarks(items, gap = 4) {
  for (let it = 0; it < 40; it++) {
    let moved = false;
    for (let a = 0; a < items.length; a++) for (let b = a + 1; b < items.length; b++) {
      const p = items[a], q = items[b];
      const ox = (p.w + q.w) / 2 + gap - Math.abs(p.x - q.x), oy = (p.h + q.h) / 2 + gap - Math.abs(p.y - q.y);
      if (ox <= 0 || oy <= 0) continue;
      moved = true;
      if (ox < oy) { const s = p.x < q.x || (p.x === q.x && a < b) ? -1 : 1; p.x += s * ox / 2; q.x -= s * ox / 2; }
      else { const s = p.y < q.y || (p.y === q.y && a < b) ? -1 : 1; p.y += s * oy / 2; q.y -= s * oy / 2; }
    }
    if (!moved) break;
  }
  return items;
}
export function placeAll(layer, el, cam, pointOf) {
  const wd = el.clientWidth, ht = el.clientHeight, v = new THREE.Vector3(), items = [];
  for (const b of layer.children) {
    v.copy(pointOf(b)).project(cam);
    const on = v.z < 1 && Math.abs(v.x) < 1.05 && Math.abs(v.y) < 1.05;
    b.hidden = !on;
    if (on) items.push({ b, x: (v.x + 1) / 2 * wd, y: (1 - v.y) / 2 * ht, w: b.offsetWidth || 120, h: b.offsetHeight || 30 });
  }
  // a mark near the edge stays whole on screen
  const clamp = () => { for (const it of items) { it.x = Math.min(Math.max(it.x, it.w / 2 + 2), wd - it.w / 2 - 2); it.y = Math.min(Math.max(it.y, it.h / 2 + 2), ht - it.h / 2 - 2); } };
  clamp(); spreadMarks(items); clamp();
  for (const it of items) it.b.style.transform = `translate(${it.x.toFixed(1)}px, ${it.y.toFixed(1)}px) translate(-50%, -50%)`;
}

export function openEditor(el, opt = {}) {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: !!opt.keepBuffer });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  el.prepend(renderer.domElement);
  const canvas = renderer.domElement;
  const scene = new THREE.Scene();
  const cam = new THREE.PerspectiveCamera(40, 1, 0.1, 20000);
  const ctl = new OrbitControls(cam, canvas);
  ctl.enableDamping = true;
  ctl.maxPolarAngle = Math.PI / 2 - 0.02;
  scene.add(new THREE.HemisphereLight(0xdfeaf2, 0x86998c, 1.6));
  const sun = new THREE.DirectionalLight(0xffffff, 2.3);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  scene.add(sun, sun.target);
  // The spec's coordinates are metres with Z up. This group turns them so Y is up: (x, y, z) -> (x, z, -y).
  const root = new THREE.Group();
  root.rotation.x = -Math.PI / 2;
  scene.add(root);
  let ground = null;

  const label = document.createElement("div");
  label.className = "draglabel";
  label.hidden = true;
  el.append(label);

  // One material per colour, glass or not, box or prism, picked or not. A picked part is tinted towards mint and also gets
  // an ink outline and ink edges, so it shows on any colour, mint included.
  const mats = {};
  const matFor = (s, sel) => {
    const colour = /^#[0-9A-Fa-f]{6}$/.test(s.colour || "") ? s.colour : FALLBACK;
    const glass = s.part === "glass", box = s.shape === "box";
    const back = s.kind === "slab" || s.kind === "context" || s.kind === "plinth";
    const key = [colour, glass, box, back, sel].join("|");
    if (!mats[key]) {
      const base = new THREE.Color(colour), mint = new THREE.Color(MINT);
      // the pick tints towards mint; a part that is already near mint is tinted towards ink instead, so the tint always shows
      const near = Math.hypot(base.r - mint.r, base.g - mint.g, base.b - mint.b) < 0.3;
      const c = sel ? base.clone().lerp(near ? new THREE.Color(INK) : mint, near ? 0.45 : 0.6) : base;
      // boxes are closed and face outward, so only their front faces are drawn: a frame face that lies in the plane of a
      // wall's reveal then cannot flicker through it
      mats[key] = new THREE.MeshStandardMaterial({ color: c, roughness: glass ? 0.35 : 0.9, metalness: 0,
        side: box ? THREE.FrontSide : THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: back ? 1 : 0, polygonOffsetUnits: 1 });
    }
    return mats[key];
  };
  // A wall box that holds the corner at the wall's start shows that corner's end on the face of the wall before it, so that
  // face of the box takes the other wall's colour (solids.py gives it as start_face). Box faces: +x, -x, +y, -y, +z, -z.
  const materialOf = (s, sel) => {
    const base = matFor(s, sel), f = s.start_face;
    if (!f || s.shape !== "box") return base;
    const n = f.normal, k = Math.abs(n[0]) > Math.abs(n[1]) ? (n[0] > 0 ? 0 : 1) : (n[1] > 0 ? 2 : 3);
    const arr = [base, base, base, base, base, base];
    arr[k] = matFor({ ...s, colour: f.colour }, sel);
    return arr;
  };
  const edgeMat = new THREE.LineBasicMaterial({ color: 0x8C99A8, transparent: true, opacity: 0.55 });
  const selEdgeMat = new THREE.LineBasicMaterial({ color: INK });
  const outlineMat = new THREE.MeshBasicMaterial({ color: INK, side: THREE.BackSide });
  const outlineFrontMat = new THREE.MeshBasicMaterial({ color: INK });

  let model = null, spec = null, meshes = [], byElement = new Map(), sel = null, cutZ = Infinity, frame = null;
  let selDecor = [];
  // furniture and floor finishes (web/inside.js), for the picture only
  let furn = null, furnOn = opt.furniture !== false;
  // placed catalogue objects: one pivot group per object, in spec coordinates under root
  let placedG = null, placedPivots = [], placedSel = null, placedHandles = null;

  function clear() {
    for (const m of meshes) { m.geometry.dispose(); if (m.userData.edges) m.userData.edges.geometry.dispose(); }
    for (const d of selDecor) d.geometry.dispose();
    disposeGroup(furn); furn = null;
    disposePlaced();
    disposePlacedHandles();
    root.clear();
    meshes = []; byElement = new Map(); selDecor = [];
  }
  function build() {
    clear();
    const joined = new Map();     // walls and slabs: one set of edges per element, the outline of all its boxes
    for (const s of model.solids) {
      const g = s.shape === "box" ? boxGeom(s) : prismGeom(s);
      const m = new THREE.Mesh(g, materialOf(s, false));
      const zs = s.shape === "box" ? [s.min[2], s.max[2]] : [...s.base.map(p => p[2]), ...s.base.map(p => p[2] + s.extrude[2])];
      // a floor band belongs to the floor above it: it is hidden with that floor's slab
      const minZ = s.kind === "band" ? (Math.min(...zs) + Math.max(...zs)) / 2 : Math.min(...zs);
      m.userData = { kind: s.kind, element: s.element, storey: s.storey, solid: s, minZ };
      m.castShadow = s.kind !== "context";
      m.receiveShadow = true;
      if ((s.kind === "wall" || s.kind === "slab") && s.shape === "box") {
        const key = s.kind + "|" + s.element;
        if (!joined.has(key)) joined.set(key, []);
        joined.get(key).push(m);
      } else if (s.kind !== "context") {
        const e = new THREE.LineSegments(new THREE.EdgesGeometry(g, 25), edgeMat);
        e.raycast = () => {};
        m.add(e);
        m.userData.edges = e;
      }
      root.add(m);
      meshes.push(m);
      if (!byElement.has(s.element)) byElement.set(s.element, []);
      byElement.get(s.element).push(m);
    }
    furn = furnitureGroup(model);
    root.add(furn);
    buildPlaced();
    for (const ms of joined.values()) {
      // the edges hang on the lowest box, so they move with a dragged wall and hide with its storey
      const host = ms.reduce((a, b) => (b.userData.minZ < a.userData.minZ ? b : a));
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.BufferAttribute(unionEdges(ms.map(m => m.userData.solid)), 3));
      const e = new THREE.LineSegments(g, edgeMat);
      e.raycast = () => {};
      host.add(e);
      host.userData.edges = e;
    }
    applyCut();
    paintSelection();
  }
  function fitFrame() {
    const b = opt.bounds || model.bounds;
    const c = new THREE.Vector3((b[0][0] + b[1][0]) / 2, (b[0][2] + b[1][2]) / 2, -(b[0][1] + b[1][1]) / 2);
    const size = new THREE.Vector3(b[1][0] - b[0][0], b[1][2] - b[0][2], b[1][1] - b[0][1]);
    const r = size.length() / 2;
    frame = { c, r, minY: b[0][2] };
    if (ground) { ground.geometry.dispose(); scene.remove(ground); }
    ground = new THREE.Mesh(new THREE.CircleGeometry(r * 6, 64), new THREE.MeshStandardMaterial({ color: 0x9db59a, roughness: 1 }));
    ground.rotation.x = -Math.PI / 2;
    ground.position.set(c.x, b[0][2] - 0.02, c.z);
    ground.receiveShadow = true;
    ground.raycast = () => {};
    scene.add(ground);
    sun.position.set(c.x - r * 0.8, c.y + r * 1.6, c.z + r * 1.4);
    sun.target.position.copy(c);
    const sc = sun.shadow.camera;
    sc.left = sc.bottom = -r * 1.4; sc.right = sc.top = r * 1.4; sc.near = 0.1; sc.far = r * 6; sc.updateProjectionMatrix();
    sun.shadow.bias = -0.0004; sun.shadow.normalBias = 0.04;
  }
  function reset() {
    if (!frame) return;
    const { c, r } = frame;
    const k = (el.clientWidth < el.clientHeight ? 1.45 : 1.12) * (opt.zoom || 1);
    cam.position.set(c.x - r * 1.3 * k, c.y + r * 1.0 * k, c.z + r * 1.9 * k);
    ctl.target.copy(c);
    cam.near = r / 200; cam.far = r * 60; cam.updateProjectionMatrix();
    ctl.update();
  }

  // The road side, seen from a little above eye level, the whole building in frame. side is the spec's plot.road:
  // front is the y = 0 side; three.js z is -y, so front looks from +z.
  function viewFrom(side = "front") {
    if (!frame) return;
    const { c, r, minY } = frame;
    const dir = { front: [0, 1], rear: [0, -1], left: [-1, 0], right: [1, 0] }[side] || [0, 1];
    const perp = [dir[1], -dir[0]];
    const aspect = Math.max(el.clientWidth, 1) / Math.max(el.clientHeight, 1);
    const half = THREE.MathUtils.degToRad(cam.fov / 2), halfH = Math.atan(Math.tan(half) * aspect);
    const dist = r / Math.sin(Math.min(half, halfH)) * 0.92;
    const eye = minY + 1.7 + r * 0.32;
    cam.position.set(c.x + dir[0] * dist + perp[0] * dist * 0.38, eye, c.z + dir[1] * dist + perp[1] * dist * 0.38);
    ctl.target.set(c.x, c.y * 0.9 + minY * 0.1, c.z);
    cam.near = r / 200; cam.far = r * 60; cam.updateProjectionMatrix();
    ctl.update();
  }

  // ------------------------------------------------ storeys above a cut are hidden, with the roof
  function applyCut() {
    for (const m of meshes) m.visible = m.userData.kind === "context" || m.userData.minZ < cutZ - 1e-4;
    if (furn) for (const m of furn.children) m.visible = (furnOn || m.userData.always) && m.userData.minZ < cutZ - 1e-4;
    // placed objects show whenever the furniture shows (they are the person's own choices), and hide above a cut
    if (placedPivots.length) for (const p of placedPivots) p.visible = furnOn && p.userData.minZ < cutZ - 1e-4;
    if (placedSel != null) { const pv = pivotFor(placedSel); if (pv && !pv.visible) { placedSel = null; if (opt.onPlacePick) opt.onPlacePick(null); } }
    if (placedHandles) { const pv = pivotFor(placedSel); placedHandles.visible = !!(pv && pv.visible); }
    if (sel && !(byElement.get(sel.element) || []).some(m => m.visible)) select(null, true);
  }
  const cutOf = storeyName => {
    const st = spec && (spec.storeys || []).find(s => s.name === storeyName);
    return st ? st.elevation + st.height - (st.slab_thickness ?? 0.15) : Infinity;
  };
  function setCutZ(z) { cutZ = z; applyCut(); paintSelection(); }
  function setCut(storeyName) {
    // inside a room every storey is shown; the cut comes back when the person steps outside
    if (mode === "inside" || inside) { cutBefore = cutOf(storeyName); return; }
    setCutZ(cutOf(storeyName));
  }

  // ------------------------------------------------ selection
  function paintSelection() {
    for (const d of selDecor) { d.geometry.dispose(); d.removeFromParent(); }
    selDecor = [];
    for (const m of meshes) {
      const on = sel && m.userData.element === sel.element;
      m.material = materialOf(m.userData.solid, on);
      if (m.userData.edges) m.userData.edges.material = on ? selEdgeMat : edgeMat;
      if (on && m.visible && m.userData.solid.shape === "box") {
        // a heavier edge: an ink shell a little larger than the part, seen from inside
        const s = m.userData.solid, pad = 0.025;
        const sh = new THREE.Mesh(boxGeom({ min: s.min.map(v => v - pad), max: s.max.map(v => v + pad) }), outlineMat);
        sh.raycast = () => {};
        m.add(sh);
        selDecor.push(sh);
      }
    }
    // a door or window sits inside its wall, so a shell would be hidden: draw an ink frame round it on both wall faces
    const host = sel && sel.type === "opening" && (byElement.get(sel.element) || [])[0];
    if (host && host.visible) for (const g of openingFrame(sel.element)) {
      const bar = new THREE.Mesh(g, outlineFrontMat);
      bar.raycast = () => {};
      host.add(bar);
      selDecor.push(bar);
    }
  }
  function openingFrame(oid) {
    const i = openingIds(spec).indexOf(oid), o = i >= 0 ? spec.openings[i] : null;
    const w = o && (spec.walls || []).find(x => x.id === o.wall), st = w && (spec.storeys || []).find(x => x.name === w.storey);
    if (!st) return [];
    const L = len2(w.start, w.end), u = [(w.end[0] - w.start[0]) / L, (w.end[1] - w.start[1]) / L], n = [-u[1], u[0]];
    const t = w.thickness || (w.type === "ext" ? 0.23 : 0.115), bw = 0.07, z0 = st.elevation;
    const s0 = ((o.fill || {}).type === "door") ? 0 : (o.sill || 0), s1 = s0 + o.height, a0 = o.offset, a1 = o.offset + o.width;
    const ang = Math.atan2(u[1], u[0]), out = [];
    const bar = (ua, ub, va, vb, side) => {
      const g = new THREE.BoxGeometry(ub - ua, 0.012, vb - va);
      g.rotateZ(ang);
      const along = (ua + ub) / 2, across = side * (t / 2 + 0.008);
      g.translate(w.start[0] + u[0] * along + n[0] * across, w.start[1] + u[1] * along + n[1] * across, z0 + (va + vb) / 2);
      return g;
    };
    for (const side of [1, -1]) {
      out.push(bar(a0 - bw, a1 + bw, s1, s1 + bw, side), bar(a0 - bw, a0, s0, s1, side), bar(a1, a1 + bw, s0, s1, side));
      if (s0 > 0) out.push(bar(a0 - bw, a1 + bw, s0 - bw, s0, side));
    }
    return out;
  }
  function select(s, quiet) {
    sel = s && s.element ? s : null;
    paintSelection();
    if (!quiet && opt.onPick) opt.onPick(sel);
  }

  // ------------------------------------------------ placed catalogue objects (for the picture only)
  let placedMatList = [];
  const placedMat = (colour, sel) => {
    const hex = /^#[0-9A-Fa-f]{6}$/.test(colour || "") ? colour : "#BFBAB0";
    const base = new THREE.Color(hex);
    const c = sel ? base.clone().lerp(new THREE.Color(MINT), 0.4) : base;
    const m = new THREE.MeshStandardMaterial({ color: c, roughness: 0.82, metalness: 0 });
    placedMatList.push(m);
    return m;
  };
  function placedMeshGeom(s) {
    try { return s.shape === "prism" && s.base && s.extrude ? prismGeom(s) : boxGeom(s); }
    catch (e) { return boxGeom(s); }
  }
  function disposePlaced() {
    if (placedG) {
      placedG.traverse(o => { if (o.geometry) o.geometry.dispose(); });
      placedG.removeFromParent();
    }
    for (const m of placedMatList) m.dispose();
    placedMatList = [];
    placedG = null;
    placedPivots = [];
  }
  function buildPlaced() {
    disposePlaced();
    placedG = new THREE.Group();
    placedG.name = "placed";
    const items = (opt.placedItems ? opt.placedItems() : []) || [];
    for (const it of items) {
      if (!it || !Array.isArray(it.solids) || !it.solids.length) continue;
      const pivot = new THREE.Group();
      pivot.position.set(it.pos[0], it.pos[1], it.floorZ || 0);
      pivot.rotation.z = (Number(it.yaw) || 0) * Math.PI / 180;
      pivot.userData = { placedIndex: it.index, id: it.id, storey: it.storey, floorZ: it.floorZ || 0, half: it.half || [0.3, 0.3], minZ: it.floorZ || 0 };
      let top = it.floorZ || 0;
      const sel = placedSel === it.index;
      for (const s of it.solids) {
        const m = new THREE.Mesh(placedMeshGeom(s), placedMat(s.colour, sel));
        m.castShadow = true; m.receiveShadow = true;
        m.userData = { placedIndex: it.index };
        pivot.add(m);
        if (s.max) top = Math.max(top, (it.floorZ || 0) + s.max[2]);
      }
      pivot.userData.top = top;
      placedG.add(pivot);
      placedPivots.push(pivot);
    }
    root.add(placedG);
    applyCut();
    if (placedSel != null && !placedPivots.some(p => p.userData.placedIndex === placedSel)) placedSel = null;
    drawPlacedHandles();
  }
  function pivotFor(index) { return placedPivots.find(p => p.userData.placedIndex === index) || null; }
  function disposePlacedHandles() {
    if (!placedHandles) return;
    placedHandles.traverse(o => { if (o.geometry) o.geometry.dispose(); if (o.material) o.material.dispose(); });
    placedHandles.removeFromParent();
    placedHandles = null;
  }
  // a thin floor ring round the selected object and a grab knob at its front; drag the body to move, the knob to turn
  const HANDLE_R = 0.18;
  function drawPlacedHandles() {
    disposePlacedHandles();
    if (placedSel == null) return;
    const pivot = pivotFor(placedSel);
    if (!pivot || !pivot.visible) return;
    const half = pivot.userData.half || [0.3, 0.3];
    const rad = Math.hypot(half[0], half[1]) + 0.12;
    placedHandles = new THREE.Group();
    placedHandles.position.copy(pivot.position);
    placedHandles.rotation.z = pivot.rotation.z;
    const ringMat = new THREE.MeshBasicMaterial({ color: INK, transparent: true, opacity: 0.6 });
    const ring = new THREE.Mesh(new THREE.RingGeometry(rad - 0.015, rad + 0.015, 48), ringMat);
    ring.raycast = () => {};
    placedHandles.add(ring);
    const knobMat = new THREE.MeshBasicMaterial({ color: MINT });
    const knob = new THREE.Mesh(new THREE.SphereGeometry(HANDLE_R, 16, 12), knobMat);
    knob.position.set(0, rad, 0.02);
    knob.userData = { rotateKnob: true };
    placedHandles.add(knob);
    const stalk = new THREE.Mesh(new THREE.BoxGeometry(0.02, rad, 0.012), ringMat);
    stalk.position.set(0, rad / 2, 0.01);
    stalk.raycast = () => {};
    placedHandles.add(stalk);
    placedHandles.userData = { knob, rad };
    root.add(placedHandles);
  }
  // pick a placed object (or clear). A rebuild re-tints the meshes towards mint and draws the handles.
  function selectPlaced(index, quiet) {
    if (index != null) select(null, true);        // clear any structural pick
    placedSel = index;
    buildPlaced();
    if (!quiet && opt.onPlacePick) opt.onPlacePick(placedSel);
  }

  // ------------------------------------------------ picking and dragging
  const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();
  function hitAt(ev) {
    const r = canvas.getBoundingClientRect();
    ndc.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(ndc, cam);
    const hits = ray.intersectObjects(meshes.filter(m => m.visible && PICKABLE.has(m.userData.kind)), false);
    return hits[0] || null;
  }
  const toWorldDir = d => new THREE.Vector3(d[0], d[1], d[2] || 0).applyQuaternion(root.quaternion);
  let down = null, drag = null, pdrag = null;

  // ---- placed objects: hit test, floor point, move and rotate
  // a point in spec [x, y] where the pointer ray meets the horizontal floor plane at spec z = floorZ
  function floorPointWorld(ev, floorZ) {
    const r = canvas.getBoundingClientRect();
    ndc.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(ndc, cam);
    const plane = new THREE.Plane(new THREE.Vector3(0, 1, 0), -floorZ);   // world y = floorZ
    const p = new THREE.Vector3();
    if (!ray.ray.intersectPlane(plane, p)) return null;
    return [p.x, -p.z];   // world (x, y, z) -> spec (x = world x, y = -world z)
  }
  function footprintBounds() {
    const fp = (spec && spec.footprint) || [];
    if (!fp.length) return null;
    const xs = fp.map(p => p[0]), ys = fp.map(p => p[1]);
    return { x0: Math.min(...xs), x1: Math.max(...xs), y0: Math.min(...ys), y1: Math.max(...ys) };
  }
  function clampToPlot(pos, half) {
    const b = footprintBounds();
    if (!b) return pos;
    const hx = Math.min(half[0], (b.x1 - b.x0) / 2), hy = Math.min(half[1], (b.y1 - b.y0) / 2);
    return [Math.min(Math.max(pos[0], b.x0 + hx), b.x1 - hx), Math.min(Math.max(pos[1], b.y0 + hy), b.y1 - hy)];
  }
  // nearest visible placed object under the pointer, and whether the rotate knob was hit
  function placedHit(ev) {
    const r = canvas.getBoundingClientRect();
    ndc.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(ndc, cam);
    if (placedSel != null && placedHandles && placedHandles.visible && placedHandles.userData.knob) {
      const kh = ray.intersectObject(placedHandles.userData.knob, false);
      if (kh.length) return { knob: true, index: placedSel, dist: kh[0].distance };
    }
    const bodies = placedPivots.filter(p => p.visible).flatMap(p => p.children);
    const hits = ray.intersectObjects(bodies, false);
    if (!hits.length) return null;
    return { knob: false, index: hits[0].object.userData.placedIndex, dist: hits[0].distance };
  }
  const yawDeg = rad => { let a = (rad * 180 / Math.PI) % 360; if (a < 0) a += 360; return a; };
  function startPlacedDrag(ev, kind, index) {
    const pivot = pivotFor(index);
    if (!pivot) return false;
    const floorZ = pivot.userData.floorZ || 0;
    const fp = floorPointWorld(ev, floorZ);
    if (!fp) return false;
    if (kind === "move") {
      pdrag = { kind: "move", index, pivot, floorZ, half: pivot.userData.half, base: pivot.position.clone(),
        grab: [fp[0] - pivot.position.x, fp[1] - pivot.position.y], baseYaw: yawDeg(pivot.rotation.z), moved: false, value: null };
    } else {
      pdrag = { kind: "rotate", index, pivot, floorZ, base: pivot.position.clone(), baseRot: pivot.rotation.z, moved: false, value: null };
    }
    ctl.enabled = false;
    canvas.setPointerCapture(ev.pointerId);
    return true;
  }
  function movePlacedDrag(ev) {
    const d = pdrag, r = canvas.getBoundingClientRect();
    const fp = floorPointWorld(ev, d.floorZ);
    if (!fp) return;
    let text;
    if (d.kind === "move") {
      let pos = [fp[0] - d.grab[0], fp[1] - d.grab[1]];
      const step = ev.shiftKey || (opt.snap && !opt.snap()) ? 0.001 : (opt.units && opt.units() === "ft" ? 0.0254 : 0.05);
      pos = pos.map(v => Math.round(v / step) * step);
      pos = clampToPlot(pos, d.half);
      d.pivot.position.set(pos[0], pos[1], d.floorZ);
      if (placedHandles) placedHandles.position.copy(d.pivot.position);
      d.value = [Math.round(pos[0] * 1000) / 1000, Math.round(pos[1] * 1000) / 1000];
      d.moved = d.moved || Math.hypot(pos[0] - d.base.x, pos[1] - d.base.y) > 0.005;
      text = "x " + showLen(pos[0]) + ", y " + showLen(pos[1]);
    } else {
      const ang = Math.atan2(fp[1] - d.base.y, fp[0] - d.base.x);   // spec-plane angle to the pointer
      let yaw = yawDeg(ang - Math.PI / 2);                          // the object faces local +y
      const free = ev.shiftKey;
      if (!free) yaw = Math.round(yaw / 15) * 15;
      yaw = ((yaw % 360) + 360) % 360;
      d.pivot.rotation.z = yaw * Math.PI / 180;
      if (placedHandles) placedHandles.rotation.z = d.pivot.rotation.z;
      d.value = Math.round(yaw * 10) / 10;
      d.moved = d.moved || Math.abs(d.value - d.baseRot * 180 / Math.PI) > 0.5;
      text = d.value.toFixed(free ? 1 : 0) + "°" + (free ? "  free" : "");
    }
    label.textContent = text;
    label.hidden = false;
    label.style.left = (ev.clientX - r.left + 14) + "px";
    label.style.top = (ev.clientY - r.top - 34) + "px";
  }
  function revertPlaced() {
    if (!pdrag) return;
    if (pdrag.kind === "move") { pdrag.pivot.position.copy(pdrag.base); if (placedHandles) placedHandles.position.copy(pdrag.base); }
    else { pdrag.pivot.rotation.z = pdrag.baseRot; if (placedHandles) placedHandles.rotation.z = pdrag.baseRot; }
    label.hidden = true;
  }
  function endPlacedDrag(ev) {
    const d = pdrag;
    pdrag = null;
    ctl.enabled = true;
    label.hidden = true;
    try { canvas.releasePointerCapture(ev.pointerId); } catch (e) { /* already released */ }
    if (!d.moved || d.value == null) { revertFromSnapshot(d); return; }
    const op = d.kind === "move" ? { op: "place_move", index: d.index, pos: d.value } : { op: "place_rotate", index: d.index, yaw: d.value };
    const undoPreview = () => revertFromSnapshot(d);
    if (opt.onPlaceOp) opt.onPlaceOp(op, undoPreview); else undoPreview();
  }
  function revertFromSnapshot(d) {
    if (d.kind === "move") { d.pivot.position.copy(d.base); if (placedHandles) placedHandles.position.copy(d.base); }
    else { d.pivot.rotation.z = d.baseRot; if (placedHandles) placedHandles.rotation.z = d.baseRot; }
  }
  const showLen = v => { const x = Math.round(v * 1000) / 1000; return (opt.units && opt.units() === "ft") ? x.toFixed(2) + " m" : x.toFixed(2) + " m"; };

  function startDrag(ev, hit) {
    const w = sel.type === "wall" ? (spec.walls || []).find(x => x.id === sel.element) : null;
    const ids = openingIds(spec);
    const oi = sel.type === "opening" ? ids.indexOf(sel.element) : -1;
    const o = oi >= 0 ? spec.openings[oi] : null;
    const host = o ? (spec.walls || []).find(x => x.id === o.wall) : w;
    if (!host) return false;
    const mv = wallMove(spec, host);
    const axis = sel.type === "wall" ? mv.n : mv.u;
    if (!axis) return false;
    const axisW = toWorldDir(axis).normalize();
    const p0 = hit.point.clone();
    // the drag plane holds the axis and faces the camera as much as it can
    const view = cam.position.clone().sub(p0).normalize();
    const nrm = axisW.clone().cross(view).cross(axisW).normalize();
    if (nrm.lengthSq() < 1e-6) return false;
    drag = { axisW, axis, p0, plane: new THREE.Plane().setFromNormalAndCoplanarPoint(nrm, p0), meshes: byElement.get(sel.element) || [],
             value: 0, kind: sel.type, wall: host, opening: o, words: mv, moved: false };
    if (sel.type === "wall") for (const oid of ids.filter((_, i) => spec.openings[i].wall === host.id)) drag.meshes = drag.meshes.concat(byElement.get(oid) || []);
    drag.base = drag.meshes.map(m => m.position.clone());
    ctl.enabled = false;
    canvas.setPointerCapture(ev.pointerId);
    return true;
  }
  function snapStep(ev) {
    if (ev.shiftKey || (opt.snap && !opt.snap())) return 0.001;
    return opt.units && opt.units() === "ft" ? 0.0254 : 0.05;
  }
  function moveDrag(ev) {
    const r = canvas.getBoundingClientRect();
    ndc.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(ndc, cam);
    const p = new THREE.Vector3();
    if (!ray.ray.intersectPlane(drag.plane, p)) return;
    const raw = p.sub(drag.p0).dot(drag.axisW);
    const step = snapStep(ev);
    let v;
    if (drag.kind === "wall") v = Math.round(raw / step) * step;
    else { const off = drag.opening.offset + raw; v = Math.round(off / step) * step - drag.opening.offset; }
    v = Math.round(v * 1000) / 1000;
    drag.value = v;
    drag.moved = drag.moved || Math.abs(raw) > 0.01;
    const shift = new THREE.Vector3(drag.axis[0] * v, drag.axis[1] * v, 0);
    drag.meshes.forEach((m, i) => m.position.copy(drag.base[i]).add(shift));
    const text = opt.dragText ? opt.dragText(drag.kind === "wall"
      ? { op: "move_wall", distance: v, words: drag.words, wall: drag.wall }
      : { op: "move_opening", offset: Math.round((drag.opening.offset + v) * 1000) / 1000, was: drag.opening.offset }, step) : String(v);
    label.textContent = text;
    label.hidden = false;
    label.style.left = (ev.clientX - r.left + 14) + "px";
    label.style.top = (ev.clientY - r.top - 34) + "px";
  }
  function revert() {
    if (drag) drag.meshes.forEach((m, i) => m.position.copy(drag.base[i]));
    label.hidden = true;
  }
  function endDrag(ev) {
    const d = drag;
    drag = null;
    ctl.enabled = true;
    label.hidden = true;
    try { canvas.releasePointerCapture(ev.pointerId); } catch (e) { /* already released */ }
    if (!d.moved || Math.abs(d.value) < 0.0005) { d.meshes.forEach((m, i) => m.position.copy(d.base[i])); return; }
    const op = d.kind === "wall" ? { op: "move_wall", wall: d.wall.id, distance: d.value }
      : { op: "move_opening", opening: sel.element, offset: Math.round((d.opening.offset + d.value) * 1000) / 1000 };
    const undoPreview = () => d.meshes.forEach((m, i) => m.position.copy(d.base[i]));
    if (opt.onDragEnd) opt.onDragEnd(op, undoPreview); else undoPreview();
  }

  canvas.addEventListener("pointerdown", ev => {
    if (ev.button !== 0 && ev.pointerType === "mouse") return;
    down = { x: ev.clientX, y: ev.clientY, id: ev.pointerId };
    // a selected placed object: its knob turns it, its body moves it (orbit view only)
    if (mode === "orbit" && !tw && placedSel != null) {
      const ph = placedHit(ev);
      if (ph && ph.index === placedSel) { if (startPlacedDrag(ev, ph.knob ? "rotate" : "move", placedSel)) return; }
    }
    if (!sel || !["wall", "opening"].includes(sel.type)) return;
    const hit = hitAt(ev);
    if (hit && hit.object.userData.element === sel.element) startDrag(ev, hit);
  }, { capture: true });
  canvas.addEventListener("pointermove", ev => { if (drag) moveDrag(ev); else if (pdrag) movePlacedDrag(ev); });
  canvas.addEventListener("pointerup", ev => {
    if (pdrag) { endPlacedDrag(ev); down = null; return; }
    if (drag) { endDrag(ev); down = null; return; }
    if (!down || Math.hypot(ev.clientX - down.x, ev.clientY - down.y) > 5) { down = null; return; }
    down = null;
    const hit = hitAt(ev);
    const ph = mode === "orbit" ? placedHit(ev) : null;
    // pick the nearest of a placed object and a structural part; a placed object is the person's own, so a tie goes to it
    if (ph && (!hit || ph.dist <= hit.distance + 1e-4)) { selectPlaced(ph.index); return; }
    if (!hit) { select(null); if (placedSel != null) selectPlaced(null); return; }
    if (placedSel != null) selectPlaced(null, true);
    const u = hit.object.userData;
    // a sill, sunshade, canopy or steps picks its door or window; a floor band picks the floor it belongs to
    const type = u.kind === "wall" && u.element !== "roof" ? "wall" : OPENING_PARTS.has(u.kind) ? "opening"
      : (u.kind === "slab" || u.kind === "band") ? "storey" : "other";
    select({ type, element: u.element, kind: u.kind, storey: u.storey });
  });
  canvas.addEventListener("pointercancel", ev => {
    if (pdrag) { revertPlaced(); pdrag = null; ctl.enabled = true; }
    if (drag) { revert(); drag = null; ctl.enabled = true; }
    down = null;
  });

  // ------------------------------------------------ the camera: spin, step inside a room, cutaway
  // mode: "orbit" (OrbitControls), "spin" (one turn round the house), "inside" (standing in a room, drag to look round).
  // A flight (tw) moves the camera smoothly between any two of these; nothing can be picked or orbited during it.
  let mode = "orbit", tw = null, spinS = null, inside = null, outsideView = null, cutBefore = Infinity, cutView = null;
  const look = { yaw: 0, pitch: 0 };
  // Inside: 75 degrees across on a wide screen, so walls do not stretch; on a tall screen at most 90 degrees up and down.
  const FOV_OUT = 40, FOV_ACROSS = 75, FOV_TALL = 90;
  const fovIn = () => {
    const aspect = Math.max(el.clientWidth, 1) / Math.max(el.clientHeight, 1);
    const v = THREE.MathUtils.radToDeg(2 * Math.atan(Math.tan(THREE.MathUtils.degToRad(FOV_ACROSS / 2)) / aspect));
    return Math.min(FOV_TALL, v);
  };
  const W = p => new THREE.Vector3(p[0], p[2], -p[1]);          // spec (x, y, z up) to three.js (y up)
  const ease = k => k < 0 ? 0 : k > 1 ? 1 : k * k * (3 - 2 * k);
  const roomLight = new THREE.PointLight(0xfbf6ee, 0, 9, 1.6);
  roomLight.visible = false;
  scene.add(roomLight);
  const marks = document.createElement("div");
  marks.className = "waymarks";
  el.append(marks);

  function lookDir() {
    const c = Math.cos(look.pitch);
    return new THREE.Vector3(c * Math.cos(look.yaw), Math.sin(look.pitch), c * Math.sin(look.yaw));
  }
  function setLookFrom(dir) {
    const d = dir.clone().normalize();
    look.yaw = Math.atan2(d.z, d.x);
    look.pitch = Math.asin(Math.max(-1, Math.min(1, d.y)));
  }
  function lookTarget() {
    if (mode === "inside") return cam.position.clone().add(lookDir());
    return ctl.target.clone();
  }
  // a flight: from where the camera is to (pos, target), bending through via when given
  function fly(pos, target, o = {}) {
    const p0 = cam.position.clone(), t0 = lookTarget();
    // the look target is kept at the same distance in front of the camera all the way, so the view turns smoothly
    tw = { p0, p1: pos.clone(), pc: o.via ? o.via.clone() : null, d0: t0.clone().sub(p0), d1: target.clone().sub(pos),
      start: performance.now(), dur: o.dur || 1700, fov0: cam.fov, fov1: o.fov || cam.fov, done: o.done };
    ctl.enabled = false;
    if (opt.reduceMotion && opt.reduceMotion()) tw.dur = 1;
  }
  function stepFlight(now) {
    const k = ease((now - tw.start) / tw.dur), j = 1 - k;
    const p = tw.pc ? tw.p0.clone().multiplyScalar(j * j).add(tw.pc.clone().multiplyScalar(2 * j * k)).add(tw.p1.clone().multiplyScalar(k * k))
      : tw.p0.clone().lerp(tw.p1, k);
    const L0 = tw.d0.length(), L1 = tw.d1.length();
    const d = tw.d0.clone().normalize().lerp(tw.d1.clone().normalize(), k).normalize().multiplyScalar(L0 + (L1 - L0) * k);
    cam.position.copy(p);
    cam.fov = tw.fov0 + (tw.fov1 - tw.fov0) * k;
    cam.updateProjectionMatrix();
    cam.lookAt(p.clone().add(d));
    if (k >= 1) { const done = tw.done; tw = null; if (done) done(p.clone().add(d)); }
  }

  // ---- one turn round the house: the camera keeps its height and distance, eases in and out, ends where it started
  function spin(seconds = 14) {
    if (!frame) return;
    if (inside) { leaveRoom(() => spin(seconds)); return; }
    if (tw) return;
    // first, from where the camera looks now, to a little above eye level with the whole house in frame (as viewFrom);
    // then one turn, which ends where it began
    const { c, r: rad, minY } = frame;
    const aspect = Math.max(el.clientWidth, 1) / Math.max(el.clientHeight, 1);
    const half = THREE.MathUtils.degToRad(FOV_OUT / 2), halfH = Math.atan(Math.tan(half) * aspect);
    const dist = rad / Math.sin(Math.min(half, halfH)) * 0.95;
    const target = new THREE.Vector3(c.x, c.y * 0.9 + minY * 0.1, c.z);
    const hz = cam.position.clone().sub(target); hz.y = 0;
    if (hz.lengthSq() < 1e-6) hz.set(0, 0, 1);
    hz.normalize();
    const pos = target.clone().add(hz.multiplyScalar(dist)).setY(minY + 1.7 + rad * 0.45);
    const begin = () => {
      ctl.target.copy(target);
      spinS = { off: cam.position.clone().sub(target), start: performance.now(), dur: seconds * 1000 };
      mode = "spin";
      ctl.enabled = false;
      if (opt.onMode) opt.onMode(mode);
    };
    if (cam.position.distanceTo(pos) < 0.05 * dist) { begin(); return; }
    fly(pos, target, { fov: FOV_OUT, dur: 900, done: begin });
  }
  function stepSpin(now) {
    const k = Math.min(1, (now - spinS.start) / spinS.dur);
    const a = 2 * Math.PI * (k - Math.sin(2 * Math.PI * k) / (2 * Math.PI));
    const o = spinS.off.clone().applyAxisAngle(new THREE.Vector3(0, 1, 0), a);
    cam.position.copy(ctl.target).add(k >= 1 ? spinS.off : o);
    cam.lookAt(ctl.target);
    if (k >= 1) stopSpin();
  }
  function stopSpin() {
    if (mode !== "spin") return;
    spinS = null;
    mode = "orbit";
    ctl.enabled = true;
    if (opt.onMode) opt.onMode(mode);
  }

  // ---- step inside a room: model.rooms (shared/inside.py) gives each room's standing point and its ways on
  const roomBy = i => ((model && model.rooms) || []).find(r => r.index === i) || null;
  // shared/inside.py works out each view: level, from eye height, along the longest clear line of the room
  const viewOf = v => ({ eye: W(v.eye), target: W([v.eye[0] + v.dir[0], v.eye[1] + v.dir[1], v.eye[2] + Math.tan(THREE.MathUtils.degToRad(v.pitch || 0))]) });
  function enterRoom(index, way) {
    const r = roomBy(index);
    if (!r || tw) return false;
    if (mode === "spin") stopSpin();
    const from = inside;
    if (!from) { outsideView = { pos: cam.position.clone(), target: ctl.target.clone() }; cutBefore = cutZ; }
    select(null);
    // the door on this room's side that leads back where we came from
    const v = viewOf(from && way && way.arrive ? way.arrive : r.view || { eye: r.eye, dir: [1, 0] });
    let via = null;
    if (!from) {
      // in from above, with the storeys over this one out of the way; the ceiling comes back on arrival
      setCutZ(cutOf(r.storey));
      via = W([(r.box[0] + r.box[2]) / 2, (r.box[1] + r.box[3]) / 2, r.ceiling + 5]);
    } else if (way && (way.kind === "up" || way.kind === "down")) {
      const lower = way.kind === "up" ? from : r;
      setCutZ(cutOf(lower.storey));
      via = W([way.at[0], way.at[1], (from.floor + r.floor) / 2 + 1.6]);
    } else if (way && way.at) via = W([way.at[0], way.at[1], r.eye[2]]);
    inside = r;
    marks.replaceChildren();
    roomLight.visible = false;
    fly(v.eye, v.target, { via, fov: fovIn(), dur: from ? 1300 : 1900, done: tgt => {
      mode = "inside";
      cam.near = 0.05; cam.updateProjectionMatrix();
      setLookFrom(tgt.clone().sub(cam.position));
      setCutZ(Infinity);
      roomLight.position.copy(W([r.eye[0], r.eye[1], r.ceiling - 0.25]));
      roomLight.intensity = 9; roomLight.visible = true;
      buildMarks();
      if (opt.onMode) opt.onMode(mode);
    } });
    if (opt.onRoom) opt.onRoom(r);
    return true;
  }
  function leaveRoom(then) {
    if (!inside || tw) return;
    const r = inside;
    marks.replaceChildren();
    roomLight.visible = false;
    const back = outsideView || (() => { reset(); return { pos: cam.position.clone(), target: ctl.target.clone() }; })();
    setCutZ(cutOf(r.storey));
    mode = "orbit";
    inside = null;
    if (opt.onRoom) opt.onRoom(null);
    fly(back.pos, back.target, { via: W([(r.box[0] + r.box[2]) / 2, (r.box[1] + r.box[3]) / 2, r.ceiling + 5]), fov: FOV_OUT, dur: 1700, done: () => {
      ctl.target.copy(back.target);
      cam.near = frame ? frame.r / 200 : 0.1; cam.updateProjectionMatrix();
      setCutZ(cutBefore);
      ctl.enabled = true;
      if (opt.onMode) opt.onMode(mode);
      if (then) then();
    } });
  }
  function buildMarks() {
    marks.replaceChildren();
    if (!inside) return;
    for (const w of inside.ways || []) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "waymark " + w.kind;
      b.textContent = wayWords(w);
      b.title = w.kind === "outside" ? "Back outside" : "Step to " + w.to_name;
      b.dataset.to = w.to == null ? "" : String(w.to);
      b.addEventListener("click", ev => { ev.stopPropagation(); if (w.kind === "outside") leaveRoom(); else enterRoom(w.to, w); });
      b._at = W(w.at);
      marks.append(b);
    }
  }
  function placeMarks() {
    el.classList.toggle("inside", !!inside);
    if (!marks.firstChild) return;
    placeAll(marks, el, cam, b => b._at);
  }

  // ---- cutaway: one storey from above, everything over it hidden, the whole floor in view from the road side
  function cutaway(storeyName) {
    if (!frame || tw) return;
    if (mode === "spin") stopSpin();
    const st = spec && (spec.storeys || []).find(s => s.name === storeyName);
    if (!st) {
      // "Off": every storey again, and back to the view the person had before the cutaway
      if (inside) { cutBefore = Infinity; leaveRoom(); return; }
      setCutZ(Infinity);
      const back = cutView;
      cutView = null;
      if (back) fly(back.pos, back.target, { fov: FOV_OUT, dur: 1400, done: () => {
        ctl.target.copy(back.target); cam.near = frame.r / 200; cam.updateProjectionMatrix(); ctl.enabled = true; mode = "orbit";
        if (opt.onMode) opt.onMode(mode);
      } });
      return;
    }
    if (!cutView) cutView = inside ? (outsideView ? { pos: outsideView.pos.clone(), target: outsideView.target.clone() } : null)
      : { pos: cam.position.clone(), target: ctl.target.clone() };
    const goIn = () => {
      setCutZ(cutOf(storeyName));
      const fp = spec.footprint || [];
      const xs = fp.map(p => p[0]), ys = fp.map(p => p[1]);
      const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
      const c = W([(x0 + x1) / 2, (y0 + y1) / 2, st.elevation + 0.6]);
      const rr = Math.hypot(x1 - x0, y1 - y0) / 2 + 0.6;
      const side = (spec.plot || {}).road || "front";
      const dir = { front: [0, 1], rear: [0, -1], left: [-1, 0], right: [1, 0] }[side] || [0, 1];
      const aspect = Math.max(el.clientWidth, 1) / Math.max(el.clientHeight, 1);
      const half = THREE.MathUtils.degToRad(FOV_OUT / 2), halfH = Math.atan(Math.tan(half) * aspect);
      const dist = rr / Math.sin(Math.min(half, halfH)) * 1.02;
      const up = THREE.MathUtils.degToRad(58), side2 = 0.28;
      const hz = new THREE.Vector3(dir[0] + dir[1] * side2, 0, dir[1] - dir[0] * side2).normalize();
      const pos = c.clone().add(hz.multiplyScalar(dist * Math.cos(up))).add(new THREE.Vector3(0, dist * Math.sin(up), 0));
      fly(pos, c, { fov: FOV_OUT, dur: 1500, done: () => {
        ctl.target.copy(c); cam.near = frame.r / 200; cam.updateProjectionMatrix(); ctl.enabled = true; mode = "orbit";
        if (opt.onMode) opt.onMode(mode);
      } });
    };
    if (inside) { cutBefore = cutOf(storeyName); leaveRoom(goIn); } else goIn();
  }

  // ---- looking round inside: drag (mouse or one finger), wheel or two fingers to zoom
  const pts = new Map();
  let pinch = null;
  canvas.addEventListener("pointerdown", ev => {
    if (mode === "spin") { stopSpin(); return; }
    if (mode !== "inside" || drag || tw) return;
    pts.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
    if (pts.size === 2) { const [a, b] = [...pts.values()]; pinch = { d: Math.hypot(a.x - b.x, a.y - b.y), fov: cam.fov }; }
  });
  canvas.addEventListener("pointermove", ev => {
    if (mode !== "inside" || drag || !pts.has(ev.pointerId)) return;
    const p = pts.get(ev.pointerId), dx = ev.clientX - p.x, dy = ev.clientY - p.y;
    pts.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
    if (pts.size >= 2 && pinch) {
      const [a, b] = [...pts.values()], d = Math.hypot(a.x - b.x, a.y - b.y);
      cam.fov = Math.min(100, Math.max(30, pinch.fov * pinch.d / Math.max(d, 1))); cam.updateProjectionMatrix();
      return;
    }
    // the picture follows the pointer, as in a panorama
    const k = THREE.MathUtils.degToRad(cam.fov) / Math.max(el.clientHeight, 1);
    look.yaw -= dx * k;
    look.pitch = Math.max(-1.35, Math.min(1.35, look.pitch + dy * k));
  });
  const lift = ev => { pts.delete(ev.pointerId); if (pts.size < 2) pinch = null; };
  canvas.addEventListener("pointerup", lift);
  canvas.addEventListener("pointercancel", lift);
  canvas.addEventListener("wheel", ev => {
    if (mode !== "inside") return;
    ev.preventDefault();
    cam.fov = Math.min(100, Math.max(30, cam.fov + Math.sign(ev.deltaY) * 4)); cam.updateProjectionMatrix();
  }, { passive: false });
  function applyLook() { cam.lookAt(cam.position.clone().add(lookDir())); }

  function fit() {
    const w = el.clientWidth, hgt = el.clientHeight;
    if (!w || !hgt) return;
    renderer.setSize(w, hgt, false);
    cam.aspect = w / hgt; cam.updateProjectionMatrix();
  }
  const ro = new ResizeObserver(fit);
  ro.observe(el);
  fit();
  let alive = true;
  (function loop() {
    if (!alive) return;
    const now = performance.now();
    if (tw) stepFlight(now);
    else if (mode === "spin") stepSpin(now);
    else if (mode === "inside") applyLook();
    else ctl.update();
    placeMarks();
    renderer.render(scene, cam);
    requestAnimationFrame(loop);
  })();

  return {
    setModel(m, s, keepView) {
      const first = !model;
      model = m; spec = s;
      if (first || !keepView) fitFrame();
      build();
      updateSetting({ el, scene, sun, ground, frame, spec, model });   // the setting, for the picture only (web/setting.js)
      if (sel && !byElement.has(sel.element)) select(null);
      if (first) reset();
      if (inside) {
        // after an edit, stay in the same room if it is still there, with its marks worked out again
        const r = roomBy(inside.index);
        if (r && r.name === inside.name) { inside = r; setCutZ(Infinity); if (mode === "inside") buildMarks(); if (opt.onRoom) opt.onRoom(r); }
        else { const back = outsideView; inside = null; mode = "orbit"; marks.replaceChildren(); roomLight.visible = false; setCutZ(cutBefore);
          if (back) { cam.position.copy(back.pos); ctl.target.copy(back.target); } cam.fov = FOV_OUT; cam.near = frame.r / 200; cam.updateProjectionMatrix();
          ctl.enabled = true; if (opt.onRoom) opt.onRoom(null); if (opt.onMode) opt.onMode(mode); }
      }
    },
    spin, stopSpin, enterRoom, leaveRoom, cutaway,
    setFurniture(on) { furnOn = !!on; applyCut(); drawPlacedHandles(); },
    get mode() { return tw ? "flying" : mode; },
    get room() { return inside; },
    select(s) { select(s, true); if (placedSel != null) selectPlaced(null, true); },
    selected: () => sel,
    setCut, reset, revert, viewFrom,
    get dragging() { return !!drag || !!pdrag; },
    // placed catalogue objects (for the picture only)
    selectPlaced(index) { selectPlaced(index == null ? null : index); },
    placedSelected: () => placedSel,
    placedCount: () => placedPivots.length,
    // the spec [x, y] on a storey's floor under a screen point, clamped to the plot; null if the point misses the floor
    floorPoint(clientX, clientY, storeyName, half) {
      const st = (spec && (spec.storeys || []).find(s => s.name === storeyName)) || null;
      const z = st ? (st.elevation || 0) : 0;
      const p = floorPointWorld({ clientX, clientY }, z);
      return p ? clampToPlot(p, half || [0, 0]) : null;
    },
    // where a part, or a point in spec coordinates, is on screen (used by browser checks)
    screenOf(element) {
      // a point where a ray from the camera meets this part first, so a click there picks it
      const ms = (byElement.get(element) || []).filter(m => m.visible);
      const r = canvas.getBoundingClientRect();
      const size = m => { const v = new THREE.Box3().setFromObject(m).getSize(new THREE.Vector3()); return v.x * v.y + v.y * v.z + v.x * v.z; };
      for (const m of ms.sort((a, b) => size(b) - size(a))) {
        const b = new THREE.Box3().setFromObject(m);
        for (const fx of [0.5, 0.3, 0.7, 0.15, 0.85]) for (const fy of [0.5, 0.3, 0.7]) for (const fz of [0.5, 0.25, 0.75]) {
          const p = new THREE.Vector3(b.min.x + (b.max.x - b.min.x) * fx, b.min.y + (b.max.y - b.min.y) * fy, b.min.z + (b.max.z - b.min.z) * fz);
          const s = this.pointOnScreen(p, true);
          if (s.x < r.left + 4 || s.x > r.right - 4 || s.y < r.top + 4 || s.y > r.bottom - 4) continue;
          const hit = hitAt({ clientX: s.x, clientY: s.y });
          if (hit && hit.object.userData.element === element) return s;
        }
      }
      return null;
    },
    pointOnScreen(p, world) {
      const v = world ? p.clone() : root.localToWorld(new THREE.Vector3(p[0], p[1], p[2]));
      v.project(cam);
      const r = canvas.getBoundingClientRect();
      return { x: r.left + (v.x + 1) / 2 * r.width, y: r.top + (1 - v.y) / 2 * r.height };
    },
    // one frame as a PNG data URL (used for the small pictures of AI options)
    snapshot() { fit(); ctl.update(); renderer.render(scene, cam); return canvas.toDataURL("image/png"); },
    dispose(loseContext) {
      alive = false; ro.disconnect(); ctl.dispose(); clear(); renderer.dispose(); canvas.remove(); label.remove(); marks.remove();
      for (const m of Object.values(mats)) m.dispose();
      if (loseContext) renderer.forceContextLoss();
    },
  };
}

// A still picture of a model, drawn in a hidden box of the given size. Every picture made with the same bounds has the
// same camera, so options can be compared side by side.
export function stillOf(model, spec, bounds, width = 480, height = 300) {
  const box = document.createElement("div");
  box.style.cssText = `position:fixed;left:-10000px;top:0;width:${width}px;height:${height}px`;
  document.body.append(box);
  const ed = openEditor(box, { bounds, keepBuffer: true, zoom: 0.78 });
  try {
    ed.setModel(model, spec);
    return ed.snapshot();
  } finally {
    ed.dispose(true);
    box.remove();
  }
}
