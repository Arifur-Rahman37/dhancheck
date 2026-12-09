// The server's photo check, on the phone (docs/OFFLINE_BN.md). Pure functions: no DOM, no network, the model is passed in.
// Mirrors backend/app/predictor.py and ml/infer.py step by step:
//   quality (size, blur, dark) -> leaf-colour check -> views -> model -> leaf guard -> temperature -> "not sure" rule.
// Every number (threshold, temperature, guard reference) comes from the server's manifest, never from this file.
import { crop, resample, thumbnail } from "./resample.js";

const r1 = (x) => Math.round(x * 10) / 10;
const r3 = (x) => Math.round(x * 1000) / 1000;
const r4 = (x) => Math.round(x * 10000) / 10000;

/** RGBA (canvas) -> RGB image. Alpha is dropped, as PIL's convert("RGB") does. */
export function fromRgba(rgba, width, height) {
  const data = new Uint8ClampedArray(width * height * 3);
  for (let i = 0, j = 0; i < width * height * 4; i += 4) { data[j++] = rgba[i]; data[j++] = rgba[i + 1]; data[j++] = rgba[i + 2]; }
  return { data, width, height, ch: 3 };
}

/** PIL's convert("L"): ITU-R 601-2 in 16-bit fixed point. */
export function toGray({ data, width, height }) {
  const out = new Uint8ClampedArray(width * height);
  for (let i = 0, j = 0; j < out.length; i += 3, j++) out[j] = (data[i] * 19595 + data[i + 1] * 38470 + data[i + 2] * 7471 + 0x8000) >> 16;
  return { data: out, width, height, ch: 1 };
}

/** ml/imgtools.analyse_image_pil: blur = variance of the Laplacian and brightness = mean grey, both on a <= 256 px copy. */
export function analyse(rgb) {
  const work = thumbnail(toGray(rgb), 256);
  const { data: a, width: w, height: h } = work;
  let sum = 0;
  for (let i = 0; i < a.length; i++) sum += a[i];
  const brightness = sum / a.length;
  const n = Math.max(0, (w - 2) * (h - 2));
  let blur = 0;
  if (n > 0) {
    const lap = new Float64Array(n);
    let k = 0, s = 0;
    for (let y = 1; y < h - 1; y++) for (let x = 1; x < w - 1; x++) {
      const v = -4 * a[y * w + x] + a[(y - 1) * w + x] + a[(y + 1) * w + x] + a[y * w + x - 1] + a[y * w + x + 1];
      lap[k++] = v; s += v;
    }
    const mean = s / n;
    let ss = 0;
    for (let i = 0; i < n; i++) ss += (lap[i] - mean) * (lap[i] - mean);
    blur = ss / n;
  }
  return { blur_score: blur, brightness };
}

export function quality(rgb, limits) {
  const { width, height } = rgb;
  const { blur_score, brightness } = analyse(rgb);
  const issues = [];
  if (Math.min(width, height) < limits.min_side) issues.push("too_small");
  if (blur_score < limits.blur_min) issues.push("blurry");
  if (brightness < limits.dark_max) issues.push("too_dark");
  return { width, height, blur_score: r1(blur_score), brightness: r1(brightness), issues };
}

/** ml/ood.green_fraction: share of leaf-coloured pixels on a <= 160 px copy (PIL's HSV conversion, with its truncation). */
export function greenFraction(rgb) {
  const t = thumbnail(rgb, 160);
  const { data, width, height } = t;
  const f = Math.fround;
  let hit = 0;
  for (let i = 0; i < width * height * 3; i += 3) {
    const r = data[i], g = data[i + 1], b = data[i + 2];
    const mx = Math.max(r, g, b), mn = Math.min(r, g, b);
    let h = 0, s = 0;
    if (mx !== mn) {
      const cr = f(mx - mn);
      s = f(cr / mx);
      const rc = f(f(mx - r) / cr), gc = f(f(mx - g) / cr), bc = f(f(mx - b) / cr);
      let hh;
      if (r === mx) hh = f(bc - gc); else if (g === mx) hh = f(2 + f(rc - bc)); else hh = f(4 + f(gc - rc));
      h = f(f(f(hh / 6) + 1) % 1);
    }
    const h8 = Math.floor(f(h * 255)), s8 = Math.floor(f(s * 255)), v8 = mx;
    const deg = f(f(h8 * 360) / 255), sat = f(s8 / 255), val = f(v8 / 255);
    if (deg >= 45 && deg <= 170 && sat >= f(0.18) && val >= f(0.12)) hit++;
  }
  return hit / (width * height);
}

/** ml/infer.tta_views: the photo itself, plus square crops when it is clearly not square. */
export function ttaViews(img) {
  const { width: w, height: h } = img;
  const s = Math.min(w, h), big = Math.max(w, h);
  const views = [img];
  if (big / s < 1.15) return views;
  const offs = w >= h
    ? [[Math.floor((w - s) / 2), 0], ...(big / s >= 1.6 ? [[0, 0], [w - s, 0]] : [])]
    : [[0, Math.floor((h - s) / 2)], ...(big / s >= 1.6 ? [[0, 0], [0, h - s]] : [])];
  for (const [x, y] of offs) views.push(crop(img, x, y, s, s));
  return views;
}

/** eval_transform: resize to img x img (bilinear), scale to 0..1, normalise, channels first. */
export function toTensor(view, size, mean, std) {
  const r = resample(view, size, size, "bilinear");
  const out = new Float32Array(3 * size * size);
  const plane = size * size;
  for (let i = 0; i < plane; i++) for (let c = 0; c < 3; c++) out[c * plane + i] = (r.data[i * 3 + c] / 255 - mean[c]) / std[c];
  return out;
}

export function softmax(logits, temperature = 1) {
  let m = -Infinity;
  for (const v of logits) m = Math.max(m, v / temperature);
  const e = Array.from(logits, (v) => Math.exp(v / temperature - m));
  const s = e.reduce((a, b) => a + b, 0);
  return e.map((v) => v / s);
}

/** float16 bits -> float32 (the guard's reference features are shipped as float16, like models/ood_ref.npz). */
export function halfToFloat(u16) {
  const out = new Float32Array(u16.length);
  for (let i = 0; i < u16.length; i++) {
    const h = u16[i], e = (h >> 10) & 0x1f, m = h & 0x3ff, sign = h & 0x8000 ? -1 : 1;
    out[i] = e === 0 ? sign * m * 2 ** -24 : e === 31 ? (m ? NaN : sign * Infinity) : sign * (1 + m / 1024) * 2 ** (e - 15);
  }
  return out;
}

/** ml/ood.knn_distance for one feature vector: 1 - mean cosine similarity of the k nearest reference rows. */
export function knnDistance(feature, ref, rows, dim, k) {
  let n = 0;
  for (let i = 0; i < dim; i++) n += feature[i] * feature[i];
  const inv = 1 / (Math.sqrt(n) + 1e-9);
  const top = [];                                  // the k largest similarities, ascending
  const kk = Math.min(k, rows);
  for (let r = 0; r < rows; r++) {
    let dot = 0;
    const b = r * dim;
    for (let i = 0; i < dim; i++) dot += feature[i] * ref[b + i];
    dot *= inv;
    if (top.length < kk) { top.push(dot); top.sort((a, b2) => a - b2); } else if (dot > top[0]) { top[0] = dot; top.sort((a, b2) => a - b2); }
  }
  return 1 - top.reduce((a, b) => a + b, 0) / kk;
}

/**
 * The whole check. `rgb` is {data,width,height,ch:3}; `m` the server's manifest; `ref` {rows,dim,data:Float32Array} or null;
 * `run(float32 chw)` -> {logits, features} for one view. Returns the same shape as POST /api/predict (without a heat-map).
 */
export async function check(rgb, m, ref, run) {
  const q = quality(rgb, m.quality);
  const base = { quality: q, advice: null, model: { name: m.model_name, temperature: m.temperature, threshold: m.not_sure_threshold }, on_device: true, engine: { model_tag: m.model_tag } };
  if (q.issues.length) return { ...base, status: "bad_photo", label: null, confidence: null, probabilities: null, message: null, heatmap_png_base64: null };
  const g = greenFraction(rgb);
  const notLeaf = (d) => ({ ...base, status: "not_rice_leaf", label: null, label_name: null, closest_class: null, confidence: null, probabilities: null,
    leaf_check: { green_fraction: r3(g), feature_distance: d }, message: null, heatmap_png_base64: null });
  if (g < m.min_green) return notLeaf(null);

  const views = ttaViews(rgb);
  const probs = new Array(m.classes.length).fill(0);
  let dist = 0;
  for (const v of views) {
    const out = await run(toTensor(v, m.img, m.mean, m.std));
    softmax(out.logits, m.temperature).forEach((p, i) => { probs[i] += p / views.length; });
    if (ref) dist += knnDistance(out.features, ref.data, ref.rows, ref.dim, m.ood.k) / views.length;
  }
  if (ref && dist > m.ood.threshold) return notLeaf(r3(dist));

  let k = 0;
  probs.forEach((p, i) => { if (p > probs[k]) k = i; });
  const conf = probs[k];
  const status = conf >= m.not_sure_threshold ? "ok" : "not_sure";
  return {
    ...base, status,
    label: status === "ok" ? m.classes[k] : null, label_name: null, closest_class: m.classes[k],
    confidence: r4(conf), probabilities: Object.fromEntries(m.classes.map((c, i) => [c, r4(probs[i])])),
    leaf_check: { green_fraction: r3(g), feature_distance: ref ? r3(dist) : null },
    message: null, heatmap_png_base64: null,
  };
}
