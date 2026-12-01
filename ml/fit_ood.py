"""Build the 'is this a rice-leaf photo?' guard for a trained checkpoint and report how it behaves.

    python -m ml.fit_ood --ckpt models/efficientnet_b0.pt --data-root data/merged --splits results/splits_merged.csv \
        --out models/ood_ref.npz --web-dir /path/to/your/web/photos

Reference set = training photos (clean) + 'real-world style' copies of some training photos (so a rice photo with
a field background is still 'close'). Threshold = 99th percentile of validation distances (clean + real-world style).
Test photos are only used to REPORT the rejection rate.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image, ImageOps

from .infer import load_checkpoint, tta_views
from .ood import K, features, knn_distance, save_guard
from .train import LeafSet


def _imgs(root: Path, df: pd.DataFrame, classes, shift: bool):
    ds = LeafSet(root, df.reset_index(drop=True), {c: i for i, c in enumerate(classes)}, tf=lambda im: im, shift=shift)
    return [ds[i][0] for i in range(len(ds))]


def nonrice_check_images() -> dict:
    """A tiny, honest set of photos that are NOT rice leaves (library sample photos + plain colours)."""
    out = {}
    try:
        from sklearn.datasets import load_sample_images
        d = load_sample_images()
        for n, a in zip(d.filenames, d.images):
            out["sk_" + Path(n).name] = Image.fromarray(a)
    except Exception:
        pass
    try:
        import skimage.data as sd
        for n in ["astronaut", "coffee", "chelsea", "rocket", "camera", "coins", "page", "text", "moon", "cat",
                  "immunohistochemistry", "retina", "brick", "grass", "gravel", "colorwheel", "hubble_deep_field"]:
            try:
                a = np.asarray(getattr(sd, n)())
                if a.ndim == 2:
                    a = np.stack([a] * 3, -1)
                out["ski_" + n] = Image.fromarray(a[..., :3].astype("uint8"))
            except Exception:
                pass
    except Exception:
        pass
    rng = np.random.default_rng(0)
    out["noise"] = Image.fromarray(rng.integers(0, 255, (300, 300, 3), dtype=np.uint8))
    for name, col in [("green_plain", (60, 140, 50)), ("brown_plain", (120, 80, 40)), ("white", (240, 240, 240))]:
        out[name] = Image.new("RGB", (300, 300), col)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", type=Path, required=True)
    ap.add_argument("--data-root", type=Path, required=True)
    ap.add_argument("--splits", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--web-dir", type=Path, default=None, help="real rice photos NOT used for training (report only)")
    ap.add_argument("--clean-per-class", type=int, default=220)
    ap.add_argument("--shift-per-class", type=int, default=110)
    ap.add_argument("--percentile", type=float, default=99.0)
    ap.add_argument("--margin", type=float, default=0.10,
                    help="added to the validation percentile. Real web photos of rice are further from the training "
                         "photos than validation photos are (domain shift); without a margin the guard refused a real "
                         "brown-spot photo. Non-rice green things (grass, flowers, plain colours) are still far beyond it.")
    a = ap.parse_args()

    model, classes, img = load_checkpoint(a.ckpt)
    df = pd.read_csv(a.splits)
    df = df[df["exclude_reason"].isna() | (df["exclude_reason"] == "")]
    tr, va, te = (df[df.split == s] for s in ("train", "val", "test"))
    rs = np.random.default_rng(0)

    def sub(d, n):
        return d.sample(frac=1, random_state=0).groupby("class").head(n)

    ref_clean = sub(tr, a.clean_per_class)
    ref_shift = sub(tr, a.shift_per_class)
    print("reference photos:", len(ref_clean), "clean +", len(ref_shift), "real-world-style")
    ref = np.concatenate([features(model, _imgs(a.data_root, ref_clean, classes, False), img),
                          features(model, _imgs(a.data_root, ref_shift, classes, True), img)])

    def dist(d, shift):
        return knn_distance(features(model, _imgs(a.data_root, d, classes, shift), img), ref, K)

    d_val = np.concatenate([dist(va, False), dist(va, True)])
    thr_val = float(np.percentile(d_val, a.percentile))
    thr = thr_val + a.margin
    save_guard(a.out, ref, thr, K, meta={"percentile": a.percentile, "margin": a.margin})
    rep = {"threshold": thr, "threshold_from_validation": thr_val, "margin": a.margin, "percentile": a.percentile, "n_reference": int(len(ref)),
           "val_rejected": float((d_val > thr).mean())}
    rep["test_clean_rejected"] = float((dist(te, False) > thr).mean())
    rep["test_realworld_style_rejected"] = float((dist(te, True) > thr).mean())

    def folder_dists(imgs):
        return np.array([knn_distance(features(model, tta_views(im.convert("RGB")), img), ref, K).mean() for im in imgs])

    non = nonrice_check_images()
    dn = folder_dists(list(non.values()))
    rep["nonrice_n"] = len(non)
    rep["nonrice_rejected"] = float((dn > thr).mean())
    rep["nonrice_accepted_names"] = [n for n, d in zip(non, dn) if d <= thr]
    if a.web_dir and a.web_dir.exists():
        fs = sorted(p for p in a.web_dir.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"})
        dw = folder_dists([ImageOps.exif_transpose(Image.open(f)).convert("RGB") for f in fs])
        rep["web_n"] = len(fs)
        rep["web_rejected"] = float((dw > thr).mean())
        rep["web_rejected_names"] = [f.name for f, d in zip(fs, dw) if d > thr]
        rep["web_distances"] = {f.name: round(float(d), 3) for f, d in zip(fs, dw)}
    print(json.dumps(rep, indent=1))
    a.out.with_suffix(".json").write_text(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main()
