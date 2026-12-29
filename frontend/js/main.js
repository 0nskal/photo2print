import * as api from "./api.js";
import { Stage } from "./stage.js";
import { startForm, renderShelf, relabelForm } from "./start.js";
import { t, has, num, clock, setLang, detectLang, getLang } from "./i18n.js";
import { el, $, icon } from "./dom.js";
import { renderPane, leavePane } from "./panes.js";
import { renderAccount, startAccount } from "./account.js";
import { setTool, renderTool, currentTool } from "./tools.js";

export const app = {
  state: null, stage: null, project: null, version: null, spots: [], tab: "design", seenDraft: null, unwatch: null,
};
export const current = () => app.project?.versions.find((v) => v.n === app.version) || null;
export const busy = () => ["queued", "running"].includes(app.project?.run?.state);
export function errorText(err) {
  if (has(`err.${err.code}`)) return t(`err.${err.code}`, { message: err.message || "" });
  return err.message ? t("err.other", { message: err.message }) : t("err.internal");
}

// ---------- screens ----------
export function goHome(push = true) {
  app.unwatch?.();
  Object.assign(app, { project: null, version: null, spots: [], seenDraft: null });
  setTool(null);
  leavePane();
  document.body.dataset.screen = "start";
  document.title = "Unflat";
  if (push) history.pushState(null, "", "#");
  app.stage?.clear();
  app.stage?.dropPhoto();
  showExample(false);
  refreshShelf();
}

async function refreshShelf() {
  try { app.state = await api.state(); } catch { return; }
  renderShelf(app.state.projects, { open: (id) => open(id), remove: async (id) => { await api.remove(id); refreshShelf(); } });
  relabelForm(app.state);
  renderAccount();
}

async function showExample(first) {
  if (!app.stage) return;
  const report = await (await fetch("demo/report.json")).json();
  if (app.project) return;
  app.stage.report = report;
  if (first) await app.stage.photo("demo/photo.jpg");
  if (app.project) return;
  if (first) await new Promise((r) => setTimeout(r, 700));
  if (app.project) return;
  app.stage.load("demo/model.glb", report, first ? "unflat" : "cut");
}

export async function open(id, push = true) {
  try { enter(await api.show(id), push); } catch { goHome(push); }
}

export function enter(project, push = true) {
  app.unwatch?.();
  Object.assign(app, { project, version: project.versions.at(-1)?.n ?? null, spots: [], seenDraft: null });
  document.body.dataset.screen = "work";
  if (push) history.pushState(null, "", `#${project.id}`);
  app.stage?.clear();
  app.stage?.dropPhoto();
  setTab(innerWidth <= 820 || !project.versions.length ? (innerWidth <= 820 ? "talk" : "design") : "design");
  if (app.version) showVersion(app.version, "cut");
  else if (project.photos) app.stage?.photo(api.photoUrl(project.id)).then(() => app.stage.waiting(busy()));
  render();
  if (busy()) follow();
}

export function follow() {
  app.unwatch?.();
  app.unwatch = api.watch(app.project.id, update);
}

// ---------- new state from the server ----------
export function update(project) {
  if (app.project?.id !== project.id) return;
  const had = app.project.versions.length, before = current();
  app.project = project;
  const draft = project.run?.draft;
  if (draft && draft.file !== app.seenDraft) {
    const how = app.seenDraft || had ? "wipe" : "unflat";
    app.seenDraft = draft.file;
    setTool(null);
    app.stage?.load(api.draftUrl(project.id, draft.file), draft.report, how).catch(() => {});
  }
  const last = project.versions.at(-1);
  if (last && (project.versions.length > had || (before && last.n === before.n && last.rev !== before.rev))) {
    const fromDraft = app.seenDraft;
    app.version = last.n;
    app.spots = [];
    app.seenDraft = null;
    if (fromDraft) { app.stage.report = last.report; showMarks(); } // the draft on screen is this very model
    else showVersion(last.n, last.kind === "tune" ? "cut" : "wipe");
    renderPane();
  }
  if (!busy()) app.stage?.waiting(false);
  render();
}

export function showVersion(n, how = "wipe") {
  app.version = n;
  const v = current();
  setTool(null);
  app.stage?.load(api.fileUrl(app.project.id, v, "model.glb"), v.report, how).then(() => { showMarks(); if (app.tab === "build") renderPane(); }).catch(() => {});
  renderPane();
  render();
}

export function showMarks() {
  app.stage?.mark(app.spots.map((s, i) => ({ kind: "pin", at: s.at, text: String(i + 1) })));
}

// ---------- conversation ----------
function phase(run) {
  if (run.state === "queued") return run.ahead ? t("run.queue", { n: run.ahead }) : t("run.start");
  if (run.stage === "look") return run.lines ? t("run.write") : app.project.photos ? t("run.look") : t("run.think");
  if (run.stage === "build") return t("run.build");
  if (run.stage === "fix") return t("run.fix");
  return run.lines ? t("run.correct") : t("run.check");
}

function render() {
  const p = app.project;
  if (!p) return;
  document.title = p.title ? `${p.title} · Unflat` : "Unflat";
  if (document.activeElement !== $("title")) $("title").value = p.title || t("top.new");
  const select = $("version");
  select.replaceChildren(...p.versions.toReversed().map((v) => el("option", { value: v.n, text: `v${v.n}` })));
  select.value = app.version ?? "";
  select.parentElement.hidden = !p.versions.length;

  const rows = [];
  if (p.photos) rows.push(["photos", () => el("li", {}, el("div", { class: "photos" }, ...Array.from({ length: p.photos }, (_, i) => el("img", { src: api.photoUrl(p.id, i), alt: t("log.photo") }))))]);
  if (p.settings.note) rows.push(["note", () => el("li", { class: "mine", text: p.settings.note })]);
  for (const v of p.versions) {
    if (v.kind === "change") rows.push([`q${v.n}`, () => el("li", { class: "mine", text: v.request })]);
    const byHand = v.kind === "shape" && v.request;
    const about = v.note || (byHand ? t(v.request.startsWith("+") ? "log.add" : "log.cut", { what: v.request.slice(2) }) : t(`log.${v.kind}`));
    rows.push([`v${v.n}-${v.rev}`, () => el("li", {}, el("button", { type: "button", class: "ver", onclick: () => v.n !== app.version && !busy() && showVersion(v.n), data: { n: v.n } },
      el("b", {}, `v${v.n} `, v.seconds ? el("small", { text: clock(v.seconds) }) : ""), el("p", { text: about })))]);
  }
  if (busy()) (p.run.notes || []).forEach((n, i) => rows.push([`n${i}`, () => el("li", {}, el("p", { text: n }))]));
  const log = $("log"), old = new Map([...log.children].map((li) => [li.dataset.key, li]));
  const fresh = log.dataset.project !== p.id;
  log.dataset.project = p.id;
  const items = rows.map(([key, make]) => {
    const k = `${getLang()}-${key}`;
    if (!fresh && old.has(k)) return old.get(k);
    const li = make();
    li.dataset.key = k;
    if (!fresh) li.classList.add("new");
    return li;
  });
  if (items.length !== log.children.length || items.some((li, i) => li !== log.children[i])) {
    log.replaceChildren(...items);
    log.scrollTop = log.scrollHeight;
  }
  log.querySelectorAll(".ver").forEach((b) => b.setAttribute("aria-current", String(Number(b.dataset.n) === app.version)));

  const run = p.run;
  $("live").hidden = !busy();
  if (busy()) {
    const now = phase(run);
    if ($("live-now").textContent !== now) $("live-now").textContent = now;
    $("stop").textContent = run.draft ? t("run.stop.keep") : t("run.stop");
    tickClock();
  }
  const err = $("talk-error");
  err.hidden = run?.state !== "error";
  if (run?.state === "error") {
    err.replaceChildren(errorText(run), " ");
    if (!p.versions.length) err.append(el("button", { type: "button", class: "link", text: t("run.retry"), onclick: async () => { app.project = await api.retry(p.id); app.stage?.waiting(true); render(); follow(); } }));
  }
  $("compose").hidden = !p.versions.length;
  $("send").disabled = busy();
  $("spots").replaceChildren(...app.spots.map((s, i) => el("li", {}, el("button", { type: "button", "aria-label": t("spot.remove"), onclick: () => { app.spots.splice(i, 1); showMarks(); render(); } }, `${i + 1}. ${s.part}`, icon("x")))));
  document.querySelectorAll("#tools button").forEach((b) => { b.disabled = busy() || !app.version || (b.dataset.tool === "explode" && (current()?.report.parts.length || 0) < 2); });
  $("views").hidden = !app.version && !run?.draft;
}
export { render };

function tickClock() {
  const run = app.project?.run;
  if (!busy() || !run.started) { $("live-meta").textContent = ""; return; }
  const bits = [clock(Math.max(0, Date.now() / 1000 - run.started))];
  if (run.checks && run.stage !== "look") bits.push(t("run.round", { n: Math.min(run.check + (run.stage === "check" ? 0 : 1), run.checks + 1) || 1, all: run.checks + 1 }));
  if (run.lines) bits.push(t("run.lines", { n: run.lines }));
  $("live-meta").textContent = bits.join(" · ");
}

export function setTab(tab) {
  leavePane();
  app.tab = tab;
  document.body.dataset.tab = tab;
  document.querySelectorAll("#tabs button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.tab === tab || (tab === "talk" && innerWidth > 820 && b.dataset.tab === "design"))));
  setTool(null);
  renderPane();
}

async function ask(e) {
  e?.preventDefault();
  const text = $("ask").value.trim();
  if (!text || busy()) return;
  const spots = app.spots.map(({ part, at, normal }) => ({ part, at, normal }));
  try {
    setTool(null);
    app.project = await api.change(app.project.id, { text, version: app.version, spots });
    $("ask").value = "";
    app.spots = [];
    showMarks();
    render();
    follow();
  } catch (err) { $("talk-error").hidden = false; $("talk-error").textContent = errorText(err); }
}

async function language(next) {
  await setLang(next);
  document.querySelectorAll("[data-lang]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.lang === next)));
  const h1 = $("h1");
  h1.setAttribute("aria-label", t("start.h1"));
  h1.className = "words";
  h1.replaceChildren(...t("start.h1").split(" ").flatMap((w, i) => [el("span", { text: w, "aria-hidden": "true", style: `--n:${i}` }), " "]));
  if (app.state) { relabelForm(app.state); renderAccount(); }
  if (app.project) { render(); renderPane(); renderTool(); } else if (app.state) refreshShelf();
}

async function boot() {
  await language(detectLang());
  try { app.stage = new Stage($("stage")); } catch { $("no-gl").hidden = false; }
  startForm({ created: (p) => { enter(p); } });
  startAccount();
  $("home").onclick = () => goHome();
  document.querySelectorAll("[data-lang]").forEach((b) => { b.onclick = () => language(b.dataset.lang); });
  document.querySelectorAll("#tabs button").forEach((b) => { b.onclick = () => setTab(b.dataset.tab); });
  document.querySelectorAll("#views button").forEach((b) => { b.onclick = () => app.stage?.view(b.dataset.view); });
  document.querySelectorAll("#tools button").forEach((b) => { b.onclick = () => setTool(currentTool() === b.dataset.tool ? null : b.dataset.tool); });
  $("version").onchange = (e) => showVersion(Number(e.target.value));
  $("title").onchange = async (e) => { if (e.target.value.trim()) { await api.rename(app.project.id, e.target.value.trim()); app.project.title = e.target.value.trim(); } render(); };
  $("title").onkeydown = (e) => { if (e.key === "Enter") e.target.blur(); };
  $("compose").onsubmit = ask;
  $("ask").onkeydown = (e) => { if (e.key === "Enter" && !e.shiftKey) ask(e); };
  $("spot").onclick = () => setTool("point");
  $("stop").onclick = () => api.stop(app.project.id);
  setInterval(tickClock, 1000);
  addEventListener("keydown", (e) => { if (e.key === "Escape") setTool(null); });
  const route = () => { const id = location.hash.slice(1); if (id) open(id, false); else goHome(false); };
  addEventListener("popstate", route);
  if (location.hash.length > 1) route();
  else showExample(true);
  refreshShelf();
}
boot();
