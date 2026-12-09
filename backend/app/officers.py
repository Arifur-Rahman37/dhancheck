"""Agriculture officers: public list, ranked match, officer portal (docs/API_CONTRACT.md section 3).

Privacy rule (FR12): in the sessions list the farmer's name and email appear ONLY when the farmer
ticked `share_identity` on that booking. Photos are never stored, so there are none to show.
"""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import exists, func, select

from . import security
from .accounts import check_password_strength, check_upazila, clean_email, get_db, require_role, user_json
from .areas import REPORTABLE, district_of
from .diseases import DISEASES as NAMES
from .db import Booking, Officer, Payment, Slot, User, as_utc, iso, utcnow

router = APIRouter(prefix="/api")
ACTIVE = ("pending_payment", "confirmed")


def release_expired(db, hold_minutes):
    """A booking that was not paid in time gives its slot back (status 'expired')."""
    cutoff = utcnow() - timedelta(minutes=hold_minutes)
    changed = False
    for b in db.scalars(select(Booking).where(Booking.status == "pending_payment")):
        if as_utc(b.created_at) < cutoff:
            b.status = "expired"
            if b.payment and b.payment.status != "paid":
                b.payment.status = "failed"
            changed = True
    if changed:
        db.commit()


def free_slots(db, officer_id, limit=None):
    q = (select(Slot).where(Slot.officer_id == officer_id, Slot.removed.is_(False), Slot.starts_at > utcnow(),
                            ~exists().where(Booking.slot_id == Slot.id, Booking.status.in_(ACTIVE)))
         .order_by(Slot.starts_at))
    if limit:
        q = q.limit(limit)
    return db.scalars(q).all()


def csv(s):
    return [x for x in (s or "").split(",") if x]


def officer_json(o, db, free=None):
    free = free_slots(db, o.id) if free is None else free
    return {"id": o.id, "name": o.user.name, "upazila": o.user.upazila, "district": o.user.district,
            "languages": csv(o.languages), "specialties": csv(o.specialties), "experience_years": o.experience_years,
            "bio": o.bio, "fee_bdt": o.fee_bdt, "rating": None, "free_slots": len(free),
            "next_slot": iso(free[0].starts_at) if free else None, "is_demo": o.is_demo}


def slot_json(s):
    return {"id": s.id, "starts_at": iso(s.starts_at), "duration_min": s.duration_min}


class ApplyIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str
    password: str = Field(max_length=200)
    upazila: str
    languages: list[str] = Field(min_length=1)
    specialties: list[str] = Field(min_length=1)
    experience_years: int = Field(ge=0, le=60)
    bio: str = Field("", max_length=1000)
    fee_bdt: int = Field(ge=0, le=5000)
    license_no: str | None = Field(None, max_length=60)


def _clean_lists(languages, specialties):
    if any(x not in ("bn", "en") for x in languages):
        raise HTTPException(422, "bad_language")
    if any(x not in REPORTABLE for x in specialties):
        raise HTTPException(422, "bad_disease")
    return sorted(set(languages)), sorted(set(specialties))


@router.post("/officers/apply", status_code=201)
def apply(body: ApplyIn, request: Request, db=Depends(get_db)):
    request.app.state.limiter.hit(f"apply:{request.client.host if request.client else 'x'}", 3600)
    email = clean_email(body.email)
    check_password_strength(body.password)
    district = check_upazila(body.upazila)
    langs, specs = _clean_lists(body.languages, body.specialties)
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "email_taken")
    u = User(name=body.name.strip(), email=email, password_hash=security.hash_password(body.password), role="officer",
             upazila=body.upazila, district=district, language=langs[0])
    u.officer = Officer(languages=",".join(langs), specialties=",".join(specs), experience_years=body.experience_years,
                        bio=body.bio.strip(), fee_bdt=body.fee_bdt, license_no=body.license_no, status="pending")
    db.add(u)
    db.commit()
    return {"ok": True, "status": "pending"}


def approved_officers(db, disease=None, language=None, upazila=None):
    rows = db.scalars(select(Officer).where(Officer.status == "approved")).all()
    out = []
    for o in rows:
        if disease and disease not in csv(o.specialties):
            continue
        if language and language not in csv(o.languages):
            continue
        if upazila and o.user.upazila != upazila:
            continue
        out.append(o)
    return out


@router.get("/officers")
def list_officers(request: Request, disease: str | None = None, language: str | None = None, upazila: str | None = None,
                  db=Depends(get_db)):
    release_expired(db, request.app.state.settings.hold_minutes)
    return [officer_json(o, db) for o in approved_officers(db, disease, language, upazila)]


REASON_TEXT = {
    "disease_experience": ("Has experience with {d}", "{d} নিয়ে অভিজ্ঞতা আছে"),
    "language_match": ("Speaks your language", "আপনার ভাষায় কথা বলেন"),
    "same_upazila": ("Works in your upazila", "আপনার উপজেলাতেই কাজ করেন"),
    "same_district": ("Works in your district", "আপনার জেলাতেই কাজ করেন"),
    "soon_free": ("Has a free time soon", "শিগগিরই খালি সময় আছে"),
    "experience_years": ("{y} years of experience", "{y} বছরের অভিজ্ঞতা"),
}


BN_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")


def _reason(code, **kw):
    en, bn = REASON_TEXT[code]
    d = kw.pop("d", None)
    kw_en = dict(kw, d=NAMES[d]["en"] if d else "")
    kw_bn = dict(kw, d=NAMES[d]["bn"] if d else "")
    return {"code": code, "en": en.format(**kw_en), "bn": bn.format(**kw_bn).translate(BN_DIGITS)}


@router.get("/officers/match")
def match(request: Request, disease: str | None = None, language: str | None = None, upazila: str | None = None,
          db=Depends(get_db)):
    """Rank approved officers. Score (0-100): disease 40, language 25, same upazila 15 (same district 7),
    free time within 2 days 10 (within a week 5), experience up to 10 years 10. Every point has a reason."""
    release_expired(db, request.app.state.settings.hold_minutes)
    now = utcnow()
    ranked = []
    for o in db.scalars(select(Officer).where(Officer.status == "approved")):
        free = free_slots(db, o.id)
        score, reasons = 0, []
        if disease and disease in csv(o.specialties):
            score += 40
            reasons.append(_reason("disease_experience", d=disease))
        if language and language in csv(o.languages):
            score += 25
            reasons.append(_reason("language_match"))
        if upazila and o.user.upazila == upazila:
            score += 15
            reasons.append(_reason("same_upazila"))
        elif upazila and district_of(upazila) and o.user.district == district_of(upazila):
            score += 7
            reasons.append(_reason("same_district"))
        if free:
            gap = as_utc(free[0].starts_at) - now
            if gap <= timedelta(days=2):
                score += 10
                reasons.append(_reason("soon_free"))
            elif gap <= timedelta(days=7):
                score += 5
        if o.experience_years:
            score += round(min(o.experience_years, 10))
            reasons.append(_reason("experience_years", y=o.experience_years))
        ranked.append({"officer": officer_json(o, db, free), "score": score, "reasons": reasons})
    ranked.sort(key=lambda r: (-r["score"], r["officer"]["next_slot"] or "9999"))
    return ranked


@router.get("/officers/{oid}/slots")
def officer_slots(oid: int, request: Request, db=Depends(get_db)):
    release_expired(db, request.app.state.settings.hold_minutes)
    o = db.get(Officer, oid)
    if not o or o.status != "approved":
        raise HTTPException(404, "officer_not_found")
    return [slot_json(s) for s in free_slots(db, o.id)]


# ---------------- officer portal ----------------

def my_officer(user: User = Depends(require_role("officer"))):
    if not user.officer:
        raise HTTPException(403, "forbidden")
    return user.officer


def approved_officer(o: Officer = Depends(my_officer)):
    if o.status != "approved":
        raise HTTPException(403, "not_approved")
    return o


class ProfileIn(BaseModel):
    bio: str | None = Field(None, max_length=1000)
    fee_bdt: int | None = Field(None, ge=0, le=5000)
    languages: list[str] | None = None
    specialties: list[str] | None = None
    experience_years: int | None = Field(None, ge=0, le=60)


@router.get("/officer/me")
def officer_me(o: Officer = Depends(my_officer), db=Depends(get_db)):
    return {"officer": officer_json(o, db), "status": o.status, "reject_reason": o.reject_reason}


@router.put("/officer/me")
def officer_update(body: ProfileIn, o: Officer = Depends(approved_officer), db=Depends(get_db)):
    if body.languages is not None or body.specialties is not None:
        langs, specs = _clean_lists(body.languages or csv(o.languages), body.specialties or csv(o.specialties))
        o.languages, o.specialties = ",".join(langs), ",".join(specs)
    for f in ("bio", "fee_bdt", "experience_years"):
        v = getattr(body, f)
        if v is not None:
            setattr(o, f, v)
    db.commit()
    return {"officer": officer_json(o, db), "status": o.status}


class SlotIn(BaseModel):
    starts_at: datetime | None = None
    starts_at_list: list[datetime] | None = None


def _utc(dt):
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


@router.post("/officer/slots", status_code=201)
def add_slots(body: SlotIn, request: Request, o: Officer = Depends(approved_officer), db=Depends(get_db)):
    times = [_utc(t) for t in ([body.starts_at] if body.starts_at else []) + (body.starts_at_list or [])]
    if not times or len(times) > 60:
        raise HTTPException(422, "bad_slots")
    dur = request.app.state.settings.slot_minutes
    mine = [(as_utc(s.starts_at), s.duration_min) for s in o.slots if not s.removed]
    made = []
    for t in times:
        if t <= utcnow():
            raise HTTPException(400, "slot_in_past")
        if any(abs((t - m).total_seconds()) < max(dur, d) * 60 for m, d in mine):
            raise HTTPException(409, "slot_overlap")
        mine.append((t, dur))
        s = Slot(officer_id=o.id, starts_at=t, duration_min=dur)
        db.add(s)
        made.append(s)
    db.commit()
    return [slot_json(s) for s in made]


def _slot_state(db, s):
    b = db.scalar(select(Booking).where(Booking.slot_id == s.id, Booking.status.in_(ACTIVE)))
    return "free" if not b else ("booked" if b.status == "confirmed" else "held")


@router.get("/officer/slots")
def my_slots(request: Request, o: Officer = Depends(approved_officer), db=Depends(get_db)):
    release_expired(db, request.app.state.settings.hold_minutes)
    rows = db.scalars(select(Slot).where(Slot.officer_id == o.id, Slot.removed.is_(False), Slot.starts_at > utcnow() - timedelta(days=1))
                      .order_by(Slot.starts_at)).all()
    return [{**slot_json(s), "state": _slot_state(db, s)} for s in rows]


@router.delete("/officer/slots/{sid}", status_code=204)
def remove_slot(sid: int, request: Request, o: Officer = Depends(approved_officer), db=Depends(get_db)):
    release_expired(db, request.app.state.settings.hold_minutes)
    s = db.get(Slot, sid)
    if not s or s.officer_id != o.id or s.removed:
        raise HTTPException(404, "slot_not_found")
    if _slot_state(db, s) != "free":
        raise HTTPException(409, "slot_not_free")
    s.removed = True
    db.commit()


@router.get("/officer/sessions")
def sessions(o: Officer = Depends(approved_officer), db=Depends(get_db)):
    q = (select(Booking).join(Slot, Booking.slot_id == Slot.id)
         .where(Slot.officer_id == o.id, Booking.status == "confirmed").order_by(Slot.starts_at))
    out = []
    for b in db.scalars(q):
        shared = bool(b.share_identity and b.user)
        out.append({"booking_id": b.id, "slot": slot_json(b.slot), "status": b.status,
                    "farmer": {"display": b.user.name if shared else f"Farmer #{b.id}",
                               "name": b.user.name if shared else None, "email": b.user.email if shared else None,
                               "identity_shared": shared},
                    "case": {"disease": b.case_disease, "note": b.case_note},
                    "amount_bdt": b.payment.amount_bdt, "officer_amount_bdt": b.payment.officer_amount_bdt})
    return out


@router.get("/officer/earnings")
def earnings(o: Officer = Depends(approved_officer), db=Depends(get_db)):
    rows = db.execute(select(Payment, Slot.starts_at).join(Booking, Payment.booking_id == Booking.id)
                      .join(Slot, Booking.slot_id == Slot.id)
                      .where(Slot.officer_id == o.id, Booking.status == "confirmed", Payment.status == "paid")).all()
    now = utcnow()
    return {"paid_sessions": len(rows), "gross_bdt": sum(p.amount_bdt for p, _ in rows),
            "commission_bdt": sum(p.platform_fee_bdt for p, _ in rows), "net_bdt": sum(p.officer_amount_bdt for p, _ in rows),
            "upcoming_sessions": sum(1 for _, t in rows if as_utc(t) > now)}
