#!/usr/bin/env bash
# Retrain with an extra dataset (e.g. Dhan-Shomadhan) WITHOUT touching the old model or the old test photos.
# Stages:  prep  -> merge + audit + split     train -> fine-tune     eval -> calibrate, guard, compare old vs new
# Usage:   EXT=data/dhan_shomadhan TAG=v3 bash tools/retrain_with_extra.sh prep|train|eval
set -euo pipefail
cd "$(dirname "$0")/.."
EXT=${EXT:-data/dhan_shomadhan}; TAG=${TAG:-v3}; EPOCHS=${EPOCHS:-5}; LIMIT=${LIMIT:-0}
M=data/merged_$TAG; A=results/data_audit_$TAG; S=results/splits_$TAG.csv; R=${RUN:-results/runs/eb0_7class_$TAG}; CMP=${CMP:-results/compare_$TAG}; INIT=${INIT:-results/runs/eb0_7class_v2/best.pt}; MINPC=${MINPC:-200}
OLD_CK=${OLD_CK:-models/efficientnet_b0.pt}; OLD_CAL=${OLD_CAL:-configs/efficientnet_b0_calibration.json}
stage=${1:-prep}
case $stage in
prep)
  rm -rf "$M"; cp -r data/merged "$M"
  python3 -m ml.merge_external --base data/riceleafbd/RiceLeafBD --external "$EXT" --out "$M" --name dhan --max-side 640 | tee results/merge_$TAG.log
  if [ -d "$M/Leaf_Scald" ]; then echo "Leaf_Scald photos (not one of our 7 classes) removed: $(ls "$M/Leaf_Scald" | wc -l)"; rm -rf "$M/Leaf_Scald"; fi
  python3 -m ml.audit_data --data "$M" --out "$A" --manual-exclude configs/manual_exclude_merged.txt
  python3 -m ml.extend_splits --manifest "$A/manifest.csv" --old-splits results/splits_merged.csv --out "$S" --sources "$M/dhan_sources.csv"
  ;;
train)
  python3 -m ml.train --data-root "$M" --splits "$S" --model efficientnet_b0 --robust --init "$INIT" \
     --epochs "$EPOCHS" --batch 16 --lr 1e-4 --min-scale 0.12 --min-per-class "$MINPC" --patience 3 --limit "$LIMIT" --out "$R"
  ;;
eval)
  python3 -m ml.calibrate --run "$R" --use-shift --target-acc 0.97
  python3 - <<PY
import pandas as pd
d = pd.read_csv("$S")
for name, mask in (("oldtest", (d.origin == "old")), ("newtest", (d.origin == "new"))):
    x = d[mask].copy(); x["split"] = x["split"].where(x["split"] == "test", "ignore"); x.to_csv(f"results/splits_${TAG}_{name}.csv", index=False)
    print(name, int((x.split == "test").sum()), "test photos")
PY
  for w in oldtest newtest; do
    python3 -m ml.evaluate --ckpt "$OLD_CK" --data-root "$M" --splits results/splits_${TAG}_$w.csv --calib "$OLD_CAL" --out $CMP/old_$w.json
    python3 -m ml.evaluate --ckpt "$R/best.pt" --data-root "$M" --splits results/splits_${TAG}_$w.csv --calib "$R/calibration.json" --out $CMP/new_$w.json
  done
  python3 -m ml.fit_ood --ckpt "$R/best.pt" --data-root "$M" --splits "$S" --out "$R/ood_ref.npz" --web-dir docs/demo_photos | tee $CMP/fit_ood.log
  ;;
esac
