// Try it: every printed piece is a rigid body, hinges are joints.
// Shapes are simplified to the convex hull of each part.
import * as THREE from "three";
import RAPIER from "../vendor/rapier/rapier.mjs";
import { fromMm } from "./stage.js";

const DT = 1 / 120;
let ready;

export class Physics {
  static async create(stage) {
    ready ??= RAPIER.init();
    await ready;
    return new Physics(stage);
  }

  constructor(stage) {
    this.stage = stage;
    this.s = 1 / stage.size; // the model is about one unit long, whatever its real size
    const s = this.s;
    this.world = new RAPIER.World({ x: 0, y: -9810 * s, z: 0 });
    this.world.timestep = DT;
    const floor = this.world.createRigidBody(RAPIER.RigidBodyDesc.fixed());
    this.world.createCollider(RAPIER.ColliderDesc.cuboid(40, 0.5, 40).setTranslation(0, -0.5, 0).setFriction(0.7), floor);
    this.bodies = new Map();
    for (const piece of stage.report.pieces) {
      const body = this.world.createRigidBody(RAPIER.RigidBodyDesc.dynamic().setLinearDamping(0.05).setAngularDamping(0.25).setCcdEnabled(true));
      const parts = stage.parts.filter((p) => p.info.piece === piece.name);
      for (const p of parts) {
        const a = p.solid.geometry.attributes.position.array, step = Math.max(1, Math.floor(a.length / 3 / 1500)) * 3;
        const pts = [];
        for (let i = 0; i + 2 < a.length; i += step) pts.push(a[i] * s, a[i + 1] * s, a[i + 2] * s);
        const hull = RAPIER.ColliderDesc.convexHull(new Float32Array(pts));
        if (hull) this.world.createCollider(hull.setFriction(0.6).setRestitution(0.12).setDensity(1), body);
      }
      this.bodies.set(piece.name, { body, parts });
    }
    for (const h of stage.report.hinges) {
      const a = this.bodies.get(h.parent), b = this.bodies.get(h.piece);
      const at = fromMm(h.at).multiplyScalar(s), axis = fromMm(h.axis).normalize();
      const data = RAPIER.JointData.revolute(at, at, axis);
      if (h.limits) { data.limitsEnabled = true; data.limits = h.limits.map(THREE.MathUtils.degToRad); }
      this.world.createImpulseJoint(data, a.body, b.body, true).setContactsEnabled(false);
    }
    // pieces inside one another would explode apart; let only the floor and loose pieces collide
    this.clock = null;
    this.rest = 0;
    stage.live = true;
    stage.onFrame = () => this.step();
    stage.grab = (e) => this.grab(e);
    stage.pull = (e) => this.held && this.aim(e);
    stage.release = () => { this.held = null; stage.controls.enabled = true; };
    this.raise(0.02);
    stage.draw();
  }

  raise(height) {
    for (const { body } of this.bodies.values()) {
      body.setTranslation({ x: 0, y: height, z: 0 }, true);
      body.setRotation({ x: 0, y: 0, z: 0, w: 1 }, true);
      body.setLinvel({ x: 0, y: 0, z: 0 }, true);
      body.setAngvel({ x: 0, y: 0, z: 0 }, true);
    }
  }

  drop() {
    const q = new THREE.Quaternion().setFromEuler(new THREE.Euler((Math.random() - 0.5) * 0.5, (Math.random() - 0.5) * 1.5, (Math.random() - 0.5) * 0.5));
    this.raise(0);
    for (const { body } of this.bodies.values()) {
      body.setTranslation({ x: 0, y: 0.45, z: 0 }, true);
      body.setRotation(q, true);
    }
  }

  push() {
    const cam = this.stage.camera.getWorldDirection(new THREE.Vector3()).setY(0).normalize();
    for (const { body } of this.bodies.values()) {
      const m = body.mass();
      const top = { x: 0, y: this.stage.report.dims[2] * this.s * 0.8, z: 0 };
      const t = body.translation();
      body.applyImpulseAtPoint({ x: cam.x * m * 3.2, y: 0, z: cam.z * m * 3.2 }, { x: t.x, y: t.y + top.y, z: t.z }, true);
    }
  }

  grab(e) {
    const hit = this.stage.hit(e);
    if (!hit) return;
    const name = this.stage.parts[hit.object.parent.userData.part].info.piece;
    const { body } = this.bodies.get(name);
    const p = hit.point.clone().multiplyScalar(this.s);
    const q = body.rotation();
    const local = p.clone().sub(body.translation()).applyQuaternion(new THREE.Quaternion(q.x, q.y, q.z, q.w).invert());
    this.held = { body, local, goal: p, plane: new THREE.Plane().setFromNormalAndCoplanarPoint(this.stage.camera.getWorldDirection(new THREE.Vector3()), hit.point) };
    this.stage.controls.enabled = false;
  }

  aim(e) {
    this.stage.hit(e); // points the ray at the cursor
    const at = this.stage.ray.ray.intersectPlane(this.held.plane, new THREE.Vector3());
    if (at) { at.y = Math.max(at.y, 0); this.held.goal = at.multiplyScalar(this.s); }
  }

  step() {
    const now = performance.now();
    const passed = Math.min(0.05, (now - (this.clock ?? now)) / 1000);
    this.clock = now;
    this.rest += passed;
    while (this.rest >= DT) {
      this.rest -= DT;
      if (this.held) {
        const { body, local, goal } = this.held;
        const q = body.rotation(), t = body.translation();
        const at = local.clone().applyQuaternion(new THREE.Quaternion(q.x, q.y, q.z, q.w)).add(t);
        const v = body.velocityAtPoint(at), m = body.mass();
        const pull = goal.clone().sub(at).multiplyScalar(420).sub(new THREE.Vector3(v.x, v.y, v.z).multiplyScalar(24)).clampLength(0, 900);
        body.applyImpulseAtPoint(pull.multiplyScalar(m * DT), at, true);
      }
      this.world.step();
    }
    for (const { body, parts } of this.bodies.values()) {
      const t = body.translation(), q = body.rotation();
      if (t.y < -3 || Math.hypot(t.x, t.z) > 6) { this.raise(0.02); break; }
      for (const p of parts) {
        p.node.position.set(t.x / this.s, t.y / this.s, t.z / this.s);
        p.node.quaternion.set(q.x, q.y, q.z, q.w);
      }
    }
    if (!this.held) this.follow();
  }

  // the camera keeps up with a model that rolls away
  follow() {
    const st = this.stage, mid = new THREE.Vector3();
    for (const { body } of this.bodies.values()) { const c = body.worldCom(); mid.x += c.x; mid.z += c.z; }
    mid.multiplyScalar(1 / this.bodies.size / this.s).setY(st.center.y);
    const move = mid.sub(st.controls.target).setY(0).multiplyScalar(0.06);
    st.controls.target.add(move);
    st.camera.position.add(move);
  }

  end() {
    const st = this.stage;
    st.live = false;
    st.onFrame = st.grab = st.pull = st.release = null;
    st.controls.enabled = true;
    st.parts.forEach((p) => { p.node.position.set(0, 0, 0); p.node.quaternion.identity(); });
    this.world.free();
    st._place(...st.angle);
    st.draw();
  }
}
