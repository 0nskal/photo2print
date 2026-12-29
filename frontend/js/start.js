// First screen: photos, wishes, earlier designs.
import * as api from "./api.js";
import { app, errorText } from "./main.js";
import { $, el, icon } from "./dom.js";
import { t, num, parse, getLang } from "./i18n.js";

let photos = [];

function fail(err) {
  $("form-error").hidden = !err;
  $("form-error").textContent = err ? errorText(err) : "";
}

function add(files) {
  const max = app.state?.max_photos ?? 4;
  const pics = [...files].filter((f) => f.type.startsWith("image/"));
  const model = [...files].find((f) => /\.(stl|3mf|obj)$/i.test(f.name));
  if (model) { send({ model }); return; }
  if (!pics.length && files.length) { fail({ code: "bad_photo" }); return; }
  fail(photos.length + pics.length > max ? { code: "too_many_photos" } : null);
  photos = [...photos, ...pics].slice(0, max);
  shots();
}

function shots() {
  const max = app.state?.max_photos ?? 4;
  $("drop").classList.toggle("has", photos.length > 0);
  $("shots").replaceChildren(
    ...photos.map((f, i) => {
      const url = URL.createObjectURL(f);
      const img = el("img", { src: url, alt: f.name });
      img.onload = () => URL.revokeObjectURL(url);
      return el("li", {}, img, el("button", { type: "button", class: "x", "aria-label": t("drop.remove"), onclick: () => { photos.splice(i, 1); shots(); } }, icon("x")));
    }),
    ...(photos.length && photos.length < max ? [el("li", { class: "more" }, el("label", { for: "file" }, icon("plus"), el("span", { text: t("drop.more") })))] : []),
  );
}

async function send({ model = null } = {}) {
  const size = $("size").value.trim() ? parse($("size").value) : 0;
  if (!model && !photos.length && !$("note").value.trim()) { fail({ code: "nothing_given" }); return; }
  if (!Number.isFinite(size) || size < 0 || size > 1000 || (size > 0 && size < 5)) { fail({ code: "bad_size" }); $("size").focus(); return; }
  fail(null);
  $("go").disabled = true;
  try {
    const p = await api.create({ photos: model ? [] : photos, model, settings: { quality: document.querySelector("[name=q]:checked").value, size_mm: size, note: model ? "" : $("note").value.trim(), lang: getLang() } });
    photos = [];
    $("form").reset();
    shots();
    onCreated(p);
  } catch (err) { fail(err); } finally { $("go").disabled = false; relabelForm(app.state); }
}

let onCreated;
export function startForm({ created }) {
  onCreated = created;
  $("file").onchange = (e) => { add(e.target.files); e.target.value = ""; };
  $("model-file").onchange = (e) => { if (e.target.files[0]) send({ model: e.target.files[0] }); e.target.value = ""; };
  $("open-model").onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); $("model-file").click(); } };
  $("form").onsubmit = (e) => { e.preventDefault(); send(); };
  document.querySelectorAll("[name=q]").forEach((r) => { r.onchange = () => relabelForm(app.state); });
  const drop = $("drop");
  let deep = 0;
  addEventListener("dragenter", (e) => { e.preventDefault(); deep++; drop.classList.add("over"); });
  addEventListener("dragleave", () => { if (--deep <= 0) { deep = 0; drop.classList.remove("over"); } });
  addEventListener("dragover", (e) => e.preventDefault());
  addEventListener("drop", (e) => { e.preventDefault(); deep = 0; drop.classList.remove("over"); if (!app.project) add(e.dataTransfer.files); });
  addEventListener("paste", (e) => { if (!app.project && e.clipboardData.files.length) add(e.clipboardData.files); });
}

export function relabelForm(state) {
  $("quality-hint").textContent = t(`quality.${document.querySelector("[name=q]:checked").value}.d`);
  if (!state) return;
  const demo = state.engine === "demo";
  $("engine").hidden = !demo;
  $("engine").textContent = t("engine.demo");
  $("privacy").textContent = demo ? t(`problem.${state.problem || "none"}`) : t(`privacy.${state.engine}`);
  shots();
}

export function renderShelf(cards, { open, remove }) {
  $("shelf").hidden = !cards.length;
  $("cards").replaceChildren(...cards.map((c) => {
    const src = c.version ? api.fileUrl(c.id, c.version, "thumb.png") : c.photos ? api.photoUrl(c.id) : null;
    const del = el("button", { type: "button", class: "card-del", "aria-label": t("shelf.delete") }, icon("trash"));
    del.onclick = () => {
      if (del.classList.contains("sure")) { remove(c.id); return; }
      del.classList.add("sure");
      del.replaceChildren(t("shelf.sure"));
      setTimeout(() => { del.classList.remove("sure"); del.replaceChildren(icon("trash")); }, 3000);
    };
    return el("li", {}, el("button", { type: "button", class: "card-open", onclick: () => open(c.id) },
      el("span", { class: "pic" }, ...(src ? [el("img", { src, alt: "", loading: "lazy" })] : [])),
      el("b", { text: c.title || t("top.new") }),
      el("small", { text: c.busy ? t("shelf.busy") : c.version ? `${c.version.dims.map((d) => num(d, 0)).join(" × ")} mm` : t("shelf.none") })), ...(c.busy ? [] : [del]));
  }));
}
