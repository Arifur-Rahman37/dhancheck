# Results (honest version)

> **Update 30 Nov:** the model in the app is now "v5" (second dataset added). Its numbers and the comparison with the model below
> are in `docs/MODEL_COMPARISON.md`. Short: 96.9 % on the 486 old test photos (stress test 92.2 %), 71.7 % on 127 new field
> photos (old model: 17.3 %), 1 confident wrong answer on those, "not sure" threshold 0.803, ECE 0.022 on 613 test photos.
> **Everything below describes the previous model of 26 Nov (kept in `models_optional/old_v2/`).**

Model: EfficientNet-B0, 7 classes, trained 8 epochs (epoch chosen on validation, test used once). Calibration
temperature 0.87, "not sure" threshold 0.704 (chosen on validation + real-world-style validation).

## 1. Held-out test split (486 photos, group-aware split, never used for training or choosing)
| | accuracy | macro-F1 | answers | accuracy when it answers |
|---|---|---|---|---|
| clean photos | 96.3% | 0.958 | 94.7% | 97.6% |
| synthetic real-world style (new background, close-up, blur) | 91.2% | 0.917 | 89.9% | 96.3% |

Per source (clean): RiceLeafBD photos 97.1% (451), GitHub field photos 85.7% (35 only). ECE after calibration 0.015.
The first model (5 classes, no background training) scored 96.1% clean but 55.1% on the same synthetic real-world copy.

Small classes: brown spot (15 test photos), bacterial leaf blight (11) come from ONE small GitHub set. Their scores
are very uncertain (one photo = 7-9 points). Do not quote them as proof.

## 2. 13 photos from the web (given by the team, never used for training) - what really matters
We have no expert labels for them; two names say "blast", two say "Cochliobolus" (= brown spot). Check each by eye.
| file | first model | new model |
|---|---|---|
| 01 blast (diamond lesions, hand) | not sure | Blast 0.86 (looks right) |
| 02 tip streak | not sure | not sure (BLB 0.55) |
| 03 tip streak | not sure | Bacterial leaf blight 0.83 |
| 04 Cochliobolus (brown spot) | not sure | not sure (NBS 0.40 / brown spot 0.38) |
| 05 small oval spots | narrow brown spot | Brown spot 0.98 |
| 06 dark spots (Minden) | not sure | not sure |
| 07, 09 two eye spots | not sure | Brown spot 0.99 |
| 08 long lesions (DAE) | not sure | BLB 0.73 (uncertain) |
| 10, 13 single streak | not sure | BLB 0.99 (unverified) |
| 11 blast single eye | not sure (blast 0.59) | Brown spot 0.81 (WRONG if the file name is right) |
| 12 Cochliobolus small spots | narrow brown spot 0.99 | Narrow brown spot 0.85 (probably wrong: brown spot) |
Reading: far better than the first model, but at least 2 confident answers look wrong. Not reliable on web photos yet.

## 3. "Not a rice leaf" check (23 non-rice images: library sample photos, plain colours, noise)
18 refused as "not a rice leaf", 5 refused as bad photo (blur/dark/plain). None got a disease name.
Weakness: only 23 images and none is a leaf of another plant. A weed or maize leaf may still get a rice answer.
The feature-distance threshold was widened by a 0.10 margin after it wrongly refused a real brown-spot web photo.

## 4. Why web photos are harder (what to say to sir)
* RiceLeafBD photos are all leaf-on-white-paper; classes also differ in capture date (shortcut risk).
* Brown spot / bacterial leaf blight / extra blast come from ONE small field set (~280 photos).
* Brown spot vs narrow brown spot look alike (Bipolaris vs Cercospora); the model mixes them.
* Fix: more varied field photos. Dhan-Shomadhan (DIU, 1,106 photos, field + white background, CC BY 4.0,
  DOI 10.17632/znsxdctwtt.1) is the best next step: `ml/merge_external.py` already knows its folder names.

## 5. Not tested
Real field use, other rice varieties/seasons/regions, phone-camera photos from farmers, other plants, other diseases
(leaf scald, leaf smut, hispa, nutrient problems are NOT recognised).
