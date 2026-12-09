"""Study step 1: frozen ImageNet features for every photo, from three networks (the AI3 networks).

Why frozen features: this computer has 2 CPU cores and no GPU, so fine-tuning three networks several times is not
possible here. A frozen backbone + a simple linear classifier is cheap, needs no tuning of the backbone, and is
the same for every experiment, so differences between experiments come from the DATA SPLIT, not from training luck.
It is a proxy, not a replacement for fine-tuning (the Colab notebook does that).

    python -m ml.study_features --data-root data/merged_v3 --splits results/splits_v3.csv --out results/study

Weights (ImageNet, timm, hosted as GitHub release files) are downloaded to data/pretrained_timm/ if missing.
Writes results/study/feats_<network>.npy (float32, rows in the same order as the splits CSV) and order.csv.
"""
from __future__ import annotations

import argparse
import time
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from PIL import Image

GH = "https://github.com/rwightman/pytorch-image-models/releases/download/"
NETS = {   # name -> (timm model name, weight file url)
    "efficientnet_b0": ("efficientnet_b0", GH + "v0.1-weights/efficientnet_b0_ra-3dd342df.pth"),
    "mobilenet_v2": ("mobilenetv2_100", GH + "v0.1-weights/mobilenetv2_100_ra-b33bc2c4.pth"),
    "resnet50": ("resnet50", GH + "v0.1-rsb-weights/resnet50_a1_0-14fe96d1.pth"),
}
MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32).reshape(1, 3, 1, 1)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32).reshape(1, 3, 1, 1)


def timm_model(net: str, n_classes: int, pretrained: bool = True, wdir: Path = Path("data/pretrained_timm")):
    """A timm network with ImageNet weights from the GitHub release file (torchvision's download site is not reachable
    from every network). n_classes=0 gives the plain feature extractor; n_classes>0 adds a fresh last layer."""
    import timm
    name, url = NETS[net]
    m = timm.create_model(name, pretrained=False, num_classes=n_classes)
    if pretrained:
        wdir.mkdir(parents=True, exist_ok=True)
        f = wdir / url.rsplit("/", 1)[1]
        if not f.exists():
            print("downloading", url, flush=True)
            urllib.request.urlretrieve(url, f)
        sd = torch.load(f, map_location="cpu", weights_only=True)
        own = m.state_dict()
        keep = {k: v for k, v in sd.items() if k in own and own[k].shape == v.shape}
        missing = [k for k in own if k not in keep]
        head = ("classifier", "fc.", "head")           # only the last layer may stay fresh
        assert all(k.startswith(head) for k in missing), f"{net}: backbone weights missing: {missing[:5]}"
        m.load_state_dict(keep, strict=False)
    return m


def get_backbone(net: str, wdir: Path = Path("data/pretrained_timm")):
    return timm_model(net, 0, True, wdir).eval()


def load_uint8(root: Path, paths, size=224):
    arr = np.zeros((len(paths), size, size, 3), dtype=np.uint8)
    for i, p in enumerate(paths):
        with Image.open(root / p) as im:
            arr[i] = np.asarray(im.convert("RGB").resize((size, size), Image.BILINEAR))
        if i % 500 == 0:
            print(f"  loaded {i}/{len(paths)}", flush=True)
    return arr


def load_views(root: Path, paths, size=224):
    """Like the app (ml/infer.py::tta_views): a long photo is looked at as the whole photo squashed + square crops.
    Returns (all views as uint8, index of the photo each view belongs to)."""
    from .infer import tta_views
    views, owner = [], []
    for i, p in enumerate(paths):
        with Image.open(root / p) as im:
            for v in tta_views(im.convert("RGB")):
                views.append(np.asarray(v.resize((size, size), Image.BILINEAR))); owner.append(i)
        if i % 1000 == 0:
            print(f"  loaded {i}/{len(paths)}", flush=True)
    return np.stack(views).astype(np.uint8), np.array(owner)


def mean_by_owner(feats, owner, n):
    out = np.zeros((n, feats.shape[1]), dtype=np.float32)
    np.add.at(out, owner, feats)
    return out / np.bincount(owner, minlength=n)[:, None]


@torch.no_grad()
def embed(model, arr, batch=32):
    out = []
    for i in range(0, len(arr), batch):
        x = arr[i:i + batch].astype(np.float32).transpose(0, 3, 1, 2) / 255.0
        x = torch.from_numpy((x - MEAN) / STD)
        out.append(model(x).numpy().astype(np.float32))
    return np.concatenate(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", type=Path, required=True)
    ap.add_argument("--splits", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("results/study"))
    ap.add_argument("--nets", nargs="*", default=list(NETS))
    ap.add_argument("--views", choices=["squash", "app"], default="app",
                    help="squash = every photo squeezed to a square; app = same views as the app (default)")
    a = ap.parse_args()
    torch.set_num_threads(2)
    a.out.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(a.splits)
    df.to_csv(a.out / "order.csv", index=False)
    t0 = time.time()
    if a.views == "app":
        arr, owner = load_views(a.data_root, df["path"].tolist())
    else:
        arr, owner = load_uint8(a.data_root, df["path"].tolist()), None
    print(f"{len(arr)} views loaded in {time.time()-t0:.0f}s", flush=True)
    suffix = "_app" if a.views == "app" else ""
    for net in a.nets:
        f = a.out / f"feats_{net}{suffix}.npy"
        if f.exists():
            print("skip", net); continue
        t1 = time.time()
        m = get_backbone(net)
        feats = embed(m, arr)
        if owner is not None:
            feats = mean_by_owner(feats, owner, len(df))
        np.save(f, feats)
        print(f"{net}: {feats.shape} in {time.time()-t1:.0f}s", flush=True)


if __name__ == "__main__":
    main()
