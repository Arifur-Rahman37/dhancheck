"""Export the app model to ONNX for the in-browser (offline) check.

    python -m ml.export_onnx                      # models/efficientnet_b0.pt -> models/efficientnet_b0.onnx

Two outputs, both for ONE 224x224 view (batch 1, NCHW float32, already resized and normalised the way
ml.infer.eval_transform does it):
  logits    (1, n_classes)
  features  (1, 1280)   the input of the last Linear layer (the "is this a rice leaf?" guard needs it; L2-normalise afterwards)

The temperature, the "not sure" threshold and the guard reference stay on the server (configs/*.json, models/ood_ref.npz);
backend/app/offline.py hands them to the phone, so the phone and the server cannot drift apart.
Then the file is checked against PyTorch on the demo photos (and two noise inputs): probabilities must agree to 1e-3 and
features to 0.5% or the export stops.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import torch
from torch import nn

from .infer import load_checkpoint


class WithFeatures(nn.Module):
    """efficientnet_b0 as (logits, penultimate features). Dropout is the identity in eval mode."""

    def __init__(self, m: nn.Module):
        super().__init__()
        self.m = m

    def forward(self, x):
        f = torch.flatten(self.m.avgpool(self.m.features(x)), 1)
        return self.m.classifier(f), f


def export(ckpt: Path, out: Path, opset: int = 17) -> dict:
    model, classes, img = load_checkpoint(ckpt)
    if model.__class__.__name__ != "EfficientNet":
        raise SystemExit(f"only the torchvision efficientnet_b0 is wired for the phone, got {model.__class__.__name__}")
    wrapped = WithFeatures(model).eval()
    x = torch.randn(1, 3, img, img)
    torch.onnx.export(wrapped, (x,), str(out), input_names=["input"], output_names=["logits", "features"], opset_version=opset,
                      dynamo=False, do_constant_folding=True)
    import onnxruntime as ort
    from PIL import Image

    from .infer import eval_transform
    sess = ort.InferenceSession(str(out), providers=["CPUExecutionProvider"])
    tf = eval_transform(img)
    photos = sorted(Path("docs/demo_photos").glob("*.jpg"))[:8]
    inputs = [tf(Image.open(p).convert("RGB")).unsqueeze(0) for p in photos]
    rng = np.random.default_rng(0)
    inputs += [torch.from_numpy(rng.standard_normal((1, 3, img, img)).astype(np.float32)) for _ in range(2)]   # noise: a stress test
    worst_p = worst_f = 0.0
    for v in inputs:
        with torch.no_grad():
            lg, ft = wrapped(v)
        olg, oft = sess.run(None, {"input": v.numpy()})
        sm = lambda z: np.exp(z - z.max()) / np.exp(z - z.max()).sum()
        worst_p = max(worst_p, float(np.abs(sm(olg[0]) - sm(lg.numpy()[0])).max()))
        worst_f = max(worst_f, float(np.abs(oft - ft.numpy()).max() / (np.abs(ft.numpy()).max() + 1e-6)))
    if worst_p > 1e-3 or worst_f > 5e-3:
        out.unlink(missing_ok=True)
        raise SystemExit(f"ONNX differs from PyTorch: probabilities by {worst_p:.1e} (limit 1e-3), features by {worst_f:.1e} relative (limit 5e-3): not saved")
    worst = max(worst_p, worst_f)
    sha = hashlib.sha256(out.read_bytes()).hexdigest()
    meta = {"onnx_sha256": sha, "ckpt_sha256": hashlib.sha256(Path(ckpt).read_bytes()).hexdigest(), "classes": classes, "img": img,
            "opset": opset, "worst_diff_vs_torch": worst}
    Path(str(out) + ".json").write_text(json.dumps(meta, indent=1))        # backend/app/offline.py refuses an .onnx whose checkpoint changed
    return {"path": str(out), "bytes": out.stat().st_size, "sha256": sha, "max_abs_diff_vs_torch": worst, "classes": classes, "img": img}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ckpt", type=Path, default=Path("models/efficientnet_b0.pt"))
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args()
    out = a.out or a.ckpt.with_suffix(".onnx")
    r = export(a.ckpt, out)
    print(f"wrote {r['path']}  {r['bytes'] / 1e6:.1f} MB  sha256 {r['sha256'][:16]}…  worst |onnx - torch| = {r['max_abs_diff_vs_torch']:.1e} (probabilities / relative features)")


if __name__ == "__main__":
    main()
