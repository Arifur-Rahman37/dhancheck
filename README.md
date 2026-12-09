---
title: DhanCheck
emoji: 🌾
colorFrom: green
colorTo: yellow
sdk: docker
app_port: 7860
pinned: false
short_description: Rice leaf disease helper for farmers (SE331 capstone demo)
---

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
| Voice | speak a question, listen to answers and results (browser speech API; our server never gets audio; Chrome's speech service does; **not tested on a real phone**) |
| Expert-label loop | farmer gives a photo per-photo with consent, two officers label it blind, admin sees the live model against those labels and exports a locked test set (**no real submissions yet**) |
| Field diary | plot names and simple on-phone counts ("same disease twice in 14 days", "check again"); stays on the phone, no push messages |
| Live voice call | farmer and the booked officer talk from the app (audio only, peer to peer, no recording; the server only passes connection messages). **Tested with two browsers and a fake microphone, not on real phones; needs a TURN server for many mobile networks** |
| Check with no internet | after "keep it on this phone" (about 37 MB, once, https or localhost) photos are checked by the model on the phone with the same rules as the server; no heat-map. **Same answer as the server on 138 of 138 test photos; speed measured on a desktop only** |
| Tests | `pytest` (168) and `vitest` (170); real-browser scripts in `tests/e2e/` |

The five newest features (voice, expert labels, field diary, live call, offline check), with demo steps and honest limits: `docs/NEW_FEATURES_BN.md`; details: `docs/LIVE_CALL_BN.md`, `docs/OFFLINE_BN.md`.
For the offline check, `models/efficientnet_b0.onnx` (+ `.onnx.json`) must exist: it is in the zip; to remake it after changing the model run `pip install -r requirements-export.txt` and `python -m ml.export_onnx`. Without the file the rest of the app works as before.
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

## Our own analysis of the secondary data (what the team contributed)
The photos come from three published datasets. What is ours: the data audit, a study of what goes wrong with such data, the fix, the
safe "not sure" design, the full app, and tools for collecting the team's own locked field test set.
* `docs/CONTRIBUTIONS_BN.md` - what is ours vs. not, with evidence, limits, and likely questions (Bangla)
* `docs/STUDY_SECONDARY_DATA.md` + `docs/figures/` - copies/leakage (21% of random-split test photos have a near-copy), dataset shift (99% inside one dataset, 40% on the other), adding field photos (28% to 78% on Dhan-Shomadhan test photos with frozen features), risk-coverage of the "not sure" rule. Frozen-feature proxy, small test sets: read its section 7 first.
* `docs/FIELD_DATA_PROTOCOL_BN.md` - how to collect and expert-label the team's own field photos; then
  `python -m ml.primary_ingest --raw data/primary_raw --out data/primary` and `python -m ml.primary_eval --data data/primary --tag final_v5`
* In the app: the footer / menu link "Data & model" (credits, licences, numbers with intervals, limitations)
* Not done: the fine-tuned comparison of three networks (`bash tools/ai3_compare.sh` on a GPU machine), own field photos, expert label check.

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
