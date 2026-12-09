"""Accounts, sign-in, password reset, saved results (docs/API_CONTRACT.md sections 1-2).

A saved result keeps ONLY {disease, upazila, date, share_to_area}. Roles `upazila` and `admin`
are never created through register (only the seed / the admin API).
"""
import re
from datetime import date

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import select

from . import security
from .areas import DISEASES, district_of
from .db import Booking, ContributionLabel, SavedResult, User, iso, remove_contribution_files, settle, utcnow

router = APIRouter(prefix="/api")
bearer = HTTPBearer(auto_error=False)
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def get_db(request: Request):
    db = request.app.state.session_factory()
    try:
        yield db
    finally:
        db.close()


def current_user(request: Request, creds: HTTPAuthorizationCredentials = Depends(bearer), db=Depends(get_db)):
    uid = security.read_token(creds.credentials, request.app.state.jwt_secret) if creds else None
    user = db.get(User, uid) if uid else None
    if user is None:
        raise HTTPException(401, "not_signed_in")
    return user


def require_role(*roles, code="forbidden"):
    def check(user: User = Depends(current_user)):
        if user.role not in roles:
            raise HTTPException(403, code)
        return user
    return check


def user_json(u):
    return {"id": u.id, "name": u.name, "email": u.email, "role": u.role, "upazila": u.upazila, "district": u.district,
            "language": u.language, "share_default": u.share_default, "is_demo": u.is_demo,
            "officer_status": u.officer.status if u.officer else None}


def check_password_strength(p):
    if len(p) < 8 or not re.search(r"[A-Za-z]", p) or not re.search(r"\d", p):
        raise HTTPException(422, "weak_password")


def clean_email(e):
    e = (e or "").strip().lower()
    if not EMAIL.match(e) or len(e) > 254:
        raise HTTPException(422, "bad_email")
    return e


def check_upazila(name):
    if name is None:
        return None
    d = district_of(name)
    if not d:
        raise HTTPException(422, "bad_upazila")
    return d


def session_for(user, request):
    return {"token": security.make_token(user.id, request.app.state.jwt_secret), "user": user_json(user)}


def limit(request, key, count, window):
    wait = request.app.state.limiter.blocked(key, count, window)
    if wait:
        raise HTTPException(429, "too_many_attempts", headers={"Retry-After": str(wait)})


def ip(request):
    return request.client.host if request.client else "unknown"


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str
    password: str = Field(max_length=200)
    upazila: str | None = None
    language: str = Field("bn", pattern="^(bn|en)$")


class LoginIn(BaseModel):
    email: str
    password: str = Field(max_length=200)


class ForgotIn(BaseModel):
    email: str


class ResetIn(BaseModel):
    token: str
    new_password: str = Field(max_length=200)


class MeIn(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=120)
    upazila: str | None = None
    language: str | None = Field(None, pattern="^(bn|en)$")
    share_default: bool | None = None


class DeleteIn(BaseModel):
    password: str


@router.get("/config")
def config(request: Request):
    from .areas import UPAZILAS
    s = request.app.state.settings
    return {"demo_mode": s.demo, "commission_rate": s.commission, "hold_minutes": s.hold_minutes, "k_min": s.k_min,
            "slot_minutes": s.slot_minutes, "payment_mode": "simulated", "diseases": DISEASES,
            "upazilas": [{"district": d, "upazila": u} for d, u in UPAZILAS]}


@router.post("/auth/register", status_code=201)
def register(body: RegisterIn, request: Request, db=Depends(get_db)):
    limit(request, f"reg:{ip(request)}", 10, 3600)
    request.app.state.limiter.hit(f"reg:{ip(request)}", 3600)
    email = clean_email(body.email)
    check_password_strength(body.password)
    district = check_upazila(body.upazila)
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "email_taken")
    u = User(name=body.name.strip(), email=email, password_hash=security.hash_password(body.password), role="farmer",
             upazila=body.upazila, district=district, language=body.language)
    db.add(u)
    db.commit()
    return session_for(u, request)


@router.post("/auth/login")
def login(body: LoginIn, request: Request, db=Depends(get_db)):
    email = (body.email or "").strip().lower()
    lim = request.app.state.limiter
    limit(request, f"login:{email}", 5, 900)
    limit(request, f"loginip:{ip(request)}", 30, 900)
    u = db.scalar(select(User).where(User.email == email))
    if not u or not security.verify_password(body.password, u.password_hash):
        lim.hit(f"login:{email}", 900)
        lim.hit(f"loginip:{ip(request)}", 900)
        raise HTTPException(401, "invalid_credentials")
    lim.clear(f"login:{email}")
    return session_for(u, request)


@router.post("/auth/forgot")
def forgot(body: ForgotIn, request: Request, db=Depends(get_db)):
    limit(request, f"forgot:{ip(request)}", 5, 3600)
    request.app.state.limiter.hit(f"forgot:{ip(request)}", 3600)
    email = (body.email or "").strip().lower()
    u = db.scalar(select(User).where(User.email == email))
    out = {"ok": True}
    if u:
        token = security.make_reset_token(u.id, u.password_hash, request.app.state.jwt_secret)
        link = f"{str(request.base_url).rstrip('/')}/#/reset?token={token}"
        request.app.state.mailer.send(u.email, "DhanCheck password reset",
                                      f"Open this link within 30 minutes to choose a new password:\n{link}\n\nIf you did not ask for this, ignore this email.")
        if request.app.state.settings.demo:
            out["dev_reset_token"] = token
    return out


@router.post("/auth/reset")
def reset(body: ResetIn, request: Request, db=Depends(get_db)):
    got = security.read_reset_token(body.token, request.app.state.jwt_secret)
    u = db.get(User, got[0]) if got else None
    if not u or not security.reset_fingerprint_ok(u.password_hash, got[1]):
        raise HTTPException(400, "invalid_or_expired_token")
    check_password_strength(body.new_password)
    u.password_hash = security.hash_password(body.new_password)   # also kills this token (fingerprint changes)
    db.commit()
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return user_json(user)


@router.patch("/me")
def update_me(body: MeIn, user: User = Depends(current_user), db=Depends(get_db)):
    if body.name is not None:
        user.name = body.name.strip()
    if body.upazila is not None:
        user.district = check_upazila(body.upazila)
        user.upazila = body.upazila
    if body.language is not None:
        user.language = body.language
    if body.share_default is not None:
        user.share_default = body.share_default
    db.commit()
    return user_json(user)


@router.delete("/me", status_code=204)
def delete_me(body: DeleteIn = Body(...), user: User = Depends(current_user), db=Depends(get_db)):
    if not security.verify_password(body.password, user.password_hash):
        raise HTTPException(401, "invalid_credentials")
    own = db.scalars(select(Booking).where(Booking.user_id == user.id)).all()
    for b in own:
        if b.status == "confirmed":
            b.user_id = None            # a paid booking is kept (anonymised) for the officer's and platform's records
        else:
            db.delete(b)
    if user.officer:
        for s in user.officer.slots:
            for b in db.scalars(select(Booking).where(Booking.slot_id == s.id)).all():
                if b.status == "confirmed":
                    raise HTTPException(409, "has_upcoming_sessions")
                db.delete(b)
    db.flush()
    remove_contribution_files(user.contributions)   # photos given for research go too (their labels via cascade)
    if user.officer:                    # an officer's labels leave with them; those photos are re-decided without them
        for lab in db.scalars(select(ContributionLabel).where(ContributionLabel.officer_id == user.officer.id)).all():
            c = lab.contribution
            c.labels.remove(lab)
            settle(c)
        db.flush()
    db.delete(user)                    # saved results go with it (cascade)
    db.commit()


# ---- saved results (FR8) and opt-in area reports (FR13) ----

class ResultIn(BaseModel):
    disease: str
    share_to_area: bool = False
    taken_on: date | None = None


class ResultPatch(BaseModel):
    share_to_area: bool


def result_json(r):
    return {"id": r.id, "disease": r.disease, "upazila": r.upazila, "taken_on": r.taken_on.isoformat(),
            "share_to_area": r.share_to_area}


@router.post("/results", status_code=201)
def save_result(body: ResultIn, user: User = Depends(current_user), db=Depends(get_db)):
    if body.disease not in DISEASES:
        raise HTTPException(422, "bad_disease")
    if not user.upazila:
        raise HTTPException(400, "upazila_required")
    r = SavedResult(user_id=user.id, disease=body.disease, upazila=user.upazila, district=user.district,
                    taken_on=body.taken_on or utcnow().date(), share_to_area=body.share_to_area)
    db.add(r)
    db.commit()
    return result_json(r)


@router.get("/results")
def my_results(user: User = Depends(current_user), db=Depends(get_db)):
    rows = db.scalars(select(SavedResult).where(SavedResult.user_id == user.id).order_by(SavedResult.taken_on.desc(), SavedResult.id.desc())).all()
    return [result_json(r) for r in rows]


def _own(db, user, rid):
    r = db.get(SavedResult, rid)
    if not r or r.user_id != user.id:
        raise HTTPException(404, "result_not_found")
    return r


@router.patch("/results/{rid}")
def patch_result(rid: int, body: ResultPatch, user: User = Depends(current_user), db=Depends(get_db)):
    r = _own(db, user, rid)
    r.share_to_area = body.share_to_area
    db.commit()
    return result_json(r)


@router.delete("/results/{rid}", status_code=204)
def delete_result(rid: int, user: User = Depends(current_user), db=Depends(get_db)):
    db.delete(_own(db, user, rid))
    db.commit()


@router.post("/results/withdraw-all")
def withdraw_all(user: User = Depends(current_user), db=Depends(get_db)):
    n = 0
    for r in db.scalars(select(SavedResult).where(SavedResult.user_id == user.id, SavedResult.share_to_area.is_(True))):
        r.share_to_area = False
        n += 1
    db.commit()
    return {"withdrawn": n}
