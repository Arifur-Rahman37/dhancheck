"""Group-aware train/val/test split (near-duplicates never cross splits).

Usage:
    python -m ml.make_splits --manifest results/data_audit/manifest.csv --out results/splits.csv
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
from sklearn.model_selection import StratifiedGroupKFold


def make_splits(manifest: pd.DataFrame, seed: int = 42, cv_folds: int = 5) -> pd.DataFrame:
    df = manifest[manifest["exclude_reason"].fillna("") == ""].copy().reset_index(drop=True)
    df["split"] = "train"
    df["cv_fold"] = -1

    # test ~ 1/7 of data
    sgk = StratifiedGroupKFold(n_splits=7, shuffle=True, random_state=seed)
    _, test_idx = next(sgk.split(df, df["class"], df["group_id"]))
    df.loc[test_idx, "split"] = "test"

    # val ~ 1/6 of the rest
    rest = df[df["split"] == "train"]
    sgk = StratifiedGroupKFold(n_splits=6, shuffle=True, random_state=seed + 1)
    _, val_pos = next(sgk.split(rest, rest["class"], rest["group_id"]))
    df.loc[rest.index[val_pos], "split"] = "val"

    # cross-validation folds over everything that is not test
    dev = df[df["split"] != "test"]
    sgk = StratifiedGroupKFold(n_splits=cv_folds, shuffle=True, random_state=seed + 2)
    for k, (_, idx) in enumerate(sgk.split(dev, dev["class"], dev["group_id"])):
        df.loc[dev.index[idx], "cv_fold"] = k

    # safety: a group must live in exactly one split
    leaks = df.groupby("group_id")["split"].nunique()
    assert (leaks == 1).all(), "group leakage between splits"
    return df


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", type=Path, default=Path("results/data_audit/manifest.csv"))
    ap.add_argument("--out", type=Path, default=Path("results/splits.csv"))
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    df = make_splits(pd.read_csv(a.manifest), a.seed)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(a.out, index=False)
    print(pd.crosstab(df["class"], df["split"], margins=True))
    print("\nNo group appears in more than one split.")


if __name__ == "__main__":
    main()
