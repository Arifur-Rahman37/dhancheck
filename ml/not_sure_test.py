"""How often does the 'not sure' rule fire on clean photos vs degraded / non-leaf images?

SYNTHETIC stress test only (blur, noise, darkness, random textures). Real non-rice photos
(other plants, hands, soil) must be added later and reported separately.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image, ImageFilter

from .infer import load_checkpoint, predict_probs


def perturb(kind: str, im: Image.Image, rng) -> Image.Image:
    im = im.convert("RGB").resize((300, 300))
    a = np.asarray(im, dtype=np.float32)
    if kind == "clean":
        return im
    if kind == "blur_heavy":
        return im.filter(ImageFilter.GaussianBlur(14))
    if kind == "noise_heavy":
        return Image.fromarray(np.clip(a + rng.normal(0, 70, a.shape), 0, 255).astype(np.uint8))
    if kind == "very_dark":
        return Image.fromarray((a * 0.08).astype(np.uint8))
    if kind == "random_texture":
        small = rng.integers(0, 255, (10, 10, 3), dtype=np.uint8)
        return Image.fromarray(small).resize((300, 300), Image.BICUBIC)
    if kind == "solid_or_gradient":
        c1, c2 = rng.integers(0, 255, 3), rng.integers(0, 255, 3)
        t = np.linspace(0, 1, 300)[None, :, None]
        return Image.fromarray((c1 * (1 - t) + c2 * t).repeat(300, 0).astype(np.uint8))
    raise ValueError(kind)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", type=Path, required=True)
    ap.add_argument("--calib", type=Path, required=True, help="calibration.json from ml.calibrate")
    ap.add_argument("--splits", type=Path, required=True)
    ap.add_argument("--data-root", type=Path, required=True)
    ap.add_argument("--n", type=int, default=120)
    a = ap.parse_args()
    cal = json.loads(a.calib.read_text())
    T, thr = cal["temperature"], cal["not_sure_threshold"]
    model, classes, img = load_checkpoint(a.ckpt)
    test = pd.read_csv(a.splits).query("split == 'test'").sample(a.n, random_state=0)
    rng = np.random.default_rng(0)
    base = [Image.open(a.data_root / p) for p in test["path"]]
    print(f"temperature {T:.3f}, 'not sure' if confidence < {thr:.3f}\n")
    rows = []
    for kind in ["clean", "blur_heavy", "noise_heavy", "very_dark", "random_texture", "solid_or_gradient"]:
        probs = predict_probs(model, [perturb(kind, b, rng) for b in base], img, T)
        conf = probs.max(1)
        rows.append({"input": kind, "n": len(conf), "flagged_not_sure_%": round(100 * (conf < thr).mean(), 1),
                     "median_confidence": round(float(np.median(conf)), 3)})
    print(pd.DataFrame(rows).to_string(index=False))


if __name__ == "__main__":
    main()
