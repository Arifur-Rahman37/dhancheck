import threading
import time
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from backend.app.db import Booking, Slot, as_utc, utcnow
from backend.app.marketplace import split_fee
from tests.platform_helpers import login, make_app, register


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("DHAN_SECRET", "test-secret-that-is-long-enough-32-bytes!!")
    return make_app(tmp_path)


@pytest.fixture
def c(app):
    with TestClient(app) as c:
        yield c


def first_slot(c, officer_id=1):
    return c.get(f"/api/officers/{officer_id}/slots").json()[0]


def book(c, h, slot_id, **case):
    return c.post("/api/bookings", json={"slot_id": slot_id, "case": case}, headers=h)


# ---------- officers: apply / approve / list / match ----------

APPLY = {"name": "Dr New", "email": "new.officer@x.com", "password": "Officer123", "upazila": "Savar", "languages": ["bn"],
         "specialties": ["Blast"], "experience_years": 4, "bio": "hi", "fee_bdt": 250}


def test_apply_pending_then_approve(c):
    assert c.post("/api/officers/apply", json=APPLY).json() == {"ok": True, "status": "pending"}
    assert c.post("/api/officers/apply", json=APPLY).json()["detail"] == "email_taken"
    h = login(c, "new.officer@x.com", "Officer123")
    me = c.get("/api/officer/me", headers=h).json()
    assert me["status"] == "pending"
    assert c.get("/api/officer/slots", headers=h).json()["detail"] == "not_approved"
    names = [o["name"] for o in c.get("/api/officers").json()]
    assert "Dr New" not in names
    admin = login(c, "admin@dhancheck.demo")
    apps = c.get("/api/admin/applications", headers=admin).json()
    oid = next(a["officer"]["id"] for a in apps if a["email"] == "new.officer@x.com")
    assert c.post(f"/api/admin/officers/{oid}/approve", headers=admin).json()["status"] == "approved"
    assert "Dr New" in [o["name"] for o in c.get("/api/officers").json()]
    assert c.get("/api/officer/slots", headers=h).status_code == 200


def test_reject_keeps_officer_hidden(c):
    c.post("/api/officers/apply", json=APPLY)
    admin = login(c, "admin@dhancheck.demo")
    oid = c.get("/api/admin/applications?status=pending", headers=admin).json()[-1]["officer"]["id"]
    assert c.post(f"/api/admin/officers/{oid}/reject", json={"reason": "no licence"}, headers=admin).json()["status"] == "rejected"
    assert "Dr New" not in [o["name"] for o in c.get("/api/officers").json()]
    h = login(c, "new.officer@x.com", "Officer123")
    assert c.get("/api/officer/me", headers=h).json()["reject_reason"] == "no licence"


def test_apply_validation(c):
    assert c.post("/api/officers/apply", json={**APPLY, "specialties": ["Cancer"]}).json()["detail"] == "bad_disease"
    assert c.post("/api/officers/apply", json={**APPLY, "languages": ["fr"]}).json()["detail"] == "bad_language"
    assert c.post("/api/officers/apply", json={**APPLY, "fee_bdt": 99999}).status_code == 422


def test_officer_list_filters(c):
    assert len(c.get("/api/officers").json()) == 4          # the pending demo officer is not listed
    assert all("Tungro" in o["specialties"] for o in c.get("/api/officers?disease=Tungro").json())
    assert all("en" in o["languages"] for o in c.get("/api/officers?language=en").json())
    assert [o["upazila"] for o in c.get("/api/officers?upazila=Dhamrai").json()] == ["Dhamrai"]


def test_match_ranking_and_reasons(c):
    r = c.get("/api/officers/match?disease=Blast&language=bn&upazila=Savar").json()
    top = r[0]
    assert top["officer"]["upazila"] == "Savar" and top["score"] > r[-1]["score"]
    assert {x["code"] for x in top["reasons"]} >= {"disease_experience", "language_match", "same_upazila"}
    assert all(0 <= x["score"] <= 100 for x in r)
    assert all(x["en"] and x["bn"] for x in top["reasons"])
    assert [x["score"] for x in r] == sorted((x["score"] for x in r), reverse=True)


# ---------- slots ----------

def test_officer_slots_overlap_past_delete(c):
    h = login(c, "officer2@dhancheck.demo")
    t = (utcnow() + timedelta(days=30)).replace(hour=3, minute=0, second=0, microsecond=0)
    r = c.post("/api/officer/slots", json={"starts_at": t.isoformat()}, headers=h)
    assert r.status_code == 201
    sid = r.json()[0]["id"]
    assert c.post("/api/officer/slots", json={"starts_at": (t + timedelta(minutes=10)).isoformat()}, headers=h).json()["detail"] == "slot_overlap"
    assert c.post("/api/officer/slots", json={"starts_at": (utcnow() - timedelta(hours=1)).isoformat()}, headers=h).json()["detail"] == "slot_in_past"
    assert c.post("/api/officer/slots", json={"starts_at_list": [(t + timedelta(hours=2)).isoformat(), (t + timedelta(hours=3)).isoformat()]}, headers=h).status_code == 201
    assert c.delete(f"/api/officer/slots/{sid}", headers=h).status_code == 204
    assert sid not in [s["id"] for s in c.get("/api/officer/slots", headers=h).json()]


def test_cannot_remove_booked_slot(c):
    f, _ = register(c, "bk@x.com")
    s = first_slot(c, 1)
    assert book(c, f, s["id"]).status_code == 201
    o = login(c, "officer1@dhancheck.demo")
    assert c.delete(f"/api/officer/slots/{s['id']}", headers=o).json()["detail"] == "slot_not_free"
    assert {x["id"]: x["state"] for x in c.get("/api/officer/slots", headers=o).json()}[s["id"]] == "held"


# ---------- booking, hold, pay, expiry, cancel ----------

def test_booking_hold_then_pay(c):
    f, _ = register(c, "pay@x.com")
    s = first_slot(c)
    b = book(c, f, s["id"], disease="Blast", note="spots", share_identity=False).json()
    assert b["status"] == "pending_payment" and b["hold_expires_at"] and b["payment"]["status"] == "pending"
    assert b["platform_fee_bdt"] + b["officer_amount_bdt"] == b["amount_bdt"] == 300
    assert s["id"] not in [x["id"] for x in c.get("/api/officers/1/slots").json()]       # held = not offered
    r = c.post(f"/api/payments/{b['payment']['id']}/sandbox", json={"outcome": "success", "method": "bkash"}, headers=f).json()
    assert r["status"] == "confirmed" and r["payment"]["status"] == "paid" and r["hold_expires_at"] is None
    assert c.post(f"/api/payments/{b['payment']['id']}/sandbox", json={"outcome": "success"}, headers=f).json()["detail"] == "already_paid"
    assert [x["id"] for x in c.get("/api/bookings", headers=f).json()] == [b["id"]]
    assert c.get(f"/api/bookings/{b['id']}", headers=f).json()["status"] == "confirmed"


def test_failed_payment_can_retry_while_held(c):
    f, _ = register(c, "retry@x.com")
    b = book(c, f, first_slot(c)["id"]).json()
    r = c.post(f"/api/payments/{b['payment']['id']}/sandbox", json={"outcome": "failure", "method": "card"}, headers=f).json()
    assert r["status"] == "pending_payment" and r["payment"]["status"] == "failed"
    r = c.post(f"/api/payments/{b['payment']['id']}/sandbox", json={"outcome": "success", "method": "nagad"}, headers=f).json()
    assert r["status"] == "confirmed" and r["payment"]["method"] == "nagad"


def test_second_farmer_cannot_take_the_same_slot(c):
    a, _ = register(c, "a1@x.com")
    b, _ = register(c, "b1@x.com")
    s = first_slot(c)
    assert book(c, a, s["id"]).status_code == 201
    assert book(c, b, s["id"]).json()["detail"] == "slot_taken"


def test_expired_hold_releases_slot(c, app):
    a, _ = register(c, "e1@x.com")
    b2, _ = register(c, "e2@x.com")
    s = first_slot(c)
    bk = book(c, a, s["id"]).json()
    app.state.settings.hold_minutes = 0
    time.sleep(0.05)
    assert s["id"] in [x["id"] for x in c.get("/api/officers/1/slots").json()]
    assert c.post(f"/api/payments/{bk['payment']['id']}/sandbox", json={"outcome": "success"}, headers=a).json()["detail"] == "hold_expired"
    assert c.get(f"/api/bookings/{bk['id']}", headers=a).json()["status"] == "expired"
    app.state.settings.hold_minutes = 10
    assert book(c, b2, s["id"]).status_code == 201


def test_concurrent_requests_never_double_book(tmp_path, monkeypatch):
    monkeypatch.setenv("DHAN_SECRET", "test-secret-that-is-long-enough-32-bytes!!")
    app = make_app(tmp_path)
    with TestClient(app) as c:
        heads = [register(c, f"cc{i}@x.com")[0] for i in range(8)]
        slot = first_slot(c)["id"]
        codes = []

        def go(h):
            with TestClient(app) as cc:
                codes.append(book(cc, h, slot).status_code)
        ts = [threading.Thread(target=go, args=(h,)) for h in heads]
        [t.start() for t in ts]
        [t.join() for t in ts]
    assert sorted(codes).count(201) == 1 and set(codes) <= {201, 409}
    with app.state.session_factory() as db:
        assert db.query(Booking).filter(Booking.slot_id == slot, Booking.status.in_(["pending_payment", "confirmed"])).count() == 1


def test_cancel_pending_frees_slot_and_confirmed_refunds(c):
    f, _ = register(c, "cn@x.com")
    s1, s2 = c.get("/api/officers/1/slots").json()[:2]
    b1 = book(c, f, s1["id"]).json()
    assert c.post(f"/api/bookings/{b1['id']}/cancel", headers=f).json()["status"] == "cancelled"
    assert s1["id"] in [x["id"] for x in c.get("/api/officers/1/slots").json()]
    b2 = book(c, f, s2["id"]).json()
    c.post(f"/api/payments/{b2['payment']['id']}/sandbox", json={"outcome": "success"}, headers=f)
    r = c.post(f"/api/bookings/{b2['id']}/cancel", headers=f).json()
    assert r["status"] == "cancelled" and r["payment"]["status"] == "refunded"
    assert c.post(f"/api/bookings/{b2['id']}/cancel", headers=f).json()["detail"] == "cannot_cancel"


def test_cancel_too_late(c, app):
    f, _ = register(c, "late@x.com")
    s = first_slot(c)
    b = book(c, f, s["id"]).json()
    c.post(f"/api/payments/{b['payment']['id']}/sandbox", json={"outcome": "success"}, headers=f)
    with app.state.session_factory() as db:
        db.get(Slot, s["id"]).starts_at = utcnow() + timedelta(hours=1)
        db.commit()
    assert c.post(f"/api/bookings/{b['id']}/cancel", headers=f).json()["detail"] == "too_late_to_cancel"


def test_booking_input_checks(c):
    f, _ = register(c, "in@x.com")
    assert book(c, f, 999999).json()["detail"] == "slot_not_found"
    assert book(c, f, first_slot(c)["id"], disease="Cancer").json()["detail"] == "bad_disease"
    assert c.post("/api/bookings", json={"slot_id": 1}).status_code == 401
    other, _ = register(c, "in2@x.com")
    b = book(c, f, first_slot(c)["id"]).json()
    assert c.get(f"/api/bookings/{b['id']}", headers=other).status_code == 404
    assert c.post(f"/api/payments/{b['payment']['id']}/sandbox", json={"outcome": "success"}, headers=other).status_code == 404


@pytest.mark.parametrize("rate", [0, 0.05, 0.1, 0.15, 0.333])
def test_commission_always_adds_up(rate):
    for amount in range(0, 5001, 37):
        fee, net = split_fee(amount, rate)
        assert fee + net == amount and fee >= 0 and net >= 0


# ---------- privacy of the farmer's identity ----------

def test_identity_hidden_unless_shared(c):
    f1, _ = register(c, "secret.farmer@x.com")
    f2, _ = register(c, "shared.farmer@x.com")
    s1, s2 = c.get("/api/officers/1/slots").json()[:2]
    for h, s, share in ((f1, s1, False), (f2, s2, True)):
        b = book(c, h, s["id"], disease="Blast", share_identity=share).json()
        c.post(f"/api/payments/{b['payment']['id']}/sandbox", json={"outcome": "success"}, headers=h)
    o = login(c, "officer1@dhancheck.demo")
    sessions = c.get("/api/officer/sessions", headers=o).json()
    mine = {s["farmer"]["identity_shared"]: s for s in sessions}
    assert mine[False]["farmer"]["name"] is None and mine[False]["farmer"]["email"] is None
    assert mine[False]["farmer"]["display"].startswith("Farmer #")
    assert mine[True]["farmer"]["email"] == "shared.farmer@x.com"
    assert "secret.farmer" not in c.get("/api/officer/sessions", headers=o).text
    assert "photo" not in c.get("/api/officer/sessions", headers=o).text.lower()


def test_earnings_and_revenue_add_up(c):
    f, _ = register(c, "money@x.com")
    b = book(c, f, first_slot(c)["id"]).json()
    c.post(f"/api/payments/{b['payment']['id']}/sandbox", json={"outcome": "success"}, headers=f)
    o = login(c, "officer1@dhancheck.demo")
    e = c.get("/api/officer/earnings", headers=o).json()
    assert e["paid_sessions"] == 2 and e["gross_bdt"] == 600 and e["commission_bdt"] == 60 and e["net_bdt"] == 540
    rev = c.get("/api/admin/revenue", headers=login(c, "admin@dhancheck.demo")).json()
    assert rev["paid_bookings"] == 2 and rev["gross_bdt"] == rev["commission_bdt"] + rev["officers_bdt"] and rev["simulated_payments"]


def test_deleting_account_keeps_paid_booking_anonymised(c):
    f, _ = register(c, "gone@x.com")
    b = book(c, f, first_slot(c)["id"]).json()
    c.post(f"/api/payments/{b['payment']['id']}/sandbox", json={"outcome": "success"}, headers=f)
    assert c.request("DELETE", "/api/me", json={"password": "Farmer123"}, headers=f).status_code == 204
    o = login(c, "officer1@dhancheck.demo")
    s = [x for x in c.get("/api/officer/sessions", headers=o).json() if x["booking_id"] == b["id"]]
    assert s and "gone@x.com" not in str(s)
