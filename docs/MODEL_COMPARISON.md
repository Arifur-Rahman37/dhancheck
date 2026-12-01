# Model update with a second field dataset (28-30 Nov) - what changed and what it really shows

**Final model in the app = "v5"**: the weight average (70 % / 30 %) of a model fine-tuned on the extra data and the previous
model. The previous model is kept in `models_optional/old_v2/` (upload its 3 files in Admin -> Model to go back).

## Extra data
Dhan-Shomadhan (DIU, CC BY 4.0, Mendeley Data DOI 10.17632/znsxdctwtt.1). 1,106 photos received (shrunk to 512 px for upload):
889 used = blast 272, sheath blight 283, tungro 195, brown spot 139 (field + white background); 217 "leaf scald" photos dropped
(not one of our 7 classes). Class = folder name, **not checked by us**. Split by near-duplicate group. The old 486 test photos
were NOT moved, so old and new models are compared on the same photos. Totals now: 4,288 photos = 3,061 train / 614 val / 613 test.

## How the final model was made (and what to be careful about)
1. v3: fine-tuned the app model 5 epochs on old + new photos (real field photos are no longer background-swapped).
2. v4: 6 more epochs, long photos shown as square crops (like the app does), small groups repeated more.
3. v5: weight-average of the old model and v4; the mixing weight (0.7) was chosen on **validation** photos only.
4. Temperature and "not sure" threshold (0.803) fitted on validation (same rule as before: 97 % accuracy when it answers).
Honesty note: the idea to average came after we had looked at v3/v4 results on the test photos and the 13 web photos, so the
final choice is not a clean one-shot test. Test sets are small (127 new photos); one training run each.

## Results (test photos, measured the way the app looks at a photo)
| | old (26 Nov) | v3 | v4 | **v5 (final)** |
|---|---|---|---|---|
| Old test photos (486): accuracy | 96.3 % | 95.5 % | 96.3 % | **96.9 %** |
| ...stress test with a changed background | 91.2 % | 90.9 % | - | **92.2 %** |
| ...answers / right when it answers / confident wrong | 95 % / 97.6 % / 11 | 86 % / 99.3 % / 3 | 87 % / 99.1 % / 4 | **91 % / 98.9 % / 5** |
| **New Dhan test photos (127): accuracy** | 17.3 % | 65.4 % | 72.4 % | **71.7 %** |
| ...answers / right when it answers / confident wrong | 54 % / 21 % / 54 | 30 % / 95 % / 2 | 38 % / 94 % / 3 | **23 % / 97 % / 1** |
| Dhan field photos only (41): accuracy | 12 % | 54 % | 73 % | **66 %** |
| 13 web photos: answered (plausible right / wrong, our reading) | 10 (8 / 2) | 3 (2 / 1) | 5 (3 / 2) | **5 (4 / 1)** |
| 23 non-rice test images given a disease name | 0 | 0 | 1 | **0** |

Calibration of the final model on the 613 test photos: ECE 0.022.

## What it means
* The **old model was badly over-confident on photos unlike its training data**: on the new Dhan photos it answered 54 % of
  the time and almost all answers were wrong (54 of 127 photos got a confident wrong disease). Say this in the report.
* The final model is right on about 72 % of the new field photos, wrong confidently on 1 of 127, but says "not sure" for 77 % of
  them, and for 8 of the 13 web photos. It is **safer, not yet good**.
* Streak-like leaf photos (the web photos 02, 03, 10, 13) are "not sure": the datasets label such photos differently
  (bacterial leaf blight vs brown spot), which we could not settle without a person who knows.
* Blast is the weakest class on new photos (63 % accuracy, almost always "not sure"); sheath blight the best (88 %).
* The web photos' labels are our own guess, and Dhan labels come from folder names.

## What would really help
More **verified** field photos of bacterial leaf blight, narrow brown spot and healthy leaves (Dhan-Shomadhan has none), photos of the
same disease from different distances, labels checked by an agronomist, and a longer run with a bigger input size on a GPU.

## Re-running
`tools/retrain_with_extra.sh` (prep / train / eval), `python -m ml.make_soup`, `ml.compare_app_path`, `ml.check_model_files`
(run the last one before swapping any model: it tests non-rice and web photos through the real API).
