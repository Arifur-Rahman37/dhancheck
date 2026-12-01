"""Weight-average two fine-tuned checkpoints that share a training history ("model soup").

    new = (1 - alpha) * A + alpha * B

Pick alpha on VALIDATION only (mean of old-photo and new-photo validation accuracy), then write the full logits files
that ml.calibrate / ml.fit_ood need. No test photo is used to choose alpha.

    python -m ml.make_soup --a models/efficientnet_b0.pt --b results/runs/eb0_7class_v4/best.pt \
        --data-root data/merged_v3 --splits results/splits_v3.csv --alphas 0.3 0.5 0.7 --out results/runs/eb0_7class_v5
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from torch.utils.data import DataLoader


from .train import LeafSet, build_model, make_transforms, predict


def blend(sa: dict, sb: dict, alpha: float) -> dict:
    out = {}
    for k, vb in sb.items():
        va = sa[k]
        out[k] = ((1 - alpha) * va.float() + alpha * vb.float()).to(vb.dtype) if vb.is_floating_point() else vb.clone()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", type=Path, required=True); ap.add_argument("--b", type=Path, required=True)
    ap.add_argument("--data-root", type=Path, required=True); ap.add_argument("--splits", type=Path, required=True)
    ap.add_argument("--alphas", type=float, nargs="+", default=[0.5]); ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=0)
    a = ap.parse_args()
    ca = torch.load(a.a, map_location="cpu", weights_only=False); cb = torch.load(a.b, map_location="cpu", weights_only=False)
    assert ca["classes"] == cb["classes"] and ca["model"] == cb["model"] and ca["img"] == cb["img"]
    classes, img = cb["classes"], cb["img"]; c2i = {c: i for i, c in enumerate(classes)}
    df = pd.read_csv(a.splits); val = df[df["split"] == "val"]; test = df[df["split"] == "test"]
    _, ev = make_transforms(img, True)
    model = build_model(cb["model"], len(classes), pretrained=False)

    def loaders(part, shift=False):
        return DataLoader(LeafSet(a.data_root, part, c2i, ev, shift=shift), batch_size=32, num_workers=a.workers)

    # 1) choose alpha on validation (clean photos only)
    scores = {}
    for al in a.alphas:
        model.load_state_dict(blend(ca["state_dict"], cb["state_dict"], al)); model.eval()
        lg, y = predict(model, loaders(val), "cpu")
        ok = lg.argmax(1) == y; new = (val["origin"] == "new").values
        scores[al] = {"val_old_acc": float(ok[~new].mean()), "val_new_acc": float(ok[new].mean())}
        scores[al]["mean"] = (scores[al]["val_old_acc"] + scores[al]["val_new_acc"]) / 2
        print("alpha", al, scores[al], flush=True)
    best = max(scores, key=lambda k: scores[k]["mean"])
    print("chosen alpha (validation only):", best)

    # 2) write checkpoint + logits for the chosen alpha
    a.out.mkdir(parents=True, exist_ok=True)
    sd = blend(ca["state_dict"], cb["state_dict"], best)
    torch.save({"model": cb["model"], "classes": classes, "state_dict": sd, "img": img}, a.out / "best.pt")
    model.load_state_dict(sd); model.eval()
    for name, part, sh in (("val", val, False), ("test", test, False), ("val_shift", val, True), ("test_shift", test, True)):
        lg, y = predict(model, loaders(part, sh), "cpu")
        np.save(a.out / f"logits_{name}.npy", lg); np.save(a.out / f"labels_{name}.npy", y)
    (a.out / "classes.json").write_text(json.dumps(classes))
    (a.out / "soup.json").write_text(json.dumps({"a": str(a.a), "b": str(a.b), "alpha": best, "validation_scores": scores}, indent=2))


if __name__ == "__main__":
    main()
