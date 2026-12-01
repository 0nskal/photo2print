// Settings state, presets and the settings form. No framework: rebuild rows on language change.
import { t, num } from "./i18n.js";

export const DEFAULTS = {
  remove_bg: true,
  steps: 50,
  guidance: 5.0,
  octree_resolution: 256,
  seed: -1,
  max_faces: 200000,
  target_mm: 0,
};

export const PRESETS = {
  fast: { steps: 30, octree_resolution: 256 },
  standard: { steps: 50, octree_resolution: 256 },
  high: { steps: 50, octree_resolution: 384 },
};

const ROWS = [
  { key: "remove_bg", kind: "switch" },
  { key: "target_mm", kind: "number", min: 0, max: 1000, step: 1, unit: true, recLabel: "0" },
  { key: "steps", kind: "slider", min: 10, max: 100, step: 1, adv: true },
  { key: "guidance", kind: "slider", min: 1, max: 10, step: 0.5, adv: true, digits: 1 },
  { key: "octree_resolution", kind: "segment", values: [256, 384, 512], adv: true },
  { key: "max_faces", kind: "number", min: 0, max: 2000000, step: 10000, adv: true, chips: [100000, 200000, 0] },
  { key: "seed", kind: "seed", adv: true },
];

const state = { ...DEFAULTS };
let ui = null;
const openHelp = new Set();
let listener = () => {};

export const getSettings = () => ({ ...state });

export function setSetting(key, value) {
  state[key] = value;
  sync();
  listener(getSettings());
}

export function currentPreset() {
  for (const [name, p] of Object.entries(PRESETS)) {
    if (state.steps === p.steps && state.octree_resolution === p.octree_resolution) return name;
  }
  return "custom";
}

function fmt(row, v) {
  if (row.key === "remove_bg") return v ? t("set.on") : t("set.off");
  if (row.key === "max_faces") return v === 0 ? t("set.none") : num(v);
  if (row.key === "target_mm") return v === 0 ? "0" : `${num(v)} ${t("unit.mm")}`;
  if (row.key === "seed") return v < 0 ? t("set.random") : String(v);
  if (row.digits) return Number(v).toFixed(row.digits);
  return num(v);
}

function recText(row) {
  const v = DEFAULTS[row.key];
  if (row.key === "remove_bg") return t("set.on");
  if (row.key === "seed") return "-1";
  if (row.key === "max_faces") return num(v);
  return row.digits ? Number(v).toFixed(row.digits) : num(v);
}

const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

function buildRow(row) {
  const el = document.createElement("div");
  el.className = "row";
  el.dataset.key = row.key;
  const id = `set-${row.key}`;

  const head = document.createElement("div");
  head.className = "row-head";
  const label = document.createElement("label");
  label.className = "row-label";
  label.id = `${id}-label`;
  label.textContent = t(`set.${row.key}`);
  head.append(label);

  const value = document.createElement("span");
  value.className = "row-value";
  value.dataset.role = "value";

  if (row.kind === "switch") {
    const sw = document.createElement("button");
    sw.type = "button";
    sw.className = "switch";
    sw.setAttribute("role", "switch");
    sw.setAttribute("aria-labelledby", label.id);
    sw.dataset.role = "switch";
    sw.addEventListener("click", () => setSetting(row.key, !state[row.key]));
    label.addEventListener("click", () => sw.click());
    head.append(value, sw);
  } else {
    head.append(value);
  }

  const help = document.createElement("button");
  help.type = "button";
  help.className = "help-btn";
  help.textContent = "?";
  help.setAttribute("aria-label", `${t("set.help")}: ${t(`set.${row.key}`)}`);
  help.setAttribute("aria-controls", `${id}-help`);
  head.append(help);
  el.append(head);

  const helpBox = document.createElement("div");
  helpBox.className = "row-help";
  helpBox.id = `${id}-help`;
  const p = document.createElement("span");
  p.textContent = t(`set.${row.key}.d`);
  const rec = document.createElement("span");
  rec.className = "rec-line";
  rec.innerHTML = "";
  rec.append(document.createTextNode(t("set.recommended", { value: "" })));
  const b = document.createElement("b");
  b.textContent = recText(row);
  rec.append(b);
  helpBox.append(p, rec);
  const open = openHelp.has(row.key);
  helpBox.hidden = !open;
  help.setAttribute("aria-expanded", String(open));
  help.addEventListener("click", () => {
    const now = helpBox.hidden;
    helpBox.hidden = !now;
    help.setAttribute("aria-expanded", String(now));
    now ? openHelp.add(row.key) : openHelp.delete(row.key);
  });

  if (row.kind === "slider") {
    const ctl = document.createElement("div");
    ctl.className = "row-ctl";
    const wrap = document.createElement("div");
    wrap.className = "slider-wrap";
    const input = document.createElement("input");
    input.type = "range";
    input.min = row.min; input.max = row.max; input.step = row.step;
    input.setAttribute("aria-labelledby", label.id);
    input.dataset.role = "input";
    input.addEventListener("input", () => setSetting(row.key, Number(input.value)));
    const tick = document.createElement("span");
    tick.className = "rec-tick";
    tick.style.setProperty("--rec", String((DEFAULTS[row.key] - row.min) / (row.max - row.min)));
    tick.dataset.label = recText(row);
    tick.title = t("set.recommended", { value: recText(row) });
    wrap.append(input, tick);
    ctl.append(wrap);
    el.append(ctl);
  } else if (row.kind === "segment") {
    const ctl = document.createElement("div");
    ctl.className = "row-ctl";
    const seg = document.createElement("div");
    seg.className = "seg";
    seg.setAttribute("role", "radiogroup");
    seg.setAttribute("aria-labelledby", label.id);
    for (const v of row.values) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.setAttribute("role", "radio");
      btn.className = "mono";
      btn.dataset.value = String(v);
      btn.textContent = String(v);
      btn.title = v === DEFAULTS[row.key] ? t("set.recommended", { value: v }) : "";
      btn.addEventListener("click", () => setSetting(row.key, v));
      seg.append(btn);
    }
    ctl.append(seg);
    el.append(ctl);
  } else if (row.kind === "number" || row.kind === "seed") {
    const ctl = document.createElement("div");
    ctl.className = "row-ctl";
    const box = document.createElement("div");
    box.className = "num";
    const input = document.createElement("input");
    input.type = "number";
    input.inputMode = row.kind === "seed" ? "numeric" : "decimal";
    input.dataset.role = "input";
    input.setAttribute("aria-labelledby", label.id);
    if (row.kind === "seed") { input.min = -1; input.step = 1; } else { input.min = row.min; input.max = row.max; input.step = row.step; }
    input.addEventListener("input", () => {
      const v = Number(input.value);
      if (input.value === "" || !Number.isFinite(v)) return;
      const ok = row.kind === "seed" ? Number.isInteger(v) && v >= -1 && v <= 2147483647 : v >= row.min && v <= row.max;
      if (ok) { state[row.key] = row.kind === "seed" || row.key === "max_faces" ? Math.round(v) : v; syncValueOnly(row); listener(getSettings()); }
    });
    input.addEventListener("change", () => {
      let v = Number(input.value);
      if (!Number.isFinite(v) || input.value === "") v = DEFAULTS[row.key];
      v = row.kind === "seed" ? clamp(Math.round(v), -1, 2147483647) : clamp(v, row.min, row.max);
      if (row.key === "max_faces" && v !== 0) v = Math.max(1000, Math.round(v));
      setSetting(row.key, v);
    });
    box.append(input);
    if (row.unit) {
      const u = document.createElement("span");
      u.className = "unit";
      u.textContent = t("unit.mm");
      box.append(u);
    }
    ctl.append(box);
    if (row.kind === "seed") {
      const rnd = document.createElement("button");
      rnd.type = "button";
      rnd.className = "ghost";
      rnd.textContent = t("set.random");
      rnd.title = t("set.random.title");
      rnd.addEventListener("click", () => setSetting("seed", -1));
      ctl.append(rnd);
    }
    el.append(ctl);
    if (row.chips) {
      const chips = document.createElement("div");
      chips.className = "chips";
      chips.style.marginTop = "8px";
      for (const v of row.chips) {
        const c = document.createElement("button");
        c.type = "button";
        c.className = "ghost";
        c.dataset.value = String(v);
        c.textContent = v === 0 ? "0" : `${v / 1000}k`;
        c.addEventListener("click", () => setSetting(row.key, v));
        chips.append(c);
      }
      el.append(chips);
    }
  }
  el.append(helpBox);
  return el;
}

function syncValueOnly(row) {
  const el = ui.rows[row.key];
  if (!el) return;
  const value = el.querySelector('[data-role="value"]');
  if (value) value.textContent = fmt(row, state[row.key]);
}

function sync() {
  if (!ui) return;
  for (const row of ROWS) {
    const el = ui.rows[row.key];
    const v = state[row.key];
    syncValueOnly(row);
    const input = el.querySelector('[data-role="input"]');
    if (input && document.activeElement !== input) input.value = String(v);
    if (row.kind === "slider") {
      input.style.setProperty("--pct", `${((v - row.min) / (row.max - row.min)) * 100}%`);
      input.setAttribute("aria-valuetext", fmt(row, v));
    }
    if (row.kind === "switch") el.querySelector('[data-role="switch"]').setAttribute("aria-checked", String(v));
    if (row.kind === "segment") el.querySelectorAll("[role=radio]").forEach((b) => b.setAttribute("aria-checked", String(Number(b.dataset.value) === v)));
    if (row.chips) el.querySelectorAll(".chips .ghost").forEach((b) => b.setAttribute("aria-pressed", String(Number(b.dataset.value) === v)));
  }
  // presets
  const cur = currentPreset();
  ui.presets.querySelectorAll("button").forEach((b) => {
    const on = b.dataset.preset === cur;
    b.setAttribute("aria-checked", String(on));
    if (b.dataset.preset === "custom") b.classList.toggle("on", on);
  });
  ui.presetHint.textContent = t(`preset.${cur}.d`);
}

export function renderSettings() {
  ui.basic.replaceChildren();
  ui.adv.replaceChildren();
  ui.rows = {};
  for (const row of ROWS) {
    const el = buildRow(row);
    ui.rows[row.key] = el;
    (row.adv ? ui.adv : ui.basic).append(el);
  }
  ui.presets.replaceChildren();
  for (const name of ["fast", "standard", "high", "custom"]) {
    const b = document.createElement("button");
    b.type = "button";
    b.setAttribute("role", "radio");
    b.dataset.preset = name;
    b.textContent = t(`preset.${name}`);
    if (name === "custom") { b.classList.add("custom"); b.tabIndex = -1; b.setAttribute("aria-disabled", "true"); }
    else b.addEventListener("click", () => { Object.assign(state, PRESETS[name]); sync(); listener(getSettings()); });
    ui.presets.append(b);
  }
  sync();
}

export function initSettings({ basic, adv, presets, presetHint, onChange }) {
  ui = { basic, adv, presets, presetHint, rows: {} };
  listener = onChange || (() => {});
  renderSettings();
}
