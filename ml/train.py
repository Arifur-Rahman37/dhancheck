"""Train one rice-leaf classifier (transfer learning). Works on CPU or GPU.

Example (Colab):
  python -m ml.train --data-root data/riceleafbd --splits results/splits.csv \
      --model mobilenet_v2 --epochs 15 --out results/runs/mobilenet_v2

The test split is used ONCE at the end, with the checkpoint that had the best
validation macro-F1. Logits are saved so calibration can be done later.
"""
from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from PIL import Image
from torch import nn
from torch.utils.data import DataLoader, Dataset
from torchvision import models, transforms as T

from .metrics import classification_report_dict, expected_calibration_error, softmax

MEAN, STD = (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)
TIMM_MODELS = ("timm_mobilenet_v2", "timm_efficientnet_b0", "timm_resnet50")   # same networks, ImageNet weights from timm release files
MODELS = ("mobilenet_v2", "efficientnet_b0", "resnet50") + TIMM_MODELS


def build_model(name: str, n_classes: int, pretrained: bool) -> nn.Module:
    if name == "mobilenet_v2":
        m = models.mobilenet_v2(weights="IMAGENET1K_V1" if pretrained else None)
        m.classifier[-1] = nn.Linear(m.classifier[-1].in_features, n_classes)
    elif name == "efficientnet_b0":
        m = models.efficientnet_b0(weights="IMAGENET1K_V1" if pretrained else None)
        m.classifier[-1] = nn.Linear(m.classifier[-1].in_features, n_classes)
    elif name == "resnet50":
        m = models.resnet50(weights="IMAGENET1K_V2" if pretrained else None)
        m.fc = nn.Linear(m.fc.in_features, n_classes)
    elif name in TIMM_MODELS:
        from .study_features import timm_model
        m = timm_model(name[len("timm_"):], n_classes, pretrained)
    else:
        raise ValueError(f"model must be one of {MODELS}")
    return m


def is_field_path(path) -> bool:
    """Photos taken in a real field: the GitHub field set (gh__) and external photos tagged '-field__' by merge_external."""
    p = str(path)
    return "gh__" in p or "-field__" in p


class RandomSquareCropIfLong:
    """Tall/wide photos: with probability p keep only a random square (side = short side).
    The app looks at square crops of long photos (ml/infer.py::tta_views), so training should see them too."""

    def __init__(self, p: float = 0.6, min_ratio: float = 1.3):
        self.p, self.min_ratio = p, min_ratio

    def __call__(self, img):
        import random
        w, h = img.size
        s, big = min(w, h), max(w, h)
        if big / s < self.min_ratio or random.random() > self.p:
            return img
        off = random.randint(0, big - s)
        im = img.crop((off, 0, off + s, s) if w >= h else (0, off, s, off + s))
        im.is_field = getattr(img, "is_field", False)
        return im


def make_transforms(img: int, robust: bool = False, bg_p: float = 0.7, min_scale: float = 0.25, square_p: float = 0.6):
    """robust=True adds what the plain version lacks: a new random background, close-up crops,
    blur and random erasing, so the network cannot rely on the white paper or the lesion size."""
    if robust:
        from .bgswap import RandomBackgroundSwap  # needs opencv + scipy (training only, not the API)
        train = T.Compose([
            RandomBackgroundSwap(p=bg_p),
            RandomSquareCropIfLong(p=square_p),
            T.RandomResizedCrop(img, scale=(min_scale, 1.0), ratio=(0.6, 1.6)),
            T.RandomHorizontalFlip(), T.RandomVerticalFlip(),
            T.RandomRotation(30),
            T.RandomApply([T.GaussianBlur(5, (0.1, 2.0))], p=0.3),
            T.ColorJitter(0.35, 0.35, 0.3, 0.02),
            T.RandomGrayscale(0.03),
            T.ToTensor(), T.Normalize(MEAN, STD),
            T.RandomErasing(p=0.2, scale=(0.02, 0.1)),
        ])
    else:
        train = T.Compose([
            T.RandomResizedCrop(img, scale=(0.7, 1.0)),
            T.RandomHorizontalFlip(), T.RandomVerticalFlip(),
            T.RandomRotation(20),
            T.ColorJitter(0.25, 0.25, 0.2, 0.03),
            T.ToTensor(), T.Normalize(MEAN, STD),
        ])
    ev = T.Compose([T.Resize((img, img)), T.ToTensor(), T.Normalize(MEAN, STD)])
    return train, ev


class LeafSet(Dataset):
    def __init__(self, root: Path, df: pd.DataFrame, class_to_idx: dict, tf, shift: bool = False):
        self.root, self.paths = root, df["path"].tolist()
        self.y = [class_to_idx[c] for c in df["class"]]
        self.tf = tf
        self.shift = shift  # True -> fixed 'real-world style' copy (stress-test set), same every time

    def __len__(self):
        return len(self.paths)

    def __getitem__(self, i):
        with Image.open(self.root / self.paths[i]) as im:
            im = im.convert("RGB")
        im.is_field = is_field_path(self.paths[i])   # real field photo: the background-swap augmentation leaves it alone
        if self.shift:
            from .bgswap import field_shift
            im = field_shift(im, np.random.default_rng(10_000 + i))
        return self.tf(im), self.y[i]


@torch.no_grad()
def predict(model, loader, device):
    model.eval()
    logits, ys = [], []
    for x, y in loader:
        logits.append(model(x.to(device)).float().cpu().numpy())
        ys.append(y.numpy())
    return np.concatenate(logits), np.concatenate(ys)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", type=Path, required=True)
    ap.add_argument("--splits", type=Path, default=Path("results/splits.csv"))
    ap.add_argument("--model", choices=MODELS, default="mobilenet_v2")
    ap.add_argument("--epochs", type=int, default=15)
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--img", type=int, default=224)
    ap.add_argument("--patience", type=int, default=5)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--robust", action="store_true", help="background swap + close-up crops + blur (recommended)")
    ap.add_argument("--bg-p", type=float, default=0.7, help="chance of swapping the background (robust mode)")
    ap.add_argument("--min-scale", type=float, default=0.25, help="smallest crop area (robust mode)")
    ap.add_argument("--min-per-class", type=int, default=0,
                    help="repeat training photos of (class, photo-style) groups that have fewer than this many (e.g. 200)")
    ap.add_argument("--init", type=Path, default=None, help="start from this checkpoint (fine-tune) instead of ImageNet")
    ap.add_argument("--no-pretrained", action="store_true", help="random init (only for quick tests)")
    ap.add_argument("--limit", type=int, default=0, help="use only N images per split (smoke test)")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()

    random.seed(a.seed); np.random.seed(a.seed); torch.manual_seed(a.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    a.out.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(a.splits)
    classes = sorted(df["class"].unique())
    c2i = {c: i for i, c in enumerate(classes)}
    parts = {s: df[df["split"] == s] for s in ("train", "val", "test")}
    if a.limit:
        parts = {s: p.groupby("class", group_keys=False).head(max(1, a.limit // len(classes)))
                 for s, p in parts.items()}
    if a.min_per_class:  # tiny groups: repeat their training rows (each repeat gets different random augmentation)
        # group = class + photo style, so "blast photographed in a field" is not drowned by "blast on white paper"
        tr = parts["train"].copy()
        tr["_g"] = tr["class"] + "|" + tr["path"].map(is_field_path).map({True: "field", False: "paper"})
        cnt = tr["_g"].value_counts()
        reps = [tr] + [tr[tr["_g"] == g] for g, n in cnt.items() if n < a.min_per_class
                       for _ in range(int(np.ceil(a.min_per_class / n)) - 1)]
        parts["train"] = pd.concat(reps, ignore_index=True)
        print("train rows per group after oversampling:", parts["train"]["_g"].value_counts().to_dict())
    tr_tf, ev_tf = make_transforms(a.img, a.robust, a.bg_p, a.min_scale)
    dl = {
        "train": DataLoader(LeafSet(a.data_root, parts["train"], c2i, tr_tf), batch_size=a.batch,
                            shuffle=True, num_workers=a.workers, drop_last=len(parts["train"]) > a.batch),
        "val": DataLoader(LeafSet(a.data_root, parts["val"], c2i, ev_tf), batch_size=a.batch, num_workers=a.workers),
        "test": DataLoader(LeafSet(a.data_root, parts["test"], c2i, ev_tf), batch_size=a.batch, num_workers=a.workers),
        # fixed 'real-world style' copies (new background + close-up). Same images, same labels.
        "val_shift": DataLoader(LeafSet(a.data_root, parts["val"], c2i, ev_tf, shift=True), batch_size=a.batch, num_workers=a.workers),
        "test_shift": DataLoader(LeafSet(a.data_root, parts["test"], c2i, ev_tf, shift=True), batch_size=a.batch, num_workers=a.workers),
    }

    counts = parts["train"]["class"].value_counts().reindex(classes).fillna(1).values.astype(float)
    weights = torch.tensor(counts.sum() / (len(classes) * counts), dtype=torch.float32, device=device)
    model = build_model(a.model, len(classes), pretrained=not a.no_pretrained and a.init is None)
    if a.init is not None:
        init = torch.load(a.init, map_location="cpu", weights_only=False)
        assert init["model"] == a.model, "--init checkpoint is a different architecture"
        if init["classes"] == classes:
            model.load_state_dict(init["state_dict"])
        else:  # class list changed (e.g. 5 -> 7 diseases): keep the learned backbone, start a fresh last layer
            own = model.state_dict()
            keep = {k: v for k, v in init["state_dict"].items() if k in own and own[k].shape == v.shape}
            model.load_state_dict(keep, strict=False)
            print(f"--init: classes differ {init['classes']} -> {classes}; loaded {len(keep)}/{len(own)} tensors, new last layer")
    model = model.to(device)
    crit = nn.CrossEntropyLoss(weight=weights)
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=a.epochs)

    best, bad, hist = -1.0, 0, []
    ckpt = a.out / "best.pt"
    for ep in range(1, a.epochs + 1):
        model.train(); t0 = time.time(); tot = 0.0; n = 0
        for x, y in dl["train"]:
            x, y = x.to(device), y.to(device)
            opt.zero_grad(); loss = crit(model(x), y); loss.backward(); opt.step()
            tot += loss.item() * len(y); n += len(y)
        sched.step()
        lv, yv = predict(model, dl["val"], device)
        rep = classification_report_dict(yv, lv.argmax(1), classes)
        row = {"epoch": ep, "train_loss": tot / max(n, 1), "val_acc": rep["accuracy"],
               "val_macro_f1": rep["macro_f1"]}
        score = rep["macro_f1"]
        if a.robust:  # pick the epoch that is good on clean AND on real-world-style copies (val only)
            ls, ys = predict(model, dl["val_shift"], device)
            rs = classification_report_dict(ys, ls.argmax(1), classes)
            row.update({"val_shift_acc": rs["accuracy"], "val_shift_macro_f1": rs["macro_f1"]})
            score = 0.5 * (rep["macro_f1"] + rs["macro_f1"])
        row.update({"select_score": score, "seconds": round(time.time() - t0, 1)})
        hist.append(row)
        print(hist[-1], flush=True)
        if score > best:
            best, bad = score, 0
            torch.save({"model": a.model, "classes": classes, "state_dict": model.state_dict(), "img": a.img}, ckpt)
        else:
            bad += 1
            if bad >= a.patience:
                print("early stopping"); break
    pd.DataFrame(hist).to_csv(a.out / "history.csv", index=False)

    model.load_state_dict(torch.load(ckpt, map_location=device)["state_dict"])
    result = {"model": a.model, "classes": classes, "pretrained": not a.no_pretrained, "init": str(a.init) if a.init else None,
              "n_train": len(parts["train"]), "n_val": len(parts["val"]), "n_test": len(parts["test"]),
              "best_select_score": best, "best_val_macro_f1": best, "robust": bool(a.robust), "smoke_test": bool(a.limit)}
    for name in ("val", "test", "val_shift", "test_shift"):
        lg, y = predict(model, dl[name], device)
        np.save(a.out / f"logits_{name}.npy", lg); np.save(a.out / f"labels_{name}.npy", y)
        rep = classification_report_dict(y, lg.argmax(1), classes)
        rep["ece_uncalibrated"] = expected_calibration_error(softmax(lg), y)
        result[name] = rep
    (a.out / "classes.json").write_text(json.dumps(classes))
    (a.out / "metrics.json").write_text(json.dumps(result, indent=2))
    print(f"\n{a.model}: test accuracy {result['test']['accuracy']:.4f}, "
          f"macro-F1 {result['test']['macro_f1']:.4f}, ECE {result['test']['ece_uncalibrated']:.4f}")


if __name__ == "__main__":
    main()
