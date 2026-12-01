import io
import json

import numpy as np
import pytest
import torch
from fastapi.testclient import TestClient
from PIL import Image

from backend.app.main import create_app
from ml.train import build_model

CLASSES = ["Blast", "Narrow_Brown_Spot", "Normal_Leaf", "Sheath_Blight", "Tungro"]


@pytest.fixture(scope="module")
def ckpt(tmp_path_factory):
    d = tmp_path_factory.mktemp("m")
    torch.manual_seed(0)
    m = build_model("mobilenet_v2", 5, pretrained=False)
    p = d / "tiny.pt"
    torch.save({"model": "mobilenet_v2", "classes": CLASSES, "state_dict": m.state_dict(), "img": 224}, p)
    return p


def calib(tmp_path, thr):
    p = tmp_path / f"cal_{thr}.json"
    p.write_text(json.dumps({"temperature": 1.0, "not_sure_threshold": thr}))
    return p


def png(arr, fmt="PNG"):
    b = io.BytesIO()
    Image.fromarray(arr.astype(np.uint8)).save(b, format=fmt)
    return b.getvalue()


def sharp(size=300, seed=0):
    rng = np.random.default_rng(seed)
    return png(rng.integers(30, 220, (size, size, 3)))


def post(c, data, ctype="image/png", **kw):
    return c.post("/api/predict", files={"file": ("x.png", data, ctype)}, **kw)


def test_health_and_ok_path(ckpt, tmp_path):
    with TestClient(create_app(ckpt, calib(tmp_path, 0.0))) as c:
        h = c.get("/api/health").json()
        assert h["model_loaded"] and h["classes"] == CLASSES
        r = post(c, sharp()).json()
        assert r["status"] == "ok" and r["label"] in CLASSES
        assert abs(sum(r["probabilities"].values()) - 1) < 1e-2
        assert r["message"]["bn"] and r["advice"] is None and r["heatmap_png_base64"] is None


def test_not_sure_when_threshold_high(ckpt, tmp_path):
    with TestClient(create_app(ckpt, calib(tmp_path, 1.01))) as c:
        r = post(c, sharp()).json()
        assert r["status"] == "not_sure" and r["label"] is None and r["label_name"] is None


def test_explain_returns_png(ckpt, tmp_path):
    with TestClient(create_app(ckpt, calib(tmp_path, 0.0))) as c:
        r = post(c, sharp(), params={"explain": "true"}).json()
        import base64
        assert base64.b64decode(r["heatmap_png_base64"])[:4] == b"\x89PNG"


@pytest.mark.parametrize("arr,issue", [
    (np.full((300, 300, 3), 128), "blurry"),                                  # flat image has no detail
    (np.random.default_rng(1).integers(0, 10, (300, 300, 3)), "too_dark"),
    (np.random.default_rng(2).integers(0, 255, (40, 40, 3)), "too_small"),
])
def test_bad_photos_are_rejected_before_the_model(ckpt, tmp_path, arr, issue):
    with TestClient(create_app(ckpt, calib(tmp_path, 0.0))) as c:
        r = post(c, png(arr)).json()
        assert r["status"] == "bad_photo" and issue in r["quality"]["issues"] and r["label"] is None


def test_upload_validation(ckpt, tmp_path):
    with TestClient(create_app(ckpt, calib(tmp_path, 0.0))) as c:
        assert post(c, b"hello", "text/plain").status_code == 415
        assert post(c, b"not an image", "image/png").status_code == 400
        assert post(c, b"\x00" * (8 * 1024 * 1024 + 10), "image/png").status_code == 413


def test_missing_model_gives_503(tmp_path):
    with TestClient(create_app(tmp_path / "nope.pt", tmp_path / "nope.json")) as c:
        h = c.get("/api/health").json()
        assert not h["model_loaded"] and h["error"]
        assert post(c, sharp()).status_code == 503


def test_server_also_serves_the_built_web_app_and_api_still_wins(ckpt, tmp_path, monkeypatch):
    dist = tmp_path / "dist"; dist.mkdir()
    (dist / "index.html").write_text("<html><title>DhanCheck</title></html>")
    monkeypatch.setenv("DHAN_WEB_DIST", str(dist))
    with TestClient(create_app(ckpt, calib(tmp_path, 0.0))) as c:
        assert "DhanCheck" in c.get("/").text
        assert c.get("/api/health").json()["model_loaded"] is True   # API routes are not shadowed by the web app


def test_not_a_rice_leaf_is_refused_before_the_model(ckpt, tmp_path):
    """A sharp, bright photo with no leaf colours at all (red noise) must not be forced into a rice class."""
    rng = np.random.default_rng(1)
    red = np.stack([rng.integers(150, 250, (300, 300)), rng.integers(0, 40, (300, 300)), rng.integers(0, 40, (300, 300))], -1)
    with TestClient(create_app(ckpt, calib(tmp_path, 0.0))) as c:
        r = post(c, png(red)).json()
        assert r["status"] == "not_rice_leaf" and r["label"] is None and r["probabilities"] is None
        assert r["message"]["bn"] and r["leaf_check"]["green_fraction"] < 0.012


def test_feature_guard_accepts_known_features_and_refuses_far_ones(ckpt, tmp_path):
    from ml.infer import load_checkpoint
    from ml.ood import features, save_guard
    model, _, img = load_checkpoint(ckpt)
    pil = Image.open(io.BytesIO(sharp()))
    f = features(model, [pil], img)
    near, far = tmp_path / "near.npz", tmp_path / "far.npz"
    save_guard(near, f, threshold=0.1)
    save_guard(far, -f, threshold=0.1)           # cosine distance 2: nothing like the reference
    with TestClient(create_app(ckpt, calib(tmp_path, 0.0), ood=near)) as c:
        assert c.get("/api/health").json()["rice_leaf_guard"] == "colour + features"
        assert post(c, sharp()).json()["status"] == "ok"
    with TestClient(create_app(ckpt, calib(tmp_path, 0.0), ood=far)) as c:
        r = post(c, sharp()).json()
        assert r["status"] == "not_rice_leaf" and r["leaf_check"]["feature_distance"] > 1.0
