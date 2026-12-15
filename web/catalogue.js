// The object catalogue: the list of things a person can drag into a room, the flat line icons the panel shows, and the
// geometry the live 3D view draws for a placed object. Placed objects are for the picture only, not part of the design:
// they are never counted, checked, drawn in the plans or written to the model file.
//
// The data worker (DM) owns the real catalogue, the server route and the Blender render. The web reads the catalogue
// from the live model as `model.catalogue` and draws each placed object from its local-frame solids (model.placed_local
// or a `solids` field on the catalogue entry) transformed by the placement's pos, yaw and storey floor. Until the real
// route lands, everything marked STUB below stands in: a small catalogue, its geometry and a client mirror of the edit
// ops. Deleting the STUB block leaves the real path untouched.

// ---------------------------------------------------------------- colours, the same family as the furniture (furnish.py)
const C = {
  wood: "#6F665B", wood_light: "#A59B8B", fabric: "#73838C", cushion: "#B7BDB8", laminate: "#CBC6BC",
  granite: "#3C4043", cabinet: "#D9D7D1", plinth: "#55595B", steel: "#A7ADB1", chair: "#5E686E",
  metal: "#9EA4A8", fridge: "#D5D8D9", screen: "#1F2225", lamp: "#E9E7E0", mirror: "#C8D5DB",
  ceramic: "#F3F3F0", pot: "#8D847C", plant: "#4F7140", neutral: "#BFBAB0",
};
const box = (part, colour, x0, x1, y0, y1, z0, z1) => ({ shape: "box", part, colour, min: [x0, y0, z0], max: [x1, y1, z1] });

// ---------------------------------------------------------------- STUB catalogue (dropped when model.catalogue lands)
// Three items across three categories, so the search, the category tabs and the grid are all exercised. Local frame:
// origin at the centre of the footprint on the floor, facing +y, z up from 0. Same solid form as furnish.py.
const STUB_SOFA = () => {
  const w = 1.05, d = 0.45; // half extents
  return [
    box("sofa_base", C.plinth, -w + 0.05, w - 0.05, -d + 0.05, d - 0.05, 0.0, 0.08),
    box("sofa", C.fabric, -w, w, -d, d, 0.08, 0.40),
    box("sofa_back", C.fabric, -w, w, -d, -d + 0.22, 0.40, 0.82),
    box("sofa_arm", C.fabric, -w, -w + 0.16, -d, d, 0.40, 0.62),
    box("sofa_arm", C.fabric, w - 0.16, w, -d, d, 0.40, 0.62),
    box("cushion", C.cushion, -0.66, -0.04, -d + 0.22, d - 0.02, 0.40, 0.50),
    box("cushion", C.cushion, 0.04, 0.66, -d + 0.22, d - 0.02, 0.40, 0.50),
  ];
};
const STUB_DINING = () => {
  const tl = 0.6, td = 0.4; // table half extents
  const out = [box("dining_top", C.wood, -tl, tl, -td, td, 0.72, 0.76)];
  for (const ax of [-tl + 0.04, tl - 0.09]) for (const by of [-td + 0.04, td - 0.09])
    out.push(box("table_leg", C.wood, ax, ax + 0.05, by, by + 0.05, 0.0, 0.72));
  // four chairs, one per side
  const chair = (cx, cy, backEdge) => {
    out.push(box("chair", C.chair, cx - 0.22, cx + 0.22, cy - 0.22, cy + 0.22, 0.42, 0.47));
    const bb = backEdge === "y0" ? cy - 0.22 : backEdge === "y1" ? cy + 0.18 : null;
    const bx = backEdge === "x0" ? cx - 0.22 : backEdge === "x1" ? cx + 0.18 : null;
    if (bb != null) out.push(box("chair_back", C.chair, cx - 0.22, cx + 0.22, bb, bb + 0.04, 0.47, 0.9));
    if (bx != null) out.push(box("chair_back", C.chair, bx, bx + 0.04, cy - 0.22, cy + 0.22, 0.47, 0.9));
  };
  chair(0, -0.62, "y0"); chair(0, 0.62, "y1"); chair(-0.86, 0, "x0"); chair(0.86, 0, "x1");
  return out;
};
const STUB_PLANT = () => [
  box("pot", C.pot, -0.17, 0.17, -0.17, 0.17, 0.0, 0.34),
  box("pot_rim", C.pot, -0.19, 0.19, -0.19, 0.19, 0.30, 0.36),
  box("stem", C.plant, -0.03, 0.03, -0.03, 0.03, 0.36, 0.9),
  box("leaves", C.plant, -0.24, 0.24, -0.24, 0.24, 0.9, 1.4),
];
const STUB_CATALOGUE = [
  { id: "sofa_3seat", name: "3-seat sofa", category: "seating", tags: ["sofa", "couch", "settee", "living", "seat"], size: [2.1, 0.9, 0.82], footprint: [2.1, 0.9], solids: STUB_SOFA() },
  { id: "dining_table", name: "Dining table (4)", category: "tables", tags: ["dining", "table", "eat", "chairs"], size: [1.6, 1.2, 0.9], footprint: [1.6, 1.2], solids: STUB_DINING() },
  { id: "floor_plant", name: "Floor plant", category: "plants", tags: ["plant", "pot", "green", "decor", "indoor"], size: [0.48, 0.48, 1.4], footprint: [0.48, 0.48], solids: STUB_PLANT() },
];
// ---------------------------------------------------------------- end STUB

// Category order and labels for the panel. Any category the catalogue uses but not listed here is shown last, as itself.
export const CATEGORIES = [
  ["seating", "Seating"], ["tables", "Tables"], ["beds", "Beds"], ["storage", "Storage"], ["kitchen", "Kitchen"],
  ["bath", "Bath"], ["lighting", "Lighting"], ["appliances", "Appliances"], ["decor", "Decor"], ["plants", "Plants"],
];

// The catalogue as the panel should show it, and whether it is the stub (so the panel can say so).
export function catalogueOf(model) {
  const real = model && Array.isArray(model.catalogue) && model.catalogue.length;
  return { list: real ? model.catalogue : STUB_CATALOGUE, isStub: !real };
}

// The floor level (finished floor) of a storey, where a placed object sits. Same datum the openings use.
export function storeyFloorZ(spec, name) {
  const st = (spec.storeys || []).find(s => s.name === name);
  return st ? (st.elevation || 0) : 0;
}
export function firstStorey(spec) {
  const s = (spec.storeys || [])[0];
  return s ? s.name : null;
}

// Local-frame solids for an id: the catalogue entry's own `solids`, else model.placed_local[id], else a plain neutral box
// of the entry's size (so any id drops something), else null. Never throws.
export function localSolids(id, model, catList) {
  const entry = (catList || []).find(e => e && e.id === id);
  if (entry && Array.isArray(entry.solids) && entry.solids.length) return entry.solids;
  const pl = model && model.placed_local;
  if (pl && Array.isArray(pl[id]) && pl[id].length) return pl[id];
  if (entry && Array.isArray(entry.size)) {
    const [w, d, hgt] = entry.size;
    return [box("body", C.neutral, -w / 2, w / 2, -d / 2, d / 2, 0, hgt || 0.5)];
  }
  return null;
}

// The footprint half-extents of an id, for the floor ring and for keeping it inside the plot. Falls back to the solids.
export function footprintOf(id, model, catList) {
  const entry = (catList || []).find(e => e && e.id === id);
  if (entry && Array.isArray(entry.footprint)) return [entry.footprint[0] / 2, entry.footprint[1] / 2];
  const sl = localSolids(id, model, catList) || [];
  let w = 0.25, d = 0.25;
  for (const s of sl) { if (!s.min || !s.max) continue; w = Math.max(w, Math.abs(s.min[0]), Math.abs(s.max[0])); d = Math.max(d, Math.abs(s.min[1]), Math.abs(s.max[1])); }
  return [w, d];
}

// ---------------------------------------------------------------- flat line icons, one per category (no images)
const ICONS = {
  seating: '<path d="M4 11v6M20 11v6M4 13h16M6 13v-2a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v2"/>',
  tables: '<path d="M3 8h18M5 8v9M19 8v9M3 8l2-2h14l2 2"/>',
  beds: '<path d="M3 18v-6a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v6M3 14h18M7 10V8M3 18h18"/>',
  storage: '<path d="M6 3h12v18H6zM12 3v18M9 7h0.5M14.5 7h0.5"/>',
  kitchen: '<path d="M4 9h16v11H4zM4 13h16M9 4v5M13 4v5M9 16h0.5"/>',
  bath: '<path d="M4 12h16v3a4 4 0 0 1-4 4H8a4 4 0 0 1-4-4zM6 12V7a2 2 0 0 1 4 0M18 20l1 1M6 20l-1 1"/>',
  lighting: '<path d="M9 16h6l-1-5H10zM12 16v4M8 20h8M12 4v2"/>',
  appliances: '<path d="M5 3h14v18H5zM5 9h14M9 6h0.5M9 13v4"/>',
  decor: '<path d="M5 4h14v12H5zM9 16l3 4 3-4M8 9l2 2 4-4"/>',
  plants: '<path d="M8 21h8l-1-6H9zM12 15c0-4 2-6 5-6-1 3-2 5-5 6zM12 15c0-3-2-5-5-5 1 2 2 4 5 5z"/>',
};
const ICON_FALLBACK = '<path d="M5 5h14v14H5zM5 9h14"/>';
export function iconSvg(category) {
  const body = ICONS[category] || ICON_FALLBACK;
  return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
}

// ---------------------------------------------------------------- search
export function searchCatalogue(list, query, category) {
  const q = (query || "").trim().toLowerCase();
  return list.filter(e => {
    if (category && e.category !== category) return false;
    if (!q) return true;
    if ((e.name || "").toLowerCase().includes(q)) return true;
    if ((e.id || "").toLowerCase().includes(q)) return true;
    return (e.tags || []).some(t => String(t).toLowerCase().includes(q));
  });
}

// ---------------------------------------------------------------- STUB: a client mirror of the placement edit ops.
// Used only while the server does not know the ops (model.catalogue absent). Each returns a new placed array; a bad entry
// is left as it is, never throws. Dropped with the rest of the stub once the real route lands.
export function applyStubOp(spec, op) {
  const placed = (spec.placed || []).map(p => ({ ...p }));
  if (op.op === "place_add") {
    placed.push({ id: op.id, storey: op.storey, pos: [round(op.pos[0]), round(op.pos[1])], yaw: norm(op.yaw || 0) });
    return { placed, index: placed.length - 1, description: "Placed " + op.id };
  }
  const i = op.index;
  if (!(i >= 0 && i < placed.length)) return { placed, index: -1, description: "No such object" };
  if (op.op === "place_move") { placed[i] = { ...placed[i], pos: [round(op.pos[0]), round(op.pos[1])] }; return { placed, index: i, description: "Moved object" }; }
  if (op.op === "place_rotate") { placed[i] = { ...placed[i], yaw: norm(op.yaw) }; return { placed, index: i, description: "Turned object" }; }
  if (op.op === "place_delete") { const id = placed[i].id; placed.splice(i, 1); return { placed, index: -1, description: "Removed " + id }; }
  return { placed, index: -1, description: "Unknown op" };
}
const round = v => Math.round(v * 1000) / 1000;
const norm = v => { let a = Number(v) || 0; a %= 360; if (a < 0) a += 360; return Math.round(a * 10) / 10; };
