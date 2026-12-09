"""Contributed photos: consent, privacy, blind two-officer labelling, model-vs-expert numbers, export that ml.primary_ingest accepts."""
import csv
import io
import zipfile

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend.app.db import Contribution, ContributionLabel
from tests.platform_helpers import login, make_app, register


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("DHAN_SECRET", "test-secret-that-is-long-enough-32-bytes!!")
    monkeypatch.setenv("DHAN_CONTRIB_DIR", str(tmp_path / "contrib"))
    return make_app(tmp_path)


@pytest.fixture
def c(app):
    with TestClient(app) as c:
        yield c


def photo(seed=0, size=300, exif=False):
    rng = np.random.default_rng(seed)
    im = Image.fromarray(rng.integers(30, 220, (size, size, 3)).astype(np.uint8))
    b = io.BytesIO()
    if exif:
        ex = Image.Exif()
        ex[0x010E] = "farmer's description"
        ex[0x8825] = {1: "N", 2: (23.0, 45.0, 0.0), 3: "E", 4: (90.0, 20.0, 0.0)}      # GPS position
        im.save(b, format="JPEG", exif=ex)
    else:
        im.save(b, format="JPEG")
    return b.getvalue()


def give(c, h, seed=0, consent="true", **kw):
    return c.post("/api/contributions", files={"file": ("leaf.jpg", photo(seed, **kw), "image/jpeg")}, data={"consent": consent}, headers=h)


def officer(c, n):
    return login(c, f"officer{n}@dhancheck.demo")


def rows(app):
    with app.state.session_factory() as db:
        out = db.query(Contribution).all()
        for c in out:
            _ = c.labels                      # load while the session is open
        return out


def label(c, h, cid, lab, conf="sure", note=""):
    return c.post(f"/api/officer/review/{cid}", json={"label": lab, "confidence": conf, "note": note}, headers=h)


def finalise(c, h_a, h_b, cid, lab="Blast"):
    assert label(c, h_a, cid, lab).status_code == 201
    r = label(c, h_b, cid, lab)
    assert r.status_code == 201 and r.json()["status"] == "final"


# ---------- consent and privacy ----------

def test_nothing_is_stored_without_consent(c, tmp_path):
    h, _ = register(c, "f1@x.com")
    r = give(c, h, consent="false")
    assert r.status_code == 422 and r.json()["detail"] == "consent_required"
    assert not (tmp_path / "contrib").exists() or not list((tmp_path / "contrib").iterdir())


def test_contributing_stores_a_clean_file_and_tells_the_farmer_nothing_about_the_model(c, app, tmp_path):
    h, _ = register(c, "f2@x.com")
    r = give(c, h, exif=True)
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "pending" and body["expert_label"] is None
    assert not any(k.startswith("model") for k in body)
    (row,) = rows(app)
    stored = tmp_path / "contrib" / row.file_name
    assert stored.is_file() and row.file_name.endswith(".jpg") and "leaf" not in row.file_name     # random name
    ex = Image.open(stored).getexif()
    assert not dict(ex) and not ex.get_ifd(0x8825)                                                 # no description, no GPS position
    assert row.model_status in {"ok", "not_sure", "not_rice_leaf"}                                 # computed on the server
    assert row.upazila == "Savar"


def test_same_photo_twice_and_bad_photos_are_refused(c, app):
    h, _ = register(c, "f3@x.com")
    assert give(c, h, seed=5).status_code == 201
    assert give(c, h, seed=5).json()["detail"] == "already_contributed"
    flat = Image.new("RGB", (300, 300), (120, 120, 120))
    b = io.BytesIO(); flat.save(b, format="JPEG")
    r = c.post("/api/contributions", files={"file": ("x.jpg", b.getvalue(), "image/jpeg")}, data={"consent": "true"}, headers=h)
    assert r.status_code == 422 and r.json()["detail"] == "bad_photo"
    assert c.post("/api/contributions", files={"file": ("x.jpg", b"not an image", "image/jpeg")}, data={"consent": "true"}, headers=h).status_code == 415
    assert len(rows(app)) == 1


def test_only_signed_in_farmers_can_contribute(c):
    assert give(c, {}).status_code == 401
    assert give(c, officer(c, 1)).status_code == 403


# ---------- blind two-officer labelling ----------

def test_officers_see_no_model_answer_and_two_matching_labels_make_it_final(c, app):
    f, _ = register(c, "f4@x.com")
    cid = give(c, f).json()["id"]
    o1, o2 = officer(c, 1), officer(c, 2)
    q = c.get("/api/officer/review-queue", headers=o1).json()
    assert q["waiting"] == 1 and set(q["items"][0]) == {"id", "taken_on", "upazila"}
    assert "Blast" in q["labels"] and "Unreadable" in q["labels"]
    img = c.get(f"/api/officer/review/{cid}/photo", headers=o1)
    assert img.status_code == 200 and img.headers["content-type"] == "image/jpeg" and img.headers["cache-control"] == "private, no-store"
    assert c.get(f"/api/officer/review/{cid}/photo", headers=f).status_code == 403              # not even the farmer's own, through this route
    assert c.get(f"/api/officer/review/{cid}/photo").status_code == 401

    assert label(c, o1, cid, "Blast").json() == {"status": "pending"}
    assert label(c, o1, cid, "Blast").status_code == 409                                       # one label per officer
    assert c.get("/api/officer/review-queue", headers=o1).json()["waiting"] == 0              # gone from officer 1's queue...
    assert c.get("/api/officer/review-queue", headers=o2).json()["waiting"] == 1              # ...still there for officer 2
    assert label(c, o2, cid, "Blast").json() == {"status": "final"}
    assert c.get("/api/contributions", headers=f).json()[0]["expert_label"] == "Blast"
    assert c.get("/api/officer/review-queue", headers=officer(c, 3)).json()["waiting"] == 0   # done: nobody needs to label it again


def test_disagreement_goes_to_a_third_officer_who_decides(c, app):
    f, _ = register(c, "f5@x.com")
    cid = give(c, f).json()["id"]
    o = {n: officer(c, n) for n in (1, 2, 3, 4)}
    label(c, o[1], cid, "Blast")
    assert label(c, o[2], cid, "Tungro").json() == {"status": "disputed"}
    assert c.get("/api/contributions", headers=f).json()[0]["expert_label"] is None
    assert c.get("/api/officer/review-queue", headers=o[3]).json()["waiting"] == 1
    assert label(c, o[3], cid, "Blast").json() == {"status": "final"}
    assert rows(app)[0].final_label == "Blast"
    assert label(c, o[4], cid, "Blast").status_code == 404                                     # a photo gets at most three labels


def test_three_different_labels_stay_disputed_and_two_unreadable_reject(c, app):
    f, _ = register(c, "f6@x.com")
    a, b = give(c, f, seed=1).json()["id"], give(c, f, seed=2).json()["id"]
    o = {n: officer(c, n) for n in (1, 2, 3)}
    for n, lab in zip((1, 2, 3), ("Blast", "Tungro", "Brown_Spot")):
        assert label(c, o[n], a, lab).status_code == 201
    label(c, o[1], b, "Unreadable"); label(c, o[2], b, "Unreadable")
    got = {r.id: r for r in rows(app)}
    assert got[a].status == "disputed" and got[a].final_label is None
    assert got[b].status == "rejected" and got[b].final_label is None


def test_review_rules(c):
    f, _ = register(c, "f7@x.com")
    cid = give(c, f).json()["id"]
    o1 = officer(c, 1)
    assert label(c, o1, cid, "Rust").status_code == 422
    assert c.post(f"/api/officer/review/{cid}", json={"label": "Blast", "confidence": "maybe"}, headers=o1).status_code == 422
    assert label(c, o1, 9999, "Blast").status_code == 404
    assert c.get("/api/officer/review-queue", headers=login(c, "officer.pending@dhancheck.demo")).status_code == 403   # not approved yet
    assert c.get("/api/officer/review-queue", headers=f).status_code == 403


def test_photos_with_one_label_are_offered_first(c):
    f, _ = register(c, "f8@x.com")
    first, second = give(c, f, seed=1).json()["id"], give(c, f, seed=2).json()["id"]
    label(c, officer(c, 1), second, "Blast")
    ids = [x["id"] for x in c.get("/api/officer/review-queue", headers=officer(c, 2)).json()["items"]]
    assert ids == [second, first]


# ---------- admin: model vs experts, export ----------

def test_admin_summary_counts_agreement_and_model_against_experts(c, app):
    f, _ = register(c, "f9@x.com")
    o1, o2 = officer(c, 1), officer(c, 2)
    ids = [give(c, f, seed=s).json()["id"] for s in range(3)]
    finalise(c, o1, o2, ids[0], "Blast")
    finalise(c, o1, o2, ids[1], "Not_Rice")
    label(c, o1, ids[2], "Blast"); label(c, o2, ids[2], "Tungro")                              # disputed
    adm = login(c, "admin@dhancheck.demo")
    s = c.get("/api/admin/contributions/summary", headers=adm).json()
    assert s["total"] == 3 and s["by_status"] == {"final": 2, "disputed": 1}
    assert s["by_label"] == {"Blast": 1, "Not_Rice": 1} and s["officers_labelling"] == 2
    assert s["agreement"]["double_labelled"] == 3 and s["agreement"]["agree"] == 2 and s["agreement"]["percent"] == 66.7
    m = s["model_vs_experts"]
    assert m["n"] == 2 and m["answered"] + m["not_sure"] + m["guard_flagged_not_leaf"] == 2
    assert m["confident_wrong"] == m["answered"] - m["right_when_answered"]
    # an in-scope answer on a photo experts call Not_Rice can never count as right
    by_id = {r.id: r for r in rows(app)}
    expected_right = int(by_id[ids[0]].model_status == "ok" and by_id[ids[0]].model_label == "Blast")
    assert m["right_when_answered"] == expected_right
    assert c.get("/api/admin/contributions/summary", headers=o1).status_code == 403


def test_export_is_a_zip_that_primary_ingest_accepts(c, app, tmp_path):
    from ml.primary_ingest import check_sheet
    f, _ = register(c, "f10@x.com")
    o1, o2 = officer(c, 1), officer(c, 2)
    a, b, d = (give(c, f, seed=s).json()["id"] for s in (11, 12, 13))
    label(c, o1, a, "Blast", "sure", "lesions with grey centre"); label(c, o2, a, "Blast", "probably")
    finalise(c, o1, o2, b, "Normal_Leaf")
    label(c, o1, d, "Tungro")                                                                   # only one label: must not be exported
    adm = login(c, "admin@dhancheck.demo")
    r = c.get("/api/admin/contributions/export", headers=adm)
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    assert c.get("/api/admin/contributions/export", headers=o1).status_code == 403
    raw = tmp_path / "raw"
    zipfile.ZipFile(io.BytesIO(r.content)).extractall(raw)
    assert (raw / "README.txt").read_text().startswith("DhanCheck contributed photos") and "LOCKED TEST SET" in (raw / "README.txt").read_text()
    df = pd.read_csv(raw / "labels.csv")
    assert list(df.columns) == ["file", "label", "field_id", "date", "upazila", "district", "crop_stage", "variety", "labeller",
                                "labeller_confidence", "notes"]
    assert sorted(df["label"]) == ["Blast", "Normal_Leaf"] and len(df) == 2
    errors, _warn = check_sheet(df, raw)
    assert errors == []                                                                          # the project's own checker is happy
    row = df[df["label"] == "Blast"].iloc[0]
    assert row["labeller_confidence"] == "probably"                                              # the weaker of "sure" and "probably"
    assert row["notes"] == "lesions with grey centre" and row["labeller"].count("officer-") == 2
    assert row["field_id"].startswith("app-") and "f10" not in open(raw / "labels.csv").read()  # no farmer name or email in the export


# ---------- withdrawing and deleting accounts ----------

def test_farmer_can_withdraw_one_or_all_and_nobody_else_can(c, app, tmp_path):
    f, _ = register(c, "f11@x.com")
    other, _ = register(c, "f12@x.com")
    a, b = give(c, f, seed=1).json()["id"], give(c, f, seed=2).json()["id"]
    label(c, officer(c, 1), a, "Blast")
    files = {r.file_name for r in rows(app)}
    assert c.delete(f"/api/contributions/{a}", headers=other).status_code == 404               # not theirs
    assert c.delete(f"/api/contributions/{a}", headers=f).status_code == 204
    assert c.delete(f"/api/contributions/{a}", headers=f).status_code == 404
    with app.state.session_factory() as db:
        assert db.query(ContributionLabel).count() == 0                                         # its labels went with it
    assert c.delete("/api/contributions", headers=f).json() == {"withdrawn": 1}
    assert not any((tmp_path / "contrib" / n).exists() for n in files)
    assert c.get("/api/contributions", headers=f).json() == []


def test_deleting_an_account_removes_its_photos_and_an_officers_labels_are_redecided(c, app, tmp_path):
    f, user = register(c, "f13@x.com", password="Farmer123")
    cid = give(c, f).json()["id"]
    o1, o2 = officer(c, 1), officer(c, 2)
    finalise(c, o1, o2, cid, "Blast")
    # officer 2 leaves: the photo is no longer final, it waits for another label
    assert c.request("DELETE", "/api/me", json={"password": "Demo@12345"}, headers=o2).status_code == 204
    r = rows(app)[0]
    assert r.status == "pending" and r.final_label is None and len(r.labels) == 1
    # the farmer leaves: photo file and row go
    name = r.file_name
    assert (tmp_path / "contrib" / name).exists()
    assert c.request("DELETE", "/api/me", json={"password": "Farmer123"}, headers=f).status_code == 204
    assert rows(app) == [] and not (tmp_path / "contrib" / name).exists()
