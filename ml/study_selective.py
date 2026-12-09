"""Study part 2: the "not sure" rule on the TEST photos, old model vs final model, measured the way the app looks at photos
(square crops of long photos + temperature + threshold), with 95 % intervals and risk-coverage curves.

    python -m ml.study_selective --data-root data/merged_v3 --splits results/splits_v3.csv --out results/study \
        --model old:models_optional/old_v2/efficientnet_b0.pt:models_optional/old_v2/efficientnet_b0_calibration.json \
        --model final:models/efficientnet_b0.pt:configs/efficientnet_b0_calibration.json

Writes results/study/selective_probs.npz (per-photo probabilities, so figures can be redrawn) and results/study/selective.json.
Risk = share of ANSWERED photos that are wrong. Coverage = share of photos the app answers. The curve sorts photos by
confidence and answers the most confident first.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image

from .infer import load_checkpoint, predict_probs_tta
from .study import source_of, style_of, wilson


def risk_coverage(conf: np.ndarray, ok: np.ndarray):
    """Return coverage and risk arrays when answering the k most confident photos, k = 1..n."""
    order = np.argsort(-conf, kind="stable")
    wrong = np.cumsum(~ok[order])
    k = np.arange(1, len(conf) + 1)
    return k / len(conf), wrong / k


def aurc(conf: np.ndarray, ok: np.ndarray) -> float:
    """Area under the risk-coverage curve (lower is better; 0 = every answered photo right at every coverage)."""
    cov, risk = risk_coverage(conf, ok)
    return float(np.trapezoid(risk, cov))


def summarize(pred, conf, true, thr) -> dict:
    ok = pred == true
    ans = conf >= thr
    n = len(ok)
    cw = int((~ok & ans).sum())
    return {"n": n, "accuracy": float(ok.mean()), "accuracy_ci95": list(wilson(int(ok.sum()), n)),
            "answered": float(ans.mean()), "answered_ci95": list(wilson(int(ans.sum()), n)),
            "accuracy_when_answered": float(ok[ans].mean()) if ans.any() else None,
            "confident_wrong": cw, "confident_wrong_rate": cw / n, "confident_wrong_rate_ci95": list(wilson(cw, n)),
            "aurc": aurc(conf, ok) if n > 1 else None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", type=Path, required=True)
    ap.add_argument("--splits", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("results/study"))
    ap.add_argument("--model", action="append", required=True, help="name:checkpoint:calibration.json")
    a = ap.parse_args()
    df = pd.read_csv(a.splits)
    df = df[df["split"] == "test"].reset_index(drop=True)
    src = df["path"].map(source_of).values
    sty = df["path"].map(style_of).values
    subsets = {"all_test": np.ones(len(df), bool), "old_test (RiceLeafBD + GitHub)": np.isin(src, ["rlbd", "gh"]),
               "dhan_test": src == "dhan", "dhan_white": (src == "dhan") & (sty == "white"), "dhan_field": (src == "dhan") & (sty == "field")}
    store = {"labels": df["class"].values.astype(str), "src": src, "style": sty, "paths": df["path"].values.astype(str)}
    res = {}
    for spec in a.model:
        name, ck, cal = spec.split(":")
        model, classes, img = load_checkpoint(Path(ck))
        c = json.loads(Path(cal).read_text())
        T, thr = float(c["temperature"]), float(c["not_sure_threshold"])
        probs = []
        for p in df["path"]:
            with Image.open(a.data_root / p) as im:
                probs.append(predict_probs_tta(model, im.convert("RGB"), img, T))
        probs = np.array(probs)
        store[f"probs_{name}"] = probs
        store["classes"] = np.array(classes)
        pred = np.array(classes)[probs.argmax(1)]
        conf = probs.max(1)
        true = df["class"].values
        res[name] = {"temperature": T, "threshold": thr,
                     "subsets": {k: summarize(pred[m], conf[m], true[m], thr) for k, m in subsets.items()}}
        print(name, {k: (round(v["accuracy"], 3), round(v["answered"], 2), v["confident_wrong"]) for k, v in res[name]["subsets"].items()}, flush=True)
    np.savez(a.out / "selective_probs.npz", **store)
    (a.out / "selective.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
