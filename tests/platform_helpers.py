"""Shared helpers for the platform tests: a tiny random-weight model and a seeded app on a temp database."""
import json

import torch
from fastapi.testclient import TestClient

from backend.app.main import create_app
from ml.train import build_model

CLASSES = ["Bacterial_Leaf_Blight", "Blast", "Brown_Spot", "Narrow_Brown_Spot", "Normal_Leaf", "Sheath_Blight", "Tungro"]
PW = "Demo@12345"


def tiny_ckpt(path, classes=CLASSES, seed=0):
    torch.manual_seed(seed)
    m = build_model("mobilenet_v2", len(classes), pretrained=False)
    torch.save({"model": "mobilenet_v2", "classes": list(classes), "state_dict": m.state_dict(), "img": 224}, path)
    return path


def calib(path, thr=0.0):
    path.write_text(json.dumps({"temperature": 1.0, "not_sure_threshold": thr}))
    return path


def make_app(tmp_path, seed=True, **env):
    import os
    os.environ["DHAN_DEMO_SEED"] = "1" if seed else "0"
    os.environ["DHAN_DB_URL"] = f"sqlite:///{tmp_path}/t.db"
    for k, v in env.items():
        os.environ[k] = str(v)
    app = create_app(tiny_ckpt(tmp_path / "m.pt"), calib(tmp_path / "c.json"), tmp_path / "none.npz", db_url=f"sqlite:///{tmp_path}/t.db")
    os.environ["DHAN_DEMO_SEED"] = "0"
    return app


def login(c, email, password=PW):
    r = c.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}


def register(c, email, upazila="Savar", password="Farmer123"):
    r = c.post("/api/auth/register", json={"name": email.split("@")[0], "email": email, "password": password, "upazila": upazila})
    assert r.status_code == 201, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}, r.json()["user"]
