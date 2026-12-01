"""Add NEW photos to an existing split WITHOUT moving any old photo.

Why: to compare an old model and a retrained model fairly, the old test photos must stay the test photos.
Rules
  * a photo that is already in --old-splits keeps its split (train / val / test);
  * a new photo whose near-duplicate group contains an old TEST photo is excluded (it would leak or inflate the test);
  * a new photo whose group contains an old VAL photo goes to val, otherwise (group has old train photos) to train;
  * groups made only of new photos are split by group, stratified by class: ~1/7 test, ~1/6 of the rest val.
Usage:
    python -m ml.extend_splits --manifest results/data_audit_v3/manifest.csv --old-splits results/splits_merged.csv \
        --out results/splits_v3.csv [--sources data/merged_v3/dhan_sources.csv]
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
from sklearn.model_selection import StratifiedGroupKFold


def extend(manifest: pd.DataFrame, old: pd.DataFrame, seed: int = 42) -> pd.DataFrame:
    df = manifest[manifest["exclude_reason"].fillna("") == ""].copy().reset_index(drop=True)
    old_split = dict(zip(old["path"], old["split"]))
    df["origin"] = df["path"].map(lambda p: "old" if p in old_split else "new")
    df["split"] = df["path"].map(old_split)          # NaN for new photos
    df["cv_fold"] = -1

    # new photos that share a near-duplicate group with old photos
    by_group_old = df[df["origin"] == "old"].groupby("group_id")["split"].agg(set)
    drop = []
    for i, r in df[df["origin"] == "new"].iterrows():
        olds = by_group_old.get(r["group_id"])
        if not olds:
            continue
        if "test" in olds:
            drop.append(i)
        elif "val" in olds:
            df.at[i, "split"] = "val"
        else:
            df.at[i, "split"] = "train"
    df = df.drop(index=drop).reset_index(drop=True)
    n_leak_dropped = len(drop)

    new = df[(df["origin"] == "new") & df["split"].isna()]
    if len(new):
        sgk = StratifiedGroupKFold(n_splits=7, shuffle=True, random_state=seed)
        _, test_pos = next(sgk.split(new, new["class"], new["group_id"]))
        df.loc[new.index[test_pos], "split"] = "test"
        rest = df[(df["origin"] == "new") & df["split"].isna()]
        sgk = StratifiedGroupKFold(n_splits=6, shuffle=True, random_state=seed + 1)
        _, val_pos = next(sgk.split(rest, rest["class"], rest["group_id"]))
        df.loc[rest.index[val_pos], "split"] = "val"
        df.loc[df["split"].isna(), "split"] = "train"

    # old photos never move
    chk = df[df["origin"] == "old"]
    assert (chk["split"] == chk["path"].map(old_split)).all()
    # a group lives in exactly one split
    leaks = df.groupby("group_id")["split"].nunique()
    assert (leaks == 1).all(), "group leakage between splits"
    df.attrs["dropped_for_test_leak"] = n_leak_dropped
    return df


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--old-splits", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--sources", type=Path, default=None, help="sidecar written by merge_external (adds a 'background' column)")
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    df = extend(pd.read_csv(a.manifest), pd.read_csv(a.old_splits), a.seed)
    df["background"] = "white_or_old"
    if a.sources and a.sources.exists():
        bgmap = dict(zip(*pd.read_csv(a.sources)[["path", "background"]].T.values))
        df.loc[df["origin"] == "new", "background"] = df.loc[df["origin"] == "new", "path"].map(bgmap).fillna("unknown")
    a.out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(a.out, index=False)
    print(pd.crosstab([df["origin"], df["class"]], df["split"], margins=True))
    print("new photos dropped because they near-duplicate an OLD TEST photo:", df.attrs.get("dropped_for_test_leak"))
    print("\nNo group appears in more than one split; no old photo moved.")


if __name__ == "__main__":
    main()
