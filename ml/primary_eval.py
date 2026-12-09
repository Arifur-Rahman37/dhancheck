"""Measure the app on the team's OWN field photos (the locked test set made by ml/primary_ingest.py).

    python -m ml.primary_eval --data data/primary --ckpt models/efficientnet_b0.pt \
        --calib configs/efficientnet_b0_calibration.json --ood models/ood_ref.npz --tag final_v5

Photos go through the real API (quality check, rice-leaf guard, square-crop views, temperature, 'not sure' rule), exactly as a
farmer's photo would. Reports accuracy, how many photos the app answers, how many answered photos are wrong, and what happens
with photos that are NOT one of our seven conditions. Intervals: Wilson, and a cluster bootstrap over fields (photos from one
field are not independent, so a plain interval would be too narrow).

LOCKED TEST SET: do not use these numbers to pick a threshold, a model or a setting. Fix those first (on the public data),
then run this once and report whatever comes out - good or bad.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image

from .primary_ingest import CLASSES, OUT_OF_SCOPE
from .study import wilson


def cluster_bootstrap_ci(values: np.ndarray, clusters: np.ndarray, n_boot: int = 2000, seed: int = 0) -> list[float]:
    """95 % percentile interval of mean(values) when whole clusters (fields) are resampled."""
    values = np.asarray(values, dtype=float)
    ids = pd.unique(clusters)
    if len(ids) < 2:
        return [float("nan"), float("nan")]
    sums = {c: values[clusters == c].sum() for c in ids}
    cnt = {c: int((clusters == c).sum()) for c in ids}
    s = np.array([sums[c] for c in ids]); k = np.array([cnt[c] for c in ids])
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(ids), size=(n_boot, len(ids)))
    est = s[idx].sum(1) / k[idx].sum(1)
    return [float(np.percentile(est, 2.5)), float(np.percentile(est, 97.5))]


def score(rows: pd.DataFrame) -> dict:
    """rows: label, field_id, status (ok / not_sure / not_rice_leaf / bad_photo), closest (top class or None), labeller_confidence."""
    inscope = rows[rows["label"].isin(CLASSES)]
    out = {"n_in_scope": int(len(inscope))}
    if len(inscope):
        ans = (inscope["status"] == "ok").values
        top_ok = (inscope["closest"].fillna("") == inscope["label"]).values & inscope["status"].isin(["ok", "not_sure"]).values
        right_answered = ans & top_ok
        wrong_answered = ans & ~top_ok
        n = len(inscope)
        f = inscope["field_id"].values
        out.update({
            "accuracy_top_class": float(top_ok.mean()), "accuracy_top_class_ci_wilson": list(wilson(int(top_ok.sum()), n)),
            "answered": float(ans.mean()), "answered_ci_wilson": list(wilson(int(ans.sum()), n)),
            "answered_ci_fields": cluster_bootstrap_ci(ans.astype(float), f),
            "accuracy_when_answered": float(right_answered.sum() / ans.sum()) if ans.any() else None,
            "confident_wrong": int(wrong_answered.sum()), "confident_wrong_rate": float(wrong_answered.mean()),
            "confident_wrong_rate_ci_wilson": list(wilson(int(wrong_answered.sum()), n)),
            "confident_wrong_rate_ci_fields": cluster_bootstrap_ci(wrong_answered.astype(float), f),
            "not_sure": int((inscope["status"] == "not_sure").sum()),
            "refused_as_not_rice": int((inscope["status"] == "not_rice_leaf").sum()),
            "bad_photo": int((inscope["status"] == "bad_photo").sum()), "fields": int(inscope["field_id"].nunique())})
        out["per_class"] = {}
        for c in CLASSES:
            s = inscope[inscope["label"] == c]
            if len(s):
                a_ = (s["status"] == "ok").values
                r_ = a_ & (s["closest"].fillna("") == c).values
                out["per_class"][c] = {"n": int(len(s)), "answered": float(a_.mean()), "right_when_answered": int(r_.sum()), "wrong_when_answered": int((a_ & ~r_).sum()),
                                       "top_class_correct": float(((s["closest"].fillna("") == c) & s["status"].isin(["ok", "not_sure"])).mean())}
        wrong = inscope[(inscope["status"] == "ok") & (inscope["closest"] != inscope["label"])]
        pairs = wrong.groupby(["label", "closest"]).size().sort_values(ascending=False).head(8)
        out["confident_wrong_pairs"] = {f"{a} -> {b}": int(n) for (a, b), n in pairs.items()}
        sure = inscope[inscope["labeller_confidence"] == "sure"]
        if 0 < len(sure) < len(inscope):
            out["sure_labels_only"] = score(sure)
    oos = rows[rows["label"].isin(OUT_OF_SCOPE)]
    out["n_out_of_scope"] = int(len(oos))
    if len(oos):
        named = int((oos["status"] == "ok").sum())
        out["out_of_scope_named_a_disease"] = named
        out["out_of_scope_named_rate_ci_wilson"] = list(wilson(named, len(oos)))
    return out


def run_api(man: pd.DataFrame, data: Path, ckpt: Path, calib: Path, ood: Path) -> pd.DataFrame:
    from fastapi.testclient import TestClient
    from backend.app.main import create_app
    app = create_app(ckpt, calib, ood, "sqlite:///:memory:")
    recs = []
    with TestClient(app) as c:
        for _, r in man.iterrows():
            b = io.BytesIO()
            with Image.open(data / r["path"]) as im:
                im.convert("RGB").save(b, "JPEG", quality=92)
            j = c.post("/api/predict?explain=false", files={"file": (Path(r["path"]).name, b.getvalue(), "image/jpeg")}).json()
            recs.append({**r.to_dict(), "status_api": j.get("status"), "status": j.get("status"), "closest": j.get("closest_class"), "confidence": j.get("confidence")})
    return pd.DataFrame(recs)


def fmt(x, pct=True):
    return "n/a" if x is None else (f"{x*100:.1f}%" if pct else str(x))


def report_md(sc: dict, meta: dict) -> str:
    L = [f"# Own-field-photo test: {meta['tag']}", "", f"Photos: {sc['n_in_scope']} in scope from {sc.get('fields', 0)} fields, {sc['n_out_of_scope']} out of scope. "
         f"Model file sha1 {meta['model_sha1'][:12]}, manifest sha1 {meta['manifest_sha1'][:12]}.", "",
         "LOCKED TEST SET: report these numbers as they are; do not tune anything on them.", ""]
    if sc["n_in_scope"]:
        L += ["| measure | value | 95% interval (Wilson) | 95% interval (resampling fields) |", "|---|---|---|---|",
              f"| top class correct, all photos | {fmt(sc['accuracy_top_class'])} | {fmt(sc['accuracy_top_class_ci_wilson'][0])} to {fmt(sc['accuracy_top_class_ci_wilson'][1])} | |",
              f"| app answers (does not say 'not sure') | {fmt(sc['answered'])} | {fmt(sc['answered_ci_wilson'][0])} to {fmt(sc['answered_ci_wilson'][1])} | {fmt(sc['answered_ci_fields'][0])} to {fmt(sc['answered_ci_fields'][1])} |",
              f"| right when it answers | {fmt(sc['accuracy_when_answered'])} | | |",
              f"| answered AND wrong | {sc['confident_wrong']} photos ({fmt(sc['confident_wrong_rate'])}) | {fmt(sc['confident_wrong_rate_ci_wilson'][0])} to {fmt(sc['confident_wrong_rate_ci_wilson'][1])} | {fmt(sc['confident_wrong_rate_ci_fields'][0])} to {fmt(sc['confident_wrong_rate_ci_fields'][1])} |",
              f"| refused as 'not a rice leaf' | {sc['refused_as_not_rice']} | | |", "",
              "| class | photos | answered | right when answered | wrong when answered |", "|---|---|---|---|---|"]
        L += [f"| {c} | {v['n']} | {fmt(v['answered'])} | {v['right_when_answered']} | {v['wrong_when_answered']} |" for c, v in sc["per_class"].items()]
        if sc["confident_wrong_pairs"]:
            L += ["", "Most common answered-and-wrong pairs: " + "; ".join(f"{k} ({v})" for k, v in sc["confident_wrong_pairs"].items())]
        if "sure_labels_only" in sc:
            s = sc["sure_labels_only"]
            L += ["", f"Only photos whose label the expert marked 'sure' ({s['n_in_scope']}): answers {fmt(s['answered'])}, right when answered {fmt(s['accuracy_when_answered'])}, answered and wrong {s['confident_wrong']}."]
    if sc["n_out_of_scope"]:
        L += ["", f"Photos that are NOT one of our seven conditions ({sc['n_out_of_scope']}): the app named a disease for {sc['out_of_scope_named_a_disease']} of them (should be 0)."]
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=Path("data/primary"))
    ap.add_argument("--ckpt", type=Path, default=Path("models/efficientnet_b0.pt"))
    ap.add_argument("--calib", type=Path, default=Path("configs/efficientnet_b0_calibration.json"))
    ap.add_argument("--ood", type=Path, default=Path("models/ood_ref.npz"))
    ap.add_argument("--tag", default="final")
    ap.add_argument("--out", type=Path, default=Path("results/primary"))
    a = ap.parse_args()
    man = pd.read_csv(a.data / "manifest.csv", dtype=str).fillna("")
    man = man[man["status"] == "ok"].reset_index(drop=True)
    if man.empty:
        raise SystemExit("no usable photos in the manifest - run ml.primary_ingest first")
    rows = run_api(man, a.data, a.ckpt, a.calib, a.ood)
    sc = score(rows)
    meta = {"tag": a.tag, "model_sha1": hashlib.sha1(a.ckpt.read_bytes()).hexdigest(), "manifest_sha1": hashlib.sha1((a.data / "manifest.csv").read_bytes()).hexdigest()}
    a.out.mkdir(parents=True, exist_ok=True)
    rows.to_csv(a.out / f"primary_predictions_{a.tag}.csv", index=False)
    (a.out / f"primary_eval_{a.tag}.json").write_text(json.dumps({"meta": meta, "scores": sc}, indent=2, ensure_ascii=False))
    md = report_md(sc, meta)
    (a.out / f"primary_eval_{a.tag}.md").write_text(md)
    print(md)


if __name__ == "__main__":
    main()
