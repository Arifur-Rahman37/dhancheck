"""Run the model on every photo in a folder (your own / web / field photos) and print a table.

    python -m ml.predict_folder my_photos --ckpt models/efficientnet_b0.pt --calib configs/efficientnet_b0_calibration.json

Writes predictions.csv next to the photos' folder name (in --out, default results/field_check).
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from .infer import load_checkpoint, predict_probs_tta, tta_views
from .ood import MIN_GREEN, OodGuard, green_fraction

EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--ckpt", type=Path, default=Path("models/efficientnet_b0.pt"))
    ap.add_argument("--calib", type=Path, default=Path("configs/efficientnet_b0_calibration.json"))
    ap.add_argument("--ood", type=Path, default=Path("models/ood_ref.npz"), help="'is it a rice leaf?' reference file")
    ap.add_argument("--out", type=Path, default=Path("results/field_check"))
    a = ap.parse_args()
    model, classes, img = load_checkpoint(a.ckpt)
    cal = json.loads(a.calib.read_text())
    T, thr = float(cal["temperature"]), float(cal["not_sure_threshold"])
    guard = OodGuard(a.ood) if a.ood.exists() else None
    files = sorted(p for p in a.folder.iterdir() if p.suffix.lower() in EXT)
    rows = []
    for f in files:
        im = ImageOps.exif_transpose(Image.open(f)).convert("RGB")
        p = predict_probs_tta(model, im, img, T)
        k = np.argsort(-p)
        verdict = classes[k[0]] if p[k[0]] >= thr else "NOT SURE"
        if green_fraction(im) < MIN_GREEN or (guard and guard.is_foreign(guard.score(model, tta_views(im), img))):
            verdict = "NOT A RICE LEAF"
        rows.append({"file": f.name, "verdict": verdict, "top1": classes[k[0]], "p1": round(float(p[k[0]]), 3),
                     "top2": classes[k[1]], "p2": round(float(p[k[1]]), 3)})
        print(f"{f.name:40s} {verdict:20s} {classes[k[0]]}={p[k[0]]:.2f}  {classes[k[1]]}={p[k[1]]:.2f}")
    a.out.mkdir(parents=True, exist_ok=True)
    with open(a.out / "predictions.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    print(f"\nSaved {a.out / 'predictions.csv'}")


if __name__ == "__main__":
    main()
