"""Temperature scaling + "not sure" threshold, from saved logits (no GPU needed).

    python -m ml.calibrate --run results/runs/efficientnet_b0 --target-acc 0.98

T is fitted on the VALIDATION logits only. The threshold is also chosen on validation.
The TEST split is only used to report the final numbers.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.optimize import minimize_scalar

from .metrics import expected_calibration_error, softmax


def nll(logits, y, T):
    p = softmax(logits / T)
    return float(-np.log(p[np.arange(len(y)), y] + 1e-12).mean())


def fit_temperature(logits, y) -> float:
    r = minimize_scalar(lambda t: nll(logits, y, t), bounds=(0.05, 10.0), method="bounded")
    return float(r.x)


def risk_coverage(probs, y, thresholds):
    conf, pred = probs.max(1), probs.argmax(1)
    rows = []
    for t in thresholds:
        keep = conf >= t
        rows.append({"threshold": float(t), "coverage": float(keep.mean()),
                     "accuracy_on_answered": float((pred[keep] == y[keep]).mean()) if keep.any() else None})
    return rows


def pick_threshold(probs, y, target_acc):
    """Smallest threshold whose accuracy on answered photos >= target_acc (on validation)."""
    for t in np.linspace(0.3, 0.999, 700):
        keep = probs.max(1) >= t
        if keep.sum() >= 20 and (probs.argmax(1)[keep] == y[keep]).mean() >= target_acc:
            return float(t)
    return 0.9


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--target-acc", type=float, default=0.98)
    ap.add_argument("--use-shift", action="store_true",
                    help="fit T and the threshold on clean + real-world-style validation logits (needs logits_val_shift.npy)")
    a = ap.parse_args()
    lv, yv = np.load(a.run / "logits_val.npy"), np.load(a.run / "labels_val.npy")
    lt, yt = np.load(a.run / "logits_test.npy"), np.load(a.run / "labels_test.npy")
    extra = {}
    if a.use_shift:
        lvs, yvs = np.load(a.run / "logits_val_shift.npy"), np.load(a.run / "labels_val_shift.npy")
        lts, yts = np.load(a.run / "logits_test_shift.npy"), np.load(a.run / "labels_test_shift.npy")
        lv, yv = np.concatenate([lv, lvs]), np.concatenate([yv, yvs])   # validation only
        extra = {"fit_on": "val_clean + val_shift"}
    T = fit_temperature(lv, yv)
    pv0, pt0, pv, pt = softmax(lv), softmax(lt), softmax(lv / T), softmax(lt / T)
    thr = pick_threshold(pv, yv, a.target_acc)
    res = {
        "temperature": T,
        "ece_val_before": expected_calibration_error(pv0, yv), "ece_val_after": expected_calibration_error(pv, yv),
        "ece_test_before": expected_calibration_error(pt0, yt), "ece_test_after": expected_calibration_error(pt, yt),
        "nll_test_before": nll(lt, yt, 1.0), "nll_test_after": nll(lt, yt, T),
        "not_sure_threshold": thr, "target_accuracy_on_answered": a.target_acc,
        "test_at_threshold": risk_coverage(pt, yt, [thr])[0],
        "val_at_threshold": risk_coverage(pv, yv, [thr])[0],
        "test_risk_coverage": risk_coverage(pt, yt, [0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.99]),
        **extra,
    }
    if a.use_shift:
        pts = softmax(lts / T)
        res["test_shift_at_threshold"] = risk_coverage(pts, yts, [thr])[0]
        res["test_shift_risk_coverage"] = risk_coverage(pts, yts, [0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.99])
        res["ece_test_shift_after"] = expected_calibration_error(pts, yts)
    (a.run / "calibration.json").write_text(json.dumps(res, indent=2))
    print(json.dumps({k: v for k, v in res.items() if k != "test_risk_coverage"}, indent=2))
    print("\nTest risk-coverage (calibrated):")
    for r in res["test_risk_coverage"]:
        print(f"  conf>={r['threshold']:.2f}: answers {r['coverage']*100:5.1f}% of photos, accuracy on those {r['accuracy_on_answered']}")


if __name__ == "__main__":
    main()
