// The phone's check (src/offline/*.js) against what the server's Python code answers (fixtures/offline_golden.json, made by
// fixtures/make_offline_golden.py). Same synthetic images by formula, no files. No browser and no model needed here:
// the model itself is replaced by a fake that returns given numbers, so the RULES around it are what is tested.
import { describe, expect, it } from "vitest";
import golden from "./fixtures/offline_golden.json";
import { analyse, check, greenFraction, halfToFloat, knnDistance, quality, softmax, toTensor, ttaViews } from "../src/offline/engine.js";
import { resample } from "../src/offline/resample.js";

// same formulas as make_offline_golden.py
function make(kind, w, h) {
  const data = new Uint8ClampedArray(w * h * 3);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const i = (y * w + x) * 3;
    let px;
    if (kind === "texture") px = [0, 1, 2].map((c) => (x * 7 + y * 13 + c * 61 + ((x * y) % 29) * 3) % 256);
    else if (kind === "green") px = [(x * 3 + y) % 90 + 20, (x * 5 + y * 2) % 100 + 110, (y * 3) % 60 + 20];
    else if (kind === "half") px = x < Math.floor(w / 2) ? [40, 140, 50] : [128, 128, 128];
    else px = [128, 128, 128];
    data[i] = px[0]; data[i + 1] = px[1]; data[i + 2] = px[2];
  }
  return { data, width: w, height: h, ch: 3 };
}
const mean = (img) => { let s = 0; for (const v of img.data) s += v; return s / img.data.length; };

describe("quality numbers match the server", () => {
  it.each(golden.analyse.map((g) => [`${g.kind} ${g.w}x${g.h}`, g]))("blur and brightness: %s", (_n, g) => {
    const r = analyse(make(g.kind, g.w, g.h));
    expect(Math.abs(r.brightness - g.brightness)).toBeLessThan(0.3);
    // The server's number is a float32 computation on Pillow's resized copy; ours is float64 on a port of it, so allow 3 %.
    expect(Math.abs(r.blur_score - g.blur)).toBeLessThanOrEqual(Math.max(0.5, g.blur * 0.03));
  });
  it("flags small, blurry and dark photos with the manifest's limits", () => {
    const lim = { min_side: 96, blur_min: 15, dark_max: 45 };
    expect(quality(make("texture", 80, 200), lim).issues).toContain("too_small");
    expect(quality(make("flat", 200, 200), lim).issues).toEqual(["blurry"]);
    const dark = make("texture", 120, 120); dark.data.forEach((_, i) => { dark.data[i] = (dark.data[i] % 40) ; });
    expect(quality(dark, lim).issues).toContain("too_dark");
    expect(quality(make("texture", 200, 150), lim).issues).toEqual([]);
  });
});

describe("leaf colour check matches the server", () => {
  it.each(golden.green.map((g) => [`${g.kind} ${g.w}x${g.h}`, g]))("green fraction: %s", (_n, g) => {
    expect(Math.abs(greenFraction(make(g.kind, g.w, g.h)) - g.value)).toBeLessThan(0.01);
  });
});

describe("Pillow-style resize", () => {
  it.each(golden.resize.map((g) => [`${g.kind} ${g.w}x${g.h} -> ${g.dw}x${g.dh}`, g]))("bilinear %s", (_n, g) => {
    const r = resample(make(g.kind, g.w, g.h), g.dw, g.dh, "bilinear");
    expect(r.width).toBe(g.dw); expect(r.height).toBe(g.dh);
    let worst = 0, sum = 0;
    g.pixels.forEach((v, i) => { const d = Math.abs(r.data[i] - v); worst = Math.max(worst, d); sum += d; });
    expect(worst).toBeLessThanOrEqual(1);                       // fixed-point vs float rounding, one grey level at most
    expect(sum / g.pixels.length).toBeLessThan(0.1);
  });
});

describe("extra views for non-square photos", () => {
  it.each(golden.tta.map((g) => [`${g.w}x${g.h}`, g]))("views of %s", (_n, g) => {
    const views = ttaViews(make("texture", g.w, g.h));
    expect(views.map((v) => [v.width, v.height])).toEqual(g.views.map((v) => [v.w, v.h]));
    views.forEach((v, i) => expect(mean(v)).toBeCloseTo(g.views[i].mean, 6));      // same crop offsets
  });
});

describe("numbers", () => {
  it("softmax with temperature", () => {
    const p = softmax(golden.softmax.logits, golden.softmax.T);
    p.forEach((v, i) => expect(v).toBeCloseTo(golden.softmax.probs[i], 12));
    expect(p.reduce((a, b) => a + b, 0)).toBeCloseTo(1, 12);
  });
  it("float16 reference values are read back exactly", () => {
    const got = halfToFloat(new Uint16Array(golden.half.bits));
    golden.half.floats.forEach((v, i) => expect(got[i]).toBe(v));
    expect(Object.is(got[8], -0)).toBe(true);
    expect(halfToFloat(new Uint16Array([0x7c00]))[0]).toBe(Infinity);
    expect(halfToFloat(new Uint16Array([0x7e00]))[0]).toBeNaN();
  });
  it("leaf-guard distance equals ml.ood.knn_distance", () => {
    const { rows, dim } = golden.knn;
    const ref = halfToFloat(new Uint16Array(golden.knn.ref_bits));
    const feats = [0, 1, 2].map((r) => Float32Array.from({ length: dim }, (_, d) => (Math.sin(0.37 * (r + 2) * (d + 1)) + 0.2) * 3.0));
    feats.forEach((f, i) => {
      expect(knnDistance(f, ref, rows, dim, 5)).toBeCloseTo(golden.knn.k5[i], 5);
      expect(knnDistance(f, ref, rows, dim, 3)).toBeCloseTo(golden.knn.k3[i], 5);
    });
  });
  it("tensor is channels-first, scaled and normalised", () => {
    const t = toTensor(make("flat", 50, 50), 8, [0.5, 0.5, 0.5], [0.25, 0.25, 0.25]);
    expect(t.length).toBe(3 * 8 * 8);
    expect(t[0]).toBeCloseTo((128 / 255 - 0.5) / 0.25, 5);
    expect(t[3 * 64 - 1]).toBeCloseTo((128 / 255 - 0.5) / 0.25, 5);
  });
});

// ---- the whole decision, with a fake model -------------------------------------------------------------
const CLASSES = ["Bacterial_Leaf_Blight", "Blast", "Brown_Spot"];
const M = {
  model_name: "efficientnet_b0", model_tag: "abc", classes: CLASSES, img: 8, mean: [0.5, 0.5, 0.5], std: [0.25, 0.25, 0.25],
  temperature: 1.0, not_sure_threshold: 0.8, quality: { min_side: 96, blur_min: 15, dark_max: 45 }, min_green: 0.012, ood: null,
};
const leaf = () => make("green", 200, 200);
const fake = (logits, features = new Float32Array(4), calls = []) => async (x) => { calls.push(x.length); return { logits: Float32Array.from(logits), features }; };

describe("the decision rules", () => {
  it("answers 'ok' with the label when the model is sure", async () => {
    const r = await check(leaf(), M, null, fake([0, 6, 0]));
    expect(r.status).toBe("ok"); expect(r.label).toBe("Blast"); expect(r.confidence).toBeGreaterThan(0.99);
    expect(r.on_device).toBe(true); expect(r.heatmap_png_base64).toBeNull();
    expect(Object.keys(r.probabilities)).toEqual(CLASSES);
  });
  it("says 'not_sure' and gives no label when the top probability is below the threshold", async () => {
    const r = await check(leaf(), M, null, fake([1, 1.5, 1]));
    expect(r.status).toBe("not_sure"); expect(r.label).toBeNull(); expect(r.closest_class).toBe("Blast"); expect(r.confidence).toBeLessThan(0.8);
  });
  it("uses the temperature from the manifest", async () => {
    const hot = await check(leaf(), { ...M, temperature: 3 }, null, fake([0, 3, 0]));
    const cold = await check(leaf(), { ...M, temperature: 1 }, null, fake([0, 3, 0]));
    expect(hot.confidence).toBeLessThan(cold.confidence);
    expect(cold.status).toBe("ok"); expect(hot.status).toBe("not_sure");
  });
  it("stops at a bad photo before the model runs", async () => {
    const calls = [];
    const r = await check(make("flat", 200, 200), M, null, fake([0, 6, 0], undefined, calls));
    expect(r.status).toBe("bad_photo"); expect(r.quality.issues).toContain("blurry"); expect(calls.length).toBe(0);
  });
  it("says it is not a rice leaf when there is no leaf colour, without running the model", async () => {
    const calls = [];
    const grey = make("texture", 200, 200); for (let i = 0; i < grey.data.length; i += 3) { const v = grey.data[i]; grey.data[i] = v; grey.data[i + 1] = v; grey.data[i + 2] = v; }
    const r = await check(grey, M, null, fake([0, 6, 0], undefined, calls));
    expect(r.status).toBe("not_rice_leaf"); expect(r.leaf_check.green_fraction).toBeLessThan(0.012); expect(calls.length).toBe(0);
  });
  it("rejects a photo whose features are far from every known leaf", async () => {
    const dim = 4, ref = { rows: 2, dim, data: Float32Array.from([1, 0, 0, 0, 0, 1, 0, 0]) };
    const m = { ...M, ood: { k: 1, threshold: 0.5 } };
    const near = await check(leaf(), m, ref, fake([0, 6, 0], Float32Array.from([1, 0.1, 0, 0])));
    expect(near.status).toBe("ok");
    const far = await check(leaf(), m, ref, fake([0, 6, 0], Float32Array.from([0, 0, 1, 0])));
    expect(far.status).toBe("not_rice_leaf"); expect(far.leaf_check.feature_distance).toBeGreaterThan(0.5); expect(far.label).toBeNull();
  });
  it("averages the views of a wide photo", async () => {
    const calls = [];
    const r = await check(make("green", 400, 200), M, null, fake([0, 6, 0], undefined, calls));
    expect(calls.length).toBe(4);                                         // ratio 2.0: the photo + centre, left and right squares
    expect(r.status).toBe("ok");
    const some = []; await check(make("green", 230, 200), M, null, fake([0, 6, 0], undefined, some));
    expect(some.length).toBe(2);                                          // ratio 1.15..1.6: the photo + the centre square
    const sq = []; await check(make("green", 200, 200), M, null, fake([0, 6, 0], undefined, sq));
    expect(sq.length).toBe(1);
  });
});
