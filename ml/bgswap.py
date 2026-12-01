"""Background-swap augmentation.

WHY THIS EXISTS
RiceLeafBD photos were taken with the leaf on white paper. A network can learn
"white paper + shadow shape = class" instead of "lesion shape = class". When a
farmer (or a teacher) shows a photo with a green field behind the leaf, that
shortcut breaks and the predictions collapse onto one class.

WHAT IT DOES
1. Finds the leaf pixels on a plain-paper photo (colourful = leaf, grey/white = paper),
   then fills holes so whitish lesions INSIDE the leaf stay part of the leaf.
2. Pastes the leaf onto a random synthetic background (blurred field greens,
   grass strokes, soil, sky, coloured paper, skin tone) with a softened edge.

If the paper photo has no clear leaf (mask too small / too big) the image is
returned unchanged, so this can never destroy a training image.

This is an augmentation only. It does NOT create new disease information, so it
makes the model ignore the background; it does not make it learn new diseases.
"""
from __future__ import annotations

import numpy as np
import cv2
from scipy import ndimage as ndi
from PIL import Image


def leaf_mask(rgb: np.ndarray) -> np.ndarray | None:
    """rgb uint8 HxWx3 -> bool mask of leaf pixels, or None if segmentation looks unreliable."""
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    h, s, v = hsv[..., 0].astype(np.float32), hsv[..., 1].astype(np.float32) / 255, hsv[..., 2].astype(np.float32) / 255
    # leaf = coloured (green / yellow / orange / brown). Paper = low saturation.
    m = (s > 0.22) & (v > 0.12)
    m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    k = max(5, int(round(min(rgb.shape[:2]) * 0.03)) | 1)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((k, k), np.uint8))
    m = ndi.binary_fill_holes(m.astype(bool))
    lab, n = ndi.label(m)
    if n == 0:
        return None
    sizes = ndi.sum(m, lab, range(1, n + 1))
    keep = np.isin(lab, [i + 1 for i, sz in enumerate(sizes) if sz >= 0.004 * m.size])
    frac = keep.mean()
    if frac < 0.015 or frac > 0.80:
        return None
    return keep


def _lowfreq(h, w, rng, scale):
    small = rng.random((max(2, h // scale), max(2, w // scale), 3)).astype(np.float32)
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_CUBIC)


def random_background(h: int, w: int, rng: np.random.Generator) -> np.ndarray:
    """Synthetic field-like background, uint8 HxWx3 (RGB)."""
    kind = rng.choice(["field", "grass", "soil", "sky", "paper", "skin", "mix"], p=[.27, .25, .08, .08, .12, .08, .12])
    if kind == "field" or kind == "mix":
        base = np.array([rng.uniform(.10, .45), rng.uniform(.35, .75), rng.uniform(.05, .35)], np.float32)
        noise = (_lowfreq(h, w, rng, rng.integers(8, 40)) - .5) * rng.uniform(.15, .5)
        bg = np.clip(base + noise, 0, 1)
    elif kind == "grass":
        bg = np.tile(np.array([rng.uniform(.15, .4), rng.uniform(.4, .7), rng.uniform(.1, .3)], np.float32), (h, w, 1))
        layer = np.zeros((h, w), np.uint8)
        for _ in range(int(rng.integers(40, 140))):
            x0, y0 = int(rng.integers(0, w)), int(rng.integers(0, h))
            ang = rng.normal(np.pi / 2, .45)
            ln = int(rng.integers(h // 6, h // 2))
            x1, y1 = int(x0 + ln * np.cos(ang)), int(y0 - ln * np.sin(ang))
            cv2.line(layer, (x0, y0), (x1, y1), 255, int(rng.integers(2, max(3, w // 25))))
        tone = (rng.random(3).astype(np.float32) * [.35, .5, .3] + [.05, .35, .05])
        a = (cv2.GaussianBlur(layer, (0, 0), 2.5).astype(np.float32) / 255)[..., None]
        bg = np.clip(bg * (1 - a) + tone * a + (_lowfreq(h, w, rng, 24) - .5) * .2, 0, 1)
    elif kind == "soil":
        base = np.array([rng.uniform(.25, .5), rng.uniform(.18, .35), rng.uniform(.08, .2)], np.float32)
        bg = np.clip(base + (_lowfreq(h, w, rng, 12) - .5) * .25, 0, 1)
    elif kind == "sky":
        base = np.array([rng.uniform(.55, .8), rng.uniform(.65, .85), rng.uniform(.8, .98)], np.float32)
        bg = np.clip(base + (_lowfreq(h, w, rng, 60) - .5) * .15, 0, 1)
    elif kind == "paper":  # other colours of plain surface, so "white" is not special
        base = rng.uniform(.25, .98, 3).astype(np.float32)
        bg = np.clip(base + (_lowfreq(h, w, rng, 80) - .5) * .1, 0, 1)
    else:  # skin-tone (hand holding the leaf)
        base = np.array([rng.uniform(.55, .9), rng.uniform(.4, .7), rng.uniform(.3, .6)], np.float32)
        bg = np.clip(base + (_lowfreq(h, w, rng, 30) - .5) * .12, 0, 1)
    if rng.random() < .8:  # most real backgrounds are out of focus
        sig = rng.uniform(1.0, 6.0)
        bg = cv2.GaussianBlur(bg, (0, 0), sig)
    return (bg * 255).astype(np.uint8)


def swap_background(pil: Image.Image, rng: np.random.Generator) -> Image.Image:
    rgb = np.asarray(pil.convert("RGB"))
    mask = leaf_mask(rgb)
    if mask is None:
        return pil
    h, w = mask.shape
    bg = random_background(h, w, rng).astype(np.float32)
    soft = cv2.GaussianBlur(mask.astype(np.float32), (0, 0), 1.2)[..., None]
    out = rgb.astype(np.float32) * soft + bg * (1 - soft)
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))


class RandomBackgroundSwap:
    """torchvision-style transform: swap background with probability p."""

    def __init__(self, p: float = 0.7, seed: int | None = None):
        self.p = p
        self._seed = seed
        self._rng = None

    def __call__(self, img):
        if self._rng is None:  # created lazily so each DataLoader worker gets its own stream
            import os
            self._rng = np.random.default_rng(None if self._seed is None else self._seed + os.getpid())
        if self._rng.random() > self.p or getattr(img, "is_field", False):
            return img
        return swap_background(img, self._rng)


def field_shift(pil: Image.Image, rng: np.random.Generator) -> Image.Image:
    """Deterministic-by-rng 'real-world style' version of a clean photo, used ONLY for stress-testing.

    swap the white paper for a field-like background, zoom into a part of the leaf (close-up),
    and sometimes soften it like a phone photo of a web page. Labels are unchanged.
    """
    im = swap_background(pil, rng)
    w, h = im.size
    f = float(rng.uniform(0.45, 0.8))
    cw, ch = int(w * f), int(h * f)
    x0 = int(rng.integers(0, w - cw + 1)); y0 = int(rng.integers(0, h - ch + 1))
    im = im.crop((x0, y0, x0 + cw, y0 + ch)).resize((w, h), Image.BICUBIC)
    if rng.random() < 0.5:
        a = cv2.GaussianBlur(np.asarray(im), (0, 0), float(rng.uniform(0.8, 1.8)))
        im = Image.fromarray(a)
    return im
