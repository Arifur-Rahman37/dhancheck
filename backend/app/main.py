"""DhanCheck inference API.

Run from the project root:
    uvicorn backend.app.main:app --reload
Needs models/efficientnet_b0.pt (the trained checkpoint) and configs/efficientnet_b0_calibration.json.
If frontend/dist exists (npm run build), the same server also serves the web app at http://127.0.0.1:8000/ -
one command is enough for a demo, no Node.js needed on the demo computer.
Uploaded photos are processed in memory and are NOT stored.
"""
from __future__ import annotations

import importlib
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .diseases import DISCLAIMER, DISEASES, MESSAGES
from .predictor import Predictor, read_image

MAX_BYTES = 8 * 1024 * 1024
ALLOWED = {"image/jpeg", "image/png", "image/webp"}


# Platform modules (see docs/API_CONTRACT.md). Each exposes `router`; a module that does not exist yet is skipped.
PLATFORM_MODULES = ("accounts", "officers", "marketplace", "area", "admin", "knowledge", "contributions", "calls", "offline")


def create_app(ckpt: Path | None = None, calib: Path | None = None, ood: Path | None = None,
               db_url: str | None = None) -> FastAPI:
    ckpt = Path(ckpt or os.getenv("DHAN_MODEL_PATH", "models/efficientnet_b0.pt"))
    calib = Path(calib or os.getenv("DHAN_CALIB_PATH", "configs/efficientnet_b0_calibration.json"))
    ood = Path(ood or os.getenv("DHAN_OOD_PATH", "models/ood_ref.npz"))
    state: dict = {"predictor": None, "error": None, "paths": {"ckpt": ckpt, "calib": calib, "ood": ood}}

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        try:
            state["predictor"] = Predictor(ckpt, calib, ood)
        except Exception as e:  # app still starts; /api/health shows why
            state["error"] = f"{type(e).__name__}: {e}"
        yield

    app = FastAPI(title="DhanCheck API", version="0.2.0", lifespan=lifespan)
    app.state.dhan = state                      # shared with the admin module (hot-swap of the model)
    try:
        _db = importlib.import_module(f"{__package__}.db")   # accounts / bookings database (SQLite by default)
    except ModuleNotFoundError as e:
        if e.name != f"{__package__}.db":
            raise
        _db = None
    if _db is not None:
        app.state.settings = _db.get_settings()
        app.state.session_factory = _db.make_session_factory(db_url or app.state.settings.db_url)
    origins = os.getenv("DHAN_CORS", "http://localhost:5173").split(",")
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])

    @app.get("/api/health")
    def health():
        p = state["predictor"]
        return {"status": "ok" if p else "model_not_loaded", "model_loaded": bool(p),
                "error": state["error"],
                "classes": p.classes if p else None,
                "rice_leaf_guard": ("colour + features" if p and p.guard else "colour only") if p else None,
                "not_sure_threshold": p.threshold if p else None}

    @app.post("/api/predict")
    async def predict(file: UploadFile = File(...), explain: bool = Query(False)):
        p: Predictor | None = state["predictor"]
        if p is None:
            raise HTTPException(503, "Model is not loaded")
        if file.content_type not in ALLOWED:
            raise HTTPException(415, "Please upload a JPEG, PNG or WebP photo")
        data = await file.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise HTTPException(413, "Photo is larger than 8 MB")
        try:
            im = read_image(data)
        except Exception:
            raise HTTPException(400, "This file could not be read as an image")

        q = p.quality(im)
        base = {"quality": q, "disclaimer": DISCLAIMER, "advice": None,
                "model": {"name": p.model_name, "temperature": p.T, "threshold": p.threshold}}
        if q["issues"]:
            return {**base, "status": "bad_photo", "label": None, "confidence": None,
                    "probabilities": None, "message": MESSAGES["bad_photo"], "heatmap_png_base64": None}

        is_leaf, leaf_info = p.looks_like_rice_leaf(im)
        if not is_leaf:   # coffee cup, book, face ... : do not force it into one of the rice classes
            return {**base, "status": "not_rice_leaf", "label": None, "label_name": None, "closest_class": None,
                    "confidence": None, "probabilities": None, "leaf_check": leaf_info,
                    "message": MESSAGES["not_rice_leaf"], "heatmap_png_base64": None}

        probs = p.predict(im)
        d = p.decide(probs)
        status = "ok" if d["label"] != "not_sure" else "not_sure"
        top = DISEASES.get(d["top_class"], {"en": d["top_class"], "bn": d["top_class"]})
        return {
            **base,
            "status": status,
            "label": d["top_class"] if status == "ok" else None,
            "label_name": top if status == "ok" else None,
            "closest_class": d["top_class"],           # shown only as a hint when not sure
            "confidence": round(d["confidence"], 4),
            "probabilities": {c: round(float(x), 4) for c, x in zip(p.classes, probs)},
            "message": MESSAGES[status],
            "heatmap_png_base64": p.heatmap_png_b64(im) if explain and status == "ok" else None,
        }

    for name in PLATFORM_MODULES:
        try:
            mod = importlib.import_module(f"{__package__}.{name}")
        except ModuleNotFoundError as e:
            if e.name != f"{__package__}.{name}":
                raise
            continue
        app.include_router(mod.router)
    if _db is not None and hasattr(_db, "on_startup"):
        _db.on_startup(app)                     # optional demo seed (DHAN_DEMO_SEED=1)

    dist = Path(os.getenv("DHAN_WEB_DIST", "frontend/dist"))
    if (dist / "index.html").exists():   # registered last, so /api/* routes above always win
        app.mount("/", StaticFiles(directory=dist, html=True), name="web")
    return app


app = create_app()
