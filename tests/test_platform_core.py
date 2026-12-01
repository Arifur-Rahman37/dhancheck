import pytest
from fastapi.testclient import TestClient

from tests.platform_helpers import PW, login, make_app, register


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("DHAN_SECRET", "test-secret-that-is-long-enough-32-bytes!!")
    return make_app(tmp_path)


@pytest.fixture
def c(app):
    with TestClient(app) as c:
        yield c


def test_config(c):
    j = c.get("/api/config").json()
    assert j["k_min"] == 5 and j["payment_mode"] == "simulated" and len(j["upazilas"]) >= 18
    assert {"district": "Dhaka", "upazila": "Savar"} in j["upazilas"]


def test_register_login_me_patch(c):
    h, u = register(c, "new@x.com")
    assert u["role"] == "farmer" and u["district"] == "Dhaka" and u["officer_status"] is None
    assert c.get("/api/me", headers=h).json()["email"] == "new@x.com"
    r = c.patch("/api/me", json={"upazila": "Bhaluka", "share_default": True, "language": "en"}, headers=h).json()
    assert r["district"] == "Mymensingh" and r["share_default"] and r["language"] == "en"
    assert login(c, "new@x.com", "Farmer123")


def test_register_rules(c):
    base = {"name": "A", "email": "a@x.com", "password": "Farmer123"}
    assert c.post("/api/auth/register", json={**base, "password": "short1"}).json()["detail"] == "weak_password"
    assert c.post("/api/auth/register", json={**base, "password": "onlyletters"}).json()["detail"] == "weak_password"
    assert c.post("/api/auth/register", json={**base, "email": "nope"}).json()["detail"] == "bad_email"
    assert c.post("/api/auth/register", json={**base, "upazila": "Atlantis"}).json()["detail"] == "bad_upazila"
    assert c.post("/api/auth/register", json=base).status_code == 201
    assert c.post("/api/auth/register", json=base).json()["detail"] == "email_taken"
    # a role in the body is ignored: nobody can make themselves admin
    r = c.post("/api/auth/register", json={**base, "email": "b@x.com", "role": "admin"})
    assert r.json()["user"]["role"] == "farmer"


def test_login_errors_and_rate_limit(c):
    assert c.post("/api/auth/login", json={"email": "farmer@dhancheck.demo", "password": "wrong"}).json()["detail"] == "invalid_credentials"
    for _ in range(5):
        c.post("/api/auth/login", json={"email": "farmer@dhancheck.demo", "password": "wrong"})
    r = c.post("/api/auth/login", json={"email": "farmer@dhancheck.demo", "password": PW})
    assert r.status_code == 429 and r.json()["detail"] == "too_many_attempts"


def test_protected_routes_need_token(c):
    assert c.get("/api/me").status_code == 401
    assert c.get("/api/me", headers={"Authorization": "Bearer junk"}).status_code == 401


def test_password_reset_single_use(c):
    r = c.post("/api/auth/forgot", json={"email": "farmer@dhancheck.demo"}).json()
    tok = r["dev_reset_token"]
    assert c.post("/api/auth/reset", json={"token": tok, "new_password": "short"}).json()["detail"] == "weak_password"
    assert c.post("/api/auth/reset", json={"token": tok, "new_password": "Brandnew99"}).json() == {"ok": True}
    assert c.post("/api/auth/reset", json={"token": tok, "new_password": "Another99"}).json()["detail"] == "invalid_or_expired_token"
    assert login(c, "farmer@dhancheck.demo", "Brandnew99")
    assert c.post("/api/auth/reset", json={"token": "garbage", "new_password": "Another99"}).status_code == 400
    # an access token is not a reset token
    h = login(c, "farmer@dhancheck.demo", "Brandnew99")
    assert c.post("/api/auth/reset", json={"token": h["Authorization"][7:], "new_password": "Another99"}).status_code == 400


def test_forgot_does_not_reveal_accounts(c):
    r = c.post("/api/auth/forgot", json={"email": "nobody@nowhere.com"})
    assert r.status_code == 200 and r.json() == {"ok": True}


def test_saved_results_flow(c):
    h, _ = register(c, "r@x.com")
    r = c.post("/api/results", json={"disease": "Blast", "share_to_area": True}, headers=h)
    assert r.status_code == 201 and r.json()["upazila"] == "Savar" and set(r.json()) == {"id", "disease", "upazila", "taken_on", "share_to_area"}
    rid = r.json()["id"]
    assert c.post("/api/results", json={"disease": "Cancer"}, headers=h).json()["detail"] == "bad_disease"
    assert c.patch(f"/api/results/{rid}", json={"share_to_area": False}, headers=h).json()["share_to_area"] is False
    c.post("/api/results", json={"disease": "Tungro", "share_to_area": True}, headers=h)
    assert c.post("/api/results/withdraw-all", headers=h).json() == {"withdrawn": 1}
    assert len(c.get("/api/results", headers=h).json()) == 2
    assert c.delete(f"/api/results/{rid}", headers=h).status_code == 204
    other, _ = register(c, "o@x.com")
    assert c.delete(f"/api/results/{rid}", headers=other).status_code == 404


def test_result_needs_upazila(c):
    h, _ = register(c, "nu@x.com", upazila=None)
    assert c.post("/api/results", json={"disease": "Blast"}, headers=h).json()["detail"] == "upazila_required"


def test_delete_account(c):
    h, _ = register(c, "d@x.com")
    c.post("/api/results", json={"disease": "Blast", "share_to_area": True}, headers=h)
    assert c.request("DELETE", "/api/me", json={"password": "wrong"}, headers=h).status_code == 401
    assert c.request("DELETE", "/api/me", json={"password": "Farmer123"}, headers=h).status_code == 204
    assert c.get("/api/me", headers=h).status_code == 401
    assert c.post("/api/auth/login", json={"email": "d@x.com", "password": "Farmer123"}).status_code == 401


def test_roles_are_enforced(c):
    f = login(c, "farmer@dhancheck.demo")
    assert c.get("/api/admin/summary", headers=f).json()["detail"] == "forbidden"
    assert c.get("/api/area/summary", headers=f).json()["detail"] == "forbidden"
    assert c.get("/api/officer/me", headers=f).json()["detail"] == "forbidden"
    o = login(c, "officer1@dhancheck.demo")
    assert c.post("/api/bookings", json={"slot_id": 1}, headers=o).json()["detail"] == "farmer_only"
