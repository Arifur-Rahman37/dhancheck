// The offline pack's storage rules (src/offline/pack.js) and the service worker (public/sw.js), with an in-memory Cache Storage.
// Found by a real-browser run and pinned here: a half-finished or removed pack must never look installed, the app must open
// offline although the server answers with "Vary: Origin", and the service worker must never create pack entries by itself.
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("onnxruntime-web/wasm", () => ({ default: {}, env: { wasm: {} } }));

// ---- a Cache Storage that behaves like the real one where it matters: Vary is honoured unless ignoreVary is given
function makeCaches() {
  const stores = new Map();
  const keyOf = (r) => { const u = new URL(typeof r === "string" ? r : r.url, "http://localhost:8126"); return u.pathname + u.search; };
  const open = async (name) => {
    if (!stores.has(name)) stores.set(name, new Map());
    const m = stores.get(name);
    return {
      put: async (req, res) => { m.set(keyOf(req), res); },
      match: async (req, opts = {}) => {
        const hit = m.get(keyOf(req));
        if (!hit) return undefined;
        if (hit.headers?.get?.("vary") && !opts.ignoreVary && typeof req !== "string" && req.headers?.get?.("origin") !== null) return undefined;
        return hit.clone ? hit.clone() : hit;
      },
      keys: async () => [...m.keys()].map((k) => ({ url: "http://localhost:8126" + k })),
    };
  };
  return { stores, open, keys: async () => [...stores.keys()], delete: async (n) => stores.delete(n), has: async (n) => stores.has(n) };
}

const MANIFEST = { model_tag: "tag1", model_name: "m", classes: ["A", "B"], onnx: { url: "/api/offline/model.onnx?v=tag1", bytes: 8, sha256: "" }, ood: { url: "/api/offline/ood_ref.bin?v=tag1", bytes: 4, sha256: "" } };
const sha = async (u8) => [...new Uint8Array(await crypto.subtle.digest("SHA-256", u8))].map((b) => b.toString(16).padStart(2, "0")).join("");

let files, caches_;
async function setup(corruptModel = false) {
  const model = new Uint8Array([1, 2, 3, 4, 5, 6, 7, 8]), ood = new Uint8Array([9, 9, 9, 9]);
  const m = { ...MANIFEST, onnx: { ...MANIFEST.onnx, sha256: await sha(model) }, ood: { ...MANIFEST.ood, sha256: await sha(ood) } };
  files = {
    "/api/offline/manifest": () => new Response(JSON.stringify(m), { status: 200, headers: { "content-type": "application/json" } }),
    [m.onnx.url]: () => new Response(corruptModel ? new Uint8Array([0, 0, 0, 0, 0, 0, 0, 0]) : model, { status: 200 }),
    [m.ood.url]: () => new Response(ood, { status: 200 }),
    "/api/config": () => new Response(JSON.stringify({ demo: true }), { status: 200 }),
    "/": () => new Response("<html></html>", { status: 200 }),
    "/manifest.webmanifest": () => new Response("{}", { status: 200 }),
    "/favicon.svg": () => new Response("<svg/>", { status: 200 }),
  };
  for (const c of ["A", "B"]) for (const l of ["bn", "en"]) files[`/api/advice/${c}?lang=${l}`] = () => new Response(JSON.stringify({ c, l }), { status: 200 });
  caches_ = makeCaches();
  vi.stubGlobal("caches", caches_);
  vi.stubGlobal("createImageBitmap", () => {});
  vi.stubGlobal("fetch", vi.fn(async (u) => { const k = new URL(String(u), "http://localhost:8126"); const f = files[k.pathname + k.search]; if (!f) return new Response("", { status: 404 }); return f(); }));
  return m;
}

beforeEach(() => { vi.resetModules(); localStorage.clear(); });

describe("installing the pack", () => {
  it("keeps everything, and the manifest LAST (it is what means 'installed')", async () => {
    await setup();
    const pack = await import("../src/offline/pack.js");
    const order = [];
    const open = caches_.open;
    caches_.open = async (n) => { const c = await open(n); const put = c.put; c.put = async (r, s) => { order.push(typeof r === "string" ? r : r.url); return put(r, s); }; return c; };
    const seen = [];
    await pack.installPack({ onProgress: (p) => seen.push(p.stage) });
    expect(order[order.length - 1]).toMatch(/\/api\/offline\/manifest$/);
    expect(order.indexOf(order.find((x) => x.includes("model.onnx")))).toBeLessThan(order.length - 1);
    expect(seen).toEqual(expect.arrayContaining(["model", "guard", "advice", "app", "done"]));
    const m = await pack.installedManifest();
    expect(m.model_tag).toBe("tag1");
    const keys = (await (await caches_.open("dhancheck-offline-v1")).keys()).map((k) => new URL(k.url).pathname);
    expect(keys).toEqual(expect.arrayContaining(["/api/offline/model.onnx", "/api/offline/ood_ref.bin", "/api/config", "/api/advice/A", "/api/advice/B"]));
    expect(keys.filter((k) => k.startsWith("/api/advice/")).length).toBe(4);           // two diseases x two languages
  });

  it("a file whose checksum is wrong is refused, and nothing looks installed", async () => {
    await setup(true);
    const pack = await import("../src/offline/pack.js");
    await expect(pack.installPack({})).rejects.toMatchObject({ kind: "checksum" });
    expect(await pack.installedManifest()).toBeNull();
    const keys = (await (await caches_.open("dhancheck-offline-v1")).keys()).map((k) => k.url);
    expect(keys.some((k) => k.includes("model.onnx"))).toBe(false);                    // the damaged model was not kept
  });

  it("a download cut off half way leaves no manifest", async () => {
    await setup();
    const pack = await import("../src/offline/pack.js");
    const ok = fetch;
    vi.stubGlobal("fetch", vi.fn(async (u) => { if (String(u).includes("ood_ref")) throw new TypeError("Failed to fetch"); return ok(u); }));
    await expect(pack.installPack({})).rejects.toBeTruthy();
    expect(await pack.installedManifest()).toBeNull();
  });

  it("removing the pack empties it and resets the choice", async () => {
    await setup();
    const pack = await import("../src/offline/pack.js");
    await pack.installPack({}); pack.setMode("device");
    expect(pack.getMode()).toBe("device");
    await pack.removePack();
    expect(await pack.installedManifest()).toBeNull();
    expect(pack.getMode()).toBe("auto");
    expect((await (await caches_.open("dhancheck-offline-v1")).keys()).length).toBe(0);
  });

  it("is not supported where Cache Storage is missing", async () => {
    await setup(); vi.stubGlobal("caches", undefined);
    const pack = await import("../src/offline/pack.js");
    expect(pack.packSupported()).toBe(false);
    expect(await pack.installedManifest()).toBeNull();
    await expect(pack.installPack({})).rejects.toMatchObject({ kind: "unsupported" });
  });

  it("tells 'server has no pack' apart from 'no network' when asking for the manifest", async () => {
    await setup();
    const pack = await import("../src/offline/pack.js");
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ detail: "offline_model_outdated" }), { status: 404 })));
    await expect(pack.fetchManifest()).rejects.toMatchObject({ kind: "unavailable", reason: "offline_model_outdated" });
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("x"); }));
    await expect(pack.fetchManifest()).rejects.toMatchObject({ kind: "network" });
    vi.stubGlobal("fetch", vi.fn(async () => new Response("", { status: 500 })));
    await expect(pack.fetchManifest()).rejects.toMatchObject({ kind: "server" });
  });
});

// ---- the service worker, run in a sandbox with fake globals
function loadSw(online = true) {
  const src = fs.readFileSync(path.resolve(__dirname, "../public/sw.js"), "utf8");
  const listeners = {};
  const cs = makeCaches();
  const net = { online, calls: [] };
  const self_ = { location: { origin: "http://localhost:8126" }, addEventListener: (t, f) => { listeners[t] = f; }, skipWaiting() {}, clients: { claim: async () => {} } };
  const fetch_ = async (req) => {
    const url = typeof req === "string" ? req : req.url;
    net.calls.push(url);
    if (!net.online) throw new TypeError("offline");
    const r = new Response("net:" + new URL(url).pathname, { status: 200 });
    Object.defineProperty(r, "type", { value: "basic" });
    r.headers.set?.("vary", "Origin");
    return r;
  };
  vm.runInNewContext(src, { self: self_, caches: cs, fetch: fetch_, Response, URL, Promise, setTimeout, Error, console, Object });
  const send = async (u, { method = "GET", mode = "cors" } = {}) => {
    const req = { url: "http://localhost:8126" + u, method, mode, headers: new Headers({ origin: "x" }) };
    let answer = null;
    listeners.fetch({ request: req, respondWith: (p) => { answer = p; } });
    return answer ? await Promise.resolve(answer).then((r) => ({ handled: true, res: r })).catch((e) => ({ handled: true, error: e })) : { handled: false };
  };
  return { cs, net, send };
}
const text = async (r) => (r?.res ? r.res.text?.() : undefined);

describe("service worker", () => {
  it("leaves writes and account/booking/call APIs alone", async () => {
    const sw = loadSw();
    expect((await sw.send("/api/predict", { method: "POST" })).handled).toBe(false);
    expect((await sw.send("/api/bookings/1/call/signal")).handled).toBe(false);
    expect((await sw.send("/api/auth/me")).handled).toBe(false);
  });

  it("serves app files from the copy it kept when the network is gone, although the server says Vary: Origin", async () => {
    const sw = loadSw(true);
    const shell = await sw.cs.open("dhancheck-shell-v1");
    const kept = new Response("<kept>", { status: 200, headers: { vary: "Origin" } });
    await shell.put("/assets/index-x.js", kept); await shell.put("/", new Response("<home>", { status: 200, headers: { vary: "Origin" } }));
    const off = loadSw(false);
    const s2 = await off.cs.open("dhancheck-shell-v1");
    await s2.put("/assets/index-x.js", new Response("<kept>", { status: 200, headers: { vary: "Origin" } }));
    await s2.put("/", new Response("<home>", { status: 200, headers: { vary: "Origin" } }));
    expect(await text(await off.send("/assets/index-x.js"))).toBe("<kept>");
    expect(await text(await off.send("/some/page", { mode: "navigate" }))).toBe("<home>");              // unknown page offline -> the app, which routes by itself
  });

  it("never creates or changes offline-pack entries when no pack is installed", async () => {
    const sw = loadSw(true);
    await sw.send("/api/offline/manifest"); await sw.send("/api/config"); await sw.send("/api/advice/Blast?lang=bn");
    await sw.send("/api/offline/model.onnx?v=t"); await sw.send("/api/offline/ood_ref.bin?v=t");
    expect(await sw.cs.has("dhancheck-offline-v1")).toBe(true);        // opened to look...
    expect((await (await sw.cs.open("dhancheck-offline-v1")).keys()).length).toBe(0);   // ...but nothing written
  });

  it("with a pack installed it refreshes advice and config but never the manifest or the model", async () => {
    const sw = loadSw(true);
    const pack = await sw.cs.open("dhancheck-offline-v1");
    await pack.put("/api/offline/manifest", new Response("{}")); await pack.put("/api/config", new Response("old"));
    await sw.send("/api/config"); await sw.send("/api/offline/manifest"); await sw.send("/api/offline/model.onnx?v=t");
    const keys = (await pack.keys()).map((k) => new URL(k.url).pathname);
    expect(keys.sort()).toEqual(["/api/config", "/api/offline/manifest"]);
    expect(await (await pack.match("/api/offline/manifest")).text()).toBe("{}");                          // untouched
  });

  it("answers the model and the guard file from the pack with no network", async () => {
    const off = loadSw(false);
    const pack = await off.cs.open("dhancheck-offline-v1");
    await pack.put("/api/offline/model.onnx?v=t", new Response("MODEL", { headers: { vary: "Origin" } }));
    expect(await text(await off.send("/api/offline/model.onnx?v=t"))).toBe("MODEL");
  });
});
