// Right side: sizes and parts, trying it out, getting it printed.
import * as api from "./api.js";
import { app, busy, current, errorText, update } from "./main.js";
import { setTool } from "./tools.js";
import { $, el, icon, segments, select } from "./dom.js";
import { t, num, parse } from "./i18n.js";

const PRINTERS = [
  ["Anycubic Kobra S1", 250, 250, 250], ["Anycubic Kobra 3", 250, 250, 260],
  ["Bambu Lab A1", 256, 256, 256], ["Bambu Lab A1 mini", 180, 180, 180], ["Bambu Lab P1S / P2S / X1C", 256, 256, 256],
  ["Creality K1", 220, 220, 250], ["Creality K1 Max", 300, 300, 300], ["Creality Ender-3 V3", 220, 220, 250],
  ["Elegoo Centauri Carbon", 256, 256, 256],
  ["Prusa Core One", 250, 220, 270], ["Prusa MK4S", 250, 210, 220], ["Prusa MINI+", 180, 180, 180],
];
const load = { kg: 1, held: "base", way: "down", material: "pla", spot: null };
let timer = null;

export function leavePane() {
  clearTimeout(timer);
  const st = app.stage;
  if (!st) return;
  st.stopPhysics();
  st.stress(null);
  st.highlight(null);
  if (app.tab === "build") { st.setBed(null); if (st.report) st.arrange("assembled"); }
}

export function renderPane() {
  const v = current(), pane = $("pane");
  if (!v) { pane.replaceChildren(el("p", { class: "hint", text: t("pane.wait") })); return; }
  pane.replaceChildren(...({ design, try: tryIt, build }[app.tab] || design)(v));
}

const block = (title, ...kids) => el("section", {}, el("h3", { text: title }), ...kids);

// ---------- sizes ----------
function design(v) {
  const err = el("p", { class: "error" });
  const send = (values) => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      if (busy()) return;
      const { id } = app.project;
      try { update(await api.tune(id, app.version, values)); } catch (e) { err.textContent = errorText(e); }
    }, 250);
  };
  const sliders = v.report.params.map((p) => {
    const span = p.hi - p.lo, step = p.whole ? 1 : span > 40 ? 0.5 : span > 8 ? 0.1 : 0.05;
    const range = el("input", { type: "range", min: p.lo, max: p.hi, step, "aria-label": p.label });
    const box = el("input", { inputmode: "decimal", "aria-label": p.label, value: num(p.value, 2) });
    range.value = p.value;
    range.oninput = () => { box.value = num(Number(range.value), 2); };
    range.onchange = () => send({ [p.name]: Number(range.value) });
    box.onchange = () => {
      const n = Math.min(p.hi, Math.max(p.lo, parse(box.value)));
      if (!Number.isFinite(n)) { box.value = num(p.value, 2); return; }
      range.value = n;
      box.value = num(n, 2);
      send({ [p.name]: n });
    };
    range.disabled = box.disabled = busy();
    return el("label", { class: "slider" }, el("span", { text: p.label }), range, box);
  });
  const parts = v.report.parts.map((p, i) => el("li", { onmouseenter: () => app.stage?.highlight(i), onmouseleave: () => app.stage?.highlight(null) },
    el("i", { style: `background:${p.color}` }), el("span", { text: p.name }), el("small", { text: p.dims.map((d) => num(d)).join(" × ") })));
  return [
    block(t("design.sizes"), ...(sliders.length ? [el("div", { class: "stack" }, ...sliders)] : [el("p", { class: "hint", text: t("design.nosliders") })]), err),
    block(t("design.parts"), el("ul", { class: "parts" }, ...parts)),
    block(t("design.whole"), el("dl", { class: "facts" },
      el("dt", { text: t("facts.dims") }), el("dd", { text: `${v.report.dims.map((d) => num(d)).join(" × ")} mm` }),
      el("dt", { text: t("facts.volume") }), el("dd", { text: `${num(v.report.volume_cm3)} cm³` }))),
  ];
}

// ---------- physics and strength ----------
function tryIt(v) {
  const st = app.stage;
  const on = Boolean(st?.physics);
  const start = el("button", { type: "button", class: on ? "btn" : "btn primary", text: t(on ? "try.end" : "try.start") });
  start.onclick = async () => {
    if (st.physics) st.stopPhysics();
    else { start.disabled = true; setTool(null); st.stress(null); await st.startPhysics(); }
    renderPane();
  };
  const tip = v.report.tip_deg;
  const verdict = tip >= 15 ? "try.tip.good" : tip >= 6 ? "try.tip.mid" : tip >= 1 ? "try.tip.bad" : "try.tip.none";

  const result = el("div", { "aria-live": "polite" });
  const go = el("button", { type: "button", class: "btn wide pick", text: t("load.pick") });
  const run = async (hit) => {
    st.setMode("orbit");
    st.onPick = null;
    st.mark([{ kind: "pin", at: hit.at, text: "↓" }]);
    go.disabled = true;
    go.textContent = t("load.busy");
    const direction = load.way === "down" ? [0, 0, -1] : load.way === "in" ? hit.normal.map((n) => -n) : hit.normal;
    try {
      const r = await api.stress(app.project.id, { version: app.version, piece: hit.part.piece, at: hit.at, direction, kg: load.kg, held: load.held, material: load.material });
      if (current()?.rev !== v.rev || app.tab !== "try") return;
      st.stress(r);
      result.replaceChildren(
        el("p", { class: "verdict", text: r.holds_kg >= 500 ? t("load.holds.lot") : t("load.holds", { kg: num(r.holds_kg, r.holds_kg < 10 ? 1 : 0) }) }),
        el("p", { text: r.sag_mm < 0.01 ? t("load.stiff", { kg: num(load.kg, 2) }) : t("load.sag", { kg: num(load.kg, 2), mm: num(r.sag_mm, 2) }) }),
        el("div", { class: "scale" }), el("div", {}, el("span", { text: t("load.low") }), el("span", { text: t("load.high") })),
      );
    } catch (e) { result.replaceChildren(el("p", { class: "error", text: errorText(e) })); }
    go.disabled = false;
    go.textContent = t("load.again");
  };
  go.onclick = () => {
    setTool(null);
    if (st.physics) { st.stopPhysics(); renderPane(); $("pane").querySelector(".pick").click(); return; }
    st.stress(null);
    result.replaceChildren(el("p", { text: t("load.click") }));
    st.setMode("load");
    st.onPick = run;
  };
  const kg = el("input", { inputmode: "decimal", value: num(load.kg, 2), "aria-label": t("load.kg") });
  kg.oninput = () => { const n = parse(kg.value); if (n > 0 && n <= 500) load.kg = n; };
  const field = (label, control) => el("div", { class: "field" }, el("span", { text: label }), control);

  return [
    block(t("try.title"), el("p", { text: t(on ? "try.on" : "try.off") }), el("div", { class: "row", style: "margin-top:12px" }, start,
      ...(on ? [el("button", { type: "button", class: "btn", text: t("try.drop"), onclick: () => st.physics.drop() }), el("button", { type: "button", class: "btn", text: t("try.push"), onclick: () => st.physics.push() })] : []))),
    block(t("try.tip"), el("p", {}, t(verdict, { deg: num(tip, 0) }))),
    block(t("load.title"), el("div", { class: "stack" },
      el("div", { class: "two" }, field(t("load.kg"), el("span", { class: "unit" }, kg, el("i", { text: "kg" }))), field(t("load.material"), select([["pla", "PLA"], ["petg", "PETG"], ["abs", "ABS"]], load.material, (m) => { load.material = m; }, t("load.material")))),
      field(t("load.held"), segments([["base", t("load.base")], ["back", t("load.back")]], load.held, (h) => { load.held = h; }, t("load.held"))),
      field(t("load.way"), segments([["down", t("load.down")], ["in", t("load.in")], ["out", t("load.out")]], load.way, (w) => { load.way = w; }, t("load.way"))),
      go, result, el("p", { class: "hint", text: t("load.note") }))),
  ];
}

// ---------- printing ----------
function build(v) {
  const st = app.stage, r = v.report;
  const name = localStorage.getItem("unflat.printer") || PRINTERS[0][0];
  const printer = PRINTERS.find((p) => p[0] === name) || PRINTERS[0];
  const size = printer.slice(1);
  st?.setBed({ size });
  if (st?.report === r || st?.parts.length === r.parts.length) st.arrange("bed", st.layout === "bed");
  const fits = r.bed[0] <= size[0] && r.bed[1] <= size[1] && r.bed[2] <= size[2];
  const link = (kind, label, cls = "btn") => el("a", { class: cls, href: api.fileUrl(app.project.id, v, `print.${kind}`), download: "" }, ...(cls.includes("primary") ? [icon("down")] : []), label);
  const loose = r.pieces.filter((p) => p.islands > 1);
  return [
    el("section", { class: "stack" },
      el("div", { class: "field" }, el("span", { text: t("build.printer") }), select(PRINTERS.map((p) => [p[0], p[0]]), printer[0], (p) => { localStorage.setItem("unflat.printer", p); renderPane(); }, t("build.printer"))),
      el("p", { class: fits ? "" : "warn", text: t(fits ? "build.fits" : "build.big", { size: r.bed.map((d) => num(d, 0)).join(" × ") }) }),
      ...loose.map((p) => el("p", { class: "warn", text: t("build.loose", { piece: r.pieces.length > 1 ? p.name : r.title || p.name, n: p.islands }) })),
      link("3mf", t("build.3mf"), "btn primary wide"),
      el("div", { class: "row" }, link("stl", "STL", "btn small"), link("obj", "OBJ", "btn small"), link("py", t("build.script"), "btn small"))),
    ...(r.steps.length ? [block(t("build.steps"), el("ol", { class: "steps" }, ...r.steps.map((s) => el("li", {}, el("span", { text: s })))))] : []),
    ...(r.needs.length ? [block(t("build.needs"), el("ul", { class: "stack" }, ...r.needs.map((n) => el("li", { text: `${n.count} × ${n.what}` }))))] : []),
    ...(r.pieces.length > 1 ? [block(t("build.pieces"), el("ul", { class: "stack" }, ...r.pieces.map((p) => el("li", { text: `${p.name}, ${p.dims.map((d) => num(d, 0)).join(" × ")} mm` }))))] : []),
    el("p", { class: "hint", text: t("build.weight", { g: num(r.volume_cm3 * 1.24, 0) }) }),
  ];
}
