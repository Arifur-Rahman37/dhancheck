"""Compare two models the way the APP uses them (square crops of long photos + temperature + 'not sure' threshold).

    python -m ml.compare_app_path --data-root data/merged_v3 --splits results/splits_v3.csv --subset new \
        --model old:models/efficientnet_b0.pt:configs/efficientnet_b0_calibration.json \
        --model new:results/runs/eb0_7class_v3/best.pt:results/runs/eb0_7class_v3/calibration.json
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image

from .infer import load_checkpoint, predict_probs_tta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", type=Path, required=True)
    ap.add_argument("--splits", type=Path, required=True)
    ap.add_argument("--subset", choices=["old", "new", "all"], default="new", help="old = photos of the old dataset, new = added photos")
    ap.add_argument("--split", default="test")
    ap.add_argument("--model", action="append", required=True, help="name:checkpoint:calibration.json")
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args()
    df = pd.read_csv(a.splits)
    df = df[df["split"] == a.split]
    if a.subset != "all":
        df = df[df["origin"] == a.subset]
    res = {}
    for spec in a.model:
        name, ck, cal = spec.split(":")
        model, classes, img = load_checkpoint(Path(ck))
        c = json.loads(Path(cal).read_text())
        T, thr = float(c["temperature"]), float(c["not_sure_threshold"])
        pred, conf, true, bg, conf_pairs = [], [], [], [], Counter()
        for _, r in df.iterrows():
            with Image.open(a.data_root / r["path"]) as im:
                p = predict_probs_tta(model, im.convert("RGB"), img, T)
            k = int(p.argmax()); pred.append(classes[k]); conf.append(float(p[k])); true.append(r["class"]); bg.append(r.get("background", "?"))
        pred, conf, true, bg = map(np.array, (pred, conf, true, bg))
        ans = conf >= thr
        ok = pred == true
        out = {"n": len(df), "threshold": thr, "temperature": T, "accuracy_all": float(ok.mean()),
               "answered": float(ans.mean()), "accuracy_when_answered": float(ok[ans].mean()) if ans.any() else None,
               "wrong_and_answered": int((~ok & ans).sum()), "correct_and_answered": int((ok & ans).sum()),
               "by_background": {b: {"n": int((bg == b).sum()), "accuracy_all": float(ok[bg == b].mean()),
                                      "answered": float(ans[bg == b].mean()),
                                      "correct_and_answered": int((ok & ans & (bg == b)).sum()),
                                      "wrong_and_answered": int((~ok & ans & (bg == b)).sum())} for b in sorted(set(bg))},
               "by_class": {k: {"n": int((true == k).sum()), "accuracy_all": float(ok[true == k].mean()), "answered": float(ans[true == k].mean())} for k in sorted(set(true))},
               "most_common_confusions": Counter(f"{t}->{p}" for t, p, o in zip(true, pred, ok) if not o).most_common(5)}
        res[name] = out
        print(name, json.dumps(out, indent=1, ensure_ascii=False))
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
