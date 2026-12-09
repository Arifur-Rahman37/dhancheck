"""The offline pack the server hands to the phone (backend/app/offline.py, docs/API_CONTRACT.md section 10).

A small random-weight efficientnet_b0 is exported to ONNX for real (ml.export_onnx), so these tests also check that the ONNX file
agrees with PyTorch and that the manifest carries exactly the numbers the server itself decides with.
"""
import hashlib
import json
import shutil
from pathlib import Path

import numpy as np
import pytest
import torch
from fastapi.testclient import TestClient
from PIL import Image

pytest.importorskip("onnxruntime")      # pip install -r requirements-export.txt
pytest.importorskip("onnx")

from backend.app.main import create_app  # noqa: E402
from ml.export_onnx import export  # noqa: E402
from ml.infer import eval_transform, load_checkpoint  # noqa: E402
from ml.ood import save_guard  # noqa: E402
from ml.train import build_model  # noqa: E402
from tests.platform_helpers import CLASSES  # noqa: E402

CLIENTS: list = []
T, THR = 1.2, 0.55
GUARD_THR, GUARD_K = 0.4, 3


def _ckpt(path: Path, seed: int) -> Path:
    torch.manual_seed(seed)
    m = build_model("efficientnet_b0", len(CLASSES), pretrained=False)
    torch.save({"model": "efficientnet_b0", "classes": list(CLASSES), "state_dict": m.state_dict(), "img": 224}, path)
    return path


@pytest.fixture(autouse=True)
def _close_clients():
    yield
    while CLIENTS:
        CLIENTS.pop().__exit__(None, None, None)


@pytest.fixture(scope="module")
def pack(tmp_path_factory):
    d = tmp_path_factory.mktemp("offline")
    ckpt = _ckpt(d / "m.pt", 0)
    export(ckpt, d / "m.onnx")
    (d / "c.json").write_text(json.dumps({"temperature": T, "not_sure_threshold": THR}))
    rng = np.random.default_rng(1)
    ref = rng.standard_normal((40, 1280)).astype(np.float32)
    ref /= np.linalg.norm(ref, axis=1, keepdims=True)
    save_guard(d / "ood.npz", ref, GUARD_THR, GUARD_K)
    return d


def _client(d: Path, ood=True):
    """A client with the app's start-up run (that is when the model is loaded)."""
    app = create_app(d / "m.pt", d / "c.json", (d / "ood.npz") if ood else (d / "none.npz"), db_url="sqlite://")
    c = TestClient(app)
    c.__enter__()
    CLIENTS.append(c)
    return c


def test_manifest_carries_the_servers_own_numbers(pack):
    m = _client(pack).get("/api/offline/manifest").json()
    assert m["available"] is True
    assert m["classes"] == CLASSES and m["img"] == 224
    assert m["temperature"] == pytest.approx(T) and m["not_sure_threshold"] == pytest.approx(THR)
    assert m["ood"]["threshold"] == pytest.approx(GUARD_THR) and m["ood"]["k"] == GUARD_K
    assert (m["ood"]["rows"], m["ood"]["dim"], m["ood"]["dtype"]) == (40, 1280, "float16")
    from backend.app.predictor import BLUR_MIN, DARK_MAX, MIN_SIDE
    from ml.ood import MIN_GREEN
    assert m["quality"] == {"min_side": MIN_SIDE, "blur_min": BLUR_MIN, "dark_max": DARK_MAX}
    assert m["min_green"] == MIN_GREEN
    assert len(m["mean"]) == 3 and len(m["std"]) == 3
    assert "heatmap" in m["not_included"] and "diseases" not in m


def test_model_file_is_served_with_the_checksum_in_the_manifest(pack):
    c = _client(pack)
    m = c.get("/api/offline/manifest").json()
    assert m["onnx"]["url"].endswith("?v=" + m["model_tag"]) and m["model_tag"] == m["onnx"]["sha256"][:12]
    r = c.get("/api/offline/model.onnx")
    assert r.status_code == 200
    assert len(r.content) == m["onnx"]["bytes"]
    assert hashlib.sha256(r.content).hexdigest() == m["onnx"]["sha256"]
    assert "immutable" in r.headers["cache-control"]


def test_guard_reference_is_raw_float16_rows_by_dim_and_matches_the_server(pack):
    c = _client(pack)
    m = c.get("/api/offline/manifest").json()["ood"]
    blob = c.get("/api/offline/ood_ref.bin").content
    assert len(blob) == m["rows"] * m["dim"] * 2 and hashlib.sha256(blob).hexdigest() == m["sha256"]
    got = np.frombuffer(blob, dtype="<f2").reshape(m["rows"], m["dim"]).astype(np.float32)
    server_ref = np.load(pack / "ood.npz")["ref"].astype(np.float32)
    assert np.abs(got - server_ref).max() < 1e-3          # float16 rounding only


def test_no_guard_means_no_ood_file(pack):
    c = _client(pack, ood=False)
    assert c.get("/api/offline/manifest").json()["ood"] is None
    assert c.get("/api/offline/ood_ref.bin").status_code == 404


def test_onnx_file_gives_the_same_probabilities_and_features_as_pytorch(pack):
    import onnxruntime as ort
    model, _, img = load_checkpoint(pack / "m.pt")
    sess = ort.InferenceSession(str(pack / "m.onnx"), providers=["CPUExecutionProvider"])
    tf = eval_transform(img)
    photos = sorted(Path("docs/demo_photos").glob("*.jpg"))[:3]
    assert photos, "demo photos are needed for this check"
    for p in photos:
        x = tf(Image.open(p).convert("RGB")).unsqueeze(0)
        with torch.no_grad():
            ref_logits = model(x).numpy()[0]
        lg, ft = sess.run(None, {"input": x.numpy()})
        sm = lambda z: np.exp(z - z.max()) / np.exp(z - z.max()).sum()
        assert np.abs(sm(lg[0]) - sm(ref_logits)).max() < 1e-3
        assert ft.shape == (1, 1280)


def test_missing_onnx_is_a_clear_404_not_a_crash(pack, tmp_path):
    shutil.copy(pack / "m.pt", tmp_path / "m.pt"); shutil.copy(pack / "c.json", tmp_path / "c.json")
    r = _client(tmp_path, ood=False).get("/api/offline/manifest")
    assert r.status_code == 404 and r.json()["detail"] == "offline_model_missing"
    assert _client(tmp_path, ood=False).get("/api/offline/model.onnx").status_code == 404


def test_pack_is_switched_off_when_the_model_changed_after_export(pack, tmp_path):
    for f in ("m.onnx", "m.onnx.json", "c.json"):
        shutil.copy(pack / f, tmp_path / f)
    _ckpt(tmp_path / "m.pt", 7)                         # a different model, the ONNX was not re-exported
    c = _client(tmp_path, ood=False)
    for url in ("/api/offline/manifest", "/api/offline/model.onnx"):
        r = c.get(url)
        assert r.status_code == 404 and r.json()["detail"] == "offline_model_outdated"


def test_a_damaged_onnx_file_is_not_served(pack, tmp_path):
    for f in ("m.pt", "m.onnx", "m.onnx.json", "c.json"):
        shutil.copy(pack / f, tmp_path / f)
    with open(tmp_path / "m.onnx", "r+b") as fh:
        fh.seek(1000); fh.write(b"\x00\x01\x02\x03")
    r = _client(tmp_path, ood=False).get("/api/offline/manifest")
    assert r.status_code == 404 and r.json()["detail"] == "offline_model_corrupt"


def test_model_not_loaded_is_503(tmp_path):
    app = create_app(tmp_path / "missing.pt", tmp_path / "c.json", None, db_url="sqlite://")
    with TestClient(app) as c:
        assert c.get("/api/offline/manifest").status_code == 503
