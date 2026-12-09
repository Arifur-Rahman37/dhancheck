// The "check with no internet" card on the home page, and how App chooses between the server and the model on the phone.
// The pack itself (cache storage, onnxruntime) is replaced by a fake: what is tested here is what the person sees and which road a photo takes.
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

const pack = vi.hoisted(() => ({
  supported: true, installed: null, manifest: null, mode: "auto", installError: null, outdated: false,
  installPack: vi.fn(), removePack: vi.fn(), checkOnDevice: vi.fn(),
}));
vi.mock("../src/offline/pack.js", () => ({
  packSupported: () => pack.supported,
  installedManifest: async () => pack.installed,
  fetchManifest: async () => { if (pack.manifest instanceof Error) throw pack.manifest; return pack.manifest; },
  packOutdated: async () => (pack.installed ? pack.outdated : null),
  getMode: () => pack.mode,
  setMode: (m) => { pack.mode = m; },
  installPack: (...a) => pack.installPack(...a),
  removePack: (...a) => pack.removePack(...a),
  checkOnDevice: (...a) => pack.checkOnDevice(...a),
}));
vi.mock("../src/image.js", () => ({ prepareImage: async (f) => f }));
// the real card appears only for a logged-in farmer; here it is a marker, to see whether the result screen offers it at all
vi.mock("../src/screens/Contribute.jsx", async (orig) => ({ ...(await orig()), ContributeCard: () => <div data-testid="contribute-offer" /> }));

import App from "../src/App";
import { ApiError } from "../src/api";
import { LangProvider } from "../src/i18n";

const MANIFEST = { model_tag: "abc123def456", onnx: { bytes: 16_056_330 }, ood: { bytes: 5_000_000 } };
const probs = { Blast: 0.97, Brown_Spot: 0.01, Bacterial_Leaf_Blight: 0.005, Narrow_Brown_Spot: 0.01, Normal_Leaf: 0.002, Sheath_Blight: 0.002, Tungro: 0.001 };
const DISCLAIMER = { en: "Decision support only.", bn: "এটি শুধু সহায়তা।" };
const SERVER_OK = { status: "ok", label: "Blast", label_name: { en: "Rice blast", bn: "ব্লাস্ট" }, closest_class: "Blast", confidence: 0.97, probabilities: probs, quality: { issues: [] }, advice: null, disclaimer: DISCLAIMER, heatmap_png_base64: "iVBORw0KGgo=" };
const DEVICE_OK = { ...SERVER_OK, heatmap_png_base64: null, on_device: true, label_name: null };

const mount = () => render(<LangProvider><App /></LangProvider>);
const photo = () => new File([new Uint8Array([1, 2, 3])], "leaf.jpg", { type: "image/jpeg" });
const setOnline = (v) => Object.defineProperty(navigator, "onLine", { value: v, configurable: true });

async function runCheck(user) {
  await user.click(screen.getAllByRole("button", { name: "ছবি দিন" })[0]);
  await user.upload(screen.getByTestId("gallery-input"), photo());
  await user.click(screen.getByRole("button", { name: /পাতাটি পরীক্ষা করুন/ }));
}

beforeEach(() => {
  Object.assign(pack, { supported: true, installed: null, manifest: MANIFEST, mode: "auto", outdated: false });
  pack.installPack = vi.fn(async ({ onProgress }) => { onProgress({ fraction: 0.5, stage: "model" }); pack.installed = { ...MANIFEST }; return pack.installed; });
  pack.removePack = vi.fn(async () => { pack.installed = null; pack.mode = "auto"; });
  pack.checkOnDevice = vi.fn(async () => DEVICE_OK);
  global.fetch = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => SERVER_OK });
  setOnline(true);
});
afterEach(() => setOnline(true));

describe("the home page card", () => {
  it("offers the download with its size and keeps the pack when the person agrees", async () => {
    const user = userEvent.setup(); mount();
    expect(await screen.findByText(/ইন্টারনেট ছাড়া ছবি পরীক্ষা/)).toBeInTheDocument();
    // the whole download: model 16.06 MB + leaf data 5.0 MB + the engine (about 15 MB), not the model alone
    const mb = Math.round((21_056_330 + __ENGINE_BYTES__) / 1e6);
    expect(mb).toBeGreaterThan(30);
    expect(screen.getByText(new RegExp(`প্রায় ${mb.toLocaleString("bn-BD", { useGrouping: false })} MB`))).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "ফোনে নামিয়ে রাখুন" }));
    expect(pack.installPack).toHaveBeenCalledTimes(1);
    expect(await screen.findByText(/তৈরি। নেট না থাকলে/)).toBeInTheDocument();
    expect(screen.getByText(/abc123def456/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "ফোনে নামিয়ে রাখুন" })).not.toBeInTheDocument();
  });

  it("shows progress while it downloads and can be cancelled", async () => {
    const user = userEvent.setup();
    let abortSeen = false;
    pack.installPack = vi.fn(({ onProgress, signal }) => new Promise((_res, rej) => {
      onProgress({ fraction: 0.4, stage: "model" });
      signal.addEventListener("abort", () => { abortSeen = true; rej(Object.assign(new Error("a"), { name: "AbortError" })); });
    }));
    mount();
    await user.click(await screen.findByRole("button", { name: "ফোনে নামিয়ে রাখুন" }));
    const bar = await screen.findByRole("progressbar");
    expect(bar).toHaveAttribute("aria-valuenow", "40");
    expect(screen.getByText(/মডেল নামছে/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "থামান" }));
    await waitFor(() => expect(abortSeen).toBe(true));
    expect(await screen.findByRole("button", { name: "ফোনে নামিয়ে রাখুন" })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();                       // a cancel is not an error
  });

  it.each([
    [Object.assign(new Error("n"), { kind: "network" }), /নেট নেই বা ছিঁড়ে গেছে/],
    [Object.assign(new Error("c"), { kind: "checksum" }), /নামানো ফাইলটি ঠিক নেই/],
    [new Error("boom"), /নামানো যায়নি/],
  ])("tells a failed download kindly (%#)", async (err, text) => {
    const user = userEvent.setup(); pack.installPack = vi.fn().mockRejectedValue(err); mount();
    await user.click(await screen.findByRole("button", { name: "ফোনে নামিয়ে রাখুন" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(text);
    expect(screen.getByRole("button", { name: "ফোনে নামিয়ে রাখুন" })).toBeInTheDocument();     // can try again
  });

  it("lets the person choose the phone even when online, and remove the pack", async () => {
    const user = userEvent.setup(); pack.installed = { ...MANIFEST }; mount();
    const box = await screen.findByRole("checkbox");
    expect(box).not.toBeChecked();
    await user.click(box);
    expect(pack.mode).toBe("device"); expect(box).toBeChecked();
    await user.click(screen.getByRole("button", { name: "ফোন থেকে মুছুন" }));
    expect(pack.removePack).toHaveBeenCalled();
    expect(await screen.findByRole("button", { name: "ফোনে নামিয়ে রাখুন" })).toBeInTheDocument();
    expect(pack.mode).toBe("auto");
  });

  it("says when a newer model is on the server", async () => {
    pack.installed = { ...MANIFEST }; pack.outdated = true; mount();
    expect(await screen.findByRole("button", { name: /নতুন|হালনাগাদ|আপডেট/ })).toBeInTheDocument();
  });

  it("explains instead of showing a broken button when the browser or server cannot do it", async () => {
    pack.supported = false; const { unmount } = mount();
    expect(await screen.findByText(/এই ব্রাউজারে মডেল ফোনে রাখা যায় না/)).toBeInTheDocument();
    unmount();
    pack.supported = true; pack.manifest = Object.assign(new Error("offline_model_missing"), { kind: "unavailable", reason: "offline_model_missing" }); mount();
    expect(await screen.findByText(/এই সার্ভারে ফোনের জন্য মডেল তৈরি নেই/)).toBeInTheDocument();
  });

  it("shows nothing at all when the server did not answer and nothing is kept", async () => {
    pack.manifest = Object.assign(new Error("network"), { kind: "network" }); mount();
    await waitFor(() => expect(screen.getByRole("heading", { level: 1 })).toBeInTheDocument());
    expect(screen.queryByText(/ইন্টারনেট ছাড়া ছবি পরীক্ষা/)).not.toBeInTheDocument();
  });
});

describe("which road a photo takes", () => {
  it("online, the server answers (with a heat-map) even when a pack is kept", async () => {
    const user = userEvent.setup(); pack.installed = { ...MANIFEST }; mount(); await runCheck(user);
    expect(await screen.findByRole("heading", { level: 1, name: "ব্লাস্ট" })).toBeInTheDocument();
    expect(pack.checkOnDevice).not.toHaveBeenCalled();
    expect(screen.getByTestId("heatmap")).toBeInTheDocument();
    expect(screen.queryByRole("note")).not.toBeInTheDocument();
    expect(screen.getByTestId("contribute-offer")).toBeInTheDocument();           // the server path still offers it (control for the test below)
  });

  it("with no internet and a pack, the phone answers, says so, sends nothing and offers no contribution", async () => {
    const user = userEvent.setup(); pack.installed = { ...MANIFEST }; setOnline(false); mount(); await runCheck(user);
    expect(await screen.findByRole("note")).toHaveTextContent(/নেট না থাকায় ফোনের মডেলে পরীক্ষা হয়েছে/);
    expect(pack.checkOnDevice).toHaveBeenCalledTimes(1);
    expect(global.fetch.mock.calls.some(([u]) => String(u).includes("/predict"))).toBe(false);
    expect(screen.queryByTestId("heatmap")).not.toBeInTheDocument();
    expect(screen.queryByTestId("contribute-offer")).not.toBeInTheDocument();       // the photo is never offered to the project from the phone path
  });

  it("'always on the phone' keeps the photo off the network even when online", async () => {
    const user = userEvent.setup(); pack.installed = { ...MANIFEST }; pack.mode = "device"; mount(); await runCheck(user);
    expect(await screen.findByRole("note")).toHaveTextContent(/এই পরীক্ষা আপনার ফোনেই হয়েছে/);
    expect(global.fetch.mock.calls.some(([u]) => String(u).includes("/predict"))).toBe(false);
  });

  it("a dropped connection in the middle falls back to the phone", async () => {
    const user = userEvent.setup(); pack.installed = { ...MANIFEST };
    global.fetch = vi.fn().mockRejectedValue(new TypeError("Failed to fetch"));
    mount(); await runCheck(user);
    expect(await screen.findByRole("note")).toHaveTextContent(/নেট না থাকায়/);
    expect(pack.checkOnDevice).toHaveBeenCalled();
  });

  it("offline with nothing kept: a clear message with the hint to keep the model next time", async () => {
    const user = userEvent.setup(); setOnline(false);
    global.fetch = vi.fn().mockRejectedValue(new TypeError("Failed to fetch"));
    mount(); await runCheck(user);
    expect(await screen.findByRole("alert")).toHaveTextContent(/ফোনে নামিয়ে রাখুন/);
    expect(pack.checkOnDevice).not.toHaveBeenCalled();
  });

  it("if the phone model itself fails, the person gets an error, not a made-up answer", async () => {
    const user = userEvent.setup(); pack.installed = { ...MANIFEST }; setOnline(false);
    pack.checkOnDevice = vi.fn().mockRejectedValue(new Error("wasm"));
    mount(); await runCheck(user);
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { level: 1, name: "ব্লাস্ট" })).not.toBeInTheDocument();
  });

  it("an on-device 'not sure' is shown as not sure, with no label", async () => {
    const user = userEvent.setup(); pack.installed = { ...MANIFEST }; setOnline(false);
    pack.checkOnDevice = vi.fn(async () => ({ ...DEVICE_OK, status: "not_sure", label: null, closest_class: "Tungro", confidence: 0.55 }));
    mount(); await runCheck(user);
    expect(await screen.findByRole("note")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("নিশ্চিত নই");
  });
});
