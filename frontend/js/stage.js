// The 3D view. World units are millimetres, Y up; the backend talks Z up,
// so (X, Y, Z) there is (x, -z, y) here.
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";

const RED = 0xd8341a;
const reduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const easeOut = (t) => 1 - (1 - t) ** 4;
const easeInOut = (t) => (t < 0.5 ? 8 * t ** 4 : 1 - (-2 * t + 2) ** 4 / 2);
export const toMm = (v) => [v.x, -v.z, v.y];
export const fromMm = ([x, y, z]) => new THREE.Vector3(x, z, -y);

export class Stage {
  constructor(host) {
    this.host = host;
    this.mode = "orbit"; // orbit | point | measure | shape | load
    this.onPick = null;
    this.parts = [];
    this.anims = new Set();
    this.size = 100;
    this.layout = "assembled"; // assembled | exploded | bed
    this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    this.renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 2));
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.localClippingEnabled = true;
    host.append(this.renderer.domElement);

    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(30, 1, 1, 10000);
    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    Object.assign(this.controls, { enableDamping: true, dampingFactor: 0.12, maxPolarAngle: Math.PI * 0.52 });
    this.controls.addEventListener("change", () => this.draw());
    this.controls.addEventListener("start", () => { this.flight?.stop(); });

    this.scene.add(new THREE.HemisphereLight(0xffffff, 0xaab2ba, 1.7));
    this.key = new THREE.DirectionalLight(0xffffff, 2.1);
    this.key.castShadow = true;
    this.key.shadow.mapSize.set(2048, 2048);
    this.key.shadow.radius = 7;
    this.fill = new THREE.DirectionalLight(0xdfe9f5, 0.55);
    this.scene.add(this.key, this.key.target, this.fill);

    this.floor = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.ShadowMaterial({ opacity: 0.2 }));
    this.floor.rotation.x = -Math.PI / 2;
    this.floor.receiveShadow = true;
    this.scene.add(this.floor);
    this.model = new THREE.Group();
    this.marks = new THREE.Group();
    this.scene.add(this.model, this.marks);
    this.clip = new THREE.Plane(new THREE.Vector3(0, -1, 0), 1e6);

    this._pointer();
    new ResizeObserver(() => this._resize()).observe(host);
    this._resize();
    this._frame(100, new THREE.Vector3(0, 30, 0));
    this._place(35, 18, true);
  }

  // ---------- drawing on demand ----------
  draw() {
    if (this.queued) return;
    this.queued = true;
    requestAnimationFrame((now) => {
      this.queued = false;
      for (const a of [...this.anims]) a.step(now);
      this.controls.update();
      this.onFrame?.();
      this.renderer.render(this.scene, this.camera);
      this._labels();
      if (this.anims.size || this.live) this.draw();
    });
  }

  animate(ms, fn, ease = easeOut) {
    return new Promise((done) => {
      if (reduced() || ms <= 0) { fn(1); this.draw(); done(); return; }
      let t0 = null;
      const a = {
        step: (now) => {
          t0 ??= now;
          const t = Math.min(1, (now - t0) / ms);
          fn(ease(t));
          if (t >= 1) a.stop();
        },
        stop: () => { this.anims.delete(a); done(); },
      };
      this.anims.add(a);
      fn.handle = a;
      this.draw();
    });
  }

  _resize() {
    const { clientWidth: w, clientHeight: h } = this.host;
    if (!w || !h) return;
    this.renderer.setSize(w, h, false);
    const before = Math.min(1, this.camera.aspect);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    // a narrow view needs more distance to show the same thing
    this.flight?.stop();
    if (this.center) this.camera.position.sub(this.controls.target).multiplyScalar(before / Math.min(1, w / h)).add(this.controls.target);
    this.draw();
  }

  // ---------- camera ----------
  _frame(size, target) {
    this.size = size;
    this.center = target;
    this.camera.near = size / 50;
    this.camera.far = size * 60;
    this.camera.updateProjectionMatrix();
    this.controls.minDistance = size * 0.4;
    this.controls.maxDistance = size * 9;
    this.key.position.set(size * 1.1, size * 2.4, size * 1.5).add(target);
    this.key.target.position.copy(target);
    this.fill.position.set(-size * 2, size, -size * 1.5);
    const c = this.key.shadow.camera;
    Object.assign(c, { left: -size * 1.6, right: size * 1.6, top: size * 1.6, bottom: -size * 1.6, near: size * 0.2, far: size * 7 });
    c.updateProjectionMatrix();
    this.key.shadow.normalBias = size * 0.004;
    this.floor.scale.setScalar(size * 30);
  }

  _distance() {
    const fov = THREE.MathUtils.degToRad(this.camera.fov);
    return (this.size * 0.68) / Math.sin(fov / 2) / Math.min(1, this.camera.aspect);
  }

  _place(az, el, instant) {
    this.angle = [az, el];
    const a = THREE.MathUtils.degToRad(az), e = THREE.MathUtils.degToRad(Math.min(89, Math.max(-2, el)));
    const way = new THREE.Vector3(Math.sin(a) * Math.cos(e), Math.sin(e), Math.cos(a) * Math.cos(e));
    const to = this.center.clone().addScaledVector(way, this._distance());
    this.flight?.stop();
    if (instant) {
      this.camera.position.copy(to);
      this.controls.target.copy(this.center);
      this.controls.update();
      this.draw();
      return;
    }
    const p0 = this.camera.position.clone().sub(this.controls.target), t0 = this.controls.target.clone();
    const s0 = new THREE.Spherical().setFromVector3(p0), s1 = new THREE.Spherical().setFromVector3(to.clone().sub(this.center));
    let turn = s1.theta - s0.theta;
    turn -= Math.round(turn / (2 * Math.PI)) * 2 * Math.PI;
    const c1 = this.center.clone();
    const fly = (k) => {
      const s = new THREE.Spherical(s0.radius + (s1.radius - s0.radius) * k, s0.phi + (s1.phi - s0.phi) * k, s0.theta + turn * k);
      this.controls.target.lerpVectors(t0, c1, k);
      this.camera.position.setFromSpherical(s).add(this.controls.target);
    };
    this.animate(520, fly, easeOut);
    this.flight = fly.handle;
  }

  view(name) {
    const { azimuth = 35, elevation = 18 } = this.report?.camera || {};
    const to = { photo: [azimuth, elevation], front: [0, 4], side: [90, 4], back: [180, 4], top: [0, 89] }[name];
    this._place(...to);
  }

  // ---------- the photo, standing up like a print on a desk ----------
  async photo(url) {
    this.dropPhoto();
    if (!url) return;
    const tex = await new THREE.TextureLoader().loadAsync(url);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.anisotropy = 8;
    const r = tex.image.width / tex.image.height;
    const h = r > 1 ? 1 / r : 1, w = r > 1 ? 1 : r;
    const card = new THREE.Group();
    const face = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ map: tex, transparent: true, toneMapped: false }));
    const back = new THREE.Mesh(new THREE.PlaneGeometry(w + 0.05, h + 0.05), new THREE.MeshStandardMaterial({ color: 0xffffff, side: THREE.DoubleSide, transparent: true, roughness: 0.9 }));
    back.castShadow = true;
    back.position.z = -0.004;
    card.add(face, back);
    face.position.y = back.position.y = h / 2 + 0.025;
    this.card = new THREE.Group();
    this.card.add(card);
    this.card.userData = { h, w, sheet: card };
    this.scene.add(this.card);
    const big = Math.max(...(this.report?.dims || [100]), 10);
    this._frame(big, new THREE.Vector3(0, big * 0.48, 0));
    this._place(this.report?.camera.azimuth ?? 0, 12, true);
    this._poseCard(0);
    this.draw();
  }

  // k = 0 standing, k = 1 lying flat under the model
  _poseCard(k) {
    const { h, sheet } = this.card.userData;
    const s = this.size * 0.95;
    this.card.scale.setScalar(s);
    this.card.rotation.y = this.controls.getAzimuthalAngle();
    sheet.rotation.x = -0.1 - (Math.PI / 2 - 0.1) * k;
    sheet.position.set(0, 0.002, (h / 2) * k);
  }

  dropPhoto() {
    if (!this.card) return;
    this.scene.remove(this.card);
    this.card.traverse((o) => { o.geometry?.dispose(); o.material?.map?.dispose(); o.material?.dispose(); });
    this.card = null;
    this.draw();
  }

  waiting(on) {
    if (!on || !this.card || reduced()) { this.sway?.stop(); this.sway = null; return; }
    if (this.sway) return;
    const a = { step: (now) => { if (this.card) this.card.userData.sheet.rotation.x = -0.1 + Math.sin(now / 1400) * 0.035; }, stop: () => this.anims.delete(a) };
    this.sway = a;
    this.anims.add(a);
    this.draw();
  }

  // ---------- model ----------
  // how: "unflat" rises out of the photo, "wipe" replaces from the bottom up, "cut" just swaps
  async load(url, report, how = "cut") {
    const token = (this.token = {});
    const gltf = await new GLTFLoader().loadAsync(url);
    if (token !== this.token) return;
    this.waiting(false);
    this.stopPhysics();
    this.stress(null);
    const old = this.model;
    const model = new THREE.Group();
    this.parts = report.parts.map((info, i) => {
      const src = gltf.scene.getObjectByName(`part${i}`);
      const solid = new THREE.Mesh(src.geometry, new THREE.MeshStandardMaterial({ color: src.material.color, roughness: 0.58, clippingPlanes: [this.clip], clipShadows: true }));
      solid.castShadow = solid.receiveShadow = true;
      // back faces in one flat colour look like a filled cut
      const inside = new THREE.Mesh(src.geometry, new THREE.MeshBasicMaterial({ color: src.material.color.clone().lerp(new THREE.Color(RED), 0.55), side: THREE.BackSide, clippingPlanes: [this.clip] }));
      inside.visible = this.cutting || false;
      const node = new THREE.Group();
      node.add(solid, inside);
      node.userData.part = i;
      model.add(node);
      solid.geometry.computeBoundingBox();
      return { info, node, solid, inside, mid: solid.geometry.boundingBox.getCenter(new THREE.Vector3()) };
    });
    this.report = report;
    this.model = model;
    this.scene.add(model);
    const [x, y, z] = report.dims;
    const size = Math.max(x, y, z, 10), first = !old.children.length;
    const resized = Math.abs(size - this.size) / this.size > 0.25;
    this._frame(size, new THREE.Vector3(0, z * 0.48, 0));
    if (this.layout !== "assembled") this.arrange(this.layout, true);

    if (how === "unflat" && this.card) {
      this._place(report.camera.azimuth, Math.max(12, report.camera.elevation), false);
      this._poseCard(0);
      model.scale.y = 0.001;
      model.visible = false;
      await this.animate(620, (k) => this.card && this._poseCard(k), easeInOut);
      if (token !== this.token) return;
      model.visible = true;
      await this.animate(1100, (k) => { model.scale.y = Math.max(0.001, k); }, easeOut);
      if (token !== this.token) return;
      const card = this.card;
      this.animate(420, (k) => { card?.traverse((o) => { if (o.material) o.material.opacity = 1 - k; }); }).then(() => { if (this.card === card) this.dropPhoto(); });
    } else {
      this.dropPhoto();
      if (first || resized) this._place(...(first ? [report.camera.azimuth, Math.max(12, report.camera.elevation)] : this.angle), first);
      if (how === "wipe" && old.children.length && !reduced()) {
        const top = z * 1.02, up = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0), down = new THREE.Plane(new THREE.Vector3(0, -1, 0), 0);
        const planes = (g, p) => g.traverse((o) => { if (o.material) o.material.clippingPlanes = p; });
        planes(old, [up]);
        planes(model, [down]);
        await this.animate(800, (k) => { down.constant = top * k; up.constant = -top * k; }, easeInOut);
        planes(model, [this.clip]);
      }
    }
    this.scene.remove(old);
    old.traverse((o) => { o.geometry?.dispose(); o.material?.dispose(); });
    this.draw();
  }

  clear() {
    this.token = {};
    this.stopPhysics();
    this.stress(null);
    this.scene.remove(this.model);
    this.model = new THREE.Group();
    this.scene.add(this.model);
    this.parts = [];
    this.report = null;
    this.mark([]);
    this.section(null);
    this.layout = "assembled";
    this.setBed(null);
    this.draw();
  }

  highlight(i) {
    this.parts.forEach((p, k) => {
      p.solid.material.transparent = i != null && k !== i;
      p.solid.material.opacity = i != null && k !== i ? 0.22 : 1;
    });
    this.draw();
  }

  // ---------- layouts: assembled, pulled apart, on the print bed ----------
  arrange(layout, instant = false) {
    this.layout = layout;
    if (!this.report) return;
    this.stopPhysics();
    const mid = new THREE.Vector3(0, this.report.dims[2] / 2, 0);
    const toYup = new THREE.Matrix4().makeRotationX(-Math.PI / 2), toZup = toYup.clone().invert();
    const goals = this.parts.map((p) => {
      const pos = new THREE.Vector3(), quat = new THREE.Quaternion();
      if (layout === "exploded") pos.copy(p.mid).sub(mid).multiplyScalar(0.9);
      if (layout === "bed") {
        const piece = this.report.pieces.find((q) => q.name === p.info.piece);
        const [rx, ry, rz] = piece.turn.map(THREE.MathUtils.degToRad);
        const m = new THREE.Matrix4().makeRotationZ(rz).multiply(new THREE.Matrix4().makeRotationY(ry)).multiply(new THREE.Matrix4().makeRotationX(rx));
        m.setPosition(...piece.move);
        toYup.clone().multiply(m).multiply(toZup).decompose(pos, quat, new THREE.Vector3());
      }
      return { pos, quat, p0: p.node.position.clone(), q0: p.node.quaternion.clone() };
    });
    if (layout === "exploded") {
      const low = Math.min(...this.parts.map((p, i) => p.solid.geometry.boundingBox.min.y + goals[i].pos.y));
      goals.forEach((g) => { g.pos.y -= low; });
    }
    const spread = layout === "exploded" ? 1.7 : 1;
    if (layout !== "bed" && !this.bed && spread !== (this.spread || 1)) {
      const [x, y, z] = this.report.dims;
      this._frame(Math.max(x, y, z, 10) * spread, new THREE.Vector3(0, z * 0.48 * spread, 0));
      this._place(...this.angle);
      this.spread = spread;
    }
    this.moving?.stop();
    const go = (k) => this.parts.forEach((p, i) => {
      const g = goals[i];
      if (!g) return;
      p.node.position.lerpVectors(g.p0, g.pos, k);
      p.node.quaternion.slerpQuaternions(g.q0, g.quat, k);
    });
    if (instant) { go(1); this.draw(); return; }
    this.animate(480, go, easeOut);
    this.moving = go.handle;
  }

  setBed(printer) {
    if (this.bed) { this.scene.remove(this.bed); this.bed.traverse((o) => { o.geometry?.dispose(); o.material?.dispose(); }); this.bed = null; }
    if (printer) {
      const [w, d, h] = printer.size;
      const fine = [], step = 10;
      for (let x = -w / 2; x <= w / 2 + 0.01; x += step) fine.push(x, 0, -d / 2, x, 0, d / 2);
      for (let z = -d / 2; z <= d / 2 + 0.01; z += step) fine.push(-w / 2, 0, z, w / 2, 0, z);
      const lines = new THREE.LineSegments(new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(fine, 3)), new THREE.LineBasicMaterial({ color: 0xb9c1c8 }));
      const plate = new THREE.Mesh(new THREE.BoxGeometry(w + 8, 3, d + 8), new THREE.MeshStandardMaterial({ color: 0xf4f6f7, roughness: 0.9 }));
      plate.position.y = -1.7;
      const room = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(w, h, d)), new THREE.LineBasicMaterial({ color: 0x9aa4ad, transparent: true, opacity: 0.6 }));
      room.position.y = h / 2;
      this.bed = new THREE.Group();
      this.bed.add(plate, lines, room);
      lines.position.y = 0.05;
      this.scene.add(this.bed);
      this._frame(Math.max(w, d) * 1.05, new THREE.Vector3(0, Math.min(h * 0.2, 60), 0));
      this._place(28, 30);
    } else if (this.report) {
      const [x, y, z] = this.report.dims;
      this._frame(Math.max(x, y, z, 10), new THREE.Vector3(0, z * 0.48, 0));
      this._place(...this.angle);
    }
    this.draw();
  }

  // ---------- looking inside ----------
  section(axis, t = 0.5) {
    this.cutting = Boolean(axis);
    if (!axis) this.cutAxis = null;
    this.parts.forEach((p) => { p.inside.visible = this.cutting; });
    if (!axis || !this.report) this.clip.set(new THREE.Vector3(0, -1, 0), 1e6);
    else {
      const [x, y, z] = this.report.dims;
      const [n, from, to] = { x: [[-1, 0, 0], -x / 2, x / 2], y: [[0, 0, -1], -y / 2, y / 2], z: [[0, -1, 0], 0, z] }[axis];
      const normal = new THREE.Vector3(...n), at = from + (to - from) * t;
      // keep the half behind the cut, as seen from where you stand
      if (axis !== this.cutAxis) this.cutFlip = axis !== "z" && this.camera.position.clone().sub(this.center).dot(normal) > 0;
      this.clip.set(this.cutFlip ? normal.negate() : normal, this.cutFlip ? -at : at);
      this.cutAxis = axis;
    }
    this.draw();
  }

  // ---------- clicking on the model ----------
  _pointer() {
    const el = this.renderer.domElement, ray = new THREE.Raycaster();
    let down = null;
    this.hit = (e) => {
      const r = el.getBoundingClientRect();
      ray.setFromCamera(new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1), this.camera);
      const hits = ray.intersectObjects(this.parts.map((p) => p.solid), false).filter((h) => this.clip.distanceToPoint(h.point) >= 0);
      return hits[0] || null;
    };
    this.ray = ray;
    el.addEventListener("pointerdown", (e) => { down = [e.clientX, e.clientY]; this.grab?.(e); });
    el.addEventListener("pointermove", (e) => {
      this.pull?.(e);
      if (this.mode !== "orbit" && !e.buttons) el.style.cursor = this.hit(e) ? "crosshair" : "default";
    });
    el.addEventListener("pointerup", (e) => {
      this.release?.(e);
      if (!down || this.mode === "orbit" || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 5) return;
      const h = this.hit(e);
      if (!h) return;
      const node = h.object.parent;
      // back to where the part sits in the assembled model
      const at = node.worldToLocal(h.point.clone());
      const normal = h.face.normal.clone();
      this.onPick?.({ at: toMm(at), normal: toMm(normal), index: node.userData.part, part: this.report.parts[node.userData.part] });
    });
  }

  setMode(mode) {
    this.mode = mode;
    this.renderer.domElement.style.cursor = mode === "orbit" ? "" : "crosshair";
  }

  // ---------- marks: pins, distances, a ghost of the shape to add ----------
  mark(items) {
    this.marks.clear();
    this.labels?.forEach((l) => l.el.remove());
    this.labels = [];
    const dot = (p) => {
      const m = new THREE.Mesh(new THREE.SphereGeometry(1, 20, 14), new THREE.MeshBasicMaterial({ color: RED, depthTest: false, transparent: true }));
      m.renderOrder = 5;
      m.scale.setScalar(this.size * 0.011);
      m.position.copy(p);
      this.marks.add(m);
    };
    const label = (p, text, kind) => {
      const el = document.createElement("span");
      el.className = `mark ${kind}`;
      el.textContent = text;
      this.host.append(el);
      this.labels.push({ el, p });
    };
    for (const it of items) {
      if (it.kind === "pin") { const p = fromMm(it.at); dot(p); label(p, it.text, "pin"); }
      if (it.kind === "line") {
        const a = fromMm(it.a), b = it.b && fromMm(it.b);
        dot(a);
        if (!b) continue;
        dot(b);
        const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints([a, b]), new THREE.LineBasicMaterial({ color: RED, depthTest: false, transparent: true }));
        line.renderOrder = 5;
        this.marks.add(line);
        label(a.clone().lerp(b, 0.5), it.text, "dist");
      }
      if (it.kind === "ghost") {
        const { shape, size, depth, op, at, normal } = it;
        const g = shape === "sphere" ? new THREE.SphereGeometry(size / 2, 32, 20) : shape === "box" ? new THREE.BoxGeometry(size, depth, size) : new THREE.CylinderGeometry(size / 2, size / 2, depth, 40);
        const m = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ color: op === "cut" ? RED : 0x14171a, transparent: true, opacity: 0.45, depthTest: op !== "cut" }));
        const n = fromMm(normal).normalize();
        m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), n);
        m.position.copy(fromMm(at)).addScaledVector(n, shape === "sphere" ? 0 : (op === "cut" ? -depth : depth) / 2);
        this.marks.add(m);
      }
    }
    this.draw();
  }

  _labels() {
    if (!this.labels?.length) return;
    const { clientWidth: w, clientHeight: h } = this.host;
    for (const { el, p } of this.labels) {
      const v = p.clone().project(this.camera);
      el.style.transform = `translate(${((v.x + 1) / 2) * w}px, ${((1 - v.y) / 2) * h}px)`;
    }
  }

  // ---------- strength result ----------
  stress(r) {
    if (this.heat) { this.scene.remove(this.heat); this.heat.geometry.dispose(); this.heat.material.dispose(); this.heat = null; this.model.visible = true; }
    if (!r) { this.draw(); return; }
    const unpack = (s, T) => new T(Uint8Array.from(atob(s), (c) => c.charCodeAt(0)).buffer);
    const v = unpack(r.v, Float32Array), f = unpack(r.f, Uint32Array), ratio = unpack(r.ratio, Float32Array), bend = unpack(r.bend, Float32Array);
    const pos = new Float32Array(v.length), base = new Float32Array(v.length), way = new Float32Array(v.length), col = new Float32Array(v.length);
    const peak = Math.max(0.05, r.stress_mpa / r.limit_mpa);
    const stops = [[0, 0xe9edf0], [0.25, 0xf7d9a8], [0.6, 0xee8a4a], [1, 0xb3170b]].map(([t, c]) => [t, new THREE.Color(c)]);
    const c = new THREE.Color();
    for (let i = 0; i < ratio.length; i++) {
      const j = i * 3;
      base.set([v[j], v[j + 2], -v[j + 1]], j);
      way.set([bend[j], bend[j + 2], -bend[j + 1]], j);
      const t = Math.min(1, ratio[i] / peak);
      const k = Math.max(1, stops.findIndex((s) => s[0] >= t));
      c.lerpColors(stops[k - 1][1], stops[k][1], (t - stops[k - 1][0]) / (stops[k][0] - stops[k - 1][0]));
      col.set([c.r, c.g, c.b], j);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    g.setAttribute("color", new THREE.BufferAttribute(col, 3));
    g.setIndex(new THREE.BufferAttribute(f, 1));
    // bending is exaggerated so that it can be seen at all
    const boost = r.sag_mm > 0 ? (this.size * 0.06) / r.sag_mm : 0;
    const pose = (k) => { for (let i = 0; i < pos.length; i++) pos[i] = base[i] + way[i] * boost * k; g.attributes.position.needsUpdate = true; };
    pose(0);
    this.heat = new THREE.Mesh(g, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.7, flatShading: true }));
    this.heat.castShadow = true;
    this.model.visible = false;
    this.scene.add(this.heat);
    this.animate(700, (k) => { if (this.heat?.geometry === g) pose(k); });
  }

  // ---------- physics, loaded on first use ----------
  async startPhysics() {
    const { Physics } = await import("./physics.js");
    this.stopPhysics();
    if (this.layout !== "assembled") this.arrange("assembled", true);
    this.physics = await Physics.create(this);
  }

  stopPhysics() {
    this.physics?.end();
    this.physics = null;
  }
}
