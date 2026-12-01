"""Grad-CAM overlays for a trained checkpoint.

    python -m ml.gradcam --ckpt results/runs/efficientnet_b0/best.pt --splits results/splits.csv \
        --data-root data/riceleafbd/RiceLeafBD --out results/gradcam
"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.cm as cm
import numpy as np
import pandas as pd
import torch
import torch.nn.functional as F
from PIL import Image, ImageDraw

from .infer import eval_transform, load_checkpoint


def target_layer(model):
    if hasattr(model, "features"):          # mobilenet_v2, efficientnet_b0
        return model.features[-1]
    return model.layer4[-1]                 # resnet50


def gradcam(model, x, layer, class_idx=None):
    acts, grads = {}, {}
    h1 = layer.register_forward_hook(lambda m, i, o: acts.__setitem__("a", o))
    h2 = layer.register_full_backward_hook(lambda m, gi, go: grads.__setitem__("g", go[0]))
    model.zero_grad()
    out = model(x)
    k = int(out.argmax(1)) if class_idx is None else class_idx
    out[0, k].backward()
    h1.remove(); h2.remove()
    w = grads["g"].mean(dim=(2, 3), keepdim=True)
    cam = F.relu((w * acts["a"]).sum(1, keepdim=True))
    cam = F.interpolate(cam, size=x.shape[-2:], mode="bilinear", align_corners=False)[0, 0]
    cam = (cam - cam.min()) / (cam.max() - cam.min() + 1e-8)
    return cam.detach().numpy(), k, torch.softmax(out, 1)[0].detach().numpy()


def overlay(pil, cam, alpha=0.45):
    base = np.asarray(pil.convert("RGB").resize(cam.shape[::-1]), dtype=np.float32) / 255
    heat = cm.jet(cam)[..., :3]
    return Image.fromarray((((1 - alpha) * base + alpha * heat) * 255).astype(np.uint8))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", type=Path, required=True)
    ap.add_argument("--splits", type=Path, required=True)
    ap.add_argument("--data-root", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("results/gradcam"))
    ap.add_argument("--per-class", type=int, default=3)
    ap.add_argument("--max-errors", type=int, default=10)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    model, classes, img = load_checkpoint(a.ckpt)
    layer, tf = target_layer(model), eval_transform(img)
    test = pd.read_csv(a.splits).query("split == 'test'").reset_index(drop=True)
    rng = np.random.default_rng(0)
    rows = []
    for i, r in test.iterrows():
        pil = Image.open(a.data_root / r["path"]).convert("RGB")
        cam, k, p = gradcam(model, tf(pil).unsqueeze(0), layer)
        rows.append((i, pil, cam, classes[k], float(p[k])))
    test["pred"] = [r[3] for r in rows]
    test["conf"] = [r[4] for r in rows]
    ok = test[test["pred"] == test["class"]]
    pick = []
    for c in classes:
        idx = ok[ok["class"] == c].index.to_numpy()
        pick += list(rng.choice(idx, size=min(a.per_class, len(idx)), replace=False))
    wrong = list(test[test["pred"] != test["class"]].index[: a.max_errors])
    test.to_csv(a.out / "test_predictions.csv", index=False)

    def sheet(ids, name, cols=4):
        W = 224
        rws = (len(ids) + cols - 1) // cols
        S = Image.new("RGB", (cols * 2 * W, rws * (W + 30)), "white")
        d = ImageDraw.Draw(S)
        for n, i in enumerate(ids):
            _, pil, cam, pred, conf = rows[i]
            x, y = (n % cols) * 2 * W, (n // cols) * (W + 30)
            S.paste(pil.resize((W, W)), (x, y)); S.paste(overlay(pil, cam).resize((W, W)), (x + W, y))
            d.text((x + 3, y + W + 3), f"true: {test.at[i, 'class']}", fill="black")
            d.text((x + 3, y + W + 15), f"pred: {pred} ({conf:.2f})", fill="red" if pred != test.at[i, "class"] else "green")
        S.save(a.out / name)
        print("saved", a.out / name, len(ids), "images")
    sheet(pick, "gradcam_correct.png")
    if wrong:
        sheet(wrong, "gradcam_errors.png")


if __name__ == "__main__":
    main()
