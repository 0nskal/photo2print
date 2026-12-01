import { t, setLang, detectLang, getLang, onLang, applyDom, num, duration } from "./i18n.js";
import * as api from "./api.js";
import { initSettings, renderSettings, getSettings, setSetting } from "./settings.js";
import { initPhotos, setMode, getMode, getFiles, hasFront, relabel, setMaxMb } from "./photos.js";
import { Viewer } from "./viewer.js";
import { showProgress, resetProgress, renderEvent, relabelProgress, cancelling } from "./progress.js";

const $ = (id) => document.getElementById(id);
const body = document.body;

const app = {
  health: null,
  busy: false,
  jobId: null,
  stopWatch: null,
  viewer: null,
  history: [],
  current: null, // history entry on screen
  lastError: null,
  installOpen: false,
  os: "win",
};

// ---------- helpers ----------
function storage(op, key, value) {
  try { return op === "get" ? sessionStorage.getItem(key) : sessionStorage.setItem(key, value); } catch { return null; }
}

function errorText(code, extra = {}, message = "") {
  const key = `err.${code}`;
  if (t(key) !== key) return t(key, { ...extra, message });
  if (code && code.startsWith("http_")) return t("err.generic", { message: message || code });
  return message ? t("err.generic", { message }) : t("err.internal");
}

const FIELD_ERRORS = new Set(["file_too_large", "bad_format", "too_small", "empty_file", "front_missing"]);

// ---------- generate button, hints ----------
function refreshGenerate() {
  const ready = hasFront() && !app.busy;
  const go = $("generate");
  go.setAttribute("aria-disabled", String(!ready));
  $("generate-label").textContent = app.busy ? t("gen.busy") : app.history.length ? t("gen.again") : t("gen.go");
  $("gen-hint").textContent = !app.busy && !hasFront() ? t("gen.need") : "";
  body.dataset.busy = String(app.busy);
}

function setPhotoError(code, extra) {
  const box = $("photo-error");
  if (!code) { box.hidden = true; return; }
  box.textContent = errorText(code, extra);
  box.hidden = false;
}

// ---------- engine / install panel ----------
function renderBadge() {
  const h = app.health;
  const b = $("engine-badge");
  if (!h) { b.hidden = true; return; }
  b.hidden = false;
  if (h.engine === "mock") {
    b.textContent = t("badge.demo");
    b.dataset.kind = "demo";
    b.title = t("badge.demo.title");
  } else {
    b.dataset.kind = "real";
    b.textContent = h.gpu ? t("badge.gpu", { name: h.gpu.name, vram: h.gpu.vram_gb }) : t("badge.hunyuan");
    b.title = "";
  }
  $("demo-banner").hidden = h.engine !== "mock";
}

const INSTALL_STEPS = {
  win: ["git clone https://github.com/0nskal/photo2print\ncd photo2print", ".\\install.ps1", "python -m photo2print"],
  lin: ["git clone https://github.com/0nskal/photo2print\ncd photo2print", "./install.sh", "python -m photo2print"],
};

function renderInstallSteps() {
  const ol = $("os-steps");
  ol.replaceChildren(...INSTALL_STEPS[app.os].map((cmd, i) => {
    const li = document.createElement("li");
    const p = document.createElement("span");
    p.textContent = t(`install.s${i + 1}`);
    const box = document.createElement("div");
    box.className = "code";
    const code = document.createElement("code");
    code.textContent = cmd;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.innerHTML = '<svg class="i" aria-hidden="true"><use href="#i-copy"/></svg><span></span>';
    btn.querySelector("span").textContent = t("install.copy");
    btn.addEventListener("click", async () => {
      try { await navigator.clipboard.writeText(cmd); } catch { return; }
      btn.querySelector("span").textContent = t("install.copied");
      setTimeout(() => { btn.querySelector("span").textContent = t("install.copy"); }, 1600);
    });
    box.append(code, btn);
    li.append(p, box);
    return li;
  }));
  document.querySelectorAll("#os-tabs button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.os === app.os)));
}

function reasonText(raw) {
  const missing = /missing Python packages: ([^)]+)/.exec(raw);
  if (/not installed/i.test(raw)) return t("install.why.missing", { pkgs: missing ? missing[1] : "" });
  if (/not implemented/i.test(raw)) return t("install.why.todo");
  return raw;
}

function renderInstall() {
  const h = app.health;
  const reason = $("install-reason");
  const why = h && h.fallback_reason;
  reason.hidden = !why;
  if (why) reason.textContent = t("install.reason", { reason: reasonText(why) });
  $("demo-go").hidden = !(h && h.engine === "mock");
  document.querySelector(".install-actions .hint").hidden = $("demo-go").hidden;
  renderInstallSteps();
}

function openInstall(open, focus = false) {
  app.installOpen = open;
  $("install").hidden = !open;
  body.dataset.install = open ? "open" : "closed";
  if (open) {
    renderInstall();
    if (focus) {
      $("install").scrollIntoView({ block: "start" });
      $("h-install").setAttribute("tabindex", "-1");
      $("h-install").focus({ preventScroll: true });
    }
  } else {
    storage("set", "p2p.installSeen", "1");
  }
}

// ---------- results ----------
function statRow(label, valueHtml, ok) {
  const row = document.createElement("div");
  const dt = document.createElement("dt");
  dt.textContent = label;
  const dd = document.createElement("dd");
  if (ok !== undefined) dd.dataset.ok = String(ok);
  if (valueHtml instanceof Node) dd.append(valueHtml); else dd.textContent = valueHtml;
  row.append(dt, dd);
  return row;
}

function fmtSize(bytes) {
  return bytes > 1048576 ? `${num(bytes / 1048576, 1)} MB` : `${num(Math.round(bytes / 1024))} KB`;
}

function renderResults() {
  const entry = app.current;
  $("results").hidden = !entry;
  if (!entry) return;
  const s = entry.stats;
  const stats = $("stats");
  stats.replaceChildren();
  stats.append(statRow(t("res.faces"), num(s.faces)));
  if (s.raw_faces !== s.faces) stats.append(statRow(t("res.raw"), num(s.raw_faces)));
  stats.append(statRow(t("res.tight"), t(s.watertight ? "res.tight.yes" : "res.tight.no"), s.watertight));
  const unit = s.dims_unit === "mm" ? t("unit.mm") : t("res.dims.model");
  stats.append(statRow(t("res.dims"), `${s.dims.map((d) => num(d, 1)).join(" × ")} ${unit}`));
  stats.append(statRow(t("res.time"), duration(s.time_s)));
  const seedWrap = document.createDocumentFragment();
  const seedBtn = document.createElement("button");
  seedBtn.type = "button";
  seedBtn.className = "mini";
  seedBtn.textContent = t("res.useSeed");
  seedBtn.addEventListener("click", () => setSetting("seed", s.seed));
  seedWrap.append(document.createTextNode(String(s.seed)), seedBtn);
  stats.append(statRow(t("res.seed"), seedWrap));

  const dl = $("downloads");
  dl.replaceChildren();
  for (const kind of ["stl", "glb", "obj"]) {
    const a = document.createElement("a");
    a.className = "dl";
    a.dataset.primary = String(kind === "stl");
    a.href = `${entry.files[kind]}?download=1`;
    a.setAttribute("download", "");
    a.innerHTML = '<svg class="i" aria-hidden="true"><use href="#i-down"/></svg><span><span class="dl-name"></span><span class="dl-sub"></span></span><span class="dl-size"></span>';
    a.querySelector(".dl-name").textContent = kind.toUpperCase();
    a.querySelector(".dl-sub").textContent = t(`res.dl.${kind}`).split(", ")[1] || "";
    a.querySelector(".dl-size").textContent = fmtSize(entry.sizes[kind]);
    a.setAttribute("aria-label", `${t("res.download")} ${kind.toUpperCase()}, ${t(`res.dl.${kind}`)}`);
    dl.append(a);
  }

  const hist = $("history");
  hist.hidden = app.history.length < 2;
  const list = $("history-list");
  list.replaceChildren(...app.history.map((h, i) => {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = `#${i + 1} · ${h.time} · ${num(h.stats.faces)}`;
    b.setAttribute("aria-label", t("res.history.item", { n: i + 1, time: h.time }));
    if (h === entry) b.setAttribute("aria-current", "true");
    b.addEventListener("click", () => showEntry(h, false));
    return b;
  }));
}

async function showEntry(entry, animate) {
  app.current = entry;
  renderResults();
  body.dataset.hasView = "true";
  try {
    await app.viewer.loadModel(entry.files.glb, { animate });
  } catch (err) {
    console.warn("model load failed", err);
  }
}

// ---------- error overlay ----------
function showViewerError(text) {
  $("viewer-error-text").textContent = text;
  $("viewer-error").hidden = false;
}
function hideViewerError() { $("viewer-error").hidden = true; app.lastError = null; }

// ---------- job flow ----------
async function generate() {
  if (app.busy) return;
  if (!hasFront()) { $("drop-single").focus(); $("gen-hint").textContent = t("gen.need"); return; }
  hideViewerError();
  setPhotoError(null);
  $("gen-hint").textContent = "";
  const settings = { ...getSettings(), mode: getMode() };
  app.busy = true;
  refreshGenerate();
  resetProgress();
  showProgress(true);
  app.viewer.startBuild();
  $("viewer").scrollIntoView({ block: "nearest", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  try {
    const { job_id } = await api.createJob(getFiles(), settings);
    app.jobId = job_id;
  } catch (err) {
    return fail(err.code, err.extra, err.message);
  }
  app.stopWatch = api.watchJob(app.jobId, onEvent, () => fail("lost"));
}

function onEvent(ev) {
  if (ev.stage === "done") return finish(ev);
  if (ev.stage === "error") {
    if (ev.code === "cancelled") return cancelled();
    return fail(ev.code, {}, ev.message);
  }
  renderEvent(ev);
  app.viewer.setProgress(ev.progress);
}

async function finish(ev) {
  renderEvent(ev);
  app.viewer.setProgress(1);
  const entry = {
    id: app.jobId,
    time: new Date().toLocaleTimeString(getLang() === "pl" ? "pl-PL" : "en-GB", { hour: "2-digit", minute: "2-digit" }),
    stats: ev.stats,
    files: ev.files,
    sizes: ev.sizes,
  };
  app.history.push(entry);
  app.busy = false;
  app.jobId = null;
  await showEntry(entry, true);
  refreshGenerate();
  const hold = matchMedia("(prefers-reduced-motion: reduce)").matches ? 400 : 1500;
  setTimeout(() => { if (!app.busy) showProgress(false); }, hold);
}

function cancelled() {
  endJob();
  $("gen-hint").textContent = t("cancelled");
}

function fail(code, extra = {}, message = "") {
  endJob();
  if (FIELD_ERRORS.has(code) && (extra.field === undefined || ["front", "back", "left", "right"].includes(extra.field))) {
    setPhotoError(code, { limit: extra.limit_mb, min: extra.min });
    $(getMode() === "multi" ? "multi-zone" : "single-zone").scrollIntoView({ block: "nearest" });
    return;
  }
  app.lastError = { code, extra, message };
  showViewerError(errorText(code, extra, message));
}

function endJob() {
  if (app.stopWatch) app.stopWatch();
  app.stopWatch = null;
  app.busy = false;
  app.jobId = null;
  app.viewer.endBuild();
  showProgress(false);
  if (app.current) app.viewer.loadModel(app.current.files.glb, { animate: false }).catch(() => {});
  refreshGenerate();
}

// ---------- modes ----------
function applyMode(mode) {
  setMode(mode);
  body.dataset.mode = mode;
  document.querySelectorAll("#mode button").forEach((b) => b.setAttribute("aria-checked", String(b.dataset.mode === mode)));
  $("mode-hint").textContent = t(`mode.${mode}.hint`);
  refreshGenerate();
}

// ---------- boot ----------
function wire() {
  document.querySelectorAll("[data-lang]").forEach((b) => b.addEventListener("click", () => setLang(b.dataset.lang)));
  document.querySelectorAll("#mode button").forEach((b) => b.addEventListener("click", () => applyMode(b.dataset.mode)));
  $("mode").addEventListener("keydown", (e) => {
    if (!["ArrowLeft", "ArrowRight"].includes(e.key)) return;
    const next = getMode() === "single" ? "multi" : "single";
    applyMode(next);
    document.querySelector(`#mode [data-mode="${next}"]`).focus();
  });
  $("generate").addEventListener("click", () => { if ($("generate").getAttribute("aria-disabled") !== "true") generate(); else if (!app.busy) $("gen-hint").textContent = t("gen.need"); });
  $("cancel").addEventListener("click", () => { if (app.jobId) { cancelling(); api.cancelJob(app.jobId); } });
  $("error-retry").addEventListener("click", () => { hideViewerError(); generate(); });

  document.querySelectorAll("[data-view3d]").forEach((b) => b.addEventListener("click", () => app.viewer.setView(b.dataset.view3d)));
  document.querySelectorAll("[data-shade]").forEach((b) => b.addEventListener("click", () => {
    app.viewer.shade(b.dataset.shade === "wire");
    document.querySelectorAll("[data-shade]").forEach((x) => x.setAttribute("aria-checked", String(x === b)));
  }));

  $("install-open").addEventListener("click", () => openInstall(!app.installOpen, true));
  $("demo-banner-link").addEventListener("click", () => openInstall(true, true));
  $("demo-go").addEventListener("click", () => { openInstall(false); $("drop-single").focus(); });
  document.querySelectorAll("#os-tabs button").forEach((b) => b.addEventListener("click", () => { app.os = b.dataset.os; renderInstallSteps(); }));
}

async function main() {
  await setLang(detectLang());
  wire();
  document.querySelectorAll("[data-lang]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.lang === getLang())));

  initSettings({
    basic: $("set-basic"), adv: $("set-adv"), presets: $("presets"), presetHint: $("preset-hint"),
    onChange: () => {},
  });
  initPhotos({
    onChange: () => {
      refreshGenerate();
      if (hasFront()) $("tips").open = false;
      if (hasFront()) setPhotoError(null);
    },
    onError: (code, extra) => setPhotoError(code, { limit: extra && extra.limit, min: extra && extra.min }),
  });
  app.viewer = new Viewer($("canvas-host"), { onFail: () => { $("viewer-nogl").hidden = false; $("viewer-empty").hidden = true; } });
  applyMode("single");
  resetProgress();

  onLang((lang) => {
    document.querySelectorAll("[data-lang]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.lang === lang)));
    renderSettings();
    relabel();
    relabelProgress();
    renderBadge();
    renderResults();
    applyMode(getMode());
    refreshGenerate();
    if (app.installOpen) renderInstall();
    if (app.lastError) showViewerError(errorText(app.lastError.code, app.lastError.extra, app.lastError.message));
  });

  try {
    app.health = await api.health();
    setMaxMb(app.health.max_upload_mb || 20);
    relabel();
    renderBadge();
    if (app.health.requested === "hunyuan" && app.health.engine === "mock" && !storage("get", "p2p.installSeen")) openInstall(true);
    if (app.health.engine !== "mock") $("demo-banner").hidden = true;
  } catch (err) {
    showViewerError(errorText("network"));
  }
  refreshGenerate();
  body.dataset.ready = "true";
  window.__p2p = app; // handy in the console and in the browser tests
}

main();
