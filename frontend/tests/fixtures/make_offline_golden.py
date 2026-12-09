"""Writes offline_golden.json: what the SERVER's Python code answers for a few synthetic images and numbers.
frontend/tests/offline_engine.test.js checks the phone's JavaScript against these. Regenerate (from the project root) with
    PYTHONPATH=. python3 frontend/tests/fixtures/make_offline_golden.py
Images are made by a formula (no files), the same formula is in the test, so nothing big is stored."""
import json
from pathlib import Path

import numpy as np
from PIL import Image

from ml.imgtools import analyse_image_pil
from ml.infer import tta_views
from ml.ood import green_fraction, knn_distance


def make(kind, w, h):
    a = np.zeros((h, w, 3), np.uint8)
    for y in range(h):
        for x in range(w):
            if kind == "texture":
                a[y, x] = [(x * 7 + y * 13 + c * 61 + ((x * y) % 29) * 3) % 256 for c in range(3)]
            elif kind == "green":
                a[y, x] = [(x * 3 + y) % 90 + 20, (x * 5 + y * 2) % 100 + 110, (y * 3) % 60 + 20]
            elif kind == "half":      # left half leaf green, right half grey
                a[y, x] = [40, 140, 50] if x < w // 2 else [128, 128, 128]
            elif kind == "flat":
                a[y, x] = [128, 128, 128]
    return a


out = {"analyse": [], "green": [], "resize": [], "tta": [], "half": {}, "knn": {}}
for kind, w, h in [("texture", 100, 70), ("texture", 300, 200), ("texture", 513, 389), ("flat", 120, 90), ("green", 120, 90)]:
    r = analyse_image_pil(Image.fromarray(make(kind, w, h)))
    out["analyse"].append({"kind": kind, "w": w, "h": h, "blur": float(r["blur_score"]), "brightness": float(r["brightness"])})
for kind, w, h in [("green", 120, 90), ("green", 400, 300), ("texture", 100, 70), ("half", 200, 100), ("flat", 64, 64)]:
    out["green"].append({"kind": kind, "w": w, "h": h, "value": green_fraction(Image.fromarray(make(kind, w, h)))})
for kind, w, h, dw, dh in [("texture", 100, 70, 16, 16), ("texture", 300, 200, 24, 24), ("green", 640, 480, 20, 20)]:
    r = np.asarray(Image.fromarray(make(kind, w, h)).resize((dw, dh), Image.BILINEAR))
    out["resize"].append({"kind": kind, "w": w, "h": h, "dw": dw, "dh": dh, "pixels": r.reshape(-1).tolist()})
for w, h in [(200, 200), (230, 200), (300, 200), (400, 200), (200, 300), (200, 400), (150, 150), (321, 180)]:
    vs = tta_views(Image.fromarray(make("texture", w, h)))
    out["tta"].append({"w": w, "h": h, "views": [{"w": v.size[0], "h": v.size[1], "mean": float(np.asarray(v, dtype=np.float64).mean())} for v in vs]})

vals = [0.0, 1.0, -2.0, 0.5, 65504.0, 6.103515625e-05, 5.960464477539063e-08, 0.333251953125, -0.0, 1234.5, -0.0009765625]
h16 = np.array(vals, np.float16)
out["half"] = {"bits": h16.view(np.uint16).tolist(), "floats": h16.astype(np.float32).tolist()}

rows, dim = 30, 16
ref = np.array([[np.sin(0.37 * (r + 1) * (d + 1)) + 0.1 * np.cos(r - d) for d in range(dim)] for r in range(rows)], np.float32)
ref /= np.linalg.norm(ref, axis=1, keepdims=True)
ref16 = ref.astype(np.float16)
feats = np.array([[np.sin(0.37 * (r + 2) * (d + 1)) + 0.2 for d in range(dim)] for r in range(3)], np.float32) * 3.0   # not normalised: the phone normalises
fn = feats / (np.linalg.norm(feats, axis=1, keepdims=True) + 1e-9)
out["knn"] = {"rows": rows, "dim": dim, "ref_bits": ref16.view(np.uint16).reshape(-1).tolist(),
              "k5": [float(knn_distance(f[None], ref16.astype(np.float32), 5)[0]) for f in fn],
              "k3": [float(knn_distance(f[None], ref16.astype(np.float32), 3)[0]) for f in fn]}
out["softmax"] = {"logits": [2.1, -0.3, 0.8, 1.9, -1.2, 0.0, 0.4], "T": 1.0731}
z = np.array(out["softmax"]["logits"]) / out["softmax"]["T"]
e = np.exp(z - z.max())
out["softmax"]["probs"] = (e / e.sum()).tolist()
Path(__file__).with_name("offline_golden.json").write_text(json.dumps(out))
print("wrote", Path(__file__).with_name("offline_golden.json"), Path(__file__).with_name("offline_golden.json").stat().st_size, "bytes")
