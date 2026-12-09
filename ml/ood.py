"""'Is this a rice-leaf photo at all?' guard (out-of-distribution check).

WHY: a classifier trained on 7 rice-leaf classes must answer with one of the 7 even for a coffee cup or a book.
Confidence does not fix that (a coffee cup got 96% 'Blast' in our test). So we also ask: do the model's internal
features of this photo look like the features of the photos it was trained on?

HOW (k-nearest-neighbour distance, Sun et al. 2022): keep L2-normalised penultimate-layer features of training
photos. For a new photo, distance = mean cosine distance to its k nearest training features. Far away -> not a
rice-leaf photo. The threshold is chosen on VALIDATION photos (clean + 'real-world style' copies), never on test.

LIMIT: it is a guard, not a proof. It can wrongly reject an unusual real rice photo, and can accept a non-rice photo
that looks leaf-like (e.g. another grass). We report both rates on a small check set in the README.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import torch
from torch import nn
from torchvision import transforms as T

from .train import MEAN, STD

K = 5
MIN_GREEN = 0.012   # a rice-leaf photo has at least ~1.2% leaf-coloured pixels (dataset minimum 1.9%, thin leaf on paper)


def green_fraction(im) -> float:
    """Share of pixels with a leaf colour (yellow-green .. green .. blue-green, not grey). Cheap first check."""
    im = im.convert("RGB").copy()
    im.thumbnail((160, 160))
    hsv = np.asarray(im.convert("HSV")).astype(np.float32)
    h, s, v = hsv[..., 0] * 360 / 255, hsv[..., 1] / 255, hsv[..., 2] / 255
    return float(((h >= 45) & (h <= 170) & (s >= 0.18) & (v >= 0.12)).mean())


def _last_linear(model: nn.Module) -> nn.Linear:
    last = None
    for m in model.modules():
        if isinstance(m, nn.Linear):
            last = m
    if last is None:
        raise ValueError("model has no Linear layer")
    return last


@torch.no_grad()
def features(model: nn.Module, pil_images, img: int, device="cpu", batch=32) -> np.ndarray:
    """Penultimate-layer features (input of the last Linear layer), L2-normalised."""
    tf = T.Compose([T.Resize((img, img)), T.ToTensor(), T.Normalize(MEAN, STD)])
    store = []
    h = _last_linear(model).register_forward_pre_hook(lambda m, inp: store.append(inp[0].detach().float().cpu()))
    try:
        for i in range(0, len(pil_images), batch):
            x = torch.stack([tf(p.convert("RGB")) for p in pil_images[i:i + batch]]).to(device)
            model.eval()(x)
    finally:
        h.remove()
    f = torch.cat(store).numpy()
    return f / (np.linalg.norm(f, axis=1, keepdims=True) + 1e-9)


def knn_distance(f: np.ndarray, ref: np.ndarray, k: int = K) -> np.ndarray:
    """mean cosine distance to the k nearest reference features; f and ref are L2-normalised."""
    sim = f @ ref.astype(np.float32).T
    k = min(k, ref.shape[0])
    top = -np.sort(-sim, axis=1)[:, :k]
    return 1.0 - top.mean(axis=1)


class OodGuard:
    def __init__(self, path: Path):
        z = np.load(path)
        self.ref = z["ref"].astype(np.float32)
        self.threshold = float(z["threshold"])
        self.k = int(z["k"])

    def score(self, model, views, img: int, device="cpu") -> float:
        """distance of a photo (average over its TTA views)."""
        f = features(model, views, img, device)
        return float(knn_distance(f, self.ref, self.k).mean())

    def is_foreign(self, d: float) -> bool:
        return d > self.threshold


def save_guard(path: Path, ref: np.ndarray, threshold: float, k: int = K, meta: dict | None = None) -> None:
    np.savez_compressed(path, ref=ref.astype(np.float16), threshold=np.float32(threshold), k=np.int32(k),
                        **{f"meta_{a}": np.asarray(b) for a, b in (meta or {}).items()})
