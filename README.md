# DhanCheck

Rice-leaf disease helper for farmers (SE331 capstone, Daffodil International University).
**Status: working prototype.** Photo of one rice leaf -> disease name with a calibrated confidence, or "not sure", or
"this is not a rice leaf". Decision support only, not a replacement for an agriculture expert.

## What is built (and tested)
| Part | What it does |
|---|---|
| Classifier | EfficientNet-B0 (transfer learning), 7 classes: blast, brown spot, bacterial leaf blight, narrow brown spot, sheath blight, tungro, healthy |
| Real-world training | random backgrounds, close-up crops, blur (`ml/bgswap.py`), 2 datasets (see Data) |
| Calibration + "not sure" | temperature scaling; answers only when calibrated confidence >= 0.803 (chosen on validation) |
| "Not a rice leaf" guard | leaf-colour check + feature-distance check (`ml/ood.py`) |
| Photo-quality gate, Grad-CAM | too small/blurry/dark photos refused; heat-map slider |
| Accounts | sign up / sign in / password reset / delete account; roles farmer, officer, upazila office, admin |
| Advice + assistant | advice card and Bangla/English Q&A copied from a small knowledge base with sources; refuses doses; says "not in verified information" |
| Experts | officers ranked with reasons, free times, booking with a 10-minute hold, **simulated** payment, cancel |
| Officer portal | apply, add/remove free times, sessions (farmer name hidden unless shared), earnings |
| Area dashboard | totals by disease/area with k >= 5 anonymity, early-warning flags (**simulated** demo data) |
| Admin | approve officers, revenue (simulated), summary, create upazila accounts, replace the model file without restart |
| Privacy/terms | draft pages |
| Tests | `pytest` (109) and `vitest` (43) |

Status of every proposal requirement (FR1-FR20, AI1-AI10), including what is NOT built: `docs/FEATURE_STATUS.md`.
Knowledge-base sources and review checklist: `docs/KB_SOURCES.md`. Assistant test: `docs/ASSISTANT_EVAL.md`.
Early-warning simulation: `docs/EARLY_WARNING_EVAL.md`. Model results: `docs/RESULTS.md`.

Demo logins (demo mode only, password `Demo@12345`): `farmer@dhancheck.demo`, `officer1@dhancheck.demo` ... `officer4@dhancheck.demo`,
`upazila.savar@dhancheck.demo`, `admin@dhancheck.demo`, `officer.pending@dhancheck.demo` (waiting for approval).
Reset demo data: close the server, double-click `RESET_DEMO_DATA.bat`. Never run with `DHAN_DEMO=1` on a public server.

## Run the demo (Windows)
1. Install Python 3.10+ (tick "Add to PATH"). 2. Unzip. 3. Double-click `RUN_DHANCHECK.bat`.
The browser opens http://127.0.0.1:8000 . First run downloads packages (needs internet, a few minutes).
Check it: http://127.0.0.1:8000/api/health must show `"model_loaded": true`.

Settings (environment): `DHAN_DEMO`, `DHAN_DEMO_SEED`, `DHAN_DB_URL`, `DHAN_SECRET`, `DHAN_K_MIN`, `DHAN_COMMISSION`, `DHAN_HOLD_MINUTES`, SMTP: `DHAN_SMTP_HOST/PORT/USER/PASS/FROM`.

Try your own photos without the app: put them in `my_photos/` and double-click `CHECK_MY_PHOTOS.bat`.

## Data (not stored in git)
* RiceLeafBD, Mendeley Data, DOI 10.17632/sjkptpgv79.1, CC BY 4.0. Photos on white paper (5 classes).
* GitHub `aldrin233/RiceDiseases-DataSet` (field close-ups: brown spot, bacterial leaf blight, blast). No licence stated:
  university project use only, credit the authors, ask before publication.
* Dhan-Shomadhan (DIU), Mendeley Data, DOI 10.17632/znsxdctwtt.1, CC BY 4.0. Real field + white-background photos
  (889 of its 1,106 used: blast, sheath blight, tungro, brown spot; "leaf scald" dropped). Added on 29-30 Nov.
* Audit: exact duplicates removed, near-duplicate photos grouped, train/val/test split by group (`ml/audit_data.py`,
  `ml/make_splits.py`). 4,288 photos used: 3,061 train / 614 val / 613 test (the first 3,399 photos keep their original split).

## Honest results: see `docs/RESULTS.md` and `docs/MODEL_COMPARISON.md`
Short version: ~97% on the held-out test photos of the first two datasets, ~92% on a synthetic "real-world style" copy of it.
On the new field photos (Dhan-Shomadhan test, 127 photos): ~72% right, almost never confidently wrong, but "not sure" for most
of them; the model before this update was right on only 17% of them. On 13 photos from the web the model answers 5 and says
"not sure" for 8: safe, but NOT reliable. The previous model is in `models_optional/old_v2/` (answers more web photos,
but is confidently wrong on field photos).

## Re-train / re-build (optional)
    pip install -r requirements-ml.txt
    python -m ml.merge_external --base data/riceleafbd/RiceLeafBD --external <github dataset> --name gh --out data/merged
    python -m ml.audit_data --data data/merged --out results/data_audit_merged --manual-exclude configs/manual_exclude_merged.txt
    python -m ml.make_splits --manifest results/data_audit_merged/manifest.csv --out results/splits_merged.csv
    python -m ml.train --data-root data/merged --splits results/splits_merged.csv --model efficientnet_b0 --robust \
        --epochs 8 --batch 16 --lr 2e-4 --min-scale 0.12 --min-per-class 200 --out results/runs/eb0_7class_v2
    python -m ml.calibrate --run results/runs/eb0_7class_v2 --use-shift --target-acc 0.97
    python -m ml.evaluate --ckpt results/runs/eb0_7class_v2/best.pt --data-root data/merged --splits results/splits_merged.csv \
        --calib results/runs/eb0_7class_v2/calibration.json --out results/runs/eb0_7class_v2/eval_test.json
    python -m ml.fit_ood --ckpt results/runs/eb0_7class_v2/best.pt --data-root data/merged --splits results/splits_merged.csv --out models/ood_ref.npz
    (copy best.pt to models/efficientnet_b0.pt and calibration.json to configs/efficientnet_b0_calibration.json)

Frontend: `cd frontend && npm install && npm run build` (dev: `npm run dev`, API on port 8000).

### Second round with the extra dataset (what produced the model in the app)
    bash tools/retrain_with_extra.sh prep        # EXT=data/dhan_shomadhan TAG=v3: merge + audit + split (old test photos stay put)
    bash tools/retrain_with_extra.sh train       # fine-tune from the previous model
    python -m ml.make_soup --a models_optional/old_v2/efficientnet_b0.pt --b <fine-tuned best.pt> --data-root data/merged_v3 \
        --splits results/splits_v3.csv --alphas 0.3 0.5 0.7 --out results/runs/eb0_7class_v5
    python -m ml.check_model_files --ckpt ... --calib ... --ood ... --web-dir docs/demo_photos   # before swapping a model
