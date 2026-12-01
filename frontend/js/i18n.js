// Tiny i18n: JSON dictionaries, {placeholders}, data-i18n attributes.

const SUPPORTED = ["pl", "en"];
let lang = "en";
let dict = {};
const listeners = new Set();

function stored() {
  try { return localStorage.getItem("p2p.lang"); } catch { return null; }
}

export function detectLang() {
  const s = stored();
  if (SUPPORTED.includes(s)) return s;
  const nav = (navigator.languages && navigator.languages[0]) || navigator.language || "en";
  return nav.toLowerCase().startsWith("pl") ? "pl" : "en";
}

export async function setLang(next) {
  if (!SUPPORTED.includes(next)) next = "en";
  const res = await fetch(`i18n/${next}.json`);
  dict = await res.json();
  lang = next;
  document.documentElement.lang = next;
  try { localStorage.setItem("p2p.lang", next); } catch { /* private mode */ }
  applyDom();
  listeners.forEach((fn) => fn(next));
}

export const getLang = () => lang;
export const onLang = (fn) => listeners.add(fn);

export function t(key, params = {}) {
  const s = dict[key];
  if (s === undefined) return key;
  return s.replace(/\{(\w+)\}/g, (_, k) => (params[k] !== undefined ? params[k] : `{${k}}`));
}

export function applyDom(root = document) {
  root.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
  root.querySelectorAll("[data-i18n-attr]").forEach((el) => {
    el.dataset.i18nAttr.split(";").forEach((pair) => {
      const [attr, key] = pair.split(":");
      if (attr && key) el.setAttribute(attr, t(key));
    });
  });
}

export function num(n, digits = 0) {
  return new Intl.NumberFormat(lang === "pl" ? "pl-PL" : "en-US", { maximumFractionDigits: digits }).format(n);
}

// 80 -> "1 min 20 s", 45 -> "45 s"
export function duration(sec) {
  const s = Math.max(0, Math.round(sec));
  const m = Math.floor(s / 60);
  const r = s % 60;
  if (m === 0) return t("time.sec", { n: r });
  if (r === 0) return t("time.min", { n: m });
  return `${t("time.min", { n: m })} ${t("time.sec", { n: r })}`;
}
