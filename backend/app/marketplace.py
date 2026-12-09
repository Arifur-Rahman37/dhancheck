"""Booking an officer's time and the SIMULATED payment (docs/API_CONTRACT.md section 4).

No money moves and no card or phone numbers are collected. To go live, replace /payments/{id}/sandbox
with a real gateway (e.g. SSLCommerz or bKash) that redirects the farmer and confirms from its callback.
Rules: a slot is held for `hold_minutes`; two bookings for one slot are impossible (database-level unique
index); platform_fee + officer_amount == amount.
"""
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .accounts import get_db, require_role
from .areas import DISEASES
from .db import Booking, Payment, Slot, User, as_utc, iso, utcnow
from .officers import ACTIVE, release_expired

router = APIRouter(prefix="/api")
FARMER = require_role("farmer", code="farmer_only")


def split_fee(amount, rate):
    fee = round(amount * rate)
    return fee, amount - fee


def booking_json(b, hold_minutes):
    p, s = b.payment, b.slot
    o = s.officer
    return {"id": b.id, "status": b.status, "created_at": iso(b.created_at),
            "hold_expires_at": iso(as_utc(b.created_at) + timedelta(minutes=hold_minutes)) if b.status == "pending_payment" else None,
            "officer": {"id": o.id, "name": o.user.name, "upazila": o.user.upazila, "district": o.user.district},
            "slot": {"id": s.id, "starts_at": iso(s.starts_at), "duration_min": s.duration_min},
            "amount_bdt": p.amount_bdt, "platform_fee_bdt": p.platform_fee_bdt, "officer_amount_bdt": p.officer_amount_bdt,
            "payment": {"id": p.id, "status": p.status, "method": p.method},
            "case": {"disease": b.case_disease, "note": b.case_note, "share_identity": b.share_identity}}


class CaseIn(BaseModel):
    disease: str | None = None
    note: str | None = Field(None, max_length=500)
    share_identity: bool = False


class BookingIn(BaseModel):
    slot_id: int
    case: CaseIn = CaseIn()


class PayIn(BaseModel):
    outcome: Literal["success", "failure"]
    method: Literal["bkash", "nagad", "card"] = "bkash"


def _mine(db, user, bid):
    b = db.get(Booking, bid)
    if not b or b.user_id != user.id:
        raise HTTPException(404, "booking_not_found")
    return b


@router.post("/bookings", status_code=201)
def create_booking(body: BookingIn, request: Request, user: User = Depends(FARMER), db=Depends(get_db)):
    st = request.app.state.settings
    release_expired(db, st.hold_minutes)
    slot = db.get(Slot, body.slot_id)
    if not slot or slot.removed or slot.officer.status != "approved":
        raise HTTPException(404, "slot_not_found")
    if as_utc(slot.starts_at) <= utcnow():
        raise HTTPException(400, "slot_in_past")
    if body.case.disease is not None and body.case.disease not in DISEASES:
        raise HTTPException(422, "bad_disease")
    if db.scalar(select(Booking.id).where(Booking.slot_id == slot.id, Booking.status.in_(ACTIVE))):
        raise HTTPException(409, "slot_taken")
    fee, net = split_fee(slot.officer.fee_bdt, st.commission)
    b = Booking(user_id=user.id, slot_id=slot.id, case_disease=body.case.disease, case_note=(body.case.note or None),
                share_identity=body.case.share_identity)
    b.payment = Payment(amount_bdt=slot.officer.fee_bdt, platform_fee_bdt=fee, officer_amount_bdt=net)
    db.add(b)
    try:
        db.commit()           # the unique index decides if two requests race for the same slot
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "slot_taken")
    return booking_json(b, st.hold_minutes)


@router.post("/payments/{pid}/sandbox")
def sandbox_pay(pid: int, body: PayIn, request: Request, user: User = Depends(FARMER), db=Depends(get_db)):
    st = request.app.state.settings
    release_expired(db, st.hold_minutes)
    p = db.get(Payment, pid)
    if not p or p.booking.user_id != user.id:
        raise HTTPException(404, "payment_not_found")
    b = p.booking
    if b.status == "confirmed":
        raise HTTPException(409, "already_paid")
    if b.status != "pending_payment":
        raise HTTPException(410, "hold_expired")
    p.method = body.method
    if body.outcome == "success":
        p.status, p.paid_at, b.status = "paid", utcnow(), "confirmed"
    else:
        p.status = "failed"            # the farmer may try again until the hold runs out
    db.commit()
    return booking_json(b, st.hold_minutes)


@router.get("/bookings")
def my_bookings(request: Request, user: User = Depends(FARMER), db=Depends(get_db)):
    st = request.app.state.settings
    release_expired(db, st.hold_minutes)
    rows = db.scalars(select(Booking).where(Booking.user_id == user.id).order_by(Booking.created_at.desc(), Booking.id.desc())).all()
    return [booking_json(b, st.hold_minutes) for b in rows]


@router.get("/bookings/{bid}")
def get_booking(bid: int, request: Request, user: User = Depends(FARMER), db=Depends(get_db)):
    st = request.app.state.settings
    release_expired(db, st.hold_minutes)
    return booking_json(_mine(db, user, bid), st.hold_minutes)


@router.post("/bookings/{bid}/cancel")
def cancel(bid: int, request: Request, user: User = Depends(FARMER), db=Depends(get_db)):
    st = request.app.state.settings
    release_expired(db, st.hold_minutes)
    b = _mine(db, user, bid)
    if b.status == "pending_payment":
        b.status = "cancelled"
    elif b.status == "confirmed":
        if as_utc(b.slot.starts_at) - utcnow() <= timedelta(hours=2):
            raise HTTPException(409, "too_late_to_cancel")
        b.status = "cancelled"
        b.payment.status = "refunded"       # simulated refund
    else:
        raise HTTPException(409, "cannot_cancel")
    db.commit()
    return booking_json(b, st.hold_minutes)
