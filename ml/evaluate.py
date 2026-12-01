"""Evaluate a checkpoint on the clean test split AND on the fixed real-world-style copy of it.

    python -m ml.evaluate --ckpt models/efficientnet_b0.pt --data-root data/riceleafbd/RiceLeafBD \
        --splits results/splits.csv --calib configs/efficientnet_b0_calibration.json --out results/eval_new.json

"shift" = same test photos, but the white paper is replaced by a field-like background and the photo is
zoomed in (see ml/bgswap.py::field_shift). It is a SYNTHETIC stress test, not real field photos.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from torch.utils.data import DataLoader

from .infer import load_checkpoint
from .metrics import classification_report_dict, softmax
from .train import LeafSet, make_transforms


@torch.no_grad()
def logits_for(model, loader):
    out, ys = [], []
    for x, y in loader:
        out.append(model(x).float().numpy()); ys.append(y.numpy())
    return np.concatenate(out), np.concatenate(ys)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", type=Path, required=True)
    ap.add_argument("--data-root", type=Path, required=True)
    ap.add_argument("--splits", type=Path, default=Path("results/splits.csv"))
    ap.add_argument("--calib", type=Path, required=True)
    ap.add_argument("--split", default="test", choices=["val", "test"])
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()

    model, classes, img = load_checkpoint(a.ckpt)
    cal = json.loads(a.calib.read_text())
    T, thr = float(cal["temperature"]), float(cal["not_sure_threshold"])
    df = pd.read_csv(a.splits); df = df[df["split"] == a.split]
    c2i = {c: i for i, c in enumerate(classes)}
    _, ev = make_transforms(img)
    res = {"ckpt": str(a.ckpt), "split": a.split, "n": len(df), "temperature": T, "threshold": thr}
    for name, shift in (("clean", False), ("shift", True)):
        dl = DataLoader(LeafSet(a.data_root, df, c2i, ev, shift=shift), batch_size=32, num_workers=0)
        lg, y = logits_for(model, dl)
        p = softmax(lg / T)
        rep = classification_report_dict(y, p.argmax(1), classes)
        keep = p.max(1) >= thr
        rep["coverage_at_threshold"] = float(keep.mean())
        rep["accuracy_on_answered"] = float((p.argmax(1)[keep] == y[keep]).mean()) if keep.any() else None
        rep["wrong_and_answered"] = int(((p.argmax(1) != y) & keep).sum())
        tag = {"rlbd": "riceleafbd", "gh": "github"}
        src = np.array([tag.get(str(x).split("/")[-1].split("__")[0], str(x).split("/")[-1].split("__")[0]) for x in df["path"]])
        pred = p.argmax(1)
        rep["by_source"] = {k: {"n": int((src == k).sum()), "accuracy": float((pred[src == k] == y[src == k]).mean())}
                            for k in sorted(set(src))}
        res[name] = rep
        print(f"{name:6s} accuracy {rep['accuracy']:.3f}  macro-F1 {rep['macro_f1']:.3f}  "
              f"answers {rep['coverage_at_threshold']*100:.0f}%  accuracy when it answers {rep['accuracy_on_answered']:.3f}"
              f"   by source: {rep['by_source']}")
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
