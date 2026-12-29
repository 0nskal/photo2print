// Connecting Claude with an API key, and the note about a new version.
import * as api from "./api.js";
import { app, errorText } from "./main.js";
import { relabelForm } from "./start.js";
import { $ } from "./dom.js";
import { t } from "./i18n.js";

export function renderAccount() {
  const s = app.state;
  if (!s) return;
  const button = $("connect");
  button.hidden = !(s.own_key || s.problem === "no_key");
  button.textContent = t(s.own_key ? "key.button.change" : "key.button");
  button.classList.toggle("primary", !s.own_key);
  $("key-forget").hidden = !s.own_key;
  $("update").hidden = !s.update;
  $("update").textContent = t("update.ready", { version: s.update || "" });
}

function apply(state) {
  app.state = state;
  renderAccount();
  relabelForm(state);
}

export function startAccount() {
  const box = $("key-box"), input = $("key"), err = $("key-error"), save = $("key-save");
  $("connect").onclick = () => { err.hidden = true; input.value = ""; box.showModal(); input.focus(); };
  $("key-close").onclick = () => box.close();
  box.onclick = (e) => { if (e.target === box) box.close(); };
  box.onclose = () => { input.value = ""; };
  $("key-forget").onclick = async () => { apply(await api.forgetKey()); box.close(); };
  $("key-form").onsubmit = async (e) => {
    e.preventDefault();
    err.hidden = true;
    save.disabled = true;
    try { apply(await api.setKey(input.value.trim())); box.close(); } catch (x) { err.textContent = x.code === "auth" ? t("key.bad") : x.code === "nothing_given" ? t("key.empty") : errorText(x); err.hidden = false; input.focus(); }
    save.disabled = false;
  };
  $("update").onclick = async (e) => { e.currentTarget.disabled = true; $("update").textContent = t("update.now"); try { await api.restart(); } catch { /* the app is already closing */ } };
  setInterval(async () => { if (app.state?.update) return; try { const s = await api.state(); app.state.update = s.update; renderAccount(); } catch { /* server is gone */ } }, 60000);
}
