"""Photos given for research with consent, labelled blind by two agriculture officers: our own expert-labelled field data.

Why this exists: the public datasets are not ours and their labels come from folder names. A farmer can choose, photo by
photo, to give a leaf photo. Two different approved officers label it WITHOUT seeing what the model said. When two agree it is
`final`; when they differ a third officer decides. The admin can then (a) see how the live model does against those expert
labels and (b) export a zip that `python -m ml.primary_ingest` reads as it is (a LOCKED TEST SET: never train on it).

Privacy: nothing is stored unless the farmer ticks consent for that photo. The stored file is re-encoded (location data in the
photo is dropped), has a random name, is shown only to approved officers and the admin, and is deleted on request or with
the account. The farmer's name never goes into the export (only an opaque field id).
"""
import csv
import hashlib
import hmac
import io
import math
import secrets
import zipfile
from collections import Counter
from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from .accounts import current_user, get_db, limit, require_role
from .areas import DISEASES
from .db import Contribution, ContributionLabel, Officer, User, contrib_dir, iso, remove_contribution_files, settle, utcnow
from .officers import approved_officer
from .predictor import read_image

router = APIRouter(prefix="/api")
admin_only = require_role("admin")

IN_SCOPE = list(DISEASES)
OUT_OF_SCOPE = ["Other_Disease", "Not_Rice"]          # a rice disease we do not model / not a rice leaf (same names as ml/primary_ingest)
REVIEW_LABELS = IN_SCOPE + OUT_OF_SCOPE + ["Unreadable"]
CONFIDENCE = ["sure", "probably", "unsure"]
MAX_BYTES = 8 * 1024 * 1024
STORE_SIDE = 1024
LABELS_NEEDED = 3                                       # a photo gets at most three labels (2 agree, or a third breaks the tie)


def _normalise(data):
    """Decode, apply the phone's rotation, shrink and re-encode as JPEG. Re-encoding drops EXIF, so GPS never reaches the disk."""
    from PIL import Image
    im = read_image(data)
    if max(im.size) > STORE_SIDE:
        s = STORE_SIDE / max(im.size)
        im = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=90)
    return im, buf.getvalue()


def _model_view(p, im):
    """What the live model says about exactly this stored photo: (status, label, confidence)."""
    if p is None:
        return None, None, None
    if not p.looks_like_rice_leaf(im)[0]:
        return "not_rice_leaf", None, None
    d = p.decide(p.predict(im))
    return ("ok" if d["label"] != "not_sure" else "not_sure"), d["top_class"], float(d["confidence"])


def _mine(c):
    return {"id": c.id, "taken_on": c.taken_on.isoformat(), "created_at": iso(c.created_at), "status": c.status,
            "expert_label": c.final_label if c.status == "final" else None}


# ---------------- farmer ----------------

@router.post("/contributions", status_code=201)
async def contribute(request: Request, file: UploadFile = File(...), consent: bool = Form(False),
                     user: User = Depends(require_role("farmer")), db=Depends(get_db)):
    if not consent:
        raise HTTPException(422, "consent_required")
    limit(request, f"contrib:{user.id}", 30, 3600)
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "file_too_large")
    try:
        im, jpeg = _normalise(data)
    except Exception:
        raise HTTPException(415, "bad_image")
    state = request.app.state.dhan
    p = state["predictor"]
    if p is not None and p.quality(im)["issues"]:
        raise HTTPException(422, "bad_photo")                # blurry / dark / tiny photos are not worth an officer's time
    sha = hashlib.sha256(jpeg).hexdigest()
    if db.scalar(select(Contribution.id).where(Contribution.user_id == user.id, Contribution.sha256 == sha)):
        raise HTTPException(409, "already_contributed")
    status, label, conf = _model_view(p, im)
    name = secrets.token_hex(12) + ".jpg"
    contrib_dir().mkdir(parents=True, exist_ok=True)
    (contrib_dir() / name).write_bytes(jpeg)
    c = Contribution(user_id=user.id, sha256=sha, file_name=name, upazila=user.upazila, district=user.district,
                     taken_on=utcnow().date(), model_tag=(f"{p.model_name}@{p.threshold:.3f}" if p else None),
                     model_status=status, model_label=label, model_confidence=conf)
    db.add(c)
    try:
        db.commit()
    except Exception:
        db.rollback()
        (contrib_dir() / name).unlink(missing_ok=True)
        raise HTTPException(409, "already_contributed")
    return _mine(c)


@router.get("/contributions")
def my_contributions(user: User = Depends(require_role("farmer")), db=Depends(get_db)):
    rows = db.scalars(select(Contribution).where(Contribution.user_id == user.id).order_by(Contribution.id.desc())).all()
    return [_mine(c) for c in rows]


@router.delete("/contributions/{cid}", status_code=204)
def withdraw(cid: int, user: User = Depends(require_role("farmer")), db=Depends(get_db)):
    c = db.get(Contribution, cid)
    if c is None or c.user_id != user.id:
        raise HTTPException(404, "not_found")
    remove_contribution_files([c])
    db.delete(c)
    db.commit()


@router.delete("/contributions")
def withdraw_all(user: User = Depends(require_role("farmer")), db=Depends(get_db)):
    rows = db.scalars(select(Contribution).where(Contribution.user_id == user.id)).all()
    remove_contribution_files(rows)
    for c in rows:
        db.delete(c)
    db.commit()
    return {"withdrawn": len(rows)}


# ---------------- officers: blind review ----------------

def reviewer(user: User = Depends(current_user)):
    """Approved officers and the admin may see contributed photos."""
    if user.role == "admin" or (user.role == "officer" and user.officer and user.officer.status == "approved"):
        return user
    raise HTTPException(403, "forbidden")


def _open_for(db, officer_id):
    done = select(ContributionLabel.contribution_id).where(ContributionLabel.officer_id == officer_id)
    rows = db.scalars(select(Contribution).where(Contribution.status.in_(("pending", "disputed")), Contribution.id.not_in(done))
                      .order_by(Contribution.created_at)).all()
    rows = [c for c in rows if len(c.labels) < LABELS_NEEDED]
    return sorted(rows, key=lambda c: -len(c.labels))        # finish photos that already have one label first


@router.get("/officer/review-queue")
def review_queue(size: int = Query(10, alias="limit", ge=1, le=50), o: Officer = Depends(approved_officer), db=Depends(get_db)):
    rows = _open_for(db, o.id)
    mine = db.scalar(select(func.count()).select_from(ContributionLabel).where(ContributionLabel.officer_id == o.id))
    # nothing about the model, the farmer or other officers' labels is sent
    return {"waiting": len(rows), "labelled_by_me": mine, "labels": REVIEW_LABELS,
            "items": [{"id": c.id, "taken_on": c.taken_on.isoformat(), "upazila": c.upazila} for c in rows[:size]]}


@router.get("/officer/review/{cid}/photo")
def review_photo(cid: int, user: User = Depends(reviewer), db=Depends(get_db)):
    c = db.get(Contribution, cid)
    f = contrib_dir() / c.file_name if c else None
    if c is None or not f.is_file():
        raise HTTPException(404, "not_found")
    return FileResponse(f, media_type="image/jpeg", headers={"Cache-Control": "private, no-store"})


class ReviewIn(BaseModel):
    label: str
    confidence: str = "probably"
    note: str = Field("", max_length=300)


@router.post("/officer/review/{cid}", status_code=201)
def review(cid: int, body: ReviewIn, o: Officer = Depends(approved_officer), db=Depends(get_db)):
    if body.label not in REVIEW_LABELS or body.confidence not in CONFIDENCE:
        raise HTTPException(422, "bad_label")
    c = db.get(Contribution, cid)
    if c is None or c.status not in ("pending", "disputed") or len(c.labels) >= LABELS_NEEDED:
        raise HTTPException(404, "not_found")
    if any(x.officer_id == o.id for x in c.labels):
        raise HTTPException(409, "already_labelled")
    c.labels.append(ContributionLabel(officer_id=o.id, label=body.label, confidence=body.confidence, note=body.note.strip()))
    settle(c)
    db.commit()
    return {"status": c.status}


# ---------------- admin: how the live model does against the officers, and the export ----------------

def wilson(k, n, z=1.96):
    if n == 0:
        return None
    ph = k / n
    d = 1 + z * z / n
    centre = (ph + z * z / (2 * n)) / d
    half = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)]


def _kappa(pairs):
    n = len(pairs)
    if n == 0:
        return None
    po = sum(a == b for a, b in pairs) / n
    ca, cb = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    pe = sum(ca[k] * cb[k] for k in ca) / (n * n)
    return None if pe >= 1 else round((po - pe) / (1 - pe), 3)


def model_vs_experts(finals):
    """Only photos with a final expert label. An answer is right if it equals the label. An in-scope answer on a photo the
    experts call 'Other_Disease' or 'Not_Rice' is wrong (the model has no such class). 'not sure' is never counted as right or wrong."""
    answered = [c for c in finals if c.model_status == "ok"]
    right = [c for c in answered if c.model_label == c.final_label]
    unsure = [c for c in finals if c.model_status == "not_sure"]
    guard = [c for c in finals if c.model_status == "not_rice_leaf"]
    return {"n": len(finals), "answered": len(answered), "answered_ci": wilson(len(answered), len(finals)),
            "right_when_answered": len(right), "right_when_answered_ci": wilson(len(right), len(answered)),
            "confident_wrong": len(answered) - len(right), "not_sure": len(unsure),
            "guard_flagged_not_leaf": len(guard), "guard_agreed_by_experts": sum(c.final_label == "Not_Rice" for c in guard),
            "right_overall": len(right), "right_overall_ci": wilson(len(right), len(finals))}


@router.get("/admin/contributions/summary")
def contributions_summary(_=Depends(admin_only), db=Depends(get_db)):
    rows = db.scalars(select(Contribution)).all()
    by_status = Counter(c.status for c in rows)
    finals = [c for c in rows if c.status == "final"]
    double = [c for c in rows if len(c.labels) >= 2]
    pairs = [(c.labels[0].label, c.labels[1].label) for c in double]
    return {"total": len(rows), "by_status": dict(by_status), "by_label": dict(Counter(c.final_label for c in finals)),
            "officers_labelling": len({x.officer_id for c in rows for x in c.labels}),
            "agreement": {"double_labelled": len(double), "agree": sum(a == b for a, b in pairs),
                          "percent": round(100 * sum(a == b for a, b in pairs) / len(pairs), 1) if pairs else None,
                          "kappa_first_two_labels": _kappa(pairs) if len(pairs) >= 10 else None},
            "model_vs_experts": model_vs_experts(finals),
            "note": "Photos were taken and given through the app and labelled from the photo by officers; this is not a trial on real farms."}


SHEET = ["file", "label", "field_id", "date", "upazila", "district", "crop_stage", "variety", "labeller", "labeller_confidence", "notes"]
README = """DhanCheck contributed photos (expert-labelled)
=================================================
photos/            leaf photos given by farmers with consent (location data removed)
labels.csv         the label sheet: columns are exactly what `python -m ml.primary_ingest` expects

    python -m ml.primary_ingest --raw <this folder> --out data/primary --reference data/merged_v3 --reference-splits results/splits_v3.csv

This is a LOCKED TEST SET. Never train on it and never pick a threshold with it.
A photo is listed only if two officers agreed on its label (a third officer broke ties). labeller = the officers who agreed.
labeller_confidence is the weakest of their stated confidences. field_id is an opaque id per farmer (same farmer = same id).
Photos come from phones through the app, labelled from the photo alone (no visit to the field), so a label can still be wrong.
"""


@router.get("/admin/contributions/export")
def export(request: Request, _=Depends(admin_only), db=Depends(get_db)):
    finals = [c for c in db.scalars(select(Contribution).where(Contribution.status == "final").order_by(Contribution.id)).all()
              if c.final_label in IN_SCOPE + OUT_OF_SCOPE and (contrib_dir() / c.file_name).is_file()]
    secret = str(request.app.state.jwt_secret).encode()
    order = {k: i for i, k in enumerate(CONFIDENCE)}
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=SHEET)
    w.writeheader()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("README.txt", README)
        for c in finals:
            agreeing = [x for x in c.labels if x.label == c.final_label]
            weakest = max(agreeing, key=lambda x: order[x.confidence]).confidence
            field = "app-" + hmac.new(secret, str(c.user_id).encode(), hashlib.sha256).hexdigest()[:8]
            w.writerow({"file": f"photos/{c.file_name}", "label": c.final_label, "field_id": field, "date": c.taken_on.isoformat(),
                        "upazila": c.upazila or "", "district": c.district or "", "crop_stage": "", "variety": "",
                        "labeller": "+".join(f"officer-{x.officer_id}" for x in agreeing), "labeller_confidence": weakest,
                        "notes": " | ".join(x.note for x in c.labels if x.note)})
            z.write(contrib_dir() / c.file_name, f"photos/{c.file_name}")
        z.writestr("labels.csv", out.getvalue())
    stamp = datetime.now().strftime("%Y%m%d")
    return Response(buf.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="dhancheck_contributions_{stamp}.zip"'})
