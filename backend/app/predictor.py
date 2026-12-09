from __future__ import annotations

import base64
import io
import json
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageOps

from ml.gradcam import gradcam, overlay, target_layer
from ml.imgtools import analyse_image_pil
from ml.infer import decide, eval_transform, load_checkpoint, predict_probs, predict_probs_tta, tta_views
from ml.ood import MIN_GREEN, OodGuard, green_fraction

MIN_SIDE = 96          # pixels
BLUR_MIN = 15.0        # Laplacian variance on a <=256px copy (dataset 1st percentile is ~24)
DARK_MAX = 45.0        # mean grey level 0-255


class Predictor:
    def __init__(self, ckpt: Path, calib: Path, ood: Path | None = None):
        self.model, self.classes, self.img = load_checkpoint(ckpt)
        # optional "is this a rice leaf?" guard (models/ood_ref.npz). Without it only the colour check runs.
        self.guard = OodGuard(ood) if ood and Path(ood).exists() else None
        cal = json.loads(Path(calib).read_text())
        self.T = float(cal["temperature"])
        self.threshold = float(cal["not_sure_threshold"])
        self.model_name = self.model.__class__.__name__

    def quality(self, im: Image.Image) -> dict:
        w, h = im.size
        info = analyse_image_pil(im)
        issues = []
        if min(w, h) < MIN_SIDE:
            issues.append("too_small")
        if info["blur_score"] < BLUR_MIN:
            issues.append("blurry")
        if info["brightness"] < DARK_MAX:
            issues.append("too_dark")
        return {"width": w, "height": h, "blur_score": round(info["blur_score"], 1),
                "brightness": round(info["brightness"], 1), "issues": issues}

    def looks_like_rice_leaf(self, im: Image.Image) -> tuple[bool, dict]:
        """(ok, details). Step 1: leaf-coloured pixels. Step 2 (if the reference file exists): feature distance."""
        g = green_fraction(im)
        info = {"green_fraction": round(g, 3), "feature_distance": None}
        if g < MIN_GREEN:
            return False, info
        if self.guard is not None:
            d = self.guard.score(self.model, tta_views(im.convert("RGB")), self.img)
            info["feature_distance"] = round(d, 3)
            if self.guard.is_foreign(d):
                return False, info
        return True, info

    def predict(self, im: Image.Image) -> np.ndarray:
        return predict_probs_tta(self.model, im, self.img, self.T)

    def decide(self, probs: np.ndarray) -> dict:
        return decide(probs, self.classes, self.threshold)

    def heatmap_png_b64(self, im: Image.Image) -> str:
        x = eval_transform(self.img)(im.convert("RGB")).unsqueeze(0)
        with torch.enable_grad():
            cam, _, _ = gradcam(self.model, x, target_layer(self.model))
        buf = io.BytesIO()
        overlay(im.convert("RGB").resize((self.img, self.img)), cam).save(buf, format="PNG")
        return base64.b64encode(buf.getvalue()).decode()


def read_image(data: bytes) -> Image.Image:
    im = Image.open(io.BytesIO(data))
    im.load()
    return ImageOps.exif_transpose(im).convert("RGB")
