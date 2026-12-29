// Tools under the model: point at a spot, measure, look inside, pull apart, add a shape.
import * as api from "./api.js";
import { app, busy, current, errorText, render, showMarks, update } from "./main.js";
import { $, el, segments } from "./dom.js";
import { t, num, parse } from "./i18n.js";

let tool = null, ends = [], cut = { axis: "x", t: 0.5 };
let shape = { op: "cut", shape: "cylinder", size: 5, depth: 10, spot: null };
export const currentTool = () => tool;

export function setTool(next) {
  if (next === tool && next !== null) return;
  const st = app.stage, was = tool;
  tool = next;
  ends = [];
  shape.spot = null;
  document.querySelectorAll("#tools button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.tool === tool)));
  if (!st) return;
  if (was === "section") st.section(null);
  if (was === "explode" && st.layout === "exploded") st.arrange("assembled");
  if (tool) { st.stress(null); st.stopPhysics(); if (st.layout === "bed") { st.setBed(null); st.arrange("assembled"); } }
  st.setMode({ point: "point", measure: "measure", shape: "shape" }[tool] || "orbit");
  st.onPick = { point: pickSpot, measure: pickEnd, shape: pickPlace }[tool] || null;
  if (tool === "section") st.section(cut.axis, cut.t);
  if (tool === "explode") st.arrange("exploded");
  showMarks();
  renderTool();
}

function pickSpot(hit) {
  if (app.spots.length >= 8) return;
  app.spots.push({ part: hit.part.name, at: hit.at, normal: hit.normal });
  setTool(null);
  render();
  $("ask").focus();
}

function pickEnd(hit) {
  ends = ends.length === 1 ? [ends[0], hit.at] : [hit.at];
  const mm = ends[1] ? Math.hypot(...ends[0].map((v, i) => v - ends[1][i])) : 0;
  app.stage.mark([{ kind: "line", a: ends[0], b: ends[1], text: `${num(mm)} mm` }]);
}

function pickPlace(hit) {
  shape.spot = hit;
  ghost();
  renderTool();
}

function ghost() {
  if (shape.spot) app.stage.mark([{ kind: "ghost", ...shape, at: shape.spot.at, normal: shape.spot.normal }]);
}

function number(key, label) {
  const input = el("input", { inputmode: "decimal", value: num(shape[key]) });
  input.oninput = () => { const v = parse(input.value); if (v >= 0.4 && v <= 500) { shape[key] = v; ghost(); } };
  return el("label", { class: "num" }, label, el("span", { class: "unit" }, input, el("i", { text: "mm" })));
}

async function apply(btn, err) {
  btn.disabled = true;
  try {
    const { op, size, depth, spot } = shape;
    const p = await api.shape(app.project.id, { version: app.version, op, shape: shape.shape, size, depth, at: spot.at, normal: spot.normal, color: spot.part.color, piece: spot.part.piece });
    update(p);
  } catch (e) { err.textContent = errorText(e); btn.disabled = false; }
}

export function renderTool() {
  const box = $("tool-panel");
  box.hidden = !tool || tool === "explode" || busy();
  if (box.hidden) return;
  if (tool === "point") box.replaceChildren(t("tool.point.d"));
  if (tool === "measure") box.replaceChildren(t("tool.measure.d"));
  if (tool === "section") {
    const slide = el("input", { type: "range", min: 0, max: 1, step: 0.005, "aria-label": t("tool.section.pos") });
    slide.value = cut.t;
    slide.oninput = () => { cut.t = Number(slide.value); app.stage.section(cut.axis, cut.t); };
    box.replaceChildren(segments([["x", t("axis.x")], ["y", t("axis.y")], ["z", t("axis.z")]], cut.axis, (a) => { cut.axis = a; app.stage.section(a, cut.t); }, t("tool.section")), slide);
  }
  if (tool === "shape") {
    const err = el("span", { class: "error" });
    const again = (k) => (v) => { shape[k] = v; ghost(); renderTool(); };
    const ok = el("button", { type: "button", class: "btn primary small", text: t(shape.op === "cut" ? "shape.cut.go" : "shape.add.go"), disabled: !shape.spot });
    ok.onclick = () => apply(ok, err);
    box.replaceChildren(
      segments([["cut", t("shape.cut")], ["add", t("shape.add")]], shape.op, again("op"), t("tool.shape")),
      segments([["cylinder", t("shape.cylinder")], ["box", t("shape.box")], ["sphere", t("shape.sphere")]], shape.shape, again("shape"), t("shape.kind")),
      number("size", shape.shape === "box" ? t("shape.side") : t("shape.diameter")),
      ...(shape.shape === "sphere" ? [] : [number("depth", shape.op === "cut" ? t("shape.depth") : t("shape.height"))]),
      shape.spot ? ok : el("span", { text: t("tool.shape.d") }), err,
    );
  }
}
export { current };
