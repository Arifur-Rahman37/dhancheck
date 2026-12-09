"""Turn the team's OWN field photos + the expert's label sheet into a clean, checkable test set.

    python -m ml.primary_ingest --raw data/primary_raw --out data/primary \
        --reference data/merged_v3 --reference-splits results/splits_v3.csv

data/primary_raw/ holds the photos (any sub-folders) and labels.csv (see docs/FIELD_DATA_PROTOCOL_BN.md):
    file,label,field_id,date,upazila,district,crop_stage,variety,labeller,labeller_confidence,notes
It checks every row, shrinks photos to at most 512 px on the long side (the same as the public data), writes
data/primary/images/<label>/..., data/primary/manifest.csv and data/primary/ingest_report.json, and FLAGS any photo that
looks like a copy of a photo we already train on (so the test set stays independent).

This set is a LOCKED TEST SET: never train on it, never pick a threshold with it (ml/primary_eval.py says so too).
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image, ImageOps

from .imgtools import analyse_image_pil, sha1_file

CLASSES = ["Bacterial_Leaf_Blight", "Blast", "Brown_Spot", "Narrow_Brown_Spot", "Normal_Leaf", "Sheath_Blight", "Tungro"]
OUT_OF_SCOPE = ["Other_Disease", "Not_Rice"]       # a rice disease we do not model / a photo that is not a rice leaf
LABELS = CLASSES + OUT_OF_SCOPE
CONFIDENCE = ["sure", "probably", "unsure"]
REQUIRED = ["file", "label", "field_id"]
MAX_SIDE, MIN_SIDE, NEAR_DUP_BITS = 512, 224, 20    # 20 of 256 bits: the same rule as the public-data audit


def check_sheet(df: pd.DataFrame, raw: Path) -> tuple[list[str], list[str]]:
    """Return (errors, warnings). Errors stop the ingest; warnings are listed in the report."""
    errors, warns = [], []
    for c in REQUIRED:
        if c not in df.columns:
            errors.append(f"column '{c}' is missing from the label sheet")
    if errors:
        return errors, warns
    for i, r in df.iterrows():
        row = f"row {i + 2} ({r['file']})"
        if not (raw / str(r["file"])).is_file():
            errors.append(f"{row}: photo file not found")
        if r["label"] not in LABELS:
            errors.append(f"{row}: label '{r['label']}' is not one of {LABELS}")
        if pd.isna(r["field_id"]) or not str(r["field_id"]).strip():
            errors.append(f"{row}: field_id is empty (needed so photos of the same field stay together)")
        conf = r.get("labeller_confidence")
        if isinstance(conf, str) and conf and conf not in CONFIDENCE:
            errors.append(f"{row}: labeller_confidence '{conf}' must be one of {CONFIDENCE}")
        if pd.isna(r.get("labeller")) or not str(r.get("labeller", "")).strip():
            warns.append(f"{row}: labeller is empty (who confirmed the label?)")
    if df["file"].duplicated().any():
        errors.append("the same file name is listed more than once: " + ", ".join(df.loc[df["file"].duplicated(), "file"].astype(str).head(5)))
    return errors, warns


def load_reference_hashes(root: Path, splits: Path) -> tuple[np.ndarray, list[str]]:
    df = pd.read_csv(splits)
    hashes, names = [], []
    for p in df["path"]:
        with Image.open(root / p) as im:
            hashes.append(analyse_image_pil(im.convert("RGB"))["dhash"])
        names.append(p)
    return np.array(hashes), names


def nearest(h: np.ndarray, ref: np.ndarray) -> tuple[int, int]:
    """Smallest Hamming distance (in bits) from hash h to the reference hashes, and its index."""
    x = np.unpackbits(np.bitwise_xor(ref, h[None, :]), axis=1).sum(1)
    j = int(x.argmin())
    return int(x[j]), j


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--sheet", type=Path, default=None, help="default: <raw>/labels.csv")
    ap.add_argument("--out", type=Path, default=Path("data/primary"))
    ap.add_argument("--reference", type=Path, default=None, help="folder of the training photos, to flag copies")
    ap.add_argument("--reference-splits", type=Path, default=None)
    a = ap.parse_args()
    sheet = a.sheet or a.raw / "labels.csv"
    df = pd.read_csv(sheet, dtype=str).fillna("")
    errors, warns = check_sheet(df, a.raw)
    if errors:
        print("STOP - fix these in the label sheet first:")
        for e in errors[:40]:
            print("  -", e)
        raise SystemExit(1)

    ref = ref_names = None
    if a.reference and a.reference_splits:
        print("hashing the training photos to look for copies ...", flush=True)
        ref, ref_names = load_reference_hashes(a.reference, a.reference_splits)

    out_img = a.out / "images"
    if out_img.exists():
        shutil.rmtree(out_img)
    rows, seen, per_field = [], {}, {}
    for _, r in df.iterrows():
        src = a.raw / r["file"]
        sha = sha1_file(src)
        status, why = "ok", ""
        if sha in seen:
            status, why = "excluded", f"exact duplicate of {seen[sha]}"
        seen.setdefault(sha, r["file"])
        try:
            with Image.open(src) as im:
                im = ImageOps.exif_transpose(im).convert("RGB")    # phones store the rotation in EXIF
                if min(im.size) < MIN_SIDE and status == "ok":
                    status, why = "excluded", f"too small ({im.size[0]}x{im.size[1]}, need {MIN_SIDE}+ px on the short side)"
                im.thumbnail((MAX_SIDE, MAX_SIDE))
                info = analyse_image_pil(im)
                field = str(r["field_id"]).strip().replace("/", "-").replace(" ", "_")
                per_field[(field, r["label"])] = per_field.get((field, r["label"]), 0) + 1
                rel = Path("images") / r["label"] / f"primary__{field}__{per_field[(field, r['label'])]:03d}.jpg"
                if status == "ok":
                    (a.out / rel).parent.mkdir(parents=True, exist_ok=True)
                    im.save(a.out / rel, "JPEG", quality=92)
        except Exception as e:                                       # unreadable file
            status, why, rel, info, field = "excluded", f"unreadable: {e}", Path(""), None, str(r["field_id"])
        dist, near = (None, "")
        if ref is not None and info is not None:
            dist, j = nearest(info["dhash"], ref)
            near = ref_names[j]
            if dist <= NEAR_DUP_BITS and status == "ok":
                status, why = "excluded", f"looks like training photo {near} ({dist}/256 bits different)"
        rows.append({"path": rel.as_posix() if status == "ok" else "", "source_file": r["file"], "label": r["label"], "field_id": field,
                     "group_id": field, "date": r.get("date", ""), "upazila": r.get("upazila", ""), "district": r.get("district", ""),
                     "crop_stage": r.get("crop_stage", ""), "variety": r.get("variety", ""), "labeller": r.get("labeller", ""),
                     "labeller_confidence": r.get("labeller_confidence", "") or "sure", "notes": r.get("notes", ""), "sha1": sha,
                     "nearest_training_photo": near, "nearest_distance_bits": dist, "status": status, "excluded_because": why})
    man = pd.DataFrame(rows)
    a.out.mkdir(parents=True, exist_ok=True)
    man.to_csv(a.out / "manifest.csv", index=False)
    ok = man[man["status"] == "ok"]
    rep = {"photos_in_sheet": int(len(man)), "photos_kept": int(len(ok)), "excluded": man[man["status"] != "ok"][["source_file", "excluded_because"]].to_dict("records"),
           "per_label": ok["label"].value_counts().to_dict(), "fields": int(ok["field_id"].nunique()),
           "photos_per_field_median": float(ok.groupby("field_id").size().median()) if len(ok) else 0,
           "labeller_confidence": ok["labeller_confidence"].value_counts().to_dict(), "warnings": warns,
           "checked_against_training_photos": ref is not None}
    (a.out / "ingest_report.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False))
    print(f"kept {rep['photos_kept']} of {rep['photos_in_sheet']} photos from {rep['fields']} fields; per label: {rep['per_label']}")
    for x in rep["excluded"][:15]:
        print("  excluded:", x["source_file"], "-", x["excluded_because"])
    for w in warns[:10]:
        print("  warning:", w)
    small = [k for k, v in rep["per_label"].items() if v < 20 and k in CLASSES]
    if small:
        print("  note: fewer than 20 photos for", small, "- numbers for these classes will be very uncertain.")
    if ref is None:
        print("  note: no --reference given, so copies of training photos were NOT checked.")


if __name__ == "__main__":
    main()
