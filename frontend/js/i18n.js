// Dictionaries in i18n/*.json, {placeholders}, data-i18n attributes.
const SUPPORTED = ["pl", "en"];
let lang = "en", dict = {};

export function detectLang() {
  const saved = localStorage.getItem("unflat.lang");
  if (SUPPORTED.includes(saved)) return saved;
  return (navigator.languages?.[0] || navigator.language || "en").toLowerCase().startsWith("pl") ? "pl" : "en";
}

export async function setLang(next) {
  dict = await (await fetch(`i18n/${next}.json`)).json();
  lang = next;
  document.documentElement.lang = next;
  localStorage.setItem("unflat.lang", next);
  document.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
  document.querySelectorAll("[data-i18n-attr]").forEach((el) => {
    for (const pair of el.dataset.i18nAttr.split(";")) { const [attr, key] = pair.split(":"); el.setAttribute(attr, t(key)); }
  });
}

export const getLang = () => lang;
export const has = (key) => key in dict;
export const t = (key, p = {}) => (dict[key] ?? key).replace(/\{(\w+)\}/g, (_, k) => p[k] ?? "");
export const num = (n, digits = 1) => new Intl.NumberFormat(lang, { maximumFractionDigits: digits }).format(n);
export const clock = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
// "12,5" and "12.5" both count
export const parse = (s) => Number(String(s).trim().replace(",", "."));
