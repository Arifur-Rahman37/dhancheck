"""Hand the phone what it needs to check a photo with no internet (docs/OFFLINE_BN.md, API_CONTRACT section 10).

The phone downloads once: the ONNX model, the "is this a rice leaf?" reference features and this manifest. After that
the photo is checked on the phone with the SAME rules as the server: same resize, same temperature, same "not sure"
threshold, same leaf guard. All numbers come from the files the server itself uses, so the two cannot drift apart.
Not on the phone: the heat-map (Grad-CAM) and the contribution of photos.

The ONNX file (python -m ml.export_onnx) is served only while it still matches the loaded checkpoint (sidecar .json with
the checkpoint's sha256). After an admin swaps the model without re-exporting, the offline pack is switched off instead
of serving an old model.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, Response

from ml.ood import MIN_GREEN
from ml.train import MEAN, STD

from .predictor import BLUR_MIN, DARK_MAX, MIN_SIDE

router = APIRouter(prefix="/api/offline", tags=["offline"])

_SHA: dict = {}     # (path, mtime, size) -> sha256: hashing a 16 MB file once, not on every request
_OOD: dict = {}     # id(guard) -> raw bytes of the reference features


def _sha_file(path: Path) -> str:
    st = path.stat()
    key = (str(path), st.st_mtime_ns, st.st_size)
    if key not in _SHA:
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        _SHA[key] = h.hexdigest()
    return _SHA[key]


def _pack(request: Request) -> dict:
    """The offline files for the model that is loaded right now, or raise 404 with the reason."""
    state = request.app.state.dhan
    p = state["predictor"]
    if p is None:
        raise HTTPException(503, "model_not_loaded")
    ckpt = Path(state["paths"]["ckpt"])
    onnx = ckpt.with_suffix(".onnx")
    side = Path(str(onnx) + ".json")
    if not onnx.exists() or not side.exists():
        raise HTTPException(404, "offline_model_missing")
    meta = json.loads(side.read_text())
    if meta.get("ckpt_sha256") != _sha_file(ckpt) or meta.get("classes") != list(p.classes):
        raise HTTPException(404, "offline_model_outdated")
    if meta.get("onnx_sha256") != _sha_file(onnx):
        raise HTTPException(404, "offline_model_corrupt")
    ood = Path(state["paths"]["ood"]) if p.guard is not None else None
    return {"p": p, "onnx": onnx, "sha": meta["onnx_sha256"], "ood": ood}


def _ood_bytes(p) -> bytes:
    """The guard's reference features as raw little-endian float16, row-major (rows x dim)."""
    key = id(p.guard)
    if key not in _OOD:
        _OOD.clear()
        _OOD[key] = np.ascontiguousarray(p.guard.ref.astype("<f2")).tobytes()
    return _OOD[key]


@router.get("/manifest")
def manifest(request: Request):
    pk = _pack(request)
    p = pk["p"]
    sha = pk["sha"]
    out = {
        "available": True,
        "model_tag": sha[:12],
        "model_name": p.model_name,
        "onnx": {"url": f"/api/offline/model.onnx?v={sha[:12]}", "bytes": pk["onnx"].stat().st_size, "sha256": sha},
        "classes": list(p.classes), "img": int(p.img), "mean": list(MEAN), "std": list(STD),
        "temperature": p.T, "not_sure_threshold": p.threshold,
        "quality": {"min_side": MIN_SIDE, "blur_min": BLUR_MIN, "dark_max": DARK_MAX},
        "min_green": MIN_GREEN,
        "ood": None,
        "not_included": ["heatmap", "contribute_photo", "assistant"],
    }
    if p.guard is not None:
        ref = p.guard.ref
        blob = _ood_bytes(p)
        out["ood"] = {"url": f"/api/offline/ood_ref.bin?v={sha[:12]}", "bytes": len(blob), "sha256": hashlib.sha256(blob).hexdigest(),
                      "rows": int(ref.shape[0]), "dim": int(ref.shape[1]), "dtype": "float16", "k": int(p.guard.k), "threshold": float(p.guard.threshold)}
    return out


@router.get("/model.onnx")
def model_file(request: Request):
    pk = _pack(request)
    return FileResponse(pk["onnx"], media_type="application/octet-stream",
                        headers={"Cache-Control": "public, max-age=31536000, immutable", "ETag": f'"{pk["sha"]}"'})


@router.get("/ood_ref.bin")
def ood_file(request: Request):
    pk = _pack(request)
    if pk["p"].guard is None:
        raise HTTPException(404, "no_leaf_guard")
    return Response(_ood_bytes(pk["p"]), media_type="application/octet-stream",
                    headers={"Cache-Control": "public, max-age=31536000, immutable"})
