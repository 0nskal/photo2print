// One continuous shot, driven by the scrollbar. Times are in units, a unit is UNIT screens of scroll.
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";

const $ = (s) => document.querySelector(s), $$ = (s) => [...document.querySelectorAll(s)];
const root = document.documentElement, base = new URL(".", import.meta.url);
const calm = matchMedia("(prefers-reduced-motion: reduce)"), small = matchMedia("(max-width: 900px)");
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v)), mix = (a, b, p) => a + (b - a) * p;
const part = (t, a, b) => { const p = clamp((t - a) / (b - a)); return calm.matches ? Math.round(p) : p; };
const soft = (p) => p * p * (3 - 2 * p), out = (p) => 1 - (1 - p) ** 3;

// ---------- the download button ----------
// The address always leads to the newest installer. This only adds its number and size.
$$("[data-to]").forEach((a) => a.addEventListener("click", () => { try { localStorage.lang = a.dataset.to; } catch { /* private window */ } }));
const phone = /iPhone|iPad|iPod|Android/.test(navigator.userAgent);
if (phone) {
  // nothing to install on a phone, so the button sends the page to a computer instead
  root.classList.add("phone");
  $$("[data-get]").forEach((a) => {
    const label = a.querySelector("span"), text = a.dataset.send;
    label.textContent = text;
    a.href = location.href.split("#")[0];
    a.addEventListener("click", async (e) => {
      e.preventDefault();
      const url = location.href.split("#")[0];
      try {
        if (navigator.share) { await navigator.share({ title: "Unflat", url }); return; }
        await navigator.clipboard.writeText(url);
        label.textContent = a.dataset.copied;
        setTimeout(() => { label.textContent = text; }, 2500);
      } catch { /* the visitor closed the share sheet */ }
    });
  });
} else {
  const agent = navigator.userAgentData, mac = /mac/i.test(agent?.platform || navigator.platform);
  const link = (os) => $(`[data-os=${os}]`).href;
  let mine = mac ? "mac_arm" : "win", release;
  const offer = () => {
    $$("[data-get]").forEach((a) => {
      a.href = link(mine);
      if (mac && a.dataset.mac) a.querySelector("span").textContent = a.dataset.mac;
    });
    $$("[data-os]").forEach((a) => { a.hidden = a.dataset.os === mine; });
    const file = release?.assets.find((a) => link(mine).endsWith(`/${a.name}`));
    if (file) $$("[data-meta]:not(.said)").forEach((p) => { p.textContent = p.dataset.meta.replace("{version}", release.tag_name.replace(/^v/, "")).replace("{size}", Math.round(file.size / 1048576)); });
  };
  if (mac) {
    root.classList.add("mac");
    // Safari does not tell Intel from Apple Silicon, Chrome does
    agent?.getHighEntropyValues?.(["architecture"]).then((v) => { if (v.architecture === "x86") { mine = "mac_intel"; offer(); } }).catch(() => {});
  }
  offer();
  // the system will object to an unsigned app, so say right away what to do about it
  $$("[data-get], [data-os]").forEach((a) => a.addEventListener("click", () => {
    const os = a.dataset.os || mine;
    $$("[data-meta]").forEach((p) => { p.textContent = os === "win" ? p.dataset.win : p.dataset.mac; p.classList.add("said"); });
  }));
  fetch("https://api.github.com/repos/0nskal/unflat/releases/latest").then((r) => (r.ok ? r.json() : null)).then((r) => { release = r; offer(); }).catch(() => {});
}

// ---------- timing ----------
const UNIT = 0.62, END = 8.75;
const CAPS = [[0.5, 1.02], [1.08, 1.98], [2.05, 3.0], [3.08, 4.02], [4.1, 4.95], [5.03, 5.85], [5.93, 6.85], [7.0, 7.98]];
const BACK = [[0.55, "#f3f5f6"], [1.0, "#8cc6ee"], [4.92, "#8cc6ee"], [5.2, "#e4e9ec"], [6.85, "#e4e9ec"], [7.1, "#1a1e22"], [7.95, "#1a1e22"], [8.3, "#d8341a"]];
// time, azimuth, elevation, height of the target, what has to fit: height and width (mm)
const CAM = [
  [0, -48, 7, 40, 112, 88], [0.5, -52, 7, 40, 112, 88], [1.02, -60, 34, 14, 128, 104], [1.75, -65, 11, 36, 108, 88],
  [2.1, -62, 8, 38, 116, 170], [2.9, -58, 8, 38, 116, 170], [3.25, -44, 16, 47, 112, 86], [3.95, -34, 12, 45, 112, 86],
  [4.25, -62, 5, 52, 150, 134], [4.9, -66, 5, 54, 150, 134], [5.2, 38, 10, 140, 150, 100], [5.9, 48, 10, 140, 150, 100],
  [6.7, 66, 6, 134, 166, 110], [7.12, -28, 24, 42, 196, 176], [7.95, -62, 16, 50, 176, 170], [8.4, -52, 7, 52, 156, 116], [9, -52, 7, 52, 156, 116],
];
const caps = $$(".caps > li"), film = $(".film"), stage = $(".stage"), intro = $(".intro"), finale = $(".finale"), dock = $(".dock"), bar = $(".nav__bar");
const typed = $$("[data-type]").map((el) => ({ el, text: el.textContent })), kg = $("[data-kg]"), sizeText = $("[data-size]"), knob = $(".slide u");
const tagSize = $(".tag--size"), tagPin = $(".tag--pin");
typed.forEach(({ el, text }) => { el.setAttribute("aria-label", text); });

// ---------- the set ----------
let renderer, scene, camera, W, H;
const things = {}, insides = [];
const plane = (n) => new THREE.Plane(new THREE.Vector3(...n), 1e6);
const low = plane([0, 1, 0]), high = plane([0, -1, 0]); // the first duck shows above the line, the second below it
const color = new THREE.Color(), RISEN = 100 / 70, HANG = 92;

function build(gltf, clip) {
  const g = new THREE.Group();
  g.add(gltf.scene);
  const meshes = [];
  gltf.scene.traverse((o) => { if (o.isMesh) meshes.push(o); });
  meshes.forEach((o) => {
    if (clip) {
      // the inside in one flat colour looks like a solid cut
      const inside = new THREE.Mesh(o.geometry, new THREE.MeshBasicMaterial({ color: o.material.color.clone().multiplyScalar(0.8), side: THREE.BackSide, clippingPlanes: [clip], polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -4 }));
      o.add(inside);
      insides.push(inside);
    }
    o.castShadow = o.receiveShadow = true;
    o.material = new THREE.MeshStandardMaterial({ color: o.material.color, roughness: 0.56, clippingPlanes: clip ? [clip] : [], clipShadows: true, shadowSide: THREE.DoubleSide });
  });
  scene.add(g);
  return g;
}

async function load() {
  renderer = new THREE.WebGLRenderer({ canvas: $("canvas"), antialias: true, alpha: true, powerPreference: "high-performance" });
  renderer.setPixelRatio(Math.min(devicePixelRatio || 1, small.matches ? 2 : 1.75));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.localClippingEnabled = true;
  scene = new THREE.Scene();
  camera = new THREE.PerspectiveCamera(26, 1, 20, 4000);
  scene.add(new THREE.HemisphereLight(0xffffff, 0xa9b4bd, 1.75));
  const key = new THREE.DirectionalLight(0xffffff, 2.2);
  key.castShadow = true;
  key.shadow.mapSize.set(2048, 2048);
  key.shadow.radius = 6;
  key.shadow.normalBias = 0.4;
  Object.assign(key.shadow.camera, { left: -190, right: 190, top: 190, bottom: -190, near: 20, far: 800 });
  scene.add(key, key.target);
  things.key = key;

  const { MeshoptDecoder } = await import(new URL("vendor/three/meshopt_decoder.module.js", base));
  const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder), glb = (n) => loader.loadAsync(new URL(`models/${n}.glb`, base).href);
  const [duck, capped, hook, heat, photo] = await Promise.all([
    glb("duck"), glb("duck-cap"), glb("hook"),
    fetch(new URL("models/hook-load.bin", base)).then((r) => r.arrayBuffer()),
    new THREE.TextureLoader().loadAsync(new URL("img/duck.webp", base).href),
  ]);
  things.duck = build(duck, low);
  things.capped = build(capped, high);
  things.cap = [3, 4].map((i) => capped.scene.getObjectByName(`part${i}`)).map((o) => ({ o, y: o.position.y, s: o.parent.getWorldScale(new THREE.Vector3()).y }));
  things.hook = build(hook);
  things.hook.position.y = HANG;
  things.heat = heated(heat);
  things.weight = weight();
  things.photo = print(photo);
  things.floor = shadowCatcher();
  things.wall = shadowCatcher();
  things.wall.rotation.x = 0;
  things.wall.position.z = -36.6;
  things.bed = bed();
  things.nozzle = nozzle();
  const line = new THREE.LineSegments(new THREE.BufferGeometry(), new THREE.LineBasicMaterial({ color: 0x14171a }));
  line.geometry.setAttribute("position", new THREE.BufferAttribute(new Float32Array([0, 0, 0, 0, 1, 0, -4, 0, 0, 4, 0, 0, -4, 1, 0, 4, 1, 0]), 3));
  scene.add(line);
  things.line = line;
}

function shadowCatcher() {
  const m = new THREE.Mesh(new THREE.PlaneGeometry(4000, 4000), new THREE.ShadowMaterial({ opacity: 0.2 }));
  m.rotation.x = -Math.PI / 2;
  m.receiveShadow = true;
  scene.add(m);
  return m;
}

function print(tex) {
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 8;
  const h = 78, w = (h * tex.image.width) / tex.image.height;
  const sheet = new THREE.Group(), turn = new THREE.Group();
  const paper = new THREE.Mesh(new THREE.BoxGeometry(w + 6, h + 6, 0.5), new THREE.MeshStandardMaterial({ color: 0xffffff, emissive: 0x6a6a6a, roughness: 0.9, transparent: true }));
  const face = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ map: tex, transparent: true, toneMapped: false }));
  paper.castShadow = true;
  paper.position.y = face.position.y = h / 2 + 3;
  face.position.z = 0.32;
  sheet.add(paper, face);
  turn.add(sheet);
  turn.rotation.y = THREE.MathUtils.degToRad(-65);
  scene.add(turn);
  return { turn, sheet, mats: [paper.material, face.material], h: h + 6 };
}

function heated(buffer) {
  const head = new DataView(buffer), n = head.getUint32(0, true), m = head.getUint32(4, true), sv = head.getFloat32(8, true), sb = head.getFloat32(12, true);
  const v = new Int16Array(buffer, 16, n * 3), b = new Int16Array(buffer, 16 + n * 6, n * 3), f = new Uint16Array(buffer.slice(16 + n * 12, 16 + n * 12 + m * 2)), q = new Uint8Array(buffer, 16 + n * 12 + m * 2, n);
  const from = new Float32Array(n * 3), way = new Float32Array(n * 3), cold = new THREE.Color("#2f3437"), hot = new Float32Array(n * 3);
  const stops = [[0, "#e9edf0"], [0.25, "#f7d9a8"], [0.6, "#ee8a4a"], [1, "#b3170b"]].map(([t, c]) => [t, new THREE.Color(c)]);
  let most = 0, tip = 0;
  for (let i = 0; i < n; i++) {
    const j = i * 3;
    from.set([v[j] * sv, v[j + 2] * sv, -v[j + 1] * sv], j);
    way.set([b[j] * sb, b[j + 2] * sb, -b[j + 1] * sb], j);
    const drop = -way[j + 1];
    if (drop > most) { most = drop; tip = j; }
    const t = q[i] / 255, k = Math.max(1, stops.findIndex((s) => s[0] >= t));
    color.lerpColors(stops[k - 1][1], stops[k][1], (t - stops[k - 1][0]) / (stops[k][0] - stops[k - 1][0]));
    hot.set([color.r, color.g, color.b], j);
  }
  const g = new THREE.BufferGeometry(), pos = new Float32Array(from), col = new Float32Array(n * 3);
  g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  g.setAttribute("color", new THREE.BufferAttribute(col, 3));
  g.setIndex(new THREE.BufferAttribute(f, 1));
  const mesh = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.6, flatShading: true }));
  mesh.castShadow = mesh.receiveShadow = true;
  mesh.position.y = HANG;
  scene.add(mesh);
  const bend = 7 / most; // far more than in reality, or nobody would see it
  return {
    mesh,
    set(k) {
      const c = clamp(k * 2.5);
      for (let i = 0; i < pos.length; i += 3) {
        for (let a = 0; a < 3; a++) pos[i + a] = from[i + a] + way[i + a] * bend * k;
        col[i] = mix(cold.r, hot[i], c); col[i + 1] = mix(cold.g, hot[i + 1], c); col[i + 2] = mix(cold.b, hot[i + 2], c);
      }
      g.attributes.position.needsUpdate = g.attributes.color.needsUpdate = true;
      return -way[tip + 1] * bend * k;
    },
  };
}

// a strap over the arm with an iron weight
function weight() {
  const g = new THREE.Group(), strap = new THREE.MeshStandardMaterial({ color: 0xd8341a, roughness: 0.7 }), iron = new THREE.MeshStandardMaterial({ color: 0x14171a, roughness: 0.45, metalness: 0.2 });
  const bit = (w, h, d, x, y, m = strap) => { const o = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), m); o.position.set(x, y, 0); g.add(o); };
  bit(45, 1.6, 9, 0, 0.8);
  bit(1.6, 38, 9, 21.7, -18); bit(1.6, 38, 9, -21.7, -18);
  bit(45, 1.6, 9, 0, -36.5);
  const body = new THREE.Mesh(new THREE.LatheGeometry([[0, -33], [15, -33], [17, -31], [17, -7], [14, -3], [5, -1], [4, 3], [0, 3]].map(([x, y]) => new THREE.Vector2(x, y)), 48), iron);
  body.position.y = -40;
  g.add(body);
  g.traverse((o) => { if (o.isMesh) o.castShadow = true; });
  g.userData.body = body;
  scene.add(g);
  return g;
}

function bed() {
  const g = new THREE.Group(), pts = [];
  for (let i = -100; i <= 100; i += 10) pts.push(i, 0, -100, i, 0, 100, -100, 0, i, 100, 0, i);
  const plate = new THREE.Mesh(new THREE.BoxGeometry(208, 3, 208), new THREE.MeshStandardMaterial({ color: 0x343b41, roughness: 0.85 }));
  plate.position.y = -1.65;
  plate.receiveShadow = true;
  g.add(plate, new THREE.LineSegments(new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(pts, 3)), new THREE.LineBasicMaterial({ color: 0x59636b })));
  scene.add(g);
  return g;
}

function nozzle() {
  const g = new THREE.Group(), steel = new THREE.MeshStandardMaterial({ color: 0xd9b36a, roughness: 0.35, metalness: 0.5 }), shell = new THREE.MeshStandardMaterial({ color: 0xf3f5f6, roughness: 0.5 });
  const tip = new THREE.Mesh(new THREE.CylinderGeometry(4.5, 0.7, 7, 24), steel), block = new THREE.Mesh(new THREE.BoxGeometry(24, 20, 20), shell), rail = new THREE.Mesh(new THREE.BoxGeometry(420, 5, 5), shell);
  tip.position.y = 3.6;
  block.position.y = 17;
  rail.position.set(0, 20, -13);
  const fan = new THREE.Mesh(new THREE.CylinderGeometry(7.5, 7.5, 0.6, 40).rotateX(Math.PI / 2), new THREE.MeshStandardMaterial({ color: 0x14171a, roughness: 0.6 }));
  fan.position.set(0, 17, 10);
  g.add(tip, block, fan);
  scene.add(g, rail);
  g.userData.rail = rail;
  return g;
}

// ---------- one frame ----------
const dark = new THREE.Color(), light = new THREE.Color(), spot = new THREE.Vector3();
function backdrop(t) {
  const i = BACK.findIndex((b) => b[0] > t);
  if (i === 0) return BACK[0][1];
  if (i < 0) return BACK.at(-1)[1];
  const [a, from] = BACK[i - 1], [b, to] = BACK[i], p = part(t, a, b);
  // blended as the eye sees it, not as light adds up
  const hex = (c, k) => parseInt(c.slice(1 + k * 2, 3 + k * 2), 16);
  return `rgb(${[0, 1, 2].map((k) => Math.round(mix(hex(from, k), hex(to, k), p))).join()})`;
}

function shoot(t) {
  let i = CAM.findIndex((k) => k[0] > t);
  if (i < 1) i = CAM.length - 1;
  const a = CAM[i - 1], b = CAM[i], p = soft(clamp((t - a[0]) / (b[0] - a[0]))), v = a.map((x, k) => mix(x, b[k], p));
  const s = small.matches, aspect = W / H, 
    ends = Math.max(1 - part(t, 0.4, 1), part(t, 8.0, 8.45)), // on a phone the first and the last words take more room
    rise = Math.max(v[4] / (s ? mix(0.6, 0.5, ends) : 0.8), v[5] / (aspect * (s ? 0.88 : 0.52)));
  const az = THREE.MathUtils.degToRad(v[1]), el = THREE.MathUtils.degToRad(v[2]), d = rise / 2 / Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
  camera.position.set(Math.sin(az) * Math.cos(el) * d, v[3] + Math.sin(el) * d, Math.cos(az) * Math.cos(el) * d);
  camera.lookAt(0, v[3], 0);
  // the action sits right of the text, or below it on a phone
  camera.setViewOffset(W, H, s ? 0 : -W * 0.2, s ? -H * mix(0.16, 0.235, ends) : -H * 0.03, W, H);
  camera.updateMatrixWorld();
  if (t > 5.17 && t < 7) things.key.position.set(-120, 330, 260); // onto the wall
  else things.key.position.set(150 * Math.cos(az) + 90 * Math.sin(az), 260, -150 * Math.sin(az) + 130 * Math.cos(az));
  return az;
}

function label(el, on, x, y, z) {
  el.classList.toggle("on", on);
  if (!on) return;
  spot.set(x, y, z).project(camera);
  el.style.transform = `translate(${((spot.x + 1) / 2) * W}px, ${((1 - spot.y) / 2) * H}px)`;
}

const stand = (g, k, axis = "y") => { g.visible = k > 0.002; g.scale[axis] = Math.max(0.002, k); };
function act(t) {
  const { duck, capped, cap, hook, heat, weight: iron, photo, floor, wall, bed: plate, nozzle: tip, line } = things;
  const az = shoot(t);

  // the photo falls flat and the duck stands up out of it; later it is back for a comparison
  const fall = soft(part(t, 0.55, 1.0)), again = part(t, 2.02, 2.28), away = part(t, 2.92, 3.08);
  const compare = t > 1.95;
  photo.turn.visible = compare ? again > 0 && away < 1 : t < 1.95;
  photo.sheet.rotation.x = compare ? -Math.PI / 2 * (1 - out(again) + soft(away)) : mix(-0.08, -Math.PI / 2, fall);
  photo.sheet.position.set(0, 0.35, compare ? 0 : (photo.h / 2) * fall);
  const side = compare ? -46 : 0;
  photo.turn.position.set(side * Math.cos(az), 0, -side * Math.sin(az));
  photo.turn.rotation.y = compare ? az : THREE.MathUtils.degToRad(-65);
  photo.mats.forEach((m) => { m.opacity = compare ? 1 : 1 - part(t, 1.55, 1.9); });

  // duck one, then duck two with the corrections, wiped in from the floor up
  const right = compare ? 53 * out(again) * (1 - soft(away)) : 0;
  const up = out(part(t, 1.02, 1.7)), wipe = soft(part(t, 2.38, 2.88)), gone = soft(part(t, 4.98, 5.16));
  const size = mix(1, RISEN, soft(part(t, 4.25, 4.85)));
  const printing = t > 6.95, layer = part(t, 7.15, 7.92);
  const drop = part(t, 3.5, 3.78);
  low.constant = -Math.min(72 * wipe, CROWN); // the head is cut under the cap, so the old crown stays until the cap covers it
  high.constant = printing ? 111 * layer : drop >= 1 ? 1e6 : Math.min(72 * wipe, CROWN);
  stand(duck, drop < 1 ? up : 0);
  stand(capped, printing ? (layer > 0 ? 1 : 0) : wipe > 0 ? 1 - gone : 0);
  if (printing) capped.scale.setScalar(RISEN); else { capped.scale.x = capped.scale.z = size; capped.scale.y *= size; }
  insides.forEach((m) => { m.visible = printing ? layer < 1 : wipe > 0 && wipe < 1; });
  [duck, capped].forEach((g) => { g.position.set(right * Math.cos(az), 0, -right * Math.sin(az)); });

  // the cap drops in
  cap.forEach(({ o, y, s }) => { o.visible = drop > 0; o.position.y = y + ((1 - drop * drop) * 85) / s; });

  // the hook grows out of the wall and takes a load
  const grow = out(part(t, 5.22, 5.5)) * (1 - soft(part(t, 6.88, 7.02))), pull = part(t, 6.0, 6.65), loaded = pull > 0 && grow === 1;
  hook.position.z = -36.5 * (1 - grow);
  stand(hook, loaded ? 0 : grow, "z");
  heat.mesh.visible = loaded;
  const sag = loaded ? heat.set(soft(pull)) : 0;
  const arrive = out(part(t, 5.92, 6.06));
  iron.visible = arrive > 0 && grow > 0.5;
  iron.position.set(0, HANG + ARM - sag * 0.75, 12);
  iron.scale.setScalar(1);
  iron.scale.z = Math.max(0.01, arrive);
  iron.userData.body.scale.setScalar(0.45 + 0.55 * soft(pull));
  floor.visible = grow < 0.05 && !printing;
  wall.visible = grow > 0.02;

  // the printer
  plate.visible = printing && t < 8.2;
  plate.scale.setScalar(Math.max(0.001, out(part(t, 6.98, 7.14)) * (1 - soft(part(t, 8.0, 8.2)))));
  tip.visible = tip.userData.rail.visible = printing && t < 8.0;
  const sweep = Math.sin(t * 95), y = 109.7 * layer, lift = part(t, 7.92, 8.0) * 120;
  tip.position.set(sweep * 26, y + lift, Math.cos(t * 61) * 22);
  tip.userData.rail.position.set(0, y + 20 + lift, tip.position.z - 13);
  if (t >= 8.2) floor.visible = true;

  // sizes and pin
  const measuring = t > 4.12 && t < 4.96, tall = 70 * size;
  line.visible = measuring;
  line.position.set(Math.cos(az) * 46 * size, 0, -Math.sin(az) * 46 * size);
  line.rotation.y = az;
  line.scale.set(1, tall, 1);
  label(tagSize, measuring, line.position.x, tall / 2, line.position.z);
  label(tagPin, t > 3.12 && t < 3.52, 0, 70, 7);
  const mm = `${Math.round(tall)} mm`;
  if (tagSize.textContent !== mm) tagSize.textContent = sizeText.textContent = mm;
  knob.style.setProperty("--k", (size - 1) / (RISEN - 1));
  type(typed[0], part(t, 3.12, 3.46));
  type(typed[1], part(t, 5.04, 5.24));
  const holds = kg.dataset.word.replace("{n}", Math.round(58 * soft(pull)));
  if (kg.textContent !== holds) kg.textContent = holds;
  renderer.render(scene, camera);
}
const CROWN = 61, ARM = 62; // top of the arm above the foot of the hook
function type({ el, text }, p) {
  const n = Math.round(text.length * p);
  if (el.dataset.n === String(n)) return;
  el.dataset.n = n;
  const shown = document.createElement("span"), rest = document.createElement("span");
  shown.textContent = text.slice(0, n);
  rest.textContent = text.slice(n);
  rest.style.opacity = 0; // keeps the bubble at its full size
  el.replaceChildren(shown, rest);
}

function draw(t) {
  stage.style.setProperty("--bg", backdrop(t));
  caps.forEach((c, i) => c.classList.toggle("on", t >= CAPS[i][0] && t < CAPS[i][1]));
  const go = part(t, 0.06, 0.4), end = part(t, 8.25, 8.55), still = calm.matches;
  intro.style.opacity = 1 - go; intro.style.visibility = go >= 1 ? "hidden" : "visible"; intro.style.transform = still ? "" : `translateY(${go * -70}px)`;
  finale.style.opacity = end; finale.style.visibility = end ? "visible" : "hidden"; finale.style.transform = still ? "" : `translateY(${(1 - end) * 50}px)`;
  bar.style.transform = `scaleX(${clamp(t / END)})`;
  dockCheck();
  if (things.line) act(t);
}

// ---------- the picture follows the scrollbar with a short glide ----------
let now = -1, frame = 0, last = 0;
const wanted = () => clamp(scrollY / H / UNIT, 0, END);
const dockCheck = () => dock.classList.toggle("away", now < 0.45 || (now > 8.2 && scrollY < film.offsetHeight - H + 40));
function tick(time) {
  frame = 0;
  const dt = clamp(time - last, 0, 100), to = wanted(), gap = to - now;
  last = time;
  now = now < 0 || calm.matches || Math.abs(gap) < 0.002 ? to : now + gap * (1 - Math.exp(-dt / 95));
  draw(now);
  if (now !== to) wake();
}
function wake() {
  if (frame) return;
  if (now === wanted()) { dockCheck(); return; }
  if (performance.now() - last > 200) last = performance.now();
  frame = requestAnimationFrame(tick);
}
function measure() {
  W = stage.clientWidth;
  H = stage.clientHeight;
  if (renderer) { renderer.setSize(W, H, false); camera.aspect = W / H; }
  now = wanted();
  draw(now);
}

film.style.setProperty("--film", `${(END * UNIT + 1) * 100}svh`);
measure();
addEventListener("scroll", wake, { passive: true });
new ResizeObserver(measure).observe(stage);
load().then(() => { measure(); root.classList.add("ready"); }).catch((e) => { console.warn("No 3D here:", e); root.classList.add("flat"); removeEventListener("scroll", wake); });
