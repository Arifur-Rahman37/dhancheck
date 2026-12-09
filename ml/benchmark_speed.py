"""AI10: how long does one check take, on THIS machine?  (Run it on the demo laptop to get the laptop's numbers.)

  python -m ml.benchmark_speed --out results/speed.json

Measures (median and 95th percentile over repeated runs):
  * the app path for one photo: quality check + rice-leaf guard + 5-view prediction (+ Grad-CAM heat-map)
  * one 224x224 forward pass for each of the three networks of the comparison (batch 1) and parameter count
The numbers belong to the machine printed in the file; they are not universal.
"""
from __future__ import annotations

import argparse
import json
import platform
import statistics
import time
from pathlib import Path

import numpy as np
import torch
from PIL import Image

from .train import build_model


def _pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))]


def _stats(xs):
    return {"median_s": round(statistics.median(xs), 3), "p95_s": round(_pct(xs, 0.95), 3),
            "min_s": round(min(xs), 3), "n": len(xs)}


def _cpu_name():
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.lower().startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or "unknown"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", type=Path, default=Path("models/efficientnet_b0.pt"))
    ap.add_argument("--calib", type=Path, default=Path("configs/efficientnet_b0_calibration.json"))
    ap.add_argument("--ood", type=Path, default=Path("models/ood_ref.npz"))
    ap.add_argument("--photos", type=Path, default=Path("docs/demo_photos"))
    ap.add_argument("--repeat", type=int, default=3, help="passes over the photos")
    ap.add_argument("--out", type=Path, default=Path("results/speed.json"))
    a = ap.parse_args()

    from backend.app.predictor import Predictor
    pred = Predictor(a.ckpt, a.calib, a.ood)
    files = sorted(p for p in a.photos.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png"})
    ims = []
    for f in files:
        with Image.open(f) as im:
            im.load()
            ims.append(im.convert("RGB"))
    sizes = sorted({f"{im.size[0]}x{im.size[1]}" for im in ims})

    def check(im, heatmap=False):
        pred.quality(im)
        ok, _ = pred.looks_like_rice_leaf(im)
        probs = pred.predict(im)
        pred.decide(probs)
        if heatmap:
            pred.heatmap_png_b64(im)

    for im in ims[:2]:                      # warm-up (first call loads kernels)
        check(im, True)
    plain, withmap = [], []
    for _ in range(a.repeat):
        for im in ims:
            t = time.perf_counter(); check(im); plain.append(time.perf_counter() - t)
            t = time.perf_counter(); check(im, True); withmap.append(time.perf_counter() - t)

    nets = {}
    x = torch.randn(1, 3, 224, 224)
    for name in ("mobilenet_v2", "efficientnet_b0", "resnet50"):
        m = build_model(name, 7, pretrained=False).eval()
        with torch.no_grad():
            for _ in range(3):
                m(x)
            ts = []
            for _ in range(15):
                t = time.perf_counter(); m(x); ts.append(time.perf_counter() - t)
        params = sum(p.numel() for p in m.parameters())
        nets[name] = {**_stats(ts), "params_million": round(params / 1e6, 2), "fp32_size_mb": round(params * 4 / 1e6, 1)}

    out = {
        "machine": {"cpu": _cpu_name(), "threads": torch.get_num_threads(), "torch": torch.__version__,
                    "python": platform.python_version(), "gpu": torch.cuda.is_available()},
        "app_path_one_photo": {"photos": len(ims), "photo_sizes": sizes, "without_heatmap": _stats(plain),
                               "with_heatmap": _stats(withmap)},
        "single_forward_224_batch1": nets,
        "note": "app path = quality check + leaf guard + 5-view TTA prediction (+ Grad-CAM). Excludes network upload and "
                "browser time. Numbers belong to the machine above.",
    }
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
