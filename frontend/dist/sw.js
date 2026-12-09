// DhanCheck service worker: lets the app open with no internet and serves the offline pack (docs/OFFLINE_BN.md).
// It never touches POST requests, other sites, or the account/booking/call APIs: those must reach the server or fail loudly.
//  - /assets/* (hashed file names, never change)          cache first
//  - pages and other static files                          network first (4 s), then the copy we kept
//  - /api/offline/model.onnx, ood_ref.bin (versioned URLs)  cache first, from the offline pack
//  - /api/offline/manifest, /api/advice/*, /api/config      network first (4 s), then the copy in the offline pack
const SHELL = "dhancheck-shell-v1";
const PACK = "dhancheck-offline-v1";
// The server answers with "Vary: Origin" (CORS middleware). A page script request and the copy we stored from fetch() differ in that header,
// so without ignoreVary the cache never matches and the app would not open offline (found in the real-browser test).
const MATCH = { ignoreVary: true };

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => {
  e.waitUntil((async () => {
    for (const k of await caches.keys()) if (k.startsWith("dhancheck-shell-") && k !== SHELL) await caches.delete(k);
    await self.clients.claim();
  })());
});

const timeout = (ms) => new Promise((_, rej) => setTimeout(() => rej(new Error("timeout")), ms));

// The app (pack.js) alone decides what is in the offline pack: the manifest is written LAST and means "installed".
// So this file only ever refreshes entries that are already in the pack, and never creates them. Otherwise removing the pack
// from the phone, or a failed download, would leave a stray manifest/model behind that looks like a working install.
const MANIFEST = "/api/offline/manifest";
async function packInstalled() { const c = await caches.open(PACK); return !!(await c.match(MANIFEST, MATCH)); }

async function networkFirst(req, cacheName, ms = 4000) {
  const cache = await caches.open(cacheName);
  const mayStore = cacheName === SHELL || (new URL(req.url).pathname !== MANIFEST && (await packInstalled()));
  try {
    const res = await Promise.race([fetch(req), timeout(ms)]);
    if (mayStore && res && res.ok && res.type === "basic") cache.put(req, res.clone());
    return res;
  } catch {
    const hit = await cache.match(req, MATCH);
    if (hit) return hit;
    if (req.mode === "navigate") { const home = await (await caches.open(SHELL)).match("/", MATCH); if (home) return home; }
    return Response.error();
  }
}

async function cacheFirst(req, cacheName, store = true) {
  const cache = await caches.open(cacheName);
  const hit = await cache.match(req, MATCH);
  if (hit) return hit;
  const res = await fetch(req);
  if (store && res && res.ok && res.type === "basic") cache.put(req, res.clone());
  return res;
}

self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin || url.pathname === "/sw.js") return;
  const p = url.pathname;
  if (p === "/api/offline/model.onnx" || p === "/api/offline/ood_ref.bin") { e.respondWith(cacheFirst(req, PACK, false)); return; }
  if (p === "/api/offline/manifest" || p.startsWith("/api/advice/") || p === "/api/config") { e.respondWith(networkFirst(req, PACK)); return; }
  if (p.startsWith("/api/")) return;
  if (p.startsWith("/assets/")) { e.respondWith(cacheFirst(req, SHELL)); return; }
  e.respondWith(networkFirst(req, SHELL));
});
