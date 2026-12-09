"""Study of OUR OWN: what goes wrong when a classifier is built from other people's (secondary) datasets, and how much
of it can be measured and fixed. Uses frozen ImageNet features + a linear classifier (see ml/study_features.py for why),
so every number below depends on the DATA and the SPLIT, not on training luck.

    python -m ml.study --out results/study          # needs results/study/feats_*.npy from ml.study_features

Experiments (all write into results/study/study_frozen.json):
  A  three networks, official group-aware split (AI3, frozen version)
  B  LEAKAGE: random split vs group-aware split, 10 repeats - how much accuracy is only "seen a copy of this photo"
  C  SOURCE SHIFT: train on one dataset, test on another (leak-free), plus what the 'not sure' rule does
  D  SHORTCUT: can a classifier tell WHICH DATASET a photo came from, inside one disease class?
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.model_selection import StratifiedGroupKFold, StratifiedKFold
from sklearn.preprocessing import StandardScaler

NETS = ("efficientnet_b0", "mobilenet_v2", "resnet50")
C_REG = 0.05            # fixed for every experiment (picked once on the official validation split)
SHARED = {              # classes that exist in BOTH datasets of a pair
    ("rlbd", "dhan"): ["Blast", "Sheath_Blight", "Tungro"],
    ("gh", "dhan"): ["Blast", "Brown_Spot"],
}


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95 % Wilson interval for a proportion k/n (better than the normal one for small n or values near 0/1)."""
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (float(max(0.0, c - h)), float(min(1.0, c + h)))


def source_of(path: str) -> str:
    """rlbd = RiceLeafBD, gh = GitHub field set, dhan = Dhan-Shomadhan (file prefix written by ml/merge_external.py)."""
    p = str(path).split("/")[-1].split("__")[0]
    return "dhan" if p.startswith("dhan") else p


def style_of(path: str) -> str:
    p = str(path).split("/")[-1].split("__")[0]
    return {"dhan-field": "field", "dhan-white": "white", "gh": "field", "rlbd": "white"}.get(p, p)


def fold_split(df: pd.DataFrame, seed: int, grouped: bool, k: int = 7):
    """Same sizes for both protocols: fold 0 = test, fold 1 = validation, rest = train (about 71/14/14 %).
    grouped=True keeps every near-duplicate group on one side; grouped=False is the usual random split."""
    y = df["class"].values
    if grouped:
        folds = [te for _, te in StratifiedGroupKFold(k, shuffle=True, random_state=seed).split(df, y, df["group_id"].values)]
    else:
        folds = [te for _, te in StratifiedKFold(k, shuffle=True, random_state=seed).split(df, y)]
    te, va = folds[0], folds[1]
    tr = np.setdiff1d(np.arange(len(df)), np.concatenate([te, va]))
    return tr, va, te


def leak_rate(df: pd.DataFrame, tr: np.ndarray, te: np.ndarray) -> float:
    """Share of test photos that have a near-duplicate (same group) photo in the training set."""
    g = set(df["group_id"].values[tr])
    return float(np.mean([x in g for x in df["group_id"].values[te]]))


def fit_probe(X, y, C: float = C_REG):
    sc = StandardScaler().fit(X)
    m = LogisticRegression(C=C, max_iter=500, class_weight="balanced").fit(sc.transform(X), y)
    return lambda Z: m.predict_proba(sc.transform(Z)), m.classes_


def rep(y, pred, labels=None) -> dict:
    ok = np.asarray(y) == np.asarray(pred)
    lo, hi = wilson(int(ok.sum()), len(ok))
    return {"n": int(len(ok)), "accuracy": float(ok.mean()), "ci95": [lo, hi],
            "macro_f1": float(f1_score(y, pred, labels=labels, average="macro", zero_division=0))}


def exp_a(df, feats) -> dict:
    out = {}
    tr, va, te = (np.where(df["split"] == s)[0] for s in ("train", "val", "test"))
    y = df["class"].values
    src = df["path"].map(source_of).values
    sty = df["path"].map(style_of).values
    for net, X in feats.items():
        pf, cl = fit_probe(X[tr], y[tr])
        pred = cl[pf(X[te]).argmax(1)]
        r = {"all_test": rep(y[te], pred, list(cl))}
        for name, mask in (("old_test", np.isin(src[te], ["rlbd", "gh"])), ("dhan_test", src[te] == "dhan"),
                           ("dhan_field_test", (src[te] == "dhan") & (sty[te] == "field"))):
            r[name] = rep(y[te][mask], pred[mask], list(cl))
        # the same, but the network never saw a Dhan-Shomadhan photo while learning (what the old model had)
        tr0 = np.where((df["split"] == "train") & np.isin(src, ["rlbd", "gh"]))[0]
        pf0, cl0 = fit_probe(X[tr0], y[tr0])
        pred0 = cl0[pf0(X[te]).argmax(1)]
        r["without_dhan_in_training"] = {"all_test": rep(y[te], pred0, list(cl0))}
        for name, mask in (("old_test", np.isin(src[te], ["rlbd", "gh"])), ("dhan_test", src[te] == "dhan"),
                           ("dhan_field_test", (src[te] == "dhan") & (sty[te] == "field"))):
            r["without_dhan_in_training"][name] = rep(y[te][mask], pred0[mask], list(cl0))
        out[net] = r
    return out


def exp_b(df, feats, seeds=range(10)) -> dict:
    y = df["class"].values
    out = {}
    for net, X in feats.items():
        rows = []
        for s in seeds:
            row = {"seed": s}
            for grouped in (False, True):
                tr, va, te = fold_split(df, s, grouped)
                pf, cl = fit_probe(X[tr], y[tr])
                pred = cl[pf(X[te]).argmax(1)]
                tag = "group" if grouped else "random"
                row[f"acc_{tag}"] = float((pred == y[te]).mean())
                row[f"f1_{tag}"] = float(f1_score(y[te], pred, average="macro", zero_division=0))
                row[f"leak_{tag}"] = leak_rate(df, tr, te)
                row[f"n_test_{tag}"] = int(len(te))
            rows.append(row)
        r = pd.DataFrame(rows)
        gap = r["acc_random"] - r["acc_group"]
        n = len(gap)
        se = gap.std(ddof=1) / np.sqrt(n)
        out[net] = {"rows": rows,
                    "acc_random_mean": float(r["acc_random"].mean()), "acc_random_sd": float(r["acc_random"].std(ddof=1)),
                    "acc_group_mean": float(r["acc_group"].mean()), "acc_group_sd": float(r["acc_group"].std(ddof=1)),
                    "f1_random_mean": float(r["f1_random"].mean()), "f1_group_mean": float(r["f1_group"].mean()),
                    "leak_random_mean": float(r["leak_random"].mean()), "leak_group_mean": float(r["leak_group"].mean()),
                    "gap_mean": float(gap.mean()), "gap_ci95": [float(gap.mean() - 2.262 * se), float(gap.mean() + 2.262 * se)],  # t, 9 d.f.
                    "seeds": n}
    return out


def pick_threshold(conf, ok, target=0.97) -> float:
    """Lowest threshold whose accuracy among answered photos is >= target on the given (validation) photos."""
    for t in np.unique(np.round(conf, 4)):               # ascending: the first one that works answers the most photos
        keep = conf >= t
        if keep.sum() >= 10 and ok[keep].mean() >= target:
            return float(t)
    return 1.01                                            # nothing reaches the target -> never answers


def run_pair(df, X, y, src, tr_src, te_src, classes, grouped_test=False):
    """Train on tr_src (official train rows), pick the 'not sure' threshold on tr_src validation rows,
    test on te_src. If te_src == tr_src the official test rows are used; otherwise ALL te_src rows, after removing
    every training photo that shares a near-duplicate group with a test photo (so no leak across datasets)."""
    inc = np.isin(y, classes)
    tr = np.where((src == tr_src) & inc & (df["split"].values == "train"))[0]
    va = np.where((src == tr_src) & inc & (df["split"].values == "val"))[0]
    if te_src == tr_src:
        te = np.where((src == te_src) & inc & (df["split"].values == "test"))[0]
    else:
        te = np.where((src == te_src) & inc)[0]
        bad = set(df["group_id"].values[te])
        tr = np.array([i for i in tr if df["group_id"].values[i] not in bad])
    pf, cl = fit_probe(X[tr], y[tr])
    pv = pf(X[va]); thr = pick_threshold(pv.max(1), cl[pv.argmax(1)] == y[va])
    p = pf(X[te]); pred = cl[p.argmax(1)]; conf = p.max(1); ok = pred == y[te]; ans = conf >= thr
    maj = pd.Series(y[te]).value_counts(normalize=True).iloc[0]
    lo, hi = wilson(int(ok.sum()), len(ok))
    return {"train": tr_src, "test": te_src, "classes": classes, "n_train": int(len(tr)), "n_test": int(len(te)),
            "accuracy": float(ok.mean()), "ci95": [lo, hi], "majority_baseline": float(maj),
            "threshold": float(thr), "answered": float(ans.mean()),
            "accuracy_when_answered": float(ok[ans].mean()) if ans.any() else None,
            "confident_wrong": int((~ok & ans).sum()), "confident_wrong_rate": float((~ok & ans).mean())}


def exp_c(df, feats) -> dict:
    y = df["class"].values
    src = df["path"].map(source_of).values
    sty = df["path"].map(style_of).values
    out = {}
    for net, X in feats.items():
        rows = []
        for (a, b), cls in SHARED.items():
            for tr_s, te_s in ((a, a), (b, b), (a, b), (b, a)):
                rows.append(run_pair(df, X, y, src, tr_s, te_s, cls))
        # the field-only part of Dhan (the part that looks most like what a farmer sends)
        inc = np.isin(y, SHARED[("rlbd", "dhan")])
        mask_field = (src == "dhan") & (sty == "field") & inc
        tr = np.where((src == "rlbd") & inc & (df["split"].values == "train"))[0]
        bad = set(df["group_id"].values[mask_field])
        tr = np.array([i for i in tr if df["group_id"].values[i] not in bad])
        pf, cl = fit_probe(X[tr], y[tr])
        te = np.where(mask_field)[0]
        ok = cl[pf(X[te]).argmax(1)] == y[te]
        rows.append({"train": "rlbd", "test": "dhan-field only", "classes": SHARED[("rlbd", "dhan")], "n_train": int(len(tr)),
                     "n_test": int(len(te)), "accuracy": float(ok.mean()), "ci95": list(wilson(int(ok.sum()), len(ok)))})
        out[net] = rows
    return out


def _meta_acc(df, idx, lab, folds=5) -> float:
    """Can the source be guessed from file facts alone (width, height, file size)? A trivial shortcut check."""
    from sklearn.ensemble import RandomForestClassifier
    M = df[["width", "height", "bytes"]].values[idx].astype(float)
    accs = []
    for tr, te in StratifiedGroupKFold(folds, shuffle=True, random_state=0).split(idx, lab, df["group_id"].values[idx]):
        m = RandomForestClassifier(100, random_state=0).fit(M[tr], lab[tr])
        accs.append(float((m.predict(M[te]) == lab[te]).mean()))
    return float(np.mean(accs))


def exp_d(df, feats, folds=5) -> dict:
    """Within ONE disease class: predict which dataset the photo came from (grouped 5-fold). High accuracy means the
    network can see the dataset instead of the disease -> shortcut risk."""
    y = df["class"].values
    src = df["path"].map(source_of).values
    out = {}
    for net, X in feats.items():
        res = {}
        for a, b, cls in (("rlbd", "dhan", c) for c in SHARED[("rlbd", "dhan")]):
            idx = np.where(np.isin(src, [a, b]) & (y == cls))[0]
            lab = src[idx]
            accs = []
            for tr, te in StratifiedGroupKFold(folds, shuffle=True, random_state=0).split(idx, lab, df["group_id"].values[idx]):
                pf, cl = fit_probe(X[idx][tr], lab[tr])
                accs.append(float((cl[pf(X[idx][te]).argmax(1)] == lab[te]).mean()))
            maj = pd.Series(lab).value_counts(normalize=True).iloc[0]
            res[f"{cls}: {a} vs {b}"] = {"n": int(len(idx)), "accuracy": float(np.mean(accs)), "majority_baseline": float(maj),
                                         "file_facts_only_accuracy": _meta_acc(df, idx, lab)}
        for cls in SHARED[("gh", "dhan")]:
            idx = np.where(np.isin(src, ["gh", "dhan"]) & (y == cls))[0]
            lab = src[idx]
            accs = []
            for tr, te in StratifiedGroupKFold(folds, shuffle=True, random_state=0).split(idx, lab, df["group_id"].values[idx]):
                pf, cl = fit_probe(X[idx][tr], lab[tr])
                accs.append(float((cl[pf(X[idx][te]).argmax(1)] == lab[te]).mean()))
            maj = pd.Series(lab).value_counts(normalize=True).iloc[0]
            res[f"{cls}: gh vs dhan"] = {"n": int(len(idx)), "accuracy": float(np.mean(accs)), "majority_baseline": float(maj),
                                         "file_facts_only_accuracy": _meta_acc(df, idx, lab)}
        out[net] = res
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("results/study"))
    ap.add_argument("--seeds", type=int, default=10)
    ap.add_argument("--views", choices=["squash", "app"], default="app", help="which feature files (see ml/study_features.py)")
    ap.add_argument("--nets", nargs="*", default=list(NETS))
    a = ap.parse_args()
    suffix = "_app" if a.views == "app" else ""
    df = pd.read_csv(a.out / "order.csv")
    feats = {n: np.load(a.out / f"feats_{n}{suffix}.npy") for n in a.nets if (a.out / f"feats_{n}{suffix}.npy").exists()}
    print("networks:", list(feats), "photos:", len(df))
    res = {"c_reg": C_REG, "networks": list(feats), "views": a.views}
    for name, fn in (("A_backbones", lambda: exp_a(df, feats)), ("B_leakage", lambda: exp_b(df, feats, range(a.seeds))),
                     ("C_source_shift", lambda: exp_c(df, feats)), ("D_shortcut", lambda: exp_d(df, feats))):
        res[name] = fn()
        print("done", name, flush=True)
    (a.out / f"study_frozen{suffix}.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
