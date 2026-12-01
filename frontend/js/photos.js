// Photo inputs: one big drop zone (single mode) and four slots around a top-down sketch (multi mode).
import { t, num } from "./i18n.js";

const VIEWS = ["front", "back", "left", "right"];
const OK_TYPES = ["image/png", "image/jpeg", "image/webp"];
const MIN_SIDE = 64;

const files = {}; // view -> { file, url, w, h }
let maxMb = 20;
let onChange = () => {};
let onError = () => {};
let mode = "single";
const slotEls = {};
let single;

export const getMode = () => mode;
export const hasFront = () => Boolean(files.front);
export const getFiles = () => {
  const out = {};
  for (const v of mode === "multi" ? VIEWS : ["front"]) if (files[v]) out[v] = files[v].file;
  return out;
};
export function setMaxMb(n) { maxMb = n; }
export function setMode(m) {
  mode = m;
  document.getElementById("single-zone").hidden = m !== "single";
  document.getElementById("multi-zone").hidden = m !== "multi";
}
export function relabel() {
  for (const v of VIEWS) if (slotEls[v]) renderSlot(v);
  renderSingle();
}

function readDims(url) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve({ w: img.naturalWidth, h: img.naturalHeight });
    img.onerror = () => reject(new Error("decode"));
    img.src = url;
  });
}

async function accept(view, file) {
  if (!file) return;
  if (!OK_TYPES.includes(file.type) && !/\.(png|jpe?g|webp)$/i.test(file.name || "")) return onError("bad_format", {});
  if (file.size > maxMb * 1024 * 1024) return onError("file_too_large", { limit: maxMb });
  const url = URL.createObjectURL(file);
  let dims;
  try { dims = await readDims(url); } catch { URL.revokeObjectURL(url); return onError("bad_format", {}); }
  if (Math.min(dims.w, dims.h) < MIN_SIDE) { URL.revokeObjectURL(url); return onError("too_small", { min: MIN_SIDE }); }
  if (files[view]) URL.revokeObjectURL(files[view].url);
  files[view] = { file, url, ...dims };
  onError(null);
  render(view);
  onChange();
}

function remove(view) {
  if (!files[view]) return;
  URL.revokeObjectURL(files[view].url);
  delete files[view];
  render(view);
  onChange();
}

function render(view) {
  renderSlot(view);
  if (view === "front") renderSingle();
}

function renderSingle() {
  const f = files.front;
  single.querySelector(".drop-empty").hidden = Boolean(f);
  const filled = single.querySelector(".drop-filled");
  filled.hidden = !f;
  single.classList.toggle("is-filled", Boolean(f));
  if (f) {
    filled.querySelector("img").src = f.url;
    filled.querySelector(".name").textContent = f.file.name || "clipboard.png";
    filled.querySelector(".dim").textContent = t("photo.size", { w: num(f.w), h: num(f.h) });
    filled.querySelector(".chip").textContent = t("photo.replace");
    single.setAttribute("aria-label", `${t("view.front")}: ${t("photo.replace")}`);
  } else {
    single.setAttribute("aria-label", `${t("photo.drop")}. ${t("photo.drop.alt")}`);
  }
  single.querySelector("#drop-fmt").textContent = t("photo.formats", { mb: maxMb });
}

function renderSlot(view) {
  const el = slotEls[view];
  const f = files[view];
  const name = t(`view.${view}`);
  el.dataset.filled = String(Boolean(f));
  el.querySelector(".slot-name span").textContent = name;
  el.querySelector(".slot-tag").textContent = view === "front" ? t("view.required") : "";
  el.setAttribute("aria-label", t(f ? "view.slot.filled" : "view.slot", { view: view === "front" ? `${name}, ${t("view.required")}` : `${name}, ${t("view.optional")}` }));
  el.querySelector(".slot-hint").hidden = Boolean(f);
  const img = el.querySelector("img");
  img.hidden = !f;
  if (f) img.src = f.url;
  el.querySelector(".drop-remove").hidden = !f;
  el.querySelector(".drop-remove").setAttribute("aria-label", `${t("photo.remove")}: ${name}`);
}

function bindZone(el, view) {
  const input = el.querySelector('input[type="file"]');
  const open = () => input.click();
  el.addEventListener("click", (e) => { if (!e.target.closest(".drop-remove")) open(); });
  el.addEventListener("keydown", (e) => {
    if ((e.key === "Enter" || e.key === " ") && e.target === el) { e.preventDefault(); open(); }
    if ((e.key === "Delete" || e.key === "Backspace") && e.target === el) remove(view);
  });
  input.addEventListener("change", () => { accept(view, input.files[0]); input.value = ""; });
  el.querySelector(".drop-remove").addEventListener("click", (e) => { e.stopPropagation(); remove(view); el.focus(); });
  let depth = 0;
  el.addEventListener("dragenter", (e) => { e.preventDefault(); depth++; el.dataset.over = "true"; });
  el.addEventListener("dragover", (e) => { e.preventDefault(); e.dataTransfer.dropEffect = "copy"; });
  el.addEventListener("dragleave", () => { if (--depth <= 0) { depth = 0; delete el.dataset.over; } });
  el.addEventListener("drop", (e) => {
    e.preventDefault();
    depth = 0;
    delete el.dataset.over;
    const f = e.dataTransfer.files && e.dataTransfer.files[0];
    if (f) accept(view, f);
  });
}

function buildSlot(view) {
  const el = document.querySelector(`.slot[data-view="${view}"]`);
  el.tabIndex = 0;
  el.setAttribute("role", "button");
  el.innerHTML = `
    <input type="file" accept="image/png,image/jpeg,image/webp" hidden>
    <img alt="" hidden>
    <div class="slot-name"><span></span><span class="slot-tag"></span></div>
    <svg class="i slot-hint" aria-hidden="true"><use href="#i-plus"/></svg>
    <button type="button" class="drop-remove" hidden><svg class="i"><use href="#i-x"/></svg></button>`;
  slotEls[view] = el;
  bindZone(el, view);
}

export function initPhotos(opts) {
  onChange = opts.onChange;
  onError = opts.onError;
  single = document.getElementById("drop-single");
  bindZone(single, "front");
  VIEWS.forEach(buildSlot);
  VIEWS.forEach(renderSlot);
  renderSingle();

  // keep the browser from opening a photo that misses the zone
  for (const ev of ["dragover", "drop"]) window.addEventListener(ev, (e) => { if (e.dataTransfer && [...e.dataTransfer.types].includes("Files")) e.preventDefault(); });

  document.addEventListener("paste", (e) => {
    const f = [...(e.clipboardData?.files || [])].find((x) => x.type.startsWith("image/"));
    if (!f) return;
    e.preventDefault();
    const order = mode === "multi" ? VIEWS : ["front"];
    accept(order.find((v) => !files[v]) || "front", f);
  });
}
