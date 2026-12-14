// SheetZero: "Describe your house". A sentence becomes a brief, the brief becomes up to three checked plans, and a plan
// becomes a normal project. The browser talks only to the local server (/api/design/); the server makes any model call.
let X;            // helpers handed over by app.js: h, api, toast, units, setUnits, fmtFtIn, parseFtIn, openProject, openNew, mailLink
const D = { opts: null, optsErr: null, text: "", brief: null, understood: [], unsure: [], read: null, roomList: null,
  phase: "entry", job: null, jobView: null, polledAt: 0, result: null, err: null, busy: false, floorPick: {}, ticker: null, startedAt: 0, briefOpen: true, seen: {}, model: null, wide: {} };

const EXAMPLE = "30 by 40 feet plot facing east, ground plus one, 3 bedrooms, parking for one car, a pooja room";
const STAGES = [["reading", "Reading your brief"], ["fit", "Checking it can fit"], ["room_list", "Writing the room list"],
  ["placing", "Placing the rooms"], ["checking", "Checking every plan"], ["drawing", "Drawing"]];
const SIDES = [["N", "North"], ["E", "East"], ["S", "South"], ["W", "West"]];
const ROOM_WORDS = { parking: "Parking", pooja: "Pooja room", sitout: "Sitout", study: "Study", office: "Home office", utility: "Utility",
  store: "Store", dining: "Dining room", family: "Family room", guest: "Guest room", passage: "Passage" };
const FT = 0.3048;
const DEFAULT_BRIEF = { plot: { width: 30, depth: 40, unit: "ft" }, facing: "E", road_width: { value: 9, unit: "m" }, rules: { pack: "none" },
  floors: 2, bedrooms: 3, toilets: 3, rooms: [{ type: "parking", cars: 1 }, { type: "pooja" }], stair: "inside", vastu: "none",
  min_sizes: "national", walls: { outer: 230, inner: 115, unit: "mm" }, notes: "" };

// ---------------------------------------------------------------- lengths: the brief can hold feet or metres
function metres(v, unit = "m") {
  if (v && typeof v === "object") return metres(v.value, v.unit || unit);
  if (typeof v === "string") {
    const m = v.match(/^\s*([\d.]+)\s*(m|ft|feet)?/i);
    return m ? metres(+m[1], (m[2] || unit).toLowerCase()) : null;
  }
  if (v == null || !Number.isFinite(+v)) return null;
  return +v * (unit === "ft" || unit === "feet" ? FT : 1);
}
const ft = () => X.units() === "ft";
const r2 = v => Math.round(v * 100) / 100;
function showLen(m) { return m == null ? "" : ft() ? X.fmtFtIn(m) : String(r2(m)); }
function readLen(s) {
  if (String(s).trim() === "") return null;
  const v = ft() ? X.parseFtIn(s) : Number(s);
  return Number.isFinite(v) && v >= 0 ? v : NaN;
}
// a length written back in the units the person is using
const lenOut = m => ft() ? { value: r2(m / FT), unit: "ft" } : { value: r2(m), unit: "m" };
const mm2 = mm => ft() ? X.fmtFtIn(mm / 1000) : (mm / 1000).toFixed(2);
const area = m2 => ft() ? `${Math.round(m2 * 10.7639).toLocaleString("en-IN")} sq ft` : `${m2.toFixed(1)} m²`;
const secs = s => s == null ? "" : s < 0.05 ? "< 0.1 s" : s < 10 ? s.toFixed(1) + " s" : Math.round(s) + " s";
const usd = v => v ? "$" + (v < 0.01 ? v.toFixed(4) : v.toFixed(3)) : "$0";
const plural = (n, w, ws) => `${n} ${n === 1 ? w : (ws || w + "s")}`;

// ---------------------------------------------------------------- entry points
export async function mountHome(main, helpers) {
  X = helpers;
  const h = X.h;
  const page = h("div", { class: "pane dz", id: "dz" });
  main.replaceChildren(page);
  if (!D.opts && !D.optsErr) {
    try { D.opts = await X.api("/api/design/options"); }
    catch (e) { D.optsErr = e.message; }
    try { D.model = (await X.api("/api/assist/status")).model || null; } catch (e) { D.model = null; }
  }
  if (!D.brief) D.brief = structuredClone(DEFAULT_BRIEF);
  // the standard room list is the default, with or without a key; the AI room list is a choice made each time
  if (!D.roomList) D.roomList = "standard";
  if (D.phase === "entry" && !(D.opts && D.opts.key)) D.phase = "brief";
  draw();
  if (D.phase === "running" && D.job) poll();
}

function draw() {
  const page = document.getElementById("dz");
  if (!page) return;
  const h = X.h;
  page.replaceChildren(h("div", { class: "dzcol" },
    entry(),
    // while the sentence is being read there is no brief yet: the old one is not shown in its place
    D.phase === "entry" || (D.read && D.read.seconds == null) ? null : briefPanel(),
    D.phase === "running" || D.phase === "result" ? stagesPanel() : null,
    D.phase === "result" ? resultPanel() : null,
    other()));
}

// ---------------------------------------------------------------- 1. the sentence
function entry() {
  const h = X.h, o = D.opts, key = !!(o && o.key), solver = !o || o.solver !== false;
  const ta = h("textarea", { id: "dzText", class: "dztext", rows: 3, maxlength: 600, disabled: !key || D.busy,
    placeholder: key ? EXAMPLE : "Writing a sentence needs an access key. The fields below work without one.", "aria-describedby": "dzTextHelp",
    oninput: ev => { D.text = ev.target.value; } });
  ta.value = D.text;
  ta.addEventListener("keydown", ev => { if (ev.key === "Enter" && (ev.ctrlKey || ev.metaKey)) { ev.preventDefault(); designFromText(); } });
  const kids = [
    h("h1", { class: "dzh1" }, "Describe your house"),
    h("p", { class: "dzlead", id: "dzTextHelp" }, key
      ? "Say the plot size, which side the road is on, the floors and the rooms. SheetZero turns it into a brief you can correct, then draws up to three plans checked against the rules listed."
      : "Fill in the fields below and SheetZero draws up to three plans checked against the rules listed."),
    h("form", { class: "dzform", onsubmit: ev => { ev.preventDefault(); designFromText(); } },
      h("label", { class: "sr", for: "dzText" }, "Your house in one sentence"),
      ta,
      h("div", { class: "row dzgo" },
        key ? h("button", { class: "btn primary big", disabled: D.busy || !solver }, D.busy ? "Designing" : "Design") : null,
        key ? h("button", { type: "button", class: "link", onclick: () => { D.text = EXAMPLE; draw(); document.getElementById("dzText").focus(); } }, "Use the example") : null,
        key ? h("span", { class: "small muted dzkbd" }, "Ctrl+Enter also designs") : null))];
  if (o && !key) kids.push(noKeyNote());
  if (o && !solver) kids.push(noSolverNote());
  if (D.optsErr) kids.push(h("div", { class: "dznote strong" }, h("b", {}, "The design service is not answering"), h("p", {}, D.optsErr),
    h("p", { class: "small" }, "Everything else in SheetZero works. Start a design from a template below.")));
  if (key && D.phase === "entry") kids.push(h("p", { class: "small" }, h("button", { type: "button", class: "link", onclick: () => { D.phase = "brief"; draw(); } }, "Fill in the fields instead")));
  return h("section", { class: "dzentry", "aria-labelledby": "dzH" }, ...kids);
}
function noKeyNote() {
  const h = X.h;
  return h("div", { class: "dznote" },
    h("b", {}, "Without an access key"),
    h("p", {}, "The sentence box and the AI room list need an access key. The fields and the standard room list work without one: the standard list is written by SheetZero's own code from the fields."),
    h("p", { class: "small" }, "For test credits write to ", X.mailLink(), "."),
    h("details", { class: "dzkey" }, h("summary", {}, "I have an access key"), keyForm()));
}
function keyForm() {
  const h = X.h;
  const f = h("input", { type: "password", autocomplete: "off", spellcheck: "false", placeholder: "Paste the access key", "aria-label": "Access key" });
  return h("form", { class: "row", onsubmit: async ev => {
    ev.preventDefault();
    if (!f.value.trim()) return;
    try {
      await X.api("/api/assist/key", "POST", { key: f.value.trim() });
      f.value = "";
      D.opts = await X.api("/api/design/options");
      D.roomList = D.opts.key ? "ai" : "standard";
      X.toast("Access key saved on this computer.");
      draw();
    } catch (e) { X.toast(e.message); }
  } }, f, h("button", { class: "btn" }, "Save"));
}
function noSolverNote() {
  const h = X.h, raw = String(D.opts.install_hint || ""), m = raw.match(/(python[^()]*?requirements[\w.-]*\.txt)/), hint = m ? m[1].trim() : "";
  return h("div", { class: "dznote strong" },
    h("b", {}, "The layout library is not installed"),
    h("p", {}, "Designing from a brief needs it. Every other part of SheetZero works without it: templates, the live 3D model, drawings, quantities, checks and the Blender build."),
    hint ? h("p", { class: "small" }, "To install it, run this in the SheetZero folder, then start the app again:") : null,
    hint ? h("pre", { class: "dzcode" }, hint) : raw ? h("p", { class: "small" }, raw) : null);
}
function other() {
  const h = X.h;
  return h("section", { class: "dzother", "aria-label": "Other ways to start" },
    h("h2", {}, "Or start from a template"),
    h("p", { class: "muted" }, "A house, a house on a 30 by 40 ft plot, a walk-up block, a flyover, a truss bridge or a cable-stayed bridge. Each is a full design you can resize and edit."),
    h("button", { class: "btn", onclick: X.openNew }, "New design"),
    h("p", { class: "small muted" }, "These are concept models to explain an idea. They are not construction drawings."));
}

async function designFromText() {
  const text = (D.text || "").trim();
  if (D.busy) return;
  if (!text) { X.toast("Write a sentence about your house first, or use the example."); document.getElementById("dzText").focus(); return; }
  D.busy = true; D.err = null; D.result = null; D.read = { seconds: null, t0: performance.now() };
  D.phase = "running"; D.jobView = null; D.job = null; D.briefOpen = false;
  draw(); tick(); showStages();
  try {
    const r = await X.api("/api/design/understand", "POST", { text });
    if (!document.getElementById("dz")) { D.busy = false; return; }
    D.brief = r.brief; D.understood = r.understood || []; D.unsure = r.unsure || [];
    const pu = (r.brief && r.brief.plot && r.brief.plot.unit) || "";
    if (/^f/i.test(pu) && !ft()) X.setUnits("ft");
    else if (/^m/i.test(pu) && ft()) X.setUnits("m");
    D.read = { seconds: r.seconds, usd: r.usd, model: r.model };
  } catch (e) {
    D.busy = false; D.read = null; D.phase = "brief"; D.err = e.message;
    stopTick(); draw();
    return;
  }
  await startJob();
}

// ---------------------------------------------------------------- 2. the brief as fields
// regions first, then "My own setbacks" and "None"; every region says it is not verified
function ruleSets() {
  const all = (D.opts && D.opts.rule_sets) || [];
  const regions = all.filter(p => p.id !== "custom" && p.id !== "none").sort((a, b) => a.name.localeCompare(b.name));
  const own = all.find(p => p.id === "custom"), none = all.find(p => p.id === "none");
  return [...regions.map(p => ({ ...p, region: p.kind !== "not a region", unverified: !p.verified })),
    { ...(own || { id: "custom" }), name: "My own setbacks", note: "Type the four setbacks from your plot papers.", region: false },
    { ...(none || { id: "none" }), name: "None", note: "No setbacks: the whole plot may be built on.", region: false }];
}
function packNote(p) {
  const h = X.h;
  if (!p) return "";
  return p.region ? [h("b", {}, p.unverified ? "Not verified against the official text. " : ""), "Setbacks are read from this rule set by plot size and road width."] : p.note || "";
}
function packChanged(id) {
  const note = document.getElementById("dzPackNote");
  if (note) note.replaceChildren(...[packNote(packOf(id))].flat());
  for (const f of document.querySelectorAll("#dzBrief .dzsb")) f.hidden = id !== "custom";
}
function packOf(id) { return ruleSets().find(p => p.id === id); }
const mmOf = v => { const n = parseFloat(String(v ?? "")); return Number.isFinite(n) ? n : null; };
function briefPanel() {
  const h = X.h, b = D.brief, o = D.opts || {};
  const from = new Set((D.understood || []).map(u => u.field));
  const tag = f => from.has(f) ? h("span", { class: "dzfrom", title: "Read from your sentence" }, "from your sentence") : null;
  const plot = b.plot || {}, pu = plot.unit || b.unit || "m";
  const lenInput = (name, m, label, extra = {}) => h("input", { name, value: showLen(m), "data-len": "1", inputmode: ft() ? "text" : "decimal",
    "aria-label": label, ...extra });
  const sel = (name, pairs, v, label) => h("select", { name, "aria-label": label }, pairs.map(([k, l]) => h("option", { value: k, selected: String(v) === String(k) }, l)));
  const num = (name, v, min, max, label) => h("input", { name, type: "number", min, max, step: 1, value: v ?? "", "aria-label": label });
  const roomsAsked = new Map((b.rooms || []).map(r => [r.type, r]));
  const types = (o.room_types && o.room_types.length ? o.room_types : Object.keys(ROOM_WORDS)).filter(t => t !== "passage");
  const pack = (b.rules && b.rules.pack) || "none";
  const sb = (b.rules && b.rules.setbacks) || {};
  const sbu = sb.unit || "m";
  const packs = ruleSets();
  const packNow = packOf(pack);
  const units = h("div", { class: "row" }, h("span", { class: "small muted" }, "Units"), X.unitSwitch(() => { const nb = readForm(); if (nb) D.brief = nb; draw(); }));

  const form = h("form", { class: "dzbrief", id: "dzBrief", onsubmit: ev => { ev.preventDefault(); designFromFields(); },
    onchange: ev => { if (ev.target.name === "pack") packChanged(ev.target.value); } },
    h("fieldset", {}, h("legend", {}, "Plot"),
      h("label", { class: "field" }, h("span", {}, "Width", ft() ? "" : ", m", tag("plot")), lenInput("plot_w", metres(plot.width, pu), "Plot width")),
      h("label", { class: "field" }, h("span", {}, "Depth", ft() ? "" : ", m"), lenInput("plot_d", metres(plot.depth, pu), "Plot depth")),
      h("label", { class: "field" }, h("span", {}, "Road on the", tag("facing")), sel("facing", SIDES, b.facing || "E", "Road on the")),
      h("label", { class: "field" }, h("span", {}, "Road width", ft() ? "" : ", m", tag("road_width")), lenInput("road", metres(b.road_width, b.unit || "m") ?? 9, "Road width"))),
    h("fieldset", {}, h("legend", {}, "Rooms"),
      h("label", { class: "field" }, h("span", {}, "Floors", tag("floors")), sel("floors", [[1, "Ground only"], [2, "Ground plus one"]], b.floors || 1, "Floors")),
      h("label", { class: "field" }, h("span", {}, "Bedrooms", tag("bedrooms")), num("bedrooms", b.bedrooms ?? 2, 0, 6, "Bedrooms")),
      h("label", { class: "field" }, h("span", {}, "Toilets", tag("toilets")), num("toilets", b.toilets ?? 2, 1, 6, "Toilets")),
      h("div", { class: "field full" }, h("span", {}, "Also", tag("rooms")),
        h("div", { class: "dzrooms" }, types.map(t => {
          const on = roomsAsked.has(t);
          return h("label", { class: "dzroom" }, h("input", { type: "checkbox", name: "room", value: t, checked: on }), ROOM_WORDS[t] || t,
            t === "parking" ? h("select", { name: "cars", "aria-label": "Cars", class: "dzcars" },
              [1, 2, 3].map(n => h("option", { value: n, selected: (roomsAsked.get("parking") || {}).cars === n }, plural(n, "car")))) : null);
        })))),
    h("fieldset", {}, h("legend", {}, "Rules"),
      h("label", { class: "field full" }, h("span", {}, "Rule set", tag("rules")),
        h("select", { name: "pack", "aria-describedby": "dzPackNote" }, packs.map(p => h("option", { value: p.id, selected: p.id === pack },
          p.region && p.unverified ? `${p.name}, not verified` : p.name)))),
      h("p", { class: "hint", id: "dzPackNote" }, packNote(packNow)),
      ["front", "rear", "left", "right"].map(k => h("label", { class: "field dzsb", hidden: pack !== "custom" }, h("span", {}, `${k[0].toUpperCase() + k.slice(1)} setback`, ft() ? "" : ", m"),
        lenInput("sb_" + k, metres(sb[k], sbu) ?? 1, `${k} setback`))),
      h("label", { class: "field" }, h("span", {}, "Outside walls, mm"), num("wall_out", mmOf(b.walls && b.walls.outer) || (o.walls_mm && o.walls_mm.outer) || 230, 50, 400, "Outside wall thickness in millimetres")),
      h("label", { class: "field" }, h("span", {}, "Inside walls, mm"), num("wall_in", mmOf(b.walls && b.walls.inner) || (o.walls_mm && o.walls_mm.inner) || 115, 50, 400, "Inside wall thickness in millimetres")),
      h("label", { class: "check" }, h("input", { type: "checkbox", name: "mins", checked: b.min_sizes !== "off" }),
        "Keep rooms at or above the minimum sizes", tag("min_sizes")),
      o.min_sizes && o.min_sizes.name ? h("p", { class: "hint" }, o.min_sizes.name + (o.min_sizes.status ? `, ${o.min_sizes.status}.` : ".")) : null,
      h("div", { class: "field full" }, h("span", { id: "dzVastuL" }, "Vastu", tag("vastu")),
        h("div", { class: "seg", role: "radiogroup", "aria-labelledby": "dzVastuL" }, (o.vastu_levels || ["none", "prefer", "strict"]).map(id => ({ id, name: { none: "Off", prefer: "Prefer", strict: "Strict" }[id] || id })).map(v =>
          h("label", { class: "segr" }, h("input", { type: "radio", name: "vastu", value: v.id, checked: (b.vastu || "none") === v.id }), h("span", {}, v.name)))))),
    roomListChoice(),
    D.err ? h("div", { class: "dznote strong", role: "alert" }, h("b", {}, "Not designed"), h("p", {}, D.err)) : null,
    h("div", { class: "row dzgo" },
      h("button", { class: "btn primary big", disabled: D.busy || (o.solver === false) }, D.busy ? "Designing" : D.phase === "result" ? "Design again" : "Design"),
      h("span", { class: "small muted" }, "Concept only, not for construction.")));
  const head = [null,
    h("p", { class: "muted small" }, D.understood.length ? "This is what SheetZero read. Correct anything that is wrong, then design again." : "Change any field, then press Design.")];
  if (D.read && D.read.model && D.understood.length) head.push(h("p", { class: "small muted" },
    `Read by ${D.read.model} in ${secs(D.read.seconds)}, cost ${usd(D.read.usd)}.`));
  if (D.unsure && D.unsure.length) head.push(h("div", { class: "dznote" }, h("b", {}, "Please check"), h("ul", {}, D.unsure.map(u => h("li", {}, u)))));
  const box = h("details", { class: "dzcard dzbriefbox", open: D.briefOpen !== false, ontoggle: ev => { D.briefOpen = ev.currentTarget.open; } },
    h("summary", {}, h("span", { class: "dzsumh" }, D.understood.length ? "Your brief" : "The brief"),
      h("span", { class: "dzsuml" }, briefLine()), h("span", { class: "dzsumx", "aria-hidden": "true" }, h("span", { class: "c" }, "Change"), h("span", { class: "o" }, "Close"))),
    h("div", { class: "dzhead" }, h("div", {}, ...head.slice(1)), units), form);
  return box;
}
function briefLine() {
  const b = D.brief || {}, p = b.plot || {}, pu = p.unit || "m";
  const w = metres(p.width, pu), d = metres(p.depth, pu);
  const plot = w && d ? (ft() ? `${X.fmtFtIn(w)} x ${X.fmtFtIn(d)}` : `${r2(w)} x ${r2(d)} m`) + " plot" : "plot not set";
  const side = (SIDES.find(x => x[0] === b.facing) || [, "?"])[1];
  const pk = packOf((b.rules || {}).pack);
  const rooms = (b.rooms || []).map(r => (ROOM_WORDS[r.type] || r.type).toLowerCase());
  return [plot, `road on the ${side.toLowerCase()}`, b.floors === 2 ? "ground plus one" : "ground only", plural(b.bedrooms || 0, "bedroom"),
    plural(b.toilets || 1, "toilet"), ...rooms, pk ? (pk.id === "none" ? "no setbacks" : pk.id === "custom" ? "my own setbacks" : `${pk.name.split(" (")[0]} rules`) : "no setbacks", `Vastu ${b.vastu || "none"}`].join(", ");
}
function roomListChoice() {
  const h = X.h, o = D.opts || {}, key = !!o.key;
  const opt = (id, title, note, disabled) => h("label", { class: "dzpick" + (disabled ? " off" : "") },
    h("input", { type: "radio", name: "roomlist", value: id, checked: D.roomList === id, disabled, onchange: () => { D.roomList = id; } }),
    h("span", {}, h("b", {}, title), h("span", { class: "small muted" }, note)));
  return h("fieldset", { class: "dzlist" }, h("legend", {}, "Room list"),
    opt("standard", "Standard room list", "Written by SheetZero's own code from the fields. No model, no cost.", false),
    opt("ai", "AI room list (experimental)", key ? `Written by ${D.model || "the model"}, then checked by SheetZero. On small plots it often does not fit yet; SheetZero then falls back to the standard list and says so. A small model cost.` : "Needs an access key.", !key));
}
function readForm() {
  const f = document.getElementById("dzBrief");
  if (!f) return D.brief;
  const b = structuredClone(D.brief), el = n => f.elements[n];
  let bad = false;
  const len = n => { const i = el(n); i.classList.remove("badval"); const v = readLen(i.value); if (v === null || Number.isNaN(v)) { i.classList.add("badval"); bad = true; } return v; };
  const pw = len("plot_w"), pd = len("plot_d"), road = len("road");
  if (bad) { X.toast(ft() ? "A marked field is not a length. Write it like 30' or 32' 6\"." : "A marked field is not a number of metres."); return null; }
  const p = lenOut(pw), q = lenOut(pd);
  b.plot = { ...(b.plot || {}), width: p.value, depth: q.value, unit: p.unit };
  b.facing = el("facing").value;
  b.road_width = lenOut(road);
  b.floors = +el("floors").value;
  b.stair = b.floors === 2 ? (b.stair && b.stair !== "none" ? b.stair : "inside") : "none";
  b.bedrooms = Math.max(0, Math.min(6, Math.round(+el("bedrooms").value || 0)));
  b.toilets = Math.max(1, Math.min(6, Math.round(+el("toilets").value || 1)));
  const prev = new Map((b.rooms || []).map(r => [r.type, r]));
  b.rooms = [...f.querySelectorAll("input[name=room]:checked")].map(i => {
    const r = { ...(prev.get(i.value) || {}), type: i.value };
    if (i.value === "parking") r.cars = +el("cars").value || 1;
    return r;
  });
  const pack = el("pack").value;
  b.rules = { ...(b.rules || {}), pack };
  if (pack === "custom") {
    {
      const s = {};
      for (const k of ["front", "rear", "left", "right"]) s[k] = len("sb_" + k);
      if (bad) { X.toast("A setback is not a length."); return null; }
      const u = ft() ? "ft" : "m";
      b.rules.setbacks = Object.fromEntries([...Object.entries(s).map(([k, v]) => [k, r2(u === "ft" ? v / FT : v)]), ["unit", u]]);
    }
  } else delete b.rules.setbacks;
  b.walls = { outer: +el("wall_out").value || 230, inner: +el("wall_in").value || 115, unit: "mm" };
  b.min_sizes = el("mins").checked ? "national" : "off";
  const v = f.querySelector("input[name=vastu]:checked");
  b.vastu = v ? v.value : "none";
  const rl = f.querySelector("input[name=roomlist]:checked");
  if (rl) D.roomList = rl.value;
  return b;
}
async function designFromFields() {
  if (D.busy) return;
  const b = readForm();
  if (!b) return;
  D.brief = b; D.read = null; D.understood = []; D.unsure = [];
  await startJob();
}

// ---------------------------------------------------------------- 3. the live stages
async function startJob() {
  const already = D.phase === "running" && document.getElementById("dzStages");
  D.busy = true; D.err = null; D.result = null; D.jobView = null; D.job = null; D.phase = "running"; D.floorPick = {}; D.seen = {};
  D.startedAt = performance.now(); D.briefOpen = false;
  if (already) {
    // straight on from reading the sentence: only the brief changes, the stages stay where the eye is
    const old = document.querySelector(".dzbriefbox"), run = document.querySelector(".dzrun");
    if (old) old.replaceWith(briefPanel());
    else if (run) run.before(briefPanel());
    tick();
  } else { draw(); tick(); showStages(); }
  try {
    const r = await X.api("/api/design/start", "POST", { brief: D.brief, room_list: D.roomList });
    D.job = r.job;
  } catch (e) {
    D.busy = false; D.phase = "brief"; D.err = e.message; D.briefOpen = true; stopTick(); draw();
    return;
  }
  poll();
}
function showStages() {
  const el = document.getElementById("dzStages");
  if (!el) return;
  updateStages();  // fill the list first, so the scroll knows its full height
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  // only as far as needed to see the whole list; the sentence stays on screen when there is room
  el.closest("section").scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "nearest" });
}
async function poll() {
  const job = D.job;
  if (!job) return;
  let v;
  try { v = await X.api("/api/design/job/" + job); }
  catch (e) {
    if (D.job !== job) return;
    D.busy = false; D.phase = "brief"; D.err = e.message; stopTick(); draw();
    return;
  }
  if (D.job !== job) return;
  D.jobView = v; D.polledAt = performance.now();
  if (v.result || ["done", "refused", "conflict", "undecided", "error"].includes(v.stage)) {
    D.result = v.result; D.busy = false; D.phase = "result"; stopTick();
    if (v.stage === "error" && !v.result) D.err = v.error || "The design stopped with an error. Try again.";
    draw();
    const t = document.getElementById("dzResH");
    if (t) {
      t.focus({ preventScroll: true });
      const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
      t.closest("section").scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "start" });
    }
    return;
  }
  updateStages();
  if (document.getElementById("dz")) setTimeout(poll, 700);
}
function tick() {
  stopTick();
  D.ticker = setInterval(updateStages, 100);
}
function stopTick() { clearInterval(D.ticker); D.ticker = null; }

// one row per stage; the running one counts up from the server's last figure, so the time on screen is real
function stageRows() {
  const v = D.jobView, rows = [], terminal = D.phase === "result";
  if (D.read !== null && D.read !== undefined && (D.read.seconds != null || D.read.t0)) {
    const done = D.read.seconds != null;
    rows.push({ id: "sentence", label: "Reading your sentence", state: done ? "done" : "run",
      seconds: done ? D.read.seconds : (performance.now() - D.read.t0) / 1000,
      note: done && D.read.model ? `${D.read.model}, ${usd(D.read.usd)}` : "" });
  }
  const got = new Map(((v && v.stages) || []).map(s => [s.id, s]));
  const res = D.result, now = performance.now();
  for (const [id, label] of STAGES) {
    const s = got.get(id);
    let state = "wait", seconds = null;
    if (s && s.done) { state = "done"; seconds = s.seconds; }
    else if (v && v.stage === id) {
      // the server adds a stage's time when it ends; until then count from when this page first saw it running
      if (!D.seen[id]) D.seen[id] = D.polledAt || now;
      state = "run"; seconds = Math.max(s ? s.seconds || 0 : 0, (now - D.seen[id]) / 1000);
    }
    else if (!v && !terminal && id === "reading" && (!D.read || D.read.seconds != null)) { state = "run"; seconds = (now - D.startedAt) / 1000; }
    if (terminal && state !== "done") state = "skip";
    rows.push({ id, label: (s && s.label) || label, state, seconds, note: stageNote(id, state, res) });
  }
  return rows;
}
function stageNote(id, state, res) {
  if (state === "skip") return "Not needed";
  if (id === "room_list") {
    if (D.roomList === "standard") return state === "wait" ? "Standard list, by code" : "Standard list, written by code";
    if (res && res.model) return `${res.model}, ${plural(res.calls || 0, "call")}, ${usd(res.usd)}`;
    return "AI room list";
  }
  if (!res || state !== "done") return "";
  if (id === "placing" && res.plans) return res.plans.length ? `${plural(res.plans.length, "plan")} found` : "";
  if (id === "checking" && res.plans && res.plans.length) {
    const n = res.plans.reduce((a, p) => a + p.checks.count, 0), f = res.plans.reduce((a, p) => a + p.checks.failures, 0);
    return `${n} checks, ${plural(f, "failure")}`;
  }
  if (id === "fit" && res.status === "refused") return "Does not fit";
  return "";
}
const SHORT = { sentence: "Sentence", reading: "Brief", fit: "Fit", room_list: "Room list", placing: "Placing", checking: "Checking", drawing: "Drawing" };
function stagesPanel() {
  const h = X.h;
  const list = h("ol", { class: "dzstages", id: "dzStages" });
  const say = h("p", { class: "sr", id: "dzSay", "aria-live": "polite" });
  queueMicrotask(updateStages);
  if (D.phase === "result") {
    // finished: one line of real times, the full list one click away
    const rows = stageRows().filter(r => r.state === "done" || r.state === "stop");
    const total = rows.reduce((a, r) => a + (r.seconds || 0), 0);
    return h("details", { class: "dzcard dzrunbox", open: !!D.stagesOpen, ontoggle: ev => { D.stagesOpen = ev.currentTarget.open; } },
      h("summary", {}, h("span", { class: "dzsumh" }, "How it was designed"),
        h("span", { class: "dztimes" }, rows.map(r => h("span", {}, SHORT[r.id] || r.label, h("b", {}, secs(r.seconds)))),
          h("span", { class: "tot" }, "Total", h("b", {}, secs(total)))),
        h("span", { class: "dzsumx", "aria-hidden": "true" }, h("span", { class: "c" }, "Details"), h("span", { class: "o" }, "Close"))),
      list, say, h("p", { class: "dztotal sr", id: "dzTotal" }));
  }
  return h("section", { class: "dzcard dzrun", "aria-labelledby": "dzRunH" },
    h("div", { class: "dzhead" }, h("h2", { id: "dzRunH" }, "Designing your house"), h("p", { class: "dztotal", id: "dzTotal" })),
    list, say);
}
let lastSaid = "";
function updateStages() {
  const list = document.getElementById("dzStages");
  if (!list) { if (!document.getElementById("dz")) stopTick(); return; }
  const h = X.h, rows = stageRows();
  // rebuild rows only when a state changes; otherwise just move the clocks
  const sig = rows.map(r => r.id + r.state + r.note).join("|");
  if (list.dataset.sig !== sig) {
    list.dataset.sig = sig;
    list.replaceChildren(...rows.map(r => h("li", { class: "dzst " + r.state, "data-id": r.id },
      h("span", { class: "mk", "aria-hidden": "true" }),
      h("span", { class: "lb" }, r.label, r.note ? h("small", {}, r.note) : null),
      h("span", { class: "tm" }, r.state === "wait" || r.state === "skip" ? "" : secs(r.seconds)),
      h("span", { class: "sr" }, { done: "done", run: "in progress", wait: "waiting", skip: "not needed", stop: "stopped" }[r.state]))));
    const run = rows.find(r => r.state === "run");
    const say = run ? run.label : D.phase === "result" ? "Finished" : "";
    if (say && say !== lastSaid) { lastSaid = say; const s = document.getElementById("dzSay"); if (s) s.textContent = say; }
  } else {
    rows.forEach((r, i) => { if (r.state === "run") list.children[i].querySelector(".tm").textContent = secs(r.seconds); });
  }
  const total = rows.reduce((a, r) => a + (r.seconds || 0), 0);
  const t = document.getElementById("dzTotal");
  if (t) t.textContent = total ? (D.phase === "result" ? "Total " : "") + secs(total) : "";
}

// ---------------------------------------------------------------- 4. the answer
function resultPanel() {
  const h = X.h, R = D.result;
  if (!R) return h("section", { class: "dzcard dzno" }, h("h2", { id: "dzResH", tabindex: "-1" }, "The design stopped"),
    h("p", {}, D.err || "No answer came back."), h("button", { class: "btn primary", onclick: designFromFields }, "Try again"));
  if (R.status === "plans" && R.plans.length) return plansPanel(R);
  if (R.status === "error") return h("section", { class: "dzcard dzno", "aria-labelledby": "dzResH" },
    h("h2", { id: "dzResH", tabindex: "-1" }, "The design stopped"),
    R.reasons && R.reasons.length ? h("ul", { class: "dzreasons" }, R.reasons.map(r => h("li", {}, r))) : h("p", {}, "No reason came back."),
    h("p", { class: "small muted" }, "Nothing was saved. Change the brief or try again."),
    h("div", { class: "dzways" }, h("button", { class: "btn", onclick: () => startJob() }, "Try again"),
      R.room_list === "ai" ? h("button", { class: "btn", onclick: () => { D.roomList = "standard"; startJob(); } }, "Use the standard room list") : null));
  const heads = { refused: "This house does not fit the plot", conflict: "Two wishes pull against each other", undecided: null };
  const t = R.status === "undecided" ? `Not decided in ${secs(R.seconds)}` : (heads[R.status] || "No plan this time");
  const intro = { refused: "Nothing was drawn, because no plan can hold every room asked for with these numbers.",
    conflict: "Each wish can be met alone, but not all of them together.",
    undecided: "SheetZero could not find a plan, or prove there is none, in the time it has. Easing the preferences usually settles it." }[R.status] || "";
  const ways = (R.ways_out || []).slice();
  if (R.status === "undecided" && !ways.length) ways.push({ label: "Try again", change: {} });
  return h("section", { class: "dzcard dzno", "aria-labelledby": "dzResH" },
    h("h2", { id: "dzResH", tabindex: "-1" }, t),
    h("p", {}, intro),
    R.reasons && R.reasons.length ? h("ul", { class: "dzreasons" }, R.reasons.map(r => h("li", {}, r))) : null,
    ways.length ? [h("h3", {}, "Ways out"), h("p", { class: "small muted" }, "Each one changes the brief and designs again.")] : null,
    ways.length ? h("div", { class: "dzways" }, ways.map(w => h("button", { class: "btn", onclick: () => wayOut(w) }, w.label))) : null);
}
async function wayOut(w) {
  const b = structuredClone(D.brief);
  for (const [k, v] of Object.entries(w.change || {})) b[k] = v && typeof v === "object" && !Array.isArray(v) && b[k] && typeof b[k] === "object" && !Array.isArray(b[k]) ? { ...b[k], ...v } : v;
  if (b.rules && b.rules.pack !== "custom") delete b.rules.setbacks;
  D.brief = b; D.read = null; D.understood = [];
  X.toast(`${w.label}: designing again`);
  await startJob();
}
function plansPanel(R) {
  const h = X.h;
  const how = R.room_list === "ai" && R.model ? `AI room list by ${R.model}, model cost ${usd(R.usd)}` : "Standard room list, no model used";
  return h("section", { class: "dzplans", "aria-labelledby": "dzResH" },
    h("div", { class: "dzhead" }, h("div", {},
      h("h2", { id: "dzResH", tabindex: "-1" }, R.plans.length === 1 ? "One plan" : `${R.plans.length} plans to pick from`),
      h("p", { class: "small muted" }, `${how}. Designed in ${secs(R.seconds)}.`))),
    h("div", { class: "dzgrid n" + R.plans.length }, R.plans.map((p, i) => planCard(p, i, R))));
}
function planCard(p, i, R) {
  const h = X.h;
  const F = floorsOf(p), pick = D.floorPick[p.id] || 0, fl = F[pick] || F[0];
  const pic = h("div", { class: "dzpic", role: F.length > 1 ? "tabpanel" : null, id: `dzPic${i}`, "aria-label": `${p.title}, ${fl.label}` });
  const zoom = h("button", { type: "button", class: "dzzoom", "aria-label": `Open the ${fl.label.toLowerCase()} plan of ${p.title} large`, onclick: () => openLarge(p, pick) }, pic);
  pic.innerHTML = fl.svg;
  const svg = pic.querySelector("svg");
  if (svg) {
    svg.removeAttribute("width"); svg.removeAttribute("height");
    svg.setAttribute("role", "img"); svg.setAttribute("aria-label", `${fl.label} plan of ${p.title}`);
    requestAnimationFrame(() => trimSvg(svg));
  }
  const tabs = F.length > 1 ? h("div", { class: "seg dztabs", role: "tablist", "aria-label": "Floor" }, F.map((f, k) =>
    h("button", { type: "button", role: "tab", "aria-selected": k === pick ? "true" : "false", "aria-controls": `dzPic${i}`, tabindex: k === pick ? "0" : "-1",
      onclick: () => { D.floorPick[p.id] = k; redrawCard(i); },
      onkeydown: ev => { if (["ArrowLeft", "ArrowRight"].includes(ev.key)) { ev.preventDefault(); D.floorPick[p.id] = (k + (ev.key === "ArrowRight" ? 1 : F.length - 1)) % F.length; redrawCard(i, true); } } },
      f.label))) : h("p", { class: "small muted dztabs" }, fl.label);
  const single = D.result && D.result.plans.length === 1;
  const c = p.checks, wide = single || !!D.wide[p.id];
  return h("article", { class: "dzplan" + (wide ? " wide" : ""), id: `dzPlan${i}`, "aria-labelledby": `dzPT${i}` },
    h("header", {}, h("div", { class: "dzph" }, h("h3", { id: `dzPT${i}` }, p.title),
      single ? null : h("button", { type: "button", class: "link dzwide", "aria-pressed": wide ? "true" : "false", onclick: () => { D.wide[p.id] = !wide; redrawCard(i); document.querySelector(`#dzPlan${i} .dzwide`).focus(); } },
        wide ? "Back to three side by side" : "Open full width")),
      h("p", { class: "dznums" }, h("span", {}, "Built", h("b", {}, area(p.built_up_m2))),
        h("span", {}, "Footprint", h("b", {}, ft() ? p.footprint_m.map(x => X.fmtFtIn(x)).join(" x ") : p.footprint_m.map(x => x.toFixed(2)).join(" x ") + " m")))),
    h("div", { class: "dzpicbox" }, tabs, zoom, h("p", { class: "small muted dzhint" }, "Tap the plan to see it large.")),
    h("div", { class: "dzinfo" },
    fl.plot ? h("p", { class: "small muted" }, "The plot with its setback lines and the road. Room sizes are on the floor tabs.") : h("table", { class: "dzrt" }, h("caption", { class: "sr" }, `Clear room sizes, ${fl.label}`),
      h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Room"), h("th", { scope: "col", class: "num" }, "Clear size"), h("th", { scope: "col", class: "num" }, "Area"))),
      h("tbody", {}, fl.rooms.filter(r => r.type !== "stair").map(r => h("tr", {}, h("td", {}, r.name),
        h("td", { class: "num" }, `${mm2(r.clear_w_mm)} x ${mm2(r.clear_d_mm)}`), h("td", { class: "num" }, area(r.clear_area_m2)))))),
    p.facts && p.facts.length ? h("ul", { class: "dzfacts" }, p.facts.map(f => h("li", {}, f))) : null,
    p.relaxed ? h("p", { class: "dznote" }, h("b", {}, "Relaxed: "), p.relaxed) : null,
    // what the app's own rules will say about this house once it is a project, in the same words
    (p.warnings && p.warnings.length) || (p.window_short && p.window_short.length) ? h("div", { class: "dznote dzwarn" },
      h("b", {}, "The app's guidelines will note"),
      h("ul", {}, [...(p.window_short || []).map(n => `${n}: its outside wall is too short for windows of 10% of its floor.`),
        ...(p.warnings || []).map(w => typeof w === "string" ? w : `${w.where ? w.where + ": " : ""}${w.msg}`)].map(t => h("li", {}, t)))) : null,
    h("details", { class: "dzchecks" },
      h("summary", {}, `Checked against the rules listed: ${plural(c.count, "check")}, ${plural(c.failures, "failure")}`),
      h("ul", {}, c.list.map(k => h("li", { class: k.pass ? "ok" : "bad" }, h("b", {}, k.label), h("span", { class: "small muted" }, k.detail))))),
    h("p", { class: "dzmeta" }, h("span", {}, `Placed in ${secs(p.solver_seconds)}`),
      R.room_list === "ai" && R.usd ? h("span", {}, `Model cost ${usd(R.usd)} for all plans`) : h("span", {}, "No model cost")),
    h("p", { class: "small muted dzconcept" }, "Concept only, not for construction."),
    h("button", { class: "btn primary", onclick: ev => usePlan(p, ev.currentTarget) }, "Use this plan")));
}
// the plan large, over the page; Escape or the button closes it
function openLarge(p, k) {
  const h = X.h;
  let pick = k;
  const F = floorsOf(p);
  const pic = h("div", { class: "dzbigpic" });
  const tabs = h("div", { class: "seg dztabs", role: "group", "aria-label": "Floor" });
  const show = () => {
    const fl = F[pick];
    pic.innerHTML = fl.svg;
    const svg = pic.querySelector("svg");
    if (svg) { svg.removeAttribute("width"); svg.removeAttribute("height"); svg.setAttribute("role", "img"); svg.setAttribute("aria-label", `${fl.label} plan of ${p.title}`); requestAnimationFrame(() => trimSvg(svg)); }
    tabs.replaceChildren(...(F.length > 1 ? F.map((f, j) => h("button", { type: "button", "aria-selected": j === pick ? "true" : "false",
      onclick: () => { pick = j; show(); } }, f.label)) : []));
  };
  const dlg = h("dialog", { class: "dzbig", "aria-label": `${p.title}, plan` },
    h("div", { class: "dzbighead" }, h("b", {}, p.title), tabs, h("button", { type: "button", class: "btn", onclick: () => dlg.close() }, "Close")), pic);
  dlg.addEventListener("close", () => dlg.remove());
  document.body.append(dlg);
  show();
  dlg.showModal();
}
// The cards' pictures are the app's own plan drawings, one per floor, and the site plan as a "Plot" tab.
function floorsOf(p) { return FLOORS(p); }
const FLOORS = p => [...p.floors, ...(p.plot_svg ? [{ level: "plot", label: "Plot", svg: p.plot_svg, rooms: [], plot: true }] : [])];
// fit the view to what is drawn, so the plan fills its card instead of a page of white
function trimSvg(svg) {
  if (!svg.isConnected) return;
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const el of svg.children) {
    if (el.getAttribute("width") === "100%" || typeof el.getBBox !== "function") continue;
    let b;
    try { b = el.getBBox(); } catch (e) { continue; }
    if (!b.width && !b.height) continue;
    x0 = Math.min(x0, b.x); y0 = Math.min(y0, b.y); x1 = Math.max(x1, b.x + b.width); y1 = Math.max(y1, b.y + b.height);
  }
  if (!Number.isFinite(x0)) return;
  const m = 8;
  svg.setAttribute("viewBox", `${x0 - m} ${y0 - m} ${x1 - x0 + 2 * m} ${y1 - y0 + 2 * m}`);
}
function redrawCard(i, focusTab) {
  const R = D.result, old = document.getElementById(`dzPlan${i}`);
  if (!old) return;
  const card = planCard(R.plans[i], i, R);
  old.replaceWith(card);
  if (focusTab) { const t = card.querySelector('[role=tab][aria-selected=true]'); if (t) t.focus(); }
}
async function usePlan(p, btn) {
  const b = D.brief || {}, pl = b.plot || {};
  const name = `House on ${pl.width} x ${pl.depth} ${pl.unit || "m"} plot, ${p.title.split(",")[0].toLowerCase()}`;
  btn.disabled = true; btn.textContent = "Making the project";
  try {
    const r = await X.api("/api/design/use", "POST", { job: D.job, plan: p.id, name });
    localStorage.setItem("sz.designed." + r.project, "new");
    if (r.look && r.look.name) localStorage.setItem("sz.look." + r.project, r.look.name);
    await X.openProject(r.project, "model");
    window.scrollTo(0, 0);
  } catch (e) {
    btn.disabled = false; btn.textContent = "Use this plan";
    X.toast(e.message);
  }
}
