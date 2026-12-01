"""Audit an image dataset: structure, corrupt files, duplicates, near-duplicates, quality.

Usage:
    python -m ml.audit_data --data data/riceleafbd --out results/data_audit
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from .imgtools import UnionFind, analyse_image, near_duplicate_pairs, sha1_file

EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}


def list_images(root: Path):
    return sorted(p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in EXTS)


def structure_summary(root: Path, files, depth: int = 3) -> list[str]:
    counts = Counter()
    for p in files:
        parts = p.relative_to(root).parts[:-1]
        for d in range(1, min(depth, len(parts)) + 1):
            counts["/".join(parts[:d])] += 1
        if not parts:
            counts["(top level)"] += 1
    return [f"{k}: {v}" for k, v in sorted(counts.items())]


def run_audit(data: Path, out: Path, threshold: int = 20, class_depth: int = 1,
              review_threshold: int = 12, manual_exclude: Path | None = None) -> dict:
    files = list_images(data)
    if not files:
        raise SystemExit(f"No images found under {data}")
    out.mkdir(parents=True, exist_ok=True)

    rows, hashes, ok_index = [], [], []
    for p in files:
        rel = p.relative_to(data)
        parts = rel.parts
        label = parts[class_depth - 1] if len(parts) > class_depth else "(none)"
        row = {"path": rel.as_posix(), "class": label, "bytes": p.stat().st_size,
               "sha1": sha1_file(p), "corrupt": False}
        try:
            info = analyse_image(p)
            hashes.append(info.pop("dhash"))
            ok_index.append(len(rows))
            row.update(info)
        except Exception as e:  # corrupt or unreadable
            row["corrupt"] = True
            row["error"] = str(e)[:120]
        rows.append(row)
    df = pd.DataFrame(rows)

    # exact duplicates (same bytes)
    dup_mask = df.duplicated("sha1", keep=False)
    exact = df[dup_mask].sort_values("sha1")[["sha1", "path", "class"]]
    exact.to_csv(out / "exact_duplicates.csv", index=False)

    # near duplicates (perceptual hash) among readable images.
    # Same-class pairs are merged into one group (same plant / burst shots).
    # Cross-class pairs are NOT merged: they are listed for manual review.
    pairs = []
    uf = UnionFind(len(df))
    if hashes:
        h = np.stack(hashes)
        for a_, b_, d in near_duplicate_pairs(h, threshold):
            i, j = ok_index[a_], ok_index[b_]
            cross = df.at[i, "class"] != df.at[j, "class"]
            pairs.append({"a": df.at[i, "path"], "b": df.at[j, "path"], "distance": d,
                          "class_a": df.at[i, "class"], "class_b": df.at[j, "class"],
                          "cross_class": cross})
            if not cross:
                uf.union(i, j)
    for _, idx in df[dup_mask].groupby("sha1").groups.items():
        idx = list(idx)
        for k in idx[1:]:
            if df.at[idx[0], "class"] == df.at[k, "class"]:
                uf.union(idx[0], k)
    pdf = pd.DataFrame(pairs, columns=["a", "b", "distance", "class_a", "class_b", "cross_class"])
    pdf.sort_values("distance").to_csv(out / "near_duplicate_pairs.csv", index=False)
    review = pdf[pdf["cross_class"] & (pdf["distance"] <= review_threshold)].sort_values("distance")
    review.to_csv(out / "cross_class_review.csv", index=False)

    df["group_id"] = [uf.find(i) for i in range(len(df))]
    df["group_size"] = df.groupby("group_id")["path"].transform("count")

    # exclusions: corrupt files, extra copies of the same bytes, bytes that appear in 2+ classes
    df["exclude_reason"] = ""
    df.loc[df["corrupt"], "exclude_reason"] = "corrupt"
    extra = df.duplicated(["sha1", "class"], keep="first") & ~df["corrupt"]
    df.loc[extra & (df["exclude_reason"] == ""), "exclude_reason"] = "exact_duplicate_copy"
    multi = df.groupby("sha1")["class"].transform("nunique") > 1
    df.loc[multi & (df["exclude_reason"] == ""), "exclude_reason"] = "same_bytes_in_two_classes"
    if manual_exclude and Path(manual_exclude).exists():
        listed = {ln.strip() for ln in Path(manual_exclude).read_text().splitlines()
                  if ln.strip() and not ln.startswith("#")}
        hit = df["path"].isin(listed) & (df["exclude_reason"] == "")
        df.loc[hit, "exclude_reason"] = "manual_review"
    df.to_csv(out / "manifest.csv", index=False)

    good = df[~df["corrupt"]]
    per_class = good.groupby("class").agg(
        count=("path", "count"),
        width_median=("width", "median"), height_median=("height", "median"),
        blur_median=("blur_score", "median"), brightness_median=("brightness", "median"),
    ).round(1)
    per_class["in_duplicate_groups"] = good[good["group_size"] > 1].groupby("class")["path"].count()
    per_class = per_class.fillna(0)

    summary = {
        "images_found": int(len(df)),
        "corrupt_files": int(df["corrupt"].sum()),
        "exact_duplicate_files": int(dup_mask.sum()),
        "near_duplicate_pairs": int(len(pdf)),
        "near_duplicate_threshold_bits_of_256": threshold,
        "groups_with_more_than_one_image": int((df.groupby("group_id").size() > 1).sum()),
        "images_in_such_groups": int((df["group_size"] > 1).sum()),
        "cross_class_pairs_to_review": int(len(review)),
        "review_threshold_bits": review_threshold,
        "excluded_images": {k: int(v) for k, v in df.loc[df["exclude_reason"] != "", "exclude_reason"].value_counts().items()},
        "class_counts": {k: int(v) for k, v in df["class"].value_counts().items()},
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2))

    struct = structure_summary(data, files)
    md = ["# Data audit", "", "## Folder structure (image counts)", ""]
    md += [f"- {s}" for s in struct]
    md += ["", "## Summary", ""] + [f"- {k}: {v}" for k, v in summary.items() if k != "class_counts"]
    md += ["", "## Per class", "", per_class.to_markdown() if _has_tabulate() else per_class.to_string()]
    (out / "summary.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))
    return summary


def _has_tabulate() -> bool:
    try:
        import tabulate  # noqa: F401
        return True
    except ImportError:
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, type=Path)
    ap.add_argument("--out", default=Path("results/data_audit"), type=Path)
    ap.add_argument("--threshold", type=int, default=20, help="max dHash bit distance (of 256)")
    ap.add_argument("--review-threshold", type=int, default=12,
                    help="cross-class pairs at or below this distance are listed for manual review")
    ap.add_argument("--manual-exclude", type=Path, default=Path("configs/manual_exclude.txt"),
                    help="text file of image paths to drop after manual review")
    ap.add_argument("--class-depth", type=int, default=1,
                    help="which folder level (under --data) is the class name")
    a = ap.parse_args()
    run_audit(a.data, a.out, a.threshold, a.class_depth, a.review_threshold, a.manual_exclude)


if __name__ == "__main__":
    main()
