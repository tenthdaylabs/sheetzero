// Furniture and floor finishes in the live 3D view, from shared/furnish.py through the server (model.furniture), and the
// room marks used when a person steps inside. Furniture and finishes, for the picture only, not part of the design: they
// are drawn in a group of their own, never picked (their raycast is off and the editor does not list them), never
// counted and never sent back to the server.
import * as THREE from "three";

export const NOTE = "Furniture and finishes, for the picture only, not part of the design.";

// A floor tile in the finish's own colour with its joint, repeated per tile. Drawn on a canvas, no image files.
const tiles = new Map();
function tileCanvas(colour, joint) {
  const key = colour + "|" + joint;
  if (tiles.has(key)) return tiles.get(key);
  const c = document.createElement("canvas");
  c.width = c.height = 128;
  const g = c.getContext("2d");
  g.fillStyle = colour;
  g.fillRect(0, 0, 128, 128);
  // a faint cloud so a large floor does not read as flat plastic
  for (let i = 0; i < 40; i++) {
    g.fillStyle = `rgba(20,33,61,${0.012 + (i % 5) * 0.004})`;
    const x = (i * 53) % 128, y = (i * 97) % 128;
    g.beginPath(); g.arc(x, y, 6 + (i % 7) * 3, 0, Math.PI * 2); g.fill();
  }
  g.fillStyle = joint;
  g.fillRect(0, 0, 128, 3);
  g.fillRect(0, 0, 3, 128);
  tiles.set(key, c);
  return c;
}

function boxOf(s) {
  const [x0, y0, z0] = s.min, [x1, y1, z1] = s.max;
  const g = new THREE.BoxGeometry(Math.max(x1 - x0, 1e-4), Math.max(y1 - y0, 1e-4), Math.max(z1 - z0, 1e-4));
  g.translate((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2);
  return g;
}

function prismOf(s) {
  // a prism with a flat base in a plane of constant z, as shared/solids.py writes them for furniture
  const shape = new THREE.Shape(s.base.map(p => new THREE.Vector2(p[0], p[1])));
  const g = new THREE.ExtrudeGeometry(shape, { depth: s.extrude[2] || 0.01, bevelEnabled: false });
  g.translate(0, 0, s.base[0][2]);
  return g;
}

// One group in spec coordinates (z up). Each mesh carries userData.minZ so the editor can hide it with its storey.
export function furnitureGroup(model) {
  const group = new THREE.Group();
  group.name = "furniture";
  const list = (model && model.furniture) || [];
  const mats = new Map();
  const mat = (colour, part) => {
    const key = colour + "|" + (part === "floor_finish" ? "f" : part === "glass" || part === "mirror" ? "g" : "s");
    if (!mats.has(key)) {
      const m = new THREE.MeshStandardMaterial({ color: new THREE.Color(colour), roughness: part === "floor_finish" ? 0.55 : 0.8, metalness: 0,
        polygonOffset: part === "floor_finish", polygonOffsetFactor: -1, polygonOffsetUnits: -1 });
      mats.set(key, m);
    }
    return mats.get(key);
  };
  const ceilMats = new Map();
  const ceilMat = colour => {
    if (!ceilMats.has(colour)) ceilMats.set(colour, new THREE.MeshStandardMaterial({ color: new THREE.Color(colour), roughness: 0.95, metalness: 0 }));
    return ceilMats.get(colour);
  };
  for (const s of list) {
    if (!s || !s.min || !s.max) continue;
    const colour = /^#[0-9A-Fa-f]{6}$/.test(s.colour || "") ? s.colour : "#C9C3B8";
    let g;
    try { g = s.shape === "prism" && s.base && s.extrude ? prismOf(s) : boxOf(s); } catch (e) { g = boxOf(s); }
    let m;
    if (s.part === "floor_finish") {
      const hex = c => /^#[0-9A-Fa-f]{6}$/.test(c || "") ? c : null;
      const tex = new THREE.CanvasTexture(tileCanvas(colour, hex(s.joint) || "#A9A59C"));
      tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
      tex.colorSpace = THREE.SRGBColorSpace;
      const size = Number(s.tile) > 0.1 ? Number(s.tile) : 0.6;
      tex.repeat.set((s.max[0] - s.min[0]) / size, (s.max[1] - s.min[1]) / size);
      m = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ color: 0xffffff, map: tex, roughness: 0.5, metalness: 0,
        polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -1 }));
      m.castShadow = false;
    } else {
      m = new THREE.Mesh(g, mat(colour, s.part));
      m.castShadow = true;
    }
    m.receiveShadow = true;
    m.raycast = () => {};
    // a ceiling stays when the furniture is switched off, and goes with its slab in a cutaway (it hangs at the cut height)
    const ceiling = s.part === "ceiling";
    if (ceiling) { m.castShadow = false; m.material = ceilMat(colour); }
    m.userData = { furniture: true, part: s.part, element: s.element, storey: s.storey, room: s.room_index, minZ: ceiling ? s.max[2] : s.min[2], always: ceiling };
    group.add(m);
  }
  return group;
}

export function disposeGroup(g) {
  if (!g) return;
  g.traverse(o => {
    if (o.geometry) o.geometry.dispose();
    if (o.material) { if (o.material.map) o.material.map.dispose(); o.material.dispose(); }
  });
  g.removeFromParent();
}

// A room's name as shown: a capital first letter ("Pooja room"), the spec unchanged.
export const roomName = n => (n ? String(n)[0].toUpperCase() + String(n).slice(1) : "");

// The words on a door mark, the same in the live view and the 360 viewer.
export function wayWords(w) {
  if (w.kind === "outside") return "Outside";
  // a stair hall named the same on every storey ("Stair") says which storey the way leads to
  const where = roomName(w.to_name) + (w.to_storey && /stair/i.test(w.to_name || "") ? ", " + w.to_storey : "");
  if (w.kind === "up") return "Up the stair: " + where;
  if (w.kind === "down") return "Down the stair: " + where;
  return roomName(w.to_name);
}
