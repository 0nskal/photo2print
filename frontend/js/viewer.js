// 3D preview on a print bed: orbit, view presets, solid/wire, rising layers while generating,
// and a bottom-up "print in" reveal when the model arrives.
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";

const ACCENT = 0xff6a1a;
const BED = 2.2; // half size of the bed, scene units
const MODEL_SIZE = 2.0; // longest side of the model after fitting
const LAYERS = 150;
const SEG = 72;
const reduced = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;
// a soft vase silhouette, so the rising stack reads as a print in progress
const layerRadius = (i) => 0.62 + 0.07 * Math.sin(i * 0.09 + 0.4) - 0.2 * Math.pow(i / LAYERS, 3);
const ease = (x) => 1 - Math.pow(1 - x, 3);

export class Viewer {
  constructor(host, { onFail } = {}) {
    this.host = host;
    this.dirty = true;
    this.model = null;
    this.modelH = MODEL_SIZE;
    this.tween = null;
    this.reveal = null;
    this.build = { on: false, target: 0, shown: 0 };
    try {
      this.renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
    } catch (err) {
      onFail && onFail(err);
      this.dead = true;
      return;
    }
    const r = this.renderer;
    r.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    r.setClearColor(0x181b1f);
    r.shadowMap.enabled = true;
    r.shadowMap.type = THREE.PCFSoftShadowMap;
    r.localClippingEnabled = true;
    host.append(r.domElement);

    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(32, 1, 0.1, 100);
    this.home = { pos: new THREE.Vector3(5.4, 4.6, 7.2), target: new THREE.Vector3(0, 0.5, 0) };
    this.camera.position.copy(this.home.pos);

    this.controls = new OrbitControls(this.camera, r.domElement);
    this.controls.target.copy(this.home.target);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.12;
    this.controls.minDistance = 1.5;
    this.controls.maxDistance = 14;
    this.controls.maxPolarAngle = Math.PI * 0.495;
    this.controls.listenToKeyEvents(host);
    this.controls.addEventListener("change", () => { this.dirty = true; });
    this.controls.addEventListener("start", () => { this.tween = null; });

    this._lights();
    this._bed();
    this._layers();

    this.ro = new ResizeObserver(() => this._resize());
    this.ro.observe(host);
    this._resize();
    this._loop = this._loop.bind(this);
    requestAnimationFrame(this._loop);
  }

  // ---------- scene ----------
  _lights() {
    this.scene.add(new THREE.HemisphereLight(0xdfe6f0, 0x20242a, 1.05));
    const key = new THREE.DirectionalLight(0xfff1e6, 2.0);
    key.position.set(3.5, 6, 4);
    key.castShadow = true;
    key.shadow.mapSize.set(1024, 1024);
    const c = key.shadow.camera;
    c.left = -3; c.right = 3; c.top = 3; c.bottom = -3; c.near = 1; c.far = 16;
    key.shadow.bias = -0.0004;
    key.shadow.radius = 4;
    this.scene.add(key);
    const rim = new THREE.DirectionalLight(0x9db4d6, 0.7);
    rim.position.set(-4, 3, -5);
    this.scene.add(rim);
  }

  _bed() {
    const fine = [], coarse = [];
    for (let i = -22; i <= 22; i++) {
      const v = i * 0.1;
      const target = i % 5 === 0 ? coarse : fine;
      target.push(-BED, 0, v, BED, 0, v, v, 0, -BED, v, 0, BED);
    }
    const mk = (pts, color) => {
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.Float32BufferAttribute(pts, 3));
      return new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color }));
    };
    const plate = new THREE.Mesh(new THREE.PlaneGeometry(BED * 2, BED * 2), new THREE.MeshBasicMaterial({ color: 0x1d2126 }));
    plate.rotation.x = -Math.PI / 2;
    plate.position.y = -0.002;
    this.scene.add(plate, mk(fine, 0x2b3138), mk(coarse, 0x434b56));
    const edge = new THREE.LineLoop(
      new THREE.BufferGeometry().setFromPoints([[-BED, -BED], [BED, -BED], [BED, BED], [-BED, BED]].map(([x, z]) => new THREE.Vector3(x, 0.001, z))),
      new THREE.LineBasicMaterial({ color: 0x59616d }),
    );
    this.scene.add(edge);
    // origin cross in the signal colour
    const o = [-0.18, 0, 0, 0.18, 0, 0, 0, 0, -0.18, 0, 0, 0.18];
    const cross = new THREE.LineSegments(new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(o, 3)), new THREE.LineBasicMaterial({ color: ACCENT }));
    cross.position.y = 0.002;
    this.scene.add(cross);
    const shadow = new THREE.Mesh(new THREE.PlaneGeometry(BED * 2, BED * 2), new THREE.ShadowMaterial({ opacity: 0.4 }));
    shadow.rotation.x = -Math.PI / 2;
    shadow.position.y = 0.003;
    shadow.receiveShadow = true;
    this.scene.add(shadow);
  }

  _layers() {
    const pos = [], col = [];
    const c = new THREE.Color(ACCENT);
    for (let i = 0; i < LAYERS; i++) {
      const y = ((i + 0.5) / LAYERS) * MODEL_SIZE;
      const r = layerRadius(i);
      const k = 0.4 + 0.6 * (i / LAYERS);
      for (let s = 0; s < SEG; s++) {
        const a0 = (s / SEG) * Math.PI * 2, a1 = ((s + 1) / SEG) * Math.PI * 2;
        const w0 = 1 + 0.025 * Math.sin(a0 * 3 + i * 0.2), w1 = 1 + 0.025 * Math.sin(a1 * 3 + i * 0.2);
        pos.push(Math.cos(a0) * r * w0, y, Math.sin(a0) * r * w0, Math.cos(a1) * r * w1, y, Math.sin(a1) * r * w1);
        col.push(c.r * k, c.g * k, c.b * k, c.r * k, c.g * k, c.b * k);
      }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    g.setAttribute("color", new THREE.Float32BufferAttribute(col, 3));
    this.layerLines = new THREE.LineSegments(g, new THREE.LineBasicMaterial({ vertexColors: true }));
    this.layerLines.geometry.setDrawRange(0, 0);

    const ringPts = [];
    for (let s = 0; s <= 96; s++) ringPts.push(new THREE.Vector3(Math.cos((s / 96) * Math.PI * 2), 0, Math.sin((s / 96) * Math.PI * 2)));
    this.cursor = new THREE.Line(new THREE.BufferGeometry().setFromPoints(ringPts), new THREE.LineBasicMaterial({ color: 0xffa066 }));
    this.sheet = new THREE.Mesh(
      new THREE.CircleGeometry(1, 64),
      new THREE.MeshBasicMaterial({ color: ACCENT, transparent: true, opacity: 0.1, side: THREE.DoubleSide, depthWrite: false }),
    );
    this.sheet.rotation.x = -Math.PI / 2;
    this.cursor.add(this.sheet);
    this.layerGroup = new THREE.Group();
    this.layerGroup.add(this.layerLines, this.cursor);
    this.layerGroup.visible = false;
    this.scene.add(this.layerGroup);
  }

  // ---------- generating ----------
  startBuild() {
    if (this.dead) return;
    this.clearModel();
    this.build = { on: true, target: 0, shown: 0 };
    this.layerGroup.visible = true;
    this.cursor.scale.set(0.7, 1, 0.7);
    this._applyBuild();
    this.setView("reset", { instant: true });
    this.dirty = true;
  }

  setProgress(p) {
    if (this.dead) return;
    this.build.target = Math.min(1, Math.max(0, p));
    if (reduced()) { this.build.shown = this.build.target; this._applyBuild(); }
    this.dirty = true;
  }

  endBuild() {
    if (this.dead) return;
    this.build.on = false;
    this.layerGroup.visible = false;
    this.dirty = true;
  }

  _applyBuild() {
    const p = this.build.shown;
    const n = Math.floor(p * LAYERS);
    this.layerLines.geometry.setDrawRange(0, n * SEG * 2);
    const y = Math.max(0.01, p * MODEL_SIZE);
    const i = Math.min(LAYERS - 1, Math.floor(p * LAYERS));
    const k = layerRadius(i);
    this.cursor.position.y = y;
    this.cursor.scale.set(k * 1.02, 1, k * 1.02);
    this.dirty = true;
  }

  // ---------- result ----------
  clearModel() {
    if (!this.model) return;
    this.scene.remove(this.model);
    this.model.traverse((o) => { if (o.isMesh) { o.geometry.dispose(); o.material.dispose(); } });
    this.model = null;
    this.reveal = null;
    this.dirty = true;
  }

  loadModel(url, { animate = true } = {}) {
    if (this.dead) return Promise.resolve(false);
    this.endBuild();
    return new Promise((resolve, reject) => {
      new GLTFLoader().load(url, (gltf) => {
        this.clearModel();
        const root = gltf.scene;
        let mesh = null;
        root.traverse((o) => { if (o.isMesh && !mesh) mesh = o; });
        if (!mesh) return reject(new Error("no mesh in GLB"));
        if (!mesh.geometry.attributes.normal) mesh.geometry.computeVertexNormals(); // the GLB has none
        mesh.geometry.computeBoundingBox();
        const box = mesh.geometry.boundingBox;
        const size = box.getSize(new THREE.Vector3());
        const scale = MODEL_SIZE / Math.max(size.x, size.y, size.z);
        const holder = new THREE.Group();
        this.clip = new THREE.Plane(new THREE.Vector3(0, -1, 0), 0);
        mesh.material = new THREE.MeshStandardMaterial({ color: 0xcfd3d9, roughness: 0.6, metalness: 0.05, clippingPlanes: [this.clip], clipShadows: true });
        mesh.castShadow = true;
        mesh.receiveShadow = false;
        mesh.position.set(-(box.min.x + box.max.x) / 2, -box.min.y, -(box.min.z + box.max.z) / 2);
        holder.add(mesh);
        holder.scale.setScalar(scale);
        this.model = holder;
        this.modelH = size.y * scale;
        this.footprint = Math.hypot(size.x, size.z) * scale * 0.5;
        this.scene.add(holder);
        this.shade(this.wire);
        this.home.target.set(0, this.modelH * 0.5, 0);
        const d = Math.max(this.modelH, size.x * scale, size.z * scale);
        this.home.pos.set(d * 1.7, d * 1.35 + this.modelH * 0.3, d * 2.2);
        if (animate && !reduced()) {
          this.reveal = { t0: performance.now(), dur: 1200 };
          this.clip.constant = 0;
          this.layerGroup.visible = true;
          this.layerLines.geometry.setDrawRange(0, 0);
          this.cursor.scale.set(this.footprint * 1.08, 1, this.footprint * 1.08);
        } else {
          this.clip.constant = 99;
        }
        this.setView("reset", { instant: !animate || reduced() });
        this.dirty = true;
        resolve(true);
      }, undefined, reject);
    });
  }

  shade(wire) {
    this.wire = Boolean(wire);
    if (!this.model) return;
    this.model.traverse((o) => {
      if (o.isMesh) { o.material.wireframe = this.wire; o.material.color.set(this.wire ? 0xa3aab4 : 0xcfd3d9); }
    });
    this.dirty = true;
  }

  // ---------- camera ----------
  setView(name, { instant = false } = {}) {
    if (this.dead) return;
    const h = this.modelH;
    const d = Math.max(h, 2) * 2.7;
    const t = new THREE.Vector3(0, h * 0.5, 0);
    let p;
    if (name === "front") p = new THREE.Vector3(0, h * 0.5, d);
    else if (name === "side") p = new THREE.Vector3(d, h * 0.5, 0);
    else if (name === "top") { p = new THREE.Vector3(0, d * 1.15, 0.001); t.set(0, 0, 0); }
    else { p = this.home.pos.clone(); t.copy(this.home.target); }
    if (instant || reduced()) {
      this.camera.position.copy(p);
      this.controls.target.copy(t);
      this.controls.update();
      this.tween = null;
    } else {
      this.tween = { t0: performance.now(), dur: 420, fp: this.camera.position.clone(), ft: this.controls.target.clone(), tp: p, tt: t };
    }
    this.dirty = true;
  }

  // ---------- loop ----------
  _resize() {
    const w = this.host.clientWidth, h = this.host.clientHeight;
    if (!w || !h) return;
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.dirty = true;
  }

  _loop(now) {
    requestAnimationFrame(this._loop);
    if (this.tween) {
      const k = Math.min(1, (now - this.tween.t0) / this.tween.dur);
      const e = ease(k);
      this.camera.position.lerpVectors(this.tween.fp, this.tween.tp, e);
      this.controls.target.lerpVectors(this.tween.ft, this.tween.tt, e);
      if (k >= 1) this.tween = null;
      this.dirty = true;
    }
    if (this.build.on && Math.abs(this.build.shown - this.build.target) > 0.0005) {
      this.build.shown += (this.build.target - this.build.shown) * 0.12;
      this._applyBuild();
    }
    if (this.reveal) {
      const k = Math.min(1, (now - this.reveal.t0) / this.reveal.dur);
      const e = k < 1 ? ease(k) : 1;
      const y = e * (this.modelH + 0.02);
      this.clip.constant = y;
      this.cursor.position.y = y;
      this.layerLines.geometry.setDrawRange(0, 0);
      if (k >= 1) { this.reveal = null; this.layerGroup.visible = false; this.clip.constant = 99; }
      this.dirty = true;
    }
    const moved = this.controls.update();
    if (this.dirty || moved) {
      this.dirty = false;
      this.renderer.render(this.scene, this.camera);
    }
  }
}
