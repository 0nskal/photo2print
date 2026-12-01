// The progress strip above the preview: big percent, stage name, stage bars, ETA.
import { t, duration } from "./i18n.js";

const el = (id) => document.getElementById(id);
let last = null;
let announced = { stage: null, bucket: -1 };

export function showProgress(open) {
  el("progress").dataset.open = String(open);
  if (open) {
    const c = el("cancel");
    c.disabled = false;
    c.textContent = t("cancel");
  }
}

export function resetProgress() {
  last = null;
  announced = { stage: null, bucket: -1 };
  renderEvent({ stage: "queued", progress: 0, stage_progress: 0, eta_s: null, stages: [], message: "" });
}

export function cancelling() {
  const c = el("cancel");
  c.disabled = true;
  c.textContent = t("cancelling");
}

function etaText(s) {
  if (s === null || s === undefined) return t("eta.unknown");
  if (s < 5) return `${t("eta.label")} ${t("eta.few")}`;
  const rounded = s > 20 ? Math.round(s / 5) * 5 : Math.round(s);
  return `${t("eta.label")} <b>${t("eta.about", { t: duration(rounded) })}</b>`;
}

function detailText(ev) {
  const d = ev.detail || {};
  if (ev.stage === "queued") return ev.queue_position ? t("queue.pos", { n: ev.queue_position }) : t("queue.start");
  if (ev.stage === "diffusion" && d.total) return t("detail.step", { step: Math.min(d.step + 1, d.total), total: d.total });
  if (ev.stage === "decoding" && d.total) return t("detail.chunk", { chunk: d.chunk, total: d.total });
  if (ev.stage === "background" && d.view) return t("detail.view", { view: t(`view.${d.view}`) });
  if (ev.stage === "loading_model") return t("detail.load");
  return "";
}

function stageName(stage) {
  const long = t(`stage.long.${stage}`);
  return long !== `stage.long.${stage}` ? long : t(`stage.${stage}`);
}

export function renderEvent(ev) {
  last = ev;
  const pct = Math.min(100, Math.floor(ev.progress * 100));
  el("pct").firstChild.nodeValue = String(pct);
  el("stage-name").textContent = stageName(ev.stage);
  el("stage-detail").textContent = detailText(ev);
  el("eta").innerHTML = ev.stage === "done" || ev.stage === "queued" ? "" : etaText(ev.eta_s);

  const plan = ev.stages || [];
  const list = el("stages");
  if (list.children.length !== plan.length || [...list.children].some((li, i) => li.dataset.stage !== plan[i])) {
    list.replaceChildren(...plan.map((s) => {
      const li = document.createElement("li");
      li.dataset.stage = s;
      li.innerHTML = '<div class="bar"><div class="fill"></div></div><div class="lbl"><svg class="i" aria-hidden="true"><use href="#i-check"/></svg><span></span></div>';
      return li;
    }));
  }
  const cur = ev.stage === "done" ? plan.length : plan.indexOf(ev.stage);
  [...list.children].forEach((li, i) => {
    li.dataset.state = i < cur ? "done" : i === cur ? "current" : "todo";
    li.querySelector(".fill").style.setProperty("--fill", i === cur ? String(ev.stage_progress) : "0");
    li.querySelector(".lbl span").textContent = t(`stage.${li.dataset.stage}`);
  });

  // screen readers: stage changes and every 10 %, not every tick
  const bucket = Math.floor(pct / 10);
  if (ev.stage !== announced.stage || bucket !== announced.bucket) {
    announced = { stage: ev.stage, bucket };
    el("announce").textContent = t("progress.announce", { stage: stageName(ev.stage), pct });
  }
}

export function relabelProgress() {
  if (last) renderEvent(last);
}
