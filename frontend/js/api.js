// The local HTTP API.
export class ApiError extends Error {
  constructor(code, message) { super(message); this.code = code; }
}

async function call(url, opts) {
  let res;
  try { res = await fetch(url, opts); } catch { throw new ApiError("network", ""); }
  if (res.ok) return res.json();
  const body = await res.json().catch(() => ({}));
  throw new ApiError(body.code || `http_${res.status}`, body.message || res.statusText);
}
const post = (url, data, method = "POST") => call(url, { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
const at = (id, rest = "") => `/api/projects/${id}${rest}`;

export const state = () => call("/api/state");
export const setKey = (key) => post("/api/key", { key });
export const forgetKey = () => call("/api/key", { method: "DELETE" });
export const restart = () => post("/api/update", {});
export const show = (id) => call(at(id));
export const remove = (id) => call(at(id), { method: "DELETE" });
export const rename = (id, title) => post(at(id), { title }, "PATCH");
export const change = (id, data) => post(at(id, "/change"), data);
export const retry = (id) => post(at(id, "/retry"), {});
export const tune = (id, version, values) => post(at(id, "/tune"), { version, values });
export const shape = (id, data) => post(at(id, "/shape"), data);
export const stress = (id, data) => post(at(id, "/stress"), data);
export const stop = (id) => post(at(id, "/stop"), {});
export const photoUrl = (id, i = 0) => at(id, `/photo/${i}`);
export const draftUrl = (id, name) => at(id, `/draft/${name}?${Date.now()}`);
export const fileUrl = (id, v, name) => at(id, `/v/${v.n}/${name}?${v.rev}`);

export function create({ photos = [], model = null, settings }) {
  const fd = new FormData();
  photos.forEach((p) => fd.append("photos", p));
  if (model) fd.append("model", model);
  fd.append("settings", JSON.stringify(settings));
  return call("/api/projects", { method: "POST", body: fd });
}

// Calls fn with the whole design each time something changes, until the work is over.
export function watch(id, fn) {
  const es = new EventSource(at(id, "/events"));
  es.onmessage = (m) => {
    const p = JSON.parse(m.data);
    if (!p.run || p.run.state === "error") es.close();
    fn(p);
  };
  return () => es.close();
}
