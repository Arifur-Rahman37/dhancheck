// The "offline pack": what the phone keeps so it can check a photo with no internet (docs/OFFLINE_BN.md).
// Kept in the browser's Cache Storage (not localStorage): the ONNX model (16 MB), the leaf-guard reference (5 MB), the manifest with the
// server's thresholds, the advice texts, and the app's own files (so the page itself opens offline; public/sw.js serves them).
// Nothing here is sent anywhere. The photo never leaves the phone when this path is used.
import wasmUrl from "onnxruntime-web/ort-wasm-simd-threaded.wasm?url";
import { check, fromRgba, halfToFloat } from "./engine.js";

const BASE = import.meta.env.VITE_API_URL || "";
export const OFFLINE_CACHE = "dhancheck-offline-v1";
export const SHELL_CACHE = "dhancheck-shell-v1";
const TAG_KEY = "dhancheck.offline.tag";
const MODE_KEY = "dhancheck.offline.mode";          // "auto" (server when online) | "device" (always on the phone)

export const MANIFEST_URL = `${BASE}/api/offline/manifest`;

export const packSupported = () =>
  typeof window !== "undefined" && typeof caches !== "undefined" && typeof WebAssembly !== "undefined" && typeof createImageBitmap === "function";

const lsGet = (k) => { try { return localStorage.getItem(k); } catch { return null; } };
const lsSet = (k, v) => { try { if (v == null) localStorage.removeItem(k); else localStorage.setItem(k, v); } catch { /* private mode */ } };

export const getMode = () => (lsGet(MODE_KEY) === "device" ? "device" : "auto");
export const setMode = (m) => lsSet(MODE_KEY, m === "device" ? "device" : "auto");

async function readJson(cache, url) {
  const r = await cache.match(url, { ignoreVary: true });
  return r ? r.json() : null;
}

/** The manifest of the installed pack, or null when nothing (complete) is installed. */
export async function installedManifest() {
  if (!packSupported()) return null;
  try {
    const cache = await caches.open(OFFLINE_CACHE);
    return await readJson(cache, MANIFEST_URL);
  } catch { return null; }
}

/** Ask the server what it offers. Throws {kind: "network" | "unavailable" | "server", reason}. */
export async function fetchManifest(signal) {
  let res;
  try { res = await fetch(MANIFEST_URL, { signal, cache: "no-store" }); } catch (e) { if (e?.name === "AbortError") throw e; throw Object.assign(new Error("network"), { kind: "network" }); }
  if (res.status === 404 || res.status === 503) {
    let reason = "unavailable";
    try { reason = (await res.json()).detail || reason; } catch { /* no body */ }
    throw Object.assign(new Error(reason), { kind: "unavailable", reason });
  }
  if (!res.ok) throw Object.assign(new Error("server"), { kind: "server" });
  return res.json();
}

async function sha256Hex(buf) {
  if (!globalThis.crypto?.subtle) return null;
  const d = await crypto.subtle.digest("SHA-256", buf);
  return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

/** Download one file with progress; returns an ArrayBuffer. */
async function download(url, onBytes, signal) {
  const res = await fetch(url.startsWith("http") || url.startsWith(BASE) ? url : BASE + url, { signal });
  if (!res.ok) throw Object.assign(new Error("download"), { kind: "server" });
  if (!res.body?.getReader) { const b = await res.arrayBuffer(); onBytes(b.byteLength); return b; }
  const reader = res.body.getReader();
  const parts = [];
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    parts.push(value); onBytes(value.byteLength);
  }
  const out = new Uint8Array(parts.reduce((n, p) => n + p.byteLength, 0));
  let o = 0;
  for (const p of parts) { out.set(p, o); o += p.byteLength; }
  return out.buffer;
}

const same = (u) => { try { return new URL(u, location.href).origin === location.origin; } catch { return false; } };

/** Keep the app's own files so the page opens with no network (public/sw.js answers from this cache). */
export async function warmShell() {
  if (typeof caches === "undefined") return;
  const cache = await caches.open(SHELL_CACHE);
  const urls = new Set(["/", "/manifest.webmanifest", "/favicon.svg", wasmUrl]);
  try { await import("onnxruntime-web/wasm"); } catch { /* the engine file is loaded now so it is kept too; no network means nothing to keep */ }
  try { performance.getEntriesByType("resource").forEach((e) => { if (same(e.name) && !new URL(e.name).pathname.startsWith("/api/")) urls.add(new URL(e.name).pathname); }); } catch { /* old browser */ }
  await Promise.all([...urls].map(async (u) => { try { const r = await fetch(u); if (r.ok) await cache.put(u, r); } catch { /* one missing file must not stop the rest */ } }));
}

/**
 * Download and keep the pack. onProgress({fraction, stage}) with stage = "model" | "guard" | "advice" | "app".
 * Everything is checked against the manifest's sha256 before it is kept; the manifest is stored LAST, so a half-finished
 * download never looks installed.
 */
export async function installPack({ onProgress = () => {}, signal } = {}) {
  if (!packSupported()) throw Object.assign(new Error("unsupported"), { kind: "unsupported" });
  const m = await fetchManifest(signal);
  const cache = await caches.open(OFFLINE_CACHE);
  const total = m.onnx.bytes + (m.ood?.bytes || 0);
  let done = 0;
  const tick = (stage) => (n) => { done += n; onProgress({ fraction: Math.min(0.95, done / total), stage }); };

  const model = await download(m.onnx.url, tick("model"), signal);
  const gotModel = await sha256Hex(model);
  if (gotModel && gotModel !== m.onnx.sha256) throw Object.assign(new Error("checksum"), { kind: "checksum" });
  await cache.put(m.onnx.url, new Response(model, { headers: { "Content-Type": "application/octet-stream" } }));

  if (m.ood) {
    const ref = await download(m.ood.url, tick("guard"), signal);
    const gotRef = await sha256Hex(ref);
    if (gotRef && gotRef !== m.ood.sha256) throw Object.assign(new Error("checksum"), { kind: "checksum" });
    await cache.put(m.ood.url, new Response(ref, { headers: { "Content-Type": "application/octet-stream" } }));
  }

  onProgress({ fraction: 0.96, stage: "advice" });
  for (const lang of ["bn", "en"]) {
    for (const c of m.classes) {
      const u = `${BASE}/api/advice/${c}?lang=${lang}`;
      try { const r = await fetch(u, { signal }); if (r.ok) await cache.put(u, r); } catch (e) { if (e?.name === "AbortError") throw e; }
    }
  }
  try { const u = `${BASE}/api/config`; const r = await fetch(u, { signal }); if (r.ok) await cache.put(u, r); } catch (e) { if (e?.name === "AbortError") throw e; }
  onProgress({ fraction: 0.98, stage: "app" });
  await warmShell();
  await cache.put(MANIFEST_URL, new Response(JSON.stringify(m), { headers: { "Content-Type": "application/json" } }));
  lsSet(TAG_KEY, m.model_tag);
  onProgress({ fraction: 1, stage: "done" });
  session = null;
  return m;
}

export async function removePack() {
  if (typeof caches !== "undefined") { try { await caches.delete(OFFLINE_CACHE); } catch { /* ignore */ } }
  lsSet(TAG_KEY, null); lsSet(MODE_KEY, null);
  session = null;
}

/** Is a newer model on the server? null when we cannot tell (offline). */
export async function packOutdated() {
  const mine = await installedManifest();
  if (!mine) return null;
  try { const now = await fetchManifest(); return now.model_tag !== mine.model_tag; } catch { return null; }
}

// ---------- running the model ----------

let session = null;        // {tag, ort, sess, ref, manifest}

async function loadSession() {
  const m = await installedManifest();
  if (!m) throw Object.assign(new Error("not_installed"), { kind: "not_installed" });
  if (session && session.tag === m.model_tag) return session;
  const cache = await caches.open(OFFLINE_CACHE);
  const mr = await cache.match(m.onnx.url, { ignoreVary: true });
  if (!mr) throw Object.assign(new Error("not_installed"), { kind: "not_installed" });
  const ort = await import("onnxruntime-web/wasm");
  ort.env.wasm.wasmPaths = { wasm: wasmUrl };
  ort.env.wasm.numThreads = 1;                      // several threads need cross-origin isolation headers; one is enough for a 224 px photo
  const sess = await ort.InferenceSession.create(new Uint8Array(await mr.arrayBuffer()), { executionProviders: ["wasm"], graphOptimizationLevel: "all" });
  let ref = null;
  if (m.ood) {
    const rr = await cache.match(m.ood.url, { ignoreVary: true });
    if (!rr) throw Object.assign(new Error("not_installed"), { kind: "not_installed" });
    const u16 = new Uint16Array(await rr.arrayBuffer());
    if (u16.length !== m.ood.rows * m.ood.dim) throw Object.assign(new Error("checksum"), { kind: "checksum" });
    ref = { rows: m.ood.rows, dim: m.ood.dim, data: halfToFloat(u16) };
  }
  session = { tag: m.model_tag, ort, sess, ref, manifest: m };
  return session;
}

/** Decode a photo (a File/Blob) into RGB pixels, with the camera's rotation applied, no colour-profile conversion. */
export async function decodePhoto(blob) {
  let bmp;
  try { bmp = await createImageBitmap(blob, { colorSpaceConversion: "none" }); } catch { bmp = await createImageBitmap(blob); }
  const canvas = typeof OffscreenCanvas !== "undefined" ? new OffscreenCanvas(bmp.width, bmp.height) : Object.assign(document.createElement("canvas"), { width: bmp.width, height: bmp.height });
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  ctx.drawImage(bmp, 0, 0);
  const px = ctx.getImageData(0, 0, bmp.width, bmp.height).data;
  bmp.close?.();
  return fromRgba(px, canvas.width, canvas.height);
}

/** Check a photo on the phone. Same answer shape as POST /api/predict, plus on_device: true and no heat-map. */
export async function checkOnDevice(blob) {
  const s = await loadSession();
  const rgb = await decodePhoto(blob);
  const run = async (chw) => {
    const x = new s.ort.Tensor("float32", chw, [1, 3, s.manifest.img, s.manifest.img]);
    const out = await s.sess.run({ input: x });
    return { logits: out.logits.data, features: out.features.data };
  };
  return check(rgb, s.manifest, s.ref, run);
}
