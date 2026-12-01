"""Platform owner: officer applications, money totals, upazila-office users, model replacement (section 6)."""
import shutil
import tempfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from . import security
from .accounts import check_password_strength, check_upazila, clean_email, get_db, require_role, user_json
from .db import Booking, Officer, Payment, SavedResult, User, iso
from .diseases import DISEASES as KNOWN_CLASSES
from .officers import csv, officer_json

router = APIRouter(prefix="/api")
admin_only = require_role("admin")
MAX_UPLOAD = 100 * 1024 * 1024


@router.get("/admin/applications")
def applications(status: str | None = "pending", _=Depends(admin_only), db=Depends(get_db)):
    q = select(Officer).order_by(Officer.applied_at)
    if status:
        q = q.where(Officer.status == status)
    return [{"officer": officer_json(o, db), "status": o.status, "license_no": o.license_no, "applied_at": iso(o.applied_at),
             "email": o.user.email} for o in db.scalars(q)]


class Reason(BaseModel):
    reason: str | None = Field(None, max_length=300)


def _decide(oid, status, reason, db):
    o = db.get(Officer, oid)
    if not o:
        raise HTTPException(404, "officer_not_found")
    o.status, o.reject_reason = status, (reason if status == "rejected" else None)
    db.commit()
    return {"ok": True, "status": status}


@router.post("/admin/officers/{oid}/approve")
def approve(oid: int, _=Depends(admin_only), db=Depends(get_db)):
    return _decide(oid, "approved", None, db)


@router.post("/admin/officers/{oid}/reject")
def reject(oid: int, body: Reason = Reason(), _=Depends(admin_only), db=Depends(get_db)):
    return _decide(oid, "rejected", body.reason, db)


@router.get("/admin/revenue")
def revenue(_=Depends(admin_only), db=Depends(get_db)):
    paid = db.scalars(select(Payment).where(Payment.status == "paid")).all()
    refunded = db.scalars(select(Payment).where(Payment.status == "refunded")).all()
    by_day = defaultdict(lambda: [0, 0])
    for p in paid:
        d = p.paid_at.date().isoformat() if p.paid_at else "unknown"
        by_day[d][0] += 1
        by_day[d][1] += p.platform_fee_bdt
    return {"paid_bookings": len(paid), "gross_bdt": sum(p.amount_bdt for p in paid),
            "commission_bdt": sum(p.platform_fee_bdt for p in paid), "officers_bdt": sum(p.officer_amount_bdt for p in paid),
            "refunded_bdt": sum(p.amount_bdt for p in refunded),
            "by_day": [{"date": d, "paid": v[0], "commission_bdt": v[1]} for d, v in sorted(by_day.items())],
            "simulated_payments": True}


@router.get("/admin/summary")
def summary(_=Depends(admin_only), db=Depends(get_db)):
    n = lambda q: db.scalar(q) or 0  # noqa: E731
    return {"farmers": n(select(func.count(User.id)).where(User.role == "farmer")),
            "officers_approved": n(select(func.count(Officer.id)).where(Officer.status == "approved")),
            "officers_pending": n(select(func.count(Officer.id)).where(Officer.status == "pending")),
            "upazila_offices": n(select(func.count(User.id)).where(User.role == "upazila")),
            "saved_results": n(select(func.count(SavedResult.id)).where(SavedResult.simulated.is_(False))),
            "shared_reports": n(select(func.count(SavedResult.id)).where(SavedResult.share_to_area.is_(True), SavedResult.simulated.is_(False))),
            "bookings": n(select(func.count(Booking.id)))}


class UpazilaUserIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str
    password: str = Field(max_length=200)
    upazila: str


@router.post("/admin/upazila-users", status_code=201)
def create_upazila_user(body: UpazilaUserIn, _=Depends(admin_only), db=Depends(get_db)):
    email = clean_email(body.email)
    check_password_strength(body.password)
    district = check_upazila(body.upazila)
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "email_taken")
    u = User(name=body.name.strip(), email=email, password_hash=security.hash_password(body.password), role="upazila",
             upazila=body.upazila, district=district)
    db.add(u)
    db.commit()
    return user_json(u)


# ---- FR20: replace the deployed model without touching the code ----

def _file_info(p):
    p = Path(p)
    if not p.exists():
        return None
    st = p.stat()
    return {"name": p.name, "size_bytes": st.st_size, "modified": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%dT%H:%M:%S")}


@router.get("/admin/model")
def model_info(request: Request, _=Depends(admin_only)):
    state = request.app.state.dhan
    p = state["predictor"]
    return {"loaded": bool(p), "error": state["error"], "classes": p.classes if p else None,
            "model_name": p.model_name if p else None, "threshold": p.threshold if p else None,
            "temperature": p.T if p else None, "file": _file_info(state["paths"]["ckpt"]),
            "rice_leaf_guard": ("colour + features" if p.guard else "colour only") if p else None}


async def _save_upload(up: UploadFile, dest: Path):
    size = 0
    with open(dest, "wb") as f:
        while chunk := await up.read(1024 * 1024):
            size += len(chunk)
            if size > MAX_UPLOAD:
                raise HTTPException(413, "file_too_large")
            f.write(chunk)


@router.post("/admin/model")
async def replace_model(request: Request, checkpoint: UploadFile = File(...), calibration: UploadFile | None = File(None),
                        ood: UploadFile | None = File(None), _=Depends(admin_only)):
    """Check the new files in a temp folder first (loads, class names known, one forward pass); only then back up
    the old files to models/backup/<time>/, copy the new ones in and swap the live predictor. A model file is
    pickle-based (can run code when loaded): upload only files made by the team."""
    from .predictor import Predictor
    import json
    state = request.app.state.dhan
    paths = state["paths"]
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ck, ca, od = tmp / "model.pt", tmp / "calibration.json", tmp / "ood.npz"
        await _save_upload(checkpoint, ck)
        if calibration:
            await _save_upload(calibration, ca)
        else:
            shutil.copy(paths["calib"], ca)
        if ood:
            await _save_upload(ood, od)
        try:
            json.loads(ca.read_text())
            new = Predictor(ck, ca, od if ood else None)
            unknown = [c for c in new.classes if c not in KNOWN_CLASSES]
            if unknown or len(new.classes) < 2:
                raise ValueError(f"unknown or too few classes: {unknown or new.classes}")
            import numpy as np
            from PIL import Image
            probs = new.predict(Image.fromarray((np.random.default_rng(0).random((224, 224, 3)) * 255).astype("uint8")))
            if len(probs) != len(new.classes):
                raise ValueError("model output size does not match its class list")
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(400, detail={"code": "invalid_checkpoint", "message": f"{type(e).__name__}: {e}"})
        backup = Path(paths["ckpt"]).parent / "backup" / datetime.now().strftime("%Y%m%d-%H%M%S")
        backup.mkdir(parents=True, exist_ok=True)
        for key in ("ckpt", "calib", "ood"):
            if Path(paths[key]).exists():
                shutil.copy(paths[key], backup / Path(paths[key]).name)
        Path(paths["ckpt"]).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ck, paths["ckpt"])
        if calibration:
            shutil.copy(ca, paths["calib"])
        if ood:
            shutil.copy(od, paths["ood"])
        elif Path(paths["ood"]).exists():
            Path(paths["ood"]).unlink()      # the old guard belongs to the old model's features
    state["predictor"], state["error"] = new, None
    return {"ok": True, "classes": new.classes, "backup": str(backup),
            "rice_leaf_guard": "colour + features" if new.guard else "colour only",
            "note": None if ood else "No guard file was uploaded, so only the colour check runs for rice-leaf detection."}
