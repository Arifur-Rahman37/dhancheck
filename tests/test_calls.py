"""Live voice call: who may call, when, and the setup-message mailbox (backend/app/calls.py). Audio never touches the server."""
import base64
import hashlib
import hmac
import json
import time
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from backend.app import calls
from backend.app.db import CallPresence, CallSignal, Slot, utcnow
from tests.platform_helpers import login, make_app, register

SDP = {"type": "offer", "sdp": "v=0\r\no=- 1 2 IN IP4 127.0.0.1\r\n"}


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("DHAN_SECRET", "test-secret-that-is-long-enough-32-bytes!!")
    for k in ("DHAN_CALL_ANYTIME", "DHAN_ICE_STUN", "DHAN_TURN_URLS", "DHAN_TURN_SECRET", "DHAN_ICE_RELAY_ONLY"):
        monkeypatch.delenv(k, raising=False)
    return make_app(tmp_path)


@pytest.fixture
def c(app):
    with TestClient(app) as c:
        yield c


def pay(c, h, b):
    r = c.post(f"/api/payments/{b['payment']['id']}/sandbox", json={"outcome": "success"}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def setup(c, paid=True, email="caller@x.com", **case):
    fh, _ = register(c, email)
    oh = login(c, "officer1@dhancheck.demo")
    oid = c.get("/api/officer/me", headers=oh).json()["officer"]["id"]
    slot = c.get(f"/api/officers/{oid}/slots").json()[0]
    b = c.post("/api/bookings", json={"slot_id": slot["id"], "case": case}, headers=fh).json()
    if paid:
        pay(c, fh, b)
    return fh, oh, b, slot


def move_slot(app, slot_id, delta):
    with app.state.session_factory() as db:
        db.get(Slot, slot_id).starts_at = utcnow() + delta
        db.commit()


def state(c, h, bid):
    r = c.get(f"/api/bookings/{bid}/call", headers=h)
    return r.json() if r.status_code == 200 else r


def send(c, h, bid, type_, data=None):
    return c.post(f"/api/bookings/{bid}/call/signal", json={"type": type_, "data": data}, headers=h)


def poll(c, h, bid, after=0):
    r = c.get(f"/api/bookings/{bid}/call/signal", params={"after": after}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def kinds(res):
    return [i["type"] for i in res["items"]]


# ---------- window ----------

def test_window_opens_10_minutes_before_and_closes_60_after(c, app, monkeypatch):
    monkeypatch.setenv("DHAN_CALL_ANYTIME", "0")
    fh, oh, b, slot = setup(c)
    for delta, reason in [(timedelta(minutes=11), "too_early"), (timedelta(minutes=9), "ok"), (timedelta(minutes=-59), "ok"),
                          (timedelta(minutes=-61), "too_late")]:
        move_slot(app, slot["id"], delta)
        s = state(c, fh, b["id"])
        assert (s["reason"], s["allowed"], s["window_relaxed"]) == (reason, reason == "ok", False), delta
        assert state(c, oh, b["id"])["reason"] == reason
    s = state(c, fh, b["id"])
    assert s["opens_at"] and s["closes_at"] and s["opens_at"] < s["closes_at"]
    assert send(c, fh, b["id"], "hello").status_code == 403 and send(c, fh, b["id"], "hello").json()["detail"] == "call_closed"
    assert c.get(f"/api/bookings/{b['id']}/call/signal", headers=oh).json()["detail"] == "call_closed"
    move_slot(app, slot["id"], timedelta(minutes=5))
    assert send(c, fh, b["id"], "hello").status_code == 201


def test_demo_mode_switches_the_window_off_but_not_the_payment(c, app):
    fh, oh, b, slot = setup(c, paid=False)
    s = state(c, fh, b["id"])
    assert (s["allowed"], s["reason"]) == (False, "closed_not_confirmed")
    assert send(c, fh, b["id"], "hello").status_code == 403
    pay(c, fh, b)
    move_slot(app, slot["id"], timedelta(days=3))
    s = state(c, fh, b["id"])
    assert (s["allowed"], s["reason"], s["window_relaxed"]) == (True, "ok", True)
    assert send(c, fh, b["id"], "hello").status_code == 201


def test_env_zero_turns_the_window_on_even_in_demo_mode(c, app, monkeypatch):
    fh, oh, b, slot = setup(c)
    move_slot(app, slot["id"], timedelta(days=3))
    assert state(c, fh, b["id"])["allowed"] is True
    monkeypatch.setenv("DHAN_CALL_ANYTIME", "0")
    assert state(c, fh, b["id"])["reason"] == "too_early"


def test_cancelled_booking_cannot_call(c, app):
    fh, oh, b, slot = setup(c)
    move_slot(app, slot["id"], timedelta(days=3))
    assert c.post(f"/api/bookings/{b['id']}/cancel", headers=fh).status_code == 200
    s = state(c, fh, b["id"])
    assert (s["allowed"], s["reason"]) == (False, "closed_not_confirmed")
    assert send(c, oh, b["id"], "hello").status_code == 403


# ---------- who ----------

def test_only_the_booked_farmer_and_the_slot_officer(c):
    fh, oh, b, slot = setup(c)
    bid = b["id"]
    assert state(c, fh, bid)["role"] == "farmer" and state(c, oh, bid)["role"] == "officer"
    stranger, _ = register(c, "stranger@x.com")
    other_officer = login(c, "officer2@dhancheck.demo")
    admin = login(c, "admin@dhancheck.demo")
    for h in (stranger, other_officer, admin):
        assert c.get(f"/api/bookings/{bid}/call", headers=h).status_code == 404
        assert send(c, h, bid, "hello").status_code == 404
        assert c.get(f"/api/bookings/{bid}/call/signal", headers=h).status_code == 404
    assert c.get(f"/api/bookings/{bid}/call").status_code == 401
    assert c.get("/api/bookings/99999/call", headers=fh).status_code == 404
    pending = login(c, "officer.pending@dhancheck.demo")
    assert c.get(f"/api/bookings/{bid}/call", headers=pending).status_code == 404


def test_labels_follow_the_existing_privacy_rule(c):
    fh, oh, b, slot = setup(c)
    s_off, s_far = state(c, oh, b["id"]), state(c, fh, b["id"])
    assert s_off["farmer_label"] == f"Farmer #{b['id']}" and "caller" not in json.dumps(s_off)
    assert s_far["officer_label"]
    assert s_off["slot"]["id"] == slot["id"]


def test_shared_identity_shows_the_farmer_name(c):
    fh, _ = register(c, "sharer@x.com")
    oh = login(c, "officer1@dhancheck.demo")
    oid = c.get("/api/officer/me", headers=oh).json()["officer"]["id"]
    slot = c.get(f"/api/officers/{oid}/slots").json()[0]
    b = c.post("/api/bookings", json={"slot_id": slot["id"], "case": {"share_identity": True}}, headers=fh).json()
    pay(c, fh, b)
    assert state(c, oh, b["id"])["farmer_label"] == "sharer"


# ---------- the mailbox ----------

def test_negotiation_both_ways_and_only_the_other_partys_messages(c):
    fh, oh, b, _ = setup(c)
    bid = b["id"]
    assert send(c, fh, bid, "hello").status_code == 201
    r = poll(c, oh, bid)
    assert kinds(r) == ["hello"] and r["other_present"] is True
    assert kinds(poll(c, fh, bid)) == []                                  # my own hello does not come back to me
    assert send(c, oh, bid, "hello").status_code == 201
    off = send(c, oh, bid, "offer", SDP).json()["id"]
    assert send(c, oh, bid, "candidate", {"candidate": "candidate:1 1 udp 1 10.0.0.1 5000 typ host", "sdpMid": "0"}).status_code == 201
    r = poll(c, fh, bid)
    assert kinds(r) == ["hello", "offer", "candidate"] and r["items"][1]["data"] == SDP and r["items"][1]["id"] == off
    assert send(c, fh, bid, "answer", {"type": "answer", "sdp": "v=0\r\n"}).status_code == 201
    later = poll(c, fh, bid, after=r["last_id"])
    assert later["items"] == [] and later["last_id"] == r["last_id"]
    assert kinds(poll(c, oh, bid, after=0)) == ["hello", "answer"]        # officer sees the farmer's hello and answer, nothing of its own
    new = poll(c, oh, bid, after=off)
    assert kinds(new) == ["answer"]
    assert send(c, fh, bid, "candidate", {"candidate": "c2"}).status_code == 201
    assert kinds(poll(c, oh, bid, after=new["last_id"])) == ["candidate"]


def test_only_the_officer_offers_and_only_the_farmer_answers(c):
    fh, oh, b, _ = setup(c)
    bid = b["id"]
    assert send(c, fh, bid, "offer", SDP).json()["detail"] == "bad_signal"
    assert send(c, oh, bid, "answer", SDP).json()["detail"] == "bad_signal"
    assert send(c, oh, bid, "offer", {"type": "offer"}).json()["detail"] == "bad_signal"       # no sdp
    assert send(c, oh, bid, "offer", {"sdp": 5}).json()["detail"] == "bad_signal"


def test_validation_of_type_and_size(c):
    fh, oh, b, _ = setup(c)
    bid = b["id"]
    assert send(c, fh, bid, "ring").status_code == 422
    assert c.post(f"/api/bookings/{bid}/call/signal", json={"type": "candidate", "data": "x"}, headers=fh).status_code == 422
    assert c.post(f"/api/bookings/{bid}/call/signal", json={"type": "candidate", "data": [1]}, headers=fh).status_code == 422
    assert send(c, fh, bid, "candidate", {"candidate": "x" * 9000}).status_code == 413
    assert send(c, fh, bid, "candidate", {"candidate": "x" * 7000}).status_code == 201
    assert send(c, fh, bid, "hello").status_code == 201                    # no data at all is fine
    assert c.get(f"/api/bookings/{bid}/call/signal?after=-1", headers=fh).status_code == 422


def test_a_new_hello_starts_clean_but_keeps_the_other_sides_hello(c):
    fh, oh, b, _ = setup(c)
    bid = b["id"]
    send(c, fh, bid, "hello"); send(c, oh, bid, "hello"); send(c, oh, bid, "offer", SDP)
    send(c, fh, bid, "answer", {"sdp": "a"}); send(c, fh, bid, "candidate", {"candidate": "f"}); send(c, oh, bid, "candidate", {"candidate": "o"})
    send(c, fh, bid, "hello")                                              # the farmer reloads the page
    assert kinds(poll(c, oh, bid)) == ["hello"]                            # the old answer and candidate are gone
    assert kinds(poll(c, fh, bid)) == ["hello"]                            # only the officer's own hello is left for the farmer
    send(c, oh, bid, "offer", SDP)                                         # the officer re-offers
    assert kinds(poll(c, fh, bid)) == ["hello", "offer"]


def test_bye_wipes_the_setup_and_leaves_one_bye(c):
    fh, oh, b, _ = setup(c)
    bid = b["id"]
    send(c, fh, bid, "hello"); send(c, oh, bid, "hello"); send(c, oh, bid, "offer", SDP); send(c, oh, bid, "candidate", {"candidate": "o"})
    poll(c, oh, bid)
    assert state(c, fh, bid)["other_present"] is True
    assert send(c, oh, bid, "bye").status_code == 201
    r = poll(c, fh, bid)
    assert kinds(r) == ["bye"]
    assert state(c, fh, bid)["other_present"] is False                     # the officer left at once, no waiting for the timeout
    send(c, fh, bid, "hello")                                              # the farmer comes back: the old bye is cleared
    assert kinds(poll(c, oh, bid)) == ["hello"]


def test_a_bye_is_delivered_to_a_phone_that_already_polled_past_the_old_ids(c):
    """Regression: a bye wipes the table, and a reused id (1) was lower than the other phone's cursor, so it never arrived."""
    fh, oh, b, _ = setup(c)
    bid = b["id"]
    for _ in range(4):
        send(c, oh, bid, "candidate", {"candidate": "o"})
    send(c, oh, bid, "offer", SDP)
    last = poll(c, fh, bid)["last_id"]
    assert last >= 5
    send(c, oh, bid, "bye")
    r = poll(c, fh, bid, after=last)
    assert kinds(r) == ["bye"] and r["last_id"] > last


def test_presence_lasts_8_seconds(c, monkeypatch):
    fh, oh, b, _ = setup(c)
    bid = b["id"]
    assert state(c, oh, bid)["other_present"] is False
    poll(c, fh, bid)
    t0 = utcnow()
    assert state(c, oh, bid)["other_present"] is True
    monkeypatch.setattr(calls, "now", lambda: t0 + timedelta(seconds=5))
    assert state(c, oh, bid)["other_present"] is True
    monkeypatch.setattr(calls, "now", lambda: t0 + timedelta(seconds=10))
    assert state(c, oh, bid)["other_present"] is False
    assert poll(c, oh, bid)["other_present"] is False


def test_old_setup_messages_are_pruned_on_write(c, app):
    fh, oh, b, _ = setup(c)
    with app.state.session_factory() as db:
        db.add(CallSignal(booking_id=b["id"], from_role="officer", type="candidate", payload="{}", created_at=utcnow() - timedelta(hours=3)))
        db.add(CallPresence(booking_id=b["id"], role="officer", seen_at=utcnow() - timedelta(hours=3)))
        db.commit()
    send(c, fh, b["id"], "candidate", {"candidate": "x"})
    with app.state.session_factory() as db:
        assert db.query(CallSignal).count() == 1 and db.query(CallPresence).count() == 1       # the farmer's own presence row only


def test_nothing_but_json_setup_messages_is_stored(c, app):
    fh, oh, b, _ = setup(c)
    send(c, oh, b["id"], "offer", SDP)
    with app.state.session_factory() as db:
        cols = {col.name for col in CallSignal.__table__.columns}
        assert cols == {"id", "booking_id", "from_role", "type", "payload", "created_at"}           # no audio column
        assert db.query(CallSignal).one().payload == json.dumps(SDP, separators=(",", ":"))


def test_rate_limit(c):
    fh, oh, b, _ = setup(c)
    codes = [c.get(f"/api/bookings/{b['id']}/call/signal", headers=fh).status_code for _ in range(calls.RATE[0] + 1)]
    assert codes[:calls.RATE[0]] == [200] * calls.RATE[0] and codes[-1] == 429
    assert c.get(f"/api/bookings/{b['id']}/call/signal", headers=oh).status_code == 200            # the officer has their own allowance
    r = c.get(f"/api/bookings/{b['id']}/call/signal", headers=fh)
    assert r.json()["detail"] == "too_many_attempts" and int(r.headers["Retry-After"]) >= 1


# ---------- ICE servers ----------

def test_ice_default_is_one_stun_server_and_no_relay(c):
    fh, oh, b, _ = setup(c)
    r = c.get("/api/calls/ice", headers=fh).json()
    assert r["ice_servers"] == [{"urls": ["stun:stun.l.google.com:19302"]}]
    assert (r["relay_only"], r["mode"]) == (False, "stun_only") and "relay" in r["note"]
    assert c.get("/api/calls/ice").status_code == 401


def test_ice_stun_can_be_changed_or_switched_off(c, monkeypatch):
    fh, oh, b, _ = setup(c)
    monkeypatch.setenv("DHAN_ICE_STUN", "stun:a.example:3478, stun:b.example:3478")
    assert c.get("/api/calls/ice", headers=fh).json()["ice_servers"] == [{"urls": ["stun:a.example:3478", "stun:b.example:3478"]}]
    monkeypatch.setenv("DHAN_ICE_STUN", "")
    r = c.get("/api/calls/ice", headers=fh).json()
    assert r["ice_servers"] == [] and r["mode"] == "none"


def test_turn_credentials_are_short_lived_hmacs_and_the_secret_never_leaves(c, monkeypatch):
    secret = "turn-shared-secret-9f3a"
    monkeypatch.setenv("DHAN_TURN_URLS", "turn:relay.example:3478?transport=udp, turns:relay.example:5349")
    monkeypatch.setenv("DHAN_TURN_SECRET", secret)
    fh, oh, b, _ = setup(c)
    for h, who in ((fh, "farmer"), (oh, "officer")):
        raw = c.get("/api/calls/ice", headers=h)
        r = raw.json()
        assert secret not in raw.text
        turn = next(s for s in r["ice_servers"] if "credential" in s)
        assert turn["urls"] == ["turn:relay.example:3478?transport=udp", "turns:relay.example:5349"]
        expiry, uid = turn["username"].split(":")
        expected = base64.b64encode(hmac.new(secret.encode(), turn["username"].encode(), hashlib.sha1).digest()).decode()
        assert turn["credential"] == expected
        assert 3500 < int(expiry) - time.time() <= 3601, who
        assert (r["relay_only"], r["mode"]) == (False, "stun_and_relay")
    uid_f = c.get("/api/me", headers=fh).json()["id"]
    assert next(s for s in c.get("/api/calls/ice", headers=fh).json()["ice_servers"] if "credential" in s)["username"].endswith(f":{uid_f}")


def test_relay_credentials_only_for_people_with_a_confirmed_booking(c, monkeypatch):
    monkeypatch.setenv("DHAN_TURN_URLS", "turn:relay.example:3478")
    monkeypatch.setenv("DHAN_TURN_SECRET", "s3cret")
    monkeypatch.setenv("DHAN_ICE_RELAY_ONLY", "1")
    stranger, _ = register(c, "nobody@x.com")
    r = c.get("/api/calls/ice", headers=stranger).json()
    assert all("credential" not in s for s in r["ice_servers"]) and (r["relay_only"], r["mode"]) == (False, "stun_only")
    unpaid, _ = register(c, "unpaid@x.com")
    oh = login(c, "officer1@dhancheck.demo")
    oid = c.get("/api/officer/me", headers=oh).json()["officer"]["id"]
    slot = c.get(f"/api/officers/{oid}/slots").json()[0]
    c.post("/api/bookings", json={"slot_id": slot["id"], "case": {}}, headers=unpaid)
    assert all("credential" not in s for s in c.get("/api/calls/ice", headers=unpaid).json()["ice_servers"])


def test_relay_only_flag_needs_a_relay_and_a_confirmed_booking(c, monkeypatch):
    fh, oh, b, _ = setup(c)
    monkeypatch.setenv("DHAN_ICE_RELAY_ONLY", "1")
    r = c.get("/api/calls/ice", headers=fh).json()
    assert r["relay_only"] is False                                        # no TURN configured: the flag alone does nothing
    monkeypatch.setenv("DHAN_TURN_URLS", "turn:relay.example:3478")
    monkeypatch.setenv("DHAN_TURN_SECRET", "s3cret")
    r = c.get("/api/calls/ice", headers=fh).json()
    assert (r["relay_only"], r["mode"]) == (True, "relay_only")
    r = c.get("/api/calls/ice", headers=oh).json()
    assert r["relay_only"] is True
