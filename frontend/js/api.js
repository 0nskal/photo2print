// Thin wrapper over the local HTTP API.

export class ApiError extends Error {
  constructor(code, message, extra = {}) {
    super(message);
    this.code = code;
    this.extra = extra;
  }
}

async function failFrom(res) {
  let body = null;
  try { body = await res.json(); } catch { /* not JSON */ }
  const d = body && body.detail;
  if (d && typeof d === "object" && !Array.isArray(d)) {
    const { code, message, ...extra } = d;
    return new ApiError(code || "http_" + res.status, message || res.statusText, extra);
  }
  if (Array.isArray(d)) return new ApiError("bad_request", "Invalid request.");
  return new ApiError("http_" + res.status, res.statusText);
}

async function request(url, opts) {
  let res;
  try {
    res = await fetch(url, opts);
  } catch {
    throw new ApiError("network", "Cannot reach the server.");
  }
  if (!res.ok) throw await failFrom(res);
  return res;
}

export async function health() {
  return (await request("/api/health")).json();
}

export async function createJob(files, settings) {
  const fd = new FormData();
  for (const [view, file] of Object.entries(files)) fd.append(view, file, file.name || `${view}.png`);
  fd.append("settings", JSON.stringify(settings));
  return (await request("/api/jobs", { method: "POST", body: fd })).json();
}

export async function cancelJob(id) {
  try { await request(`/api/jobs/${id}/cancel`, { method: "POST" }); } catch { /* already gone */ }
}

// Calls onEvent for every event and resolves after the terminal one.
// onLost fires when the stream dies before a terminal event.
export function watchJob(id, onEvent, onLost) {
  const es = new EventSource(`/api/jobs/${id}/events`);
  let ended = false;
  es.onmessage = (m) => {
    const ev = JSON.parse(m.data);
    if (ev.stage === "done" || ev.stage === "error") { ended = true; es.close(); }
    onEvent(ev);
  };
  es.onerror = () => {
    if (ended) return;
    // EventSource retries by itself; give up only when it closed for good.
    if (es.readyState === EventSource.CLOSED) { ended = true; onLost(); }
  };
  return () => { ended = true; es.close(); };
}
