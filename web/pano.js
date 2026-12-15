// A 360 viewer for the room pictures Blender makes (equirectangular, 2 to 1). Drag to look all the way round, wheel or
// two fingers to zoom, marks on the doors step to the next room's picture. panos.json (written by the engine) gives each
// picture's room, camera point, the direction seen at the middle of the picture, and its doors.
//
// The picture is drawn on the inside of a sphere by a small shader that works out the picture's (u, v) from the view
// direction, so the mapping is exact and does not depend on how three.js stores a background:
//   u = 0.5 looks along the picture's centre_yaw; u grows to the right (turning clockwise seen from above); v = 1 is up.
import * as THREE from "three";
import { placeAll } from "./editor.js";
import { roomName } from "./inside.js";

const VERT = `varying vec3 vDir;
void main() { vDir = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;
const FRAG = `uniform sampler2D map; varying vec3 vDir;
void main() {
  vec3 d = normalize(vDir);
  float u = atan(d.z, d.x) * 0.15915494 + 0.5;
  float v = asin(clamp(d.y, -1.0, 1.0)) * 0.31830989 + 0.5;
  gl_FragColor = texture2D(map, vec2(u, v));
  #include <colorspace_fragment>
}`;

// panos.json as the engine writes it ({rooms: [{room, storey, file, camera, yaw_deg, doors: [{id, to, u, v}]}]}) or as
// first agreed ({panos: [{id, room, storey, file, camera, centre_yaw, doors: [{at, to, to_room}]}]}), in one form:
// {id, room, storey, file, camera, yaw, doors: [{dir: [u, v] or at, to: id or null, label}]}
export function normalise(d) {
  const list = ((d && (d.panos || d.rooms)) || []).filter(q => q && q.file);
  const id = q => q.id || `${q.storey}:${q.room}`;
  const out = list.map(q => ({ id: id(q), room: roomName(q.room || q.id), storey: q.storey, file: q.file, camera: q.camera, type: q.type,
    yaw: Number(q.centre_yaw ?? q.yaw_deg ?? 0), raw: q }));
  for (const q of out) {
    q.doors = (q.raw.doors || []).map(dr => {
      const to = dr.to;
      let target = null, label = roomName(dr.to_room || (typeof to === "string" ? to : "") || "Door");
      if (typeof to === "string" && to) {
        target = out.find(x => x.id === to) || out.find(x => x.raw.room === to && x.storey === q.storey) || null;
        if (/^stair$/i.test(to)) {
          // the stair leads to the picture on another storey that also has a door to the stair
          target = out.find(x => x.storey !== q.storey && (x.raw.doors || []).some(e => /^stair$/i.test(e.to || ""))) || null;
          const up = target && target.camera && q.camera ? target.camera[2] > q.camera[2] : true;
          label = target ? (up ? "Up the stair: " : "Down the stair: ") + target.room : "Stair";
        }
        if (/^outside$/i.test(to)) label = "Outside";
      }
      return { uv: dr.u != null && dr.v != null ? [Number(dr.u), Number(dr.v)] : null, at: dr.at || null, target, label };
    }).filter(dr => dr.uv || (dr.at && q.camera));
  }
  return out;
}

// The direction of a place in the picture, in the viewer's frame: u across (0.5 the middle), v down from the top.
export function uvDir(u, v) {
  const a = (u - 0.5) * 2 * Math.PI, e = (0.5 - v) * Math.PI;
  return new THREE.Vector3(Math.cos(e) * Math.cos(a), Math.sin(e), Math.cos(e) * Math.sin(a));
}

// The direction of a point seen from the camera, in the viewer's frame: three.js +x is the picture's middle, y is up.
export function viewDir(camera, at, centreYawDeg) {
  const dx = at[0] - camera[0], dy = at[1] - camera[1], dz = (at[2] ?? camera[2]) - camera[2];
  const a = Math.atan2(dy, dx) - THREE.MathUtils.degToRad(centreYawDeg || 0);
  const e = Math.atan2(dz, Math.hypot(dx, dy));
  return new THREE.Vector3(Math.cos(e) * Math.cos(a), Math.sin(e), -Math.cos(e) * Math.sin(a));
}

export function openPano(el, opt = {}) {
  const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: !!opt.keepBuffer });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  el.prepend(renderer.domElement);
  const canvas = renderer.domElement;
  canvas.style.touchAction = "none";
  const scene = new THREE.Scene();
  const cam = new THREE.PerspectiveCamera(75, 1, 0.1, 100);
  const mat = new THREE.ShaderMaterial({ uniforms: { map: { value: null } }, vertexShader: VERT, fragmentShader: FRAG, side: THREE.BackSide, depthWrite: false });
  const sphere = new THREE.Mesh(new THREE.SphereGeometry(50, 64, 32), mat);
  scene.add(sphere);
  const marks = document.createElement("div");
  marks.className = "waymarks";
  el.append(marks);
  const loader = new THREE.TextureLoader();
  let cur = null, yaw = 0, pitch = 0, alive = true, tex = null;

  const look = () => { const c = Math.cos(pitch); return new THREE.Vector3(c * Math.cos(yaw), Math.sin(pitch), c * Math.sin(yaw)); };

  function show(p, keepLook) {
    if (!p) return;
    cur = p;
    if (!keepLook) { yaw = 0; pitch = -0.08; }
    const t = loader.load(opt.url(p.file), () => { if (opt.onLoad) opt.onLoad(p); }, undefined, () => { if (opt.onError) opt.onError(p); });
    t.colorSpace = THREE.SRGBColorSpace;
    t.generateMipmaps = false;
    t.minFilter = THREE.LinearFilter;
    t.wrapS = THREE.RepeatWrapping;
    if (tex) tex.dispose();
    tex = t;
    mat.uniforms.map.value = t;
    marks.replaceChildren();
    for (const d of p.doors || []) {
      const target = d.target;
      const b = document.createElement("button");
      b.type = "button";
      b.className = "waymark" + (target ? "" : " nopic");
      b.textContent = d.label;
      b.title = target ? "Step to " + target.room : (d.label === "Outside" ? "Outside: no 360 picture" : "No 360 picture of this room");
      b.disabled = !target;
      if (target) b.addEventListener("click", ev => { ev.stopPropagation(); go(target, d); });
      b._dir = (d.uv ? uvDir(d.uv[0], d.uv[1]) : viewDir(p.camera, d.at, p.yaw)).multiplyScalar(10);
      marks.append(b);
    }
    if (opt.onRoom) opt.onRoom(p);
  }
  // stepping through a door: turn to face the way we walked, then show the next room facing on
  function go(next, door) {
    const away = door.uv ? uvDir(door.uv[0], door.uv[1]) : viewDir(cur.camera, door.at, cur.yaw);
    const yawWorld = Math.atan2(-away.z, away.x) + THREE.MathUtils.degToRad(cur.yaw || 0);   // the door's direction in plan
    show(next, true);
    yaw = -(yawWorld - THREE.MathUtils.degToRad(next.yaw || 0));
    pitch = -0.08;
  }

  const pts = new Map();
  let pinch = null;
  canvas.addEventListener("pointerdown", ev => {
    pts.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
    canvas.setPointerCapture(ev.pointerId);
    if (pts.size === 2) { const [a, b] = [...pts.values()]; pinch = { d: Math.hypot(a.x - b.x, a.y - b.y), fov: cam.fov }; }
  });
  canvas.addEventListener("pointermove", ev => {
    if (!pts.has(ev.pointerId)) return;
    const p = pts.get(ev.pointerId), dx = ev.clientX - p.x, dy = ev.clientY - p.y;
    pts.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
    if (pts.size >= 2 && pinch) {
      const [a, b] = [...pts.values()];
      cam.fov = Math.min(95, Math.max(30, pinch.fov * pinch.d / Math.max(Math.hypot(a.x - b.x, a.y - b.y), 1)));
      cam.updateProjectionMatrix();
      return;
    }
    const k = THREE.MathUtils.degToRad(cam.fov) / Math.max(el.clientHeight, 1);
    yaw -= dx * k;
    pitch = Math.max(-1.45, Math.min(1.45, pitch + dy * k));
  });
  const lift = ev => { pts.delete(ev.pointerId); if (pts.size < 2) pinch = null; };
  canvas.addEventListener("pointerup", lift);
  canvas.addEventListener("pointercancel", lift);
  canvas.addEventListener("wheel", ev => { ev.preventDefault(); cam.fov = Math.min(95, Math.max(30, cam.fov + Math.sign(ev.deltaY) * 5)); cam.updateProjectionMatrix(); }, { passive: false });
  // arrow keys turn the view, for people who do not drag
  canvas.tabIndex = 0;
  canvas.setAttribute("aria-label", "360 picture of the room. Drag or use the arrow keys to look round.");
  canvas.addEventListener("keydown", ev => {
    const step = 0.12;
    if (ev.key === "ArrowLeft") yaw -= step; else if (ev.key === "ArrowRight") yaw += step;
    else if (ev.key === "ArrowUp") pitch = Math.min(1.45, pitch + step); else if (ev.key === "ArrowDown") pitch = Math.max(-1.45, pitch - step);
    else return;
    ev.preventDefault();
  });

  function fit() {
    const w = el.clientWidth, h = el.clientHeight;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    cam.aspect = w / h; cam.updateProjectionMatrix();
  }
  const ro = new ResizeObserver(fit);
  ro.observe(el);
  fit();
  (function loop() {
    if (!alive) return;
    cam.lookAt(look());
    renderer.render(scene, cam);
    placeAll(marks, el, cam, b => b._dir);
    requestAnimationFrame(loop);
  })();
  if (opt.panos && opt.panos.length) show(opt.panos.find(p => p.id === opt.start) || opt.panos[0]);
  return {
    show: id => show((opt.panos || []).find(p => p.id === id)),
    get current() { return cur; },
    turn(dyaw, dpitch = 0) { yaw += dyaw; pitch = Math.max(-1.45, Math.min(1.45, pitch + dpitch)); },
    dispose() {
      alive = false; ro.disconnect(); if (tex) tex.dispose(); mat.dispose(); sphere.geometry.dispose(); renderer.dispose(); canvas.remove(); marks.remove();
    },
  };
}
