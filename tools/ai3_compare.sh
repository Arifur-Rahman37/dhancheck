#!/usr/bin/env bash
# AI3: three networks, ONE recipe. Same photos, same split (results/splits_v3.csv), same augmentation, same epochs,
# all start from ImageNet weights (no staged fine-tuning chain), same calibration rule. Only the network changes.
# Networks are the timm versions (ImageNet weights from GitHub release files; see ml/study_features.py).
# Usage: bash tools/ai3_compare.sh [models...]      env: EPOCHS (4), SEED (42), TAGSUF (""), MINPC (200)
set -uo pipefail
cd "$(dirname "$0")/.."
EPOCHS=${EPOCHS:-4}; SEED=${SEED:-42}; SUF=${TAGSUF:-}; MINPC=${MINPC:-200}
M=data/merged_v3; S=results/splits_v3.csv
MODELS=${*:-timm_efficientnet_b0 timm_mobilenet_v2 timm_resnet50}
for m in $MODELS; do
  R=results/runs/ai3_${m}${SUF}
  if [ -f "$R/DONE" ]; then echo "[skip] $m already done"; continue; fi
  echo "=== $m  $(date '+%F %T')"
  python3 -m ml.train --data-root "$M" --splits "$S" --model "$m" --robust --epochs "$EPOCHS" --batch 16 --lr 3e-4 \
      --min-scale 0.12 --min-per-class "$MINPC" --patience 3 --seed "$SEED" --out "$R" || { echo "train failed: $m"; continue; }
  python3 -m ml.calibrate --run "$R" --use-shift --target-acc 0.97
  for w in oldtest newtest; do
    python3 -m ml.evaluate --ckpt "$R/best.pt" --data-root "$M" --splits results/splits_v3_$w.csv \
        --calib "$R/calibration.json" --out "results/ai3/${m}${SUF}_$w.json"
  done
  touch "$R/DONE"; echo "=== done $m  $(date '+%F %T')"
done
