export const $ = (id) => document.getElementById(id);

export function el(tag, props = {}, ...kids) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "text") node.textContent = v;
    else if (k === "data") Object.assign(node.dataset, v);
    else if (k.startsWith("on")) node[k] = v;
    else node.setAttribute(k, v === true ? "" : v);
  }
  node.append(...kids);
  return node;
}

export function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "i");
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
  use.setAttribute("href", `#i-${name}`);
  svg.append(use);
  return svg;
}

let group = 0;
// [[value, label], ...] -> segmented radio buttons
export function segments(options, value, onchange, label) {
  const name = `g${++group}`;
  return el("div", { class: "seg", role: "radiogroup", "aria-label": label }, ...options.map(([v, text]) => {
    const input = el("input", { type: "radio", name, value: v });
    input.checked = v === value;
    input.onchange = () => onchange(v);
    return el("label", {}, input, el("span", { text }));
  }));
}

export function select(options, value, onchange, label) {
  const s = el("select", { "aria-label": label }, ...options.map(([v, text]) => el("option", { value: v, text })));
  s.value = value;
  s.onchange = () => onchange(s.value);
  return el("span", { class: "select" }, s, icon("chev"));
}
