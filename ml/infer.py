"""Load a trained checkpoint and predict one image (shared by Grad-CAM, tests, and the API later)."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from torchvision import transforms as T

from .metrics import softmax
from .train import MEAN, STD, build_model


def load_checkpoint(path: Path, device="cpu"):
    ck = torch.load(path, map_location=device, weights_only=False)
    m = build_model(ck["model"], len(ck["classes"]), pretrained=False)
    m.load_state_dict(ck["state_dict"])
    return m.to(device).eval(), ck["classes"], ck["img"]


def eval_transform(img: int):
    return T.Compose([T.Resize((img, img)), T.ToTensor(), T.Normalize(MEAN, STD)])


@torch.no_grad()
def predict_probs(model, pil_images, img, temperature=1.0, device="cpu", batch=32):
    tf = eval_transform(img)
    out = []
    for i in range(0, len(pil_images), batch):
        x = torch.stack([tf(p.convert("RGB")) for p in pil_images[i:i + batch]]).to(device)
        out.append(softmax(model(x).cpu().numpy() / temperature))
    return np.concatenate(out)


def decide(probs: np.ndarray, classes: list[str], threshold: float) -> dict:
    """The 'not sure' rule: answer only if the top calibrated probability >= threshold."""
    k = int(probs.argmax())
    conf = float(probs[k])
    return {"label": classes[k] if conf >= threshold else "not_sure", "top_class": classes[k], "confidence": conf}


def tta_views(im: Image.Image) -> list[Image.Image]:
    """Extra views for non-square photos (most phone / web photos are). Training photos were all square,
    so squashing a tall photo into a square distorts the lesions. We also look at square crops and average.
    Square photos return just the photo itself, so the dataset results do not change."""
    w, h = im.size
    s, big = min(w, h), max(w, h)
    views = [im]
    if big / s < 1.15:
        return views
    def crop(x0, y0):
        return im.crop((x0, y0, x0 + s, y0 + s))
    if w >= h:
        offs = [((w - s) // 2, 0)] + ([(0, 0), (w - s, 0)] if big / s >= 1.6 else [])
    else:
        offs = [(0, (h - s) // 2)] + ([(0, 0), (0, h - s)] if big / s >= 1.6 else [])
    views += [crop(x, y) for x, y in offs]
    return views


def predict_probs_tta(model, pil_image, img, temperature=1.0, device="cpu") -> np.ndarray:
    """Average calibrated probabilities over the views of tta_views()."""
    views = tta_views(pil_image.convert("RGB"))
    return predict_probs(model, views, img, temperature, device).mean(0)
