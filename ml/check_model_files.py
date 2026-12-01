"""Run BEFORE you replace the model in the app: sends photos through the real API with a given set of model files.

    python -m ml.check_model_files --ckpt X.pt --calib X_cal.json --ood X_ood.npz --web-dir docs/demo_photos

Reports: for the non-rice test images (library photos + plain colours) how many were refused or "not sure" and how many got
a DISEASE NAME (that is the bad outcome); for your web photos what the app says.
"""
from __future__ import annotations

import argparse
import io
import json
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app.main import create_app
from .fit_ood import nonrice_check_images


def jpeg(im) -> bytes:
    b = io.BytesIO(); im.convert("RGB").save(b, "JPEG", quality=92); return b.getvalue()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", type=Path, required=True); ap.add_argument("--calib", type=Path, required=True)
    ap.add_argument("--ood", type=Path, required=True); ap.add_argument("--web-dir", type=Path, default=None)
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args()
    app = create_app(a.ckpt, a.calib, a.ood, "sqlite:///:memory:")
    res = {"nonrice": {}, "web": {}}
    with TestClient(app) as c:
        for n, im in nonrice_check_images().items():
            r = c.post("/api/predict?explain=false", files={"file": (n + ".jpg", jpeg(im), "image/jpeg")}).json()
            res["nonrice"][n] = {"status": r.get("status"), "label": r.get("label")}
        if a.web_dir:
            for f in sorted(a.web_dir.glob("*")):
                if f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
                    r = c.post("/api/predict?explain=false", files={"file": (f.name, f.read_bytes(), "image/jpeg")}).json()
                    res["web"][f.name] = {"status": r.get("status"), "label": r.get("label"), "closest": r.get("closest_class"),
                                           "conf": round(r["confidence"], 3) if r.get("confidence") is not None else None}
    from collections import Counter
    st = Counter(v["status"] for v in res["nonrice"].values())
    named = [k for k, v in res["nonrice"].items() if v["status"] == "ok"]
    print("non-rice images:", len(res["nonrice"]), dict(st), "| got a disease name:", named)
    for k, v in res["web"].items():
        print(f"  {k:32s} {v['status']:14s} {str(v['label']):22s} closest={v['closest']} conf={v['conf']}")
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True); a.out.write_text(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
