import io
import json
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from backend.app.area import decide_flag, poisson_tail
from backend.app.db import SavedResult, utcnow
from tests.platform_helpers import CLASSES, login, make_app, register, tiny_ckpt


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("DHAN_SECRET", "test-secret-that-is-long-enough-32-bytes!!")
    return make_app(tmp_path)


@pytest.fixture
def c(app):
    with TestClient(app) as c:
        yield c


def add_reports(app, upazila, disease, n, days_ago=1, simulated=False, share=True):
    from backend.app.areas import district_of
    with app.state.session_factory() as db:
        for _ in range(n):
            db.add(SavedResult(disease=disease, upazila=upazila, district=district_of(upazila), taken_on=(utcnow() - timedelta(days=days_ago)).date(),
                               share_to_area=share, simulated=simulated))
        db.commit()


def office(c, app, upazila):
    admin = login(c, "admin@dhancheck.demo")
    email = f"office.{upazila.lower().replace(' ', '')}@x.com"
    assert c.post("/api/admin/upazila-users", json={"name": "Office", "email": email, "password": "Office1234", "upazila": upazila}, headers=admin).status_code == 201
    return login(c, email, "Office1234")


# ---------- the statistics ----------

def test_poisson_tail_known_values():
    assert poisson_tail(0, 2.0) == 1.0
    assert poisson_tail(3, 2.0) == pytest.approx(1 - 5 * pow(2.718281828459045, -2), rel=1e-9)
    assert poisson_tail(14, 2.2) < 1e-6
    assert poisson_tail(5, 0.0) == 0.0


def test_decide_flag_rules():
    assert decide_flag(14, [3, 2, 4, 3], 5)[0] == "alert"
    assert decide_flag(4, [0, 0, 0, 0], 5)[0] is None            # below the minimum number of reports
    assert decide_flag(6, [5, 6, 5, 6], 5)[0] is None            # high, but normal for this area
    assert decide_flag(9, [3, 3, 2, 4], 5)[0] in ("watch", "alert")


# ---------- anonymity ----------

def test_small_counts_are_never_sent(c, app):
    add_reports(app, "Godagari", "Blast", 4)                       # k_min - 1
    admin = login(c, "admin@dhancheck.demo")
    s = c.get("/api/area/summary?upazila=Godagari", headers=admin).json()
    assert s["suppressed"] and s["total"] is None
    assert all(d["count"] is None and d["suppressed"] for d in s["by_disease"])
    assert all(v is None for w in s["timeline"] for v in w["counts"].values())
    assert c.get("/api/area/early-warning?upazila=Godagari", headers=admin).json()["flags"] == []


def test_enough_reports_are_shown(c, app):
    add_reports(app, "Shibganj", "Tungro", 6)
    admin = login(c, "admin@dhancheck.demo")
    s = c.get("/api/area/summary?upazila=Shibganj", headers=admin).json()
    assert s["total"] == 6 and not s["suppressed"]
    assert {d["disease"]: d["count"] for d in s["by_disease"]}["Tungro"] == 6
    assert not s["includes_simulated"]


def test_cells_below_k_hidden_inside_a_shown_area(c, app):
    add_reports(app, "Shibganj", "Tungro", 7)
    add_reports(app, "Shibganj", "Blast", 2)
    s = c.get("/api/area/summary?upazila=Shibganj", headers=login(c, "admin@dhancheck.demo")).json()
    cells = {d["disease"]: d for d in s["by_disease"]}
    assert cells["Blast"]["count"] is None and cells["Blast"]["suppressed"] and cells["Tungro"]["count"] == 7
    assert cells["Sheath_Blight"]["count"] == 0 and not cells["Sheath_Blight"]["suppressed"]


def test_only_opted_in_and_reportable_rows_count(c, app):
    add_reports(app, "Mithapukur", "Blast", 9, share=False)       # not opted in
    add_reports(app, "Mithapukur", "Normal_Leaf", 9)              # healthy leaf is never counted
    s = c.get("/api/area/summary?upazila=Mithapukur", headers=login(c, "admin@dhancheck.demo")).json()
    assert s["total"] == 0


def test_withdrawn_reports_disappear(c, app):
    h, _ = register(c, "w@x.com", "Sylhet Sadar")
    for _ in range(6):
        c.post("/api/results", json={"disease": "Blast", "share_to_area": True}, headers=h)
    admin = login(c, "admin@dhancheck.demo")
    assert c.get("/api/area/summary?upazila=Sylhet Sadar", headers=admin).json()["total"] == 6
    c.post("/api/results/withdraw-all", headers=h)
    assert c.get("/api/area/summary?upazila=Sylhet Sadar", headers=admin).json()["total"] == 0


def test_no_individual_data_in_area_json(c, app):
    h, u = register(c, "who@x.com", "Sylhet Sadar")
    for _ in range(6):
        c.post("/api/results", json={"disease": "Blast", "share_to_area": True}, headers=h)
    admin = login(c, "admin@dhancheck.demo")
    text = c.get("/api/area/summary?upazila=Sylhet Sadar", headers=admin).text + c.get("/api/area/early-warning?upazila=Sylhet Sadar", headers=admin).text
    assert "who@x.com" not in text and "user_id" not in text and '"name"' not in text


def test_area_roles_and_scope(c, app):
    assert c.get("/api/area/summary").status_code == 401
    savar = login(c, "upazila.savar@dhancheck.demo")
    s = c.get("/api/area/summary?upazila=Rangpur Sadar", headers=savar).json()
    assert s["upazila"] == "Savar" and "Rangpur Sadar" not in [a["upazila"] for a in s["by_area"]]   # own area only; same-district neighbours
    assert c.get("/api/area/summary", headers=login(c, "admin@dhancheck.demo")).json()["detail"] == "upazila_required"
    assert c.get("/api/area/summary?upazila=Atlantis", headers=login(c, "admin@dhancheck.demo")).json()["detail"] == "bad_upazila"


# ---------- early warning on the seeded (simulated) data ----------

def test_seeded_demo_shows_alert_and_suppression(c):
    savar = login(c, "upazila.savar@dhancheck.demo")
    w = c.get("/api/area/early-warning", headers=savar).json()
    flags = {f["disease"]: f for f in w["flags"]}
    assert flags["Blast"]["level"] == "alert" and flags["Blast"]["week_count"] >= 5 and flags["Blast"]["message_bn"]
    assert w["includes_simulated"] and w["rule"]["min_reports"] == 5
    s = c.get("/api/area/summary", headers=savar).json()
    assert s["includes_simulated"] and any(a["suppressed"] for a in s["by_area"])
    assert all(f["week_count"] >= 5 for f in w["flags"])           # a flag never exposes a number below k


def test_new_outbreak_raises_a_flag(c, app):
    add_reports(app, "Cumilla Sadar", "Brown_Spot", 12, days_ago=1)
    for wk in (2, 3, 4, 5):
        add_reports(app, "Cumilla Sadar", "Brown_Spot", 1, days_ago=7 * wk)
    flags = c.get("/api/area/early-warning?upazila=Cumilla Sadar", headers=login(c, "admin@dhancheck.demo")).json()["flags"]
    assert [f["disease"] for f in flags] == ["Brown_Spot"] and flags[0]["level"] == "alert"


# ---------- admin ----------

def test_admin_summary_and_upazila_user(c):
    admin = login(c, "admin@dhancheck.demo")
    s = c.get("/api/admin/summary", headers=admin).json()
    assert s["officers_approved"] == 4 and s["officers_pending"] == 1 and s["upazila_offices"] == 1
    assert c.post("/api/admin/upazila-users", json={"name": "X", "email": "farmer@dhancheck.demo", "password": "Office1234", "upazila": "Savar"}, headers=admin).json()["detail"] == "email_taken"
    assert c.post("/api/admin/upazila-users", json={"name": "X", "email": "x@x.com", "password": "Office1234", "upazila": "Nowhere"}, headers=admin).json()["detail"] == "bad_upazila"


def test_model_info(c):
    j = c.get("/api/admin/model", headers=login(c, "admin@dhancheck.demo")).json()
    assert j["loaded"] and j["classes"] == CLASSES and j["file"]["name"] == "m.pt" and j["rice_leaf_guard"] == "colour only"


def upload(c, headers, ckpt_bytes, calib=None):
    files = {"checkpoint": ("new.pt", ckpt_bytes, "application/octet-stream")}
    if calib is not None:
        files["calibration"] = ("c.json", json.dumps(calib), "application/json")
    return c.post("/api/admin/model", files=files, headers=headers)


def test_model_replace_hot_swaps_and_backs_up(c, tmp_path):
    admin = login(c, "admin@dhancheck.demo")
    new = tiny_ckpt(tmp_path / "new.pt", classes=CLASSES[:6], seed=3)       # a different model: 6 classes
    r = upload(c, admin, new.read_bytes(), {"temperature": 1.0, "not_sure_threshold": 0.5})
    assert r.status_code == 200, r.text
    assert r.json()["classes"] == CLASSES[:6]
    assert c.get("/api/health").json()["classes"] == CLASSES[:6] and c.get("/api/health").json()["not_sure_threshold"] == 0.5
    assert (tmp_path / "backup").exists() and any((tmp_path / "backup").rglob("m.pt"))
    assert c.get("/api/admin/model", headers=admin).json()["classes"] == CLASSES[:6]


def test_model_replace_rejects_bad_files(c, tmp_path):
    admin = login(c, "admin@dhancheck.demo")
    before = c.get("/api/health").json()["classes"]
    r = upload(c, admin, b"this is not a model")
    assert r.status_code == 400 and r.json()["detail"]["code"] == "invalid_checkpoint"
    bad = tiny_ckpt(tmp_path / "bad.pt", classes=["Foo", "Bar"], seed=1)
    r = upload(c, admin, bad.read_bytes())
    assert r.status_code == 400 and "unknown" in r.json()["detail"]["message"]
    assert c.get("/api/health").json()["classes"] == before          # the running model was not touched


def test_model_replace_is_admin_only(c, tmp_path):
    f = login(c, "farmer@dhancheck.demo")
    assert upload(c, f, b"x").status_code == 403
    assert c.get("/api/admin/model").status_code == 401
