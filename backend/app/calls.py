"""Live voice call between a farmer and the officer they booked (docs/API_CONTRACT.md section 9).

Audio only, peer to peer (WebRTC). This server is just a mailbox for the connection-setup messages: it never receives,
relays or records audio, and there is no video and no transcript. Phones poll the mailbox about once a second.

Rules
* A call needs a CONFIRMED (paid; sandbox payments count) booking and only its farmer and the officer who owns the slot may use it.
* The window opens 10 minutes before the slot starts and closes 60 minutes after it starts. In demo mode (or DHAN_CALL_ANYTIME=1)
  the time window is off, so a demo slot booked for tomorrow can be called now; the booking must still be confirmed.
* The OFFICER always makes the offer. A new `hello` means "I just (re)joined": it wipes the earlier setup messages so a reload starts clean.
* STUN: DHAN_ICE_STUN (default Google's public server: the phone's address is shown to it). Without a TURN relay many mobile networks
  (carrier NAT) cannot connect directly. TURN: DHAN_TURN_URLS + DHAN_TURN_SECRET (coturn `use-auth-secret`): short-lived
  credentials are handed only to people who have a confirmed booking; DHAN_ICE_RELAY_ONLY=1 then forces every call through the
  relay so the two phones never see each other's address. The secret is never sent to anyone.
"""
import base64
import hashlib
import hmac
import json
import os
import time
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import delete, select

from .accounts import current_user, get_db, limit
from .db import Booking, CallPresence, CallSignal, Slot, as_utc, iso, utcnow

router = APIRouter(prefix="/api")

OPEN_BEFORE = timedelta(minutes=10)
CLOSE_AFTER = timedelta(minutes=60)
PRESENT_FOR = timedelta(seconds=8)       # the other phone counts as "on the call screen" if it polled this recently
KEEP = timedelta(hours=2)                # setup messages older than this are deleted
MAX_DATA = 8 * 1024
CRED_TTL = 3600
RATE = (240, 60)                         # per person, per minute: a poll a second plus bursts of ICE candidates


def now():
    return utcnow()


def unix_now():
    return time.time()


def anytime(request):
    """The time window is off in demo mode, or when DHAN_CALL_ANYTIME=1; DHAN_CALL_ANYTIME=0 turns it on even in demo mode."""
    v = os.getenv("DHAN_CALL_ANYTIME")
    return v == "1" if v in ("0", "1") else bool(request.app.state.settings.demo)


def _party(db, user, bid):
    """The booking and which side `user` is on. Anyone else gets 404 (the booking's existence is not revealed)."""
    b = db.get(Booking, bid)
    if b:
        if user.role == "farmer" and b.user_id == user.id:
            return b, "farmer"
        if user.role == "officer" and user.officer and user.officer.status == "approved" and b.slot.officer_id == user.officer.id:
            return b, "officer"
    raise HTTPException(404, "booking_not_found")


def _window(request, b):
    start = as_utc(b.slot.starts_at)
    opens, closes = start - OPEN_BEFORE, start + CLOSE_AFTER
    relaxed = anytime(request)
    if b.status != "confirmed":
        reason = "closed_not_confirmed"
    elif relaxed:
        reason = "ok"
    else:
        t = now()
        reason = "too_early" if t < opens else "too_late" if t > closes else "ok"
    return {"allowed": reason == "ok", "reason": reason, "opens_at": iso(opens), "closes_at": iso(closes), "window_relaxed": relaxed}


def _touch(db, bid, role):
    row = db.scalar(select(CallPresence).where(CallPresence.booking_id == bid, CallPresence.role == role))
    if row:
        row.seen_at = now()
    else:
        db.add(CallPresence(booking_id=bid, role=role, seen_at=now()))
    db.flush()


def _present(db, bid, role):
    row = db.scalar(select(CallPresence).where(CallPresence.booking_id == bid, CallPresence.role == role))
    return bool(row and now() - as_utc(row.seen_at) <= PRESENT_FOR)


def _rate(request, user, kind):
    key = f"call-{kind}:{user.id}"
    limit(request, key, *RATE)
    request.app.state.limiter.hit(key, RATE[1])


def _other(role):
    return "officer" if role == "farmer" else "farmer"


# ---------------- ICE servers ----------------

def _eligible_for_relay(db, user):
    """Relay credentials cost bandwidth, so only people with a confirmed booking get them."""
    if user.role == "farmer":
        q = select(Booking.id).where(Booking.user_id == user.id, Booking.status == "confirmed")
    elif user.role == "officer" and user.officer and user.officer.status == "approved":
        q = select(Booking.id).join(Slot, Booking.slot_id == Slot.id).where(Slot.officer_id == user.officer.id, Booking.status == "confirmed")
    else:
        return False
    return db.scalar(q.limit(1)) is not None


def turn_credentials(secret, user_id, ttl=CRED_TTL, at=None):
    """coturn `use-auth-secret` style: username = expiry:user, credential = base64(HMAC-SHA1(secret, username))."""
    username = f"{int(at if at is not None else unix_now()) + ttl}:{user_id}"
    credential = base64.b64encode(hmac.new(secret.encode(), username.encode(), hashlib.sha1).digest()).decode()
    return username, credential


def _csv(v):
    return [x.strip() for x in (v or "").split(",") if x.strip()]


@router.get("/calls/ice")
def ice(request: Request, user=Depends(current_user), db=Depends(get_db)):
    stun = _csv(os.getenv("DHAN_ICE_STUN", "stun:stun.l.google.com:19302"))
    servers = [{"urls": stun}] if stun else []
    turn_urls, secret = _csv(os.getenv("DHAN_TURN_URLS")), os.getenv("DHAN_TURN_SECRET")
    has_relay = bool(turn_urls and secret)
    relay_on = False
    if has_relay and _eligible_for_relay(db, user):
        username, credential = turn_credentials(secret, user.id)
        servers.append({"urls": turn_urls, "username": username, "credential": credential})
        relay_on = True
    relay_only = relay_on and os.getenv("DHAN_ICE_RELAY_ONLY") == "1"
    mode = "relay_only" if relay_only else "stun_and_relay" if relay_on else "stun_only" if stun else "none"
    note = {"relay_only": "Every call goes through our relay server; the two phones cannot see each other's address.",
            "stun_and_relay": "Direct connection first, our relay server as a fallback.",
            "stun_only": "Direct connection only. Without a relay server, some mobile networks cannot connect.",
            "none": "No connection helper is set: only phones on the same network can connect."}[mode]
    return {"ice_servers": servers, "relay_only": relay_only, "mode": mode, "ttl_seconds": CRED_TTL, "note": note}


# ---------------- state, presence, signalling ----------------

@router.get("/bookings/{bid}/call")
def call_state(bid: int, request: Request, user=Depends(current_user), db=Depends(get_db)):
    b, role = _party(db, user, bid)
    farmer_shared = bool(b.share_identity and b.user)
    return {**_window(request, b), "role": role, "other_present": _present(db, bid, _other(role)),
            "farmer_label": b.user.name if farmer_shared else f"Farmer #{b.id}",
            "officer_label": b.slot.officer.user.name,
            "slot": {"id": b.slot.id, "starts_at": iso(b.slot.starts_at), "duration_min": b.slot.duration_min}}


class SignalIn(BaseModel):
    type: Literal["hello", "offer", "answer", "candidate", "bye"]
    data: dict | None = None


@router.post("/bookings/{bid}/call/signal", status_code=201)
def send_signal(bid: int, body: SignalIn, request: Request, user=Depends(current_user), db=Depends(get_db)):
    _rate(request, user, "post")
    b, role = _party(db, user, bid)
    if not _window(request, b)["allowed"]:
        raise HTTPException(403, "call_closed")
    data = body.data or {}
    payload = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
    if len(payload.encode()) > MAX_DATA:
        raise HTTPException(413, "signal_too_large")
    if body.type in ("offer", "answer"):
        if (body.type == "offer") != (role == "officer") or not isinstance(data.get("sdp"), str):
            raise HTTPException(422, "bad_signal")          # only the officer offers, only the farmer answers
    t = now()
    db.execute(delete(CallSignal).where(CallSignal.created_at < t - KEEP))
    db.execute(delete(CallPresence).where(CallPresence.seen_at < t - KEEP))
    mine = CallSignal.booking_id == bid
    if body.type == "hello":            # a fresh start: forget the earlier setup, keep only the other side's own "hello"
        db.execute(delete(CallSignal).where(mine, ~((CallSignal.from_role == _other(role)) & (CallSignal.type == "hello"))))
    elif body.type == "bye":            # leaving: wipe the setup, leave one "bye" for the other side to read
        db.execute(delete(CallSignal).where(mine))
        db.execute(delete(CallPresence).where(CallPresence.booking_id == bid, CallPresence.role == role))
    row = CallSignal(booking_id=bid, from_role=role, type=body.type, payload=payload, created_at=t)
    db.add(row)
    if body.type != "bye":
        _touch(db, bid, role)
    db.commit()
    return {"id": row.id}


@router.get("/bookings/{bid}/call/signal")
def read_signals(bid: int, request: Request, after: int = Query(0, ge=0), user=Depends(current_user), db=Depends(get_db)):
    _rate(request, user, "poll")
    b, role = _party(db, user, bid)
    if not _window(request, b)["allowed"]:
        raise HTTPException(403, "call_closed")
    _touch(db, bid, role)
    rows = db.scalars(select(CallSignal).where(CallSignal.booking_id == bid, CallSignal.id > after, CallSignal.from_role != role)
                      .order_by(CallSignal.id).limit(100)).all()
    db.commit()
    return {"items": [{"id": r.id, "type": r.type, "data": json.loads(r.payload)} for r in rows],
            "last_id": max([after] + [r.id for r in rows]), "other_present": _present(db, bid, _other(role))}
