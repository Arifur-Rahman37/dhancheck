const BASE = import.meta.env.VITE_API_URL || "";
const TOKEN_KEY = "dhancheck.token";
let memToken = null; // used only when localStorage is blocked

export class ApiError extends Error {
  constructor(kind, status = 0, extra = {}) { super(kind); this.kind = kind; this.status = status; Object.assign(this, extra); }
}

export function getToken() {
  try { return localStorage.getItem(TOKEN_KEY); } catch { return memToken; }
}
export function setToken(t) {
  memToken = t || null;
  try { if (t) localStorage.setItem(TOKEN_KEY, t); else localStorage.removeItem(TOKEN_KEY); } catch { /* storage blocked: stay signed in for this tab only */ }
}

const STATUS_KIND = { 401: "unauthorized", 403: "forbidden", 404: "not_found", 413: "file_too_large", 422: "validation", 429: "too_many_requests", 503: "model" };

/** One fetch wrapper for the whole platform API. Errors arrive as {detail: code} and become ApiError(kind = code). */
export async function request(path, { method = "GET", body, form, auth = true, signal } = {}) {
  const headers = {};
  const token = auth ? getToken() : null;
  if (token) headers.Authorization = `Bearer ${token}`;
  let payload;
  if (form) payload = form;
  else if (body !== undefined) { headers["Content-Type"] = "application/json"; payload = JSON.stringify(body); }
  let res;
  try {
    res = await fetch(`${BASE}/api${path}`, { method, headers, body: payload, signal });
  } catch {
    throw new ApiError("network");
  }
  if (!res.ok) {
    let data = null;
    try { data = await res.json(); } catch { /* no body */ }
    const d = data?.detail;
    const kind = typeof d === "string" ? d : (d && typeof d === "object" && !Array.isArray(d) && (d.code || d.detail)) || STATUS_KIND[res.status] || "server";
    const message = data?.message ?? (d && typeof d === "object" && !Array.isArray(d) ? d.message : undefined);
    if (res.status === 401 && token && kind !== "invalid_credentials") {
      setToken(null);
      window.dispatchEvent(new Event("dhan:signout"));
    }
    throw new ApiError(kind, res.status, { message });
  }
  if (res.status === 204) return null;
  return res.json();
}

/** Fetch a protected file (photo, zip) with the sign-in token. Returns the Blob. */
export async function requestBlob(path) {
  const token = getToken();
  let res;
  try { res = await fetch(`${BASE}/api${path}`, { headers: token ? { Authorization: `Bearer ${token}` } : {} }); } catch { throw new ApiError("network"); }
  if (!res.ok) {
    let data = null;
    try { data = await res.json(); } catch { /* no body */ }
    const d = data?.detail;
    throw new ApiError(typeof d === "string" ? d : STATUS_KIND[res.status] || "server", res.status);
  }
  return res.blob();
}

const post = (path, body, o) => request(path, { method: "POST", body, ...o });
const qs = (o) => {
  const p = new URLSearchParams();
  Object.entries(o || {}).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== "") p.set(k, v); });
  const s = p.toString();
  return s ? `?${s}` : "";
};

export const api = {
  config: () => request("/config", { auth: false }),
  // accounts
  register: (b) => post("/auth/register", b, { auth: false }),
  login: (email, password) => post("/auth/login", { email, password }, { auth: false }),
  forgot: (email) => post("/auth/forgot", { email }, { auth: false }),
  reset: (token, new_password) => post("/auth/reset", { token, new_password }, { auth: false }),
  me: () => request("/me"),
  updateMe: (b) => request("/me", { method: "PATCH", body: b }),
  deleteMe: (password) => request("/me", { method: "DELETE", body: { password } }),
  // saved results
  saveResult: (b) => post("/results", b),
  results: () => request("/results"),
  setShare: (id, share_to_area) => request(`/results/${id}`, { method: "PATCH", body: { share_to_area } }),
  deleteResult: (id) => request(`/results/${id}`, { method: "DELETE" }),
  withdrawAll: () => post("/results/withdraw-all"),
  // contributed photos (research, opt-in)
  contribute: (file) => { const fd = new FormData(); fd.append("file", file, file.name || "leaf.jpg"); fd.append("consent", "true"); return request("/contributions", { method: "POST", form: fd }); },
  myContributions: () => request("/contributions"),
  withdrawContribution: (id) => request(`/contributions/${id}`, { method: "DELETE" }),
  withdrawContributions: () => request("/contributions", { method: "DELETE" }),
  reviewQueue: () => request("/officer/review-queue"),
  reviewPhoto: (id) => requestBlob(`/officer/review/${id}/photo`),
  review: (id, b) => post(`/officer/review/${id}`, b),
  contribSummary: () => request("/admin/contributions/summary"),
  contribExport: () => requestBlob("/admin/contributions/export"),
  // knowledge
  advice: (disease, lang) => request(`/advice/${disease}${qs({ lang })}`, { auth: false }),
  ask: (b) => post("/assistant/ask", b, { auth: false }),
  // officers
  officers: (f) => request(`/officers${qs(f)}`, { auth: false }),
  officerMatch: (f) => request(`/officers/match${qs(f)}`, { auth: false }),
  officerSlots: (id) => request(`/officers/${id}/slots`, { auth: false }),
  applyOfficer: (b) => post("/officers/apply", b, { auth: false }),
  officerMe: () => request("/officer/me"),
  updateOfficer: (b) => request("/officer/me", { method: "PUT", body: b }),
  mySlots: () => request("/officer/slots"),
  addSlots: (starts_at_list) => post("/officer/slots", { starts_at_list }),
  removeSlot: (id) => request(`/officer/slots/${id}`, { method: "DELETE" }),
  sessions: () => request("/officer/sessions"),
  earnings: () => request("/officer/earnings"),
  // bookings
  book: (b) => post("/bookings", b),
  bookings: () => request("/bookings"),
  booking: (id) => request(`/bookings/${id}`),
  cancelBooking: (id) => post(`/bookings/${id}/cancel`),
  pay: (paymentId, outcome, method) => post(`/payments/${paymentId}/sandbox`, { outcome, method }),
  // area
  areaSummary: (f) => request(`/area/summary${qs(f)}`),
  earlyWarning: (f) => request(`/area/early-warning${qs(f)}`),
  // admin
  applications: (status) => request(`/admin/applications${qs({ status })}`),
  approve: (id) => post(`/admin/officers/${id}/approve`, {}),
  reject: (id, reason) => post(`/admin/officers/${id}/reject`, reason ? { reason } : {}),
  revenue: () => request("/admin/revenue"),
  adminSummary: () => request("/admin/summary"),
  createUpazilaUser: (b) => post("/admin/upazila-users", b),
  model: () => request("/admin/model"),
  uploadModel: (form) => request("/admin/model", { method: "POST", form }),
};

export async function predict(file) {
  const fd = new FormData();
  fd.append("file", file, file.name || "leaf.jpg");
  let res;
  try {
    res = await fetch(`${BASE}/api/predict?explain=true`, { method: "POST", body: fd });
  } catch {
    throw new ApiError("network");
  }
  if (!res.ok) {
    throw new ApiError(res.status === 503 ? "model" : res.status === 413 ? "toolarge" : res.status === 415 || res.status === 400 ? "badfile" : "server");
  }
  return res.json();
}
