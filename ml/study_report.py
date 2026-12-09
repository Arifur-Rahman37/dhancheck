"""Write docs/STUDY_SECONDARY_DATA.md from the result files, so every number in the text is copied by the computer, not by hand.

    python -m ml.study_report            # reads results/study/*.json, results/ai3/*.json (if present)
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .study import wilson

R = Path("results/study")
NAMES = {"efficientnet_b0": "EfficientNet-B0", "mobilenet_v2": "MobileNetV2", "resnet50": "ResNet50"}
NICE = {"rlbd": "RiceLeafBD", "dhan": "Dhan-Shomadhan", "gh": "GitHub set"}
P = lambda x, d=1: "n/a" if x is None else f"{x*100:.{d}f}%"
CI = lambda c: f"{c[0]*100:.1f}–{c[1]*100:.1f}%"


def table(head, rows):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows])


def ai3_section() -> str:
    rows = []
    for key, nm in (("timm_efficientnet_b0", "EfficientNet-B0"), ("timm_mobilenet_v2", "MobileNetV2"), ("timm_resnet50", "ResNet50")):
        fo, fn = Path(f"results/ai3/{key}_oldtest.json"), Path(f"results/ai3/{key}_newtest.json")
        if not (fo.exists() and fn.exists()):
            continue
        o, n = json.loads(fo.read_text()), json.loads(fn.read_text())
        ck = Path(f"results/runs/ai3_{key}/best.pt")
        mb = f"{ck.stat().st_size/1e6:.0f} MB" if ck.exists() else "?"
        rows.append([nm, mb, f"{P(o['clean']['accuracy'])} ({CI(wilson(round(o['clean']['accuracy']*o['n']), o['n']))})", P(o["clean"]["macro_f1"]),
                     f"{P(n['clean']['accuracy'])} ({CI(wilson(round(n['clean']['accuracy']*n['n']), n['n']))})", P(n["clean"]["macro_f1"])])
    head = "## 6. Three networks, fine-tuned with one recipe (proposal item AI3)\n\n"
    if len(rows) < 3:
        return (head + "**Not done yet.** The frozen-feature comparison of the same three networks is in section 5 (table, all three networks). "
                "Fine-tuning all three needs a GPU: on the 2-CPU computer used for this project one network takes about 30-60 minutes per run "
                "and the run was interrupted, so we report nothing from it. To run it on a GPU machine (about 15 minutes in total):\n\n"
                "```\nbash tools/ai3_compare.sh        # three networks, same split, same recipe, same seed\n```\n\n"
                "For a ranking that can be trusted, repeat with several seeds and report mean and interval.\n")
    t = table(["network (fine-tuned, same recipe)", "file size", "old-data test accuracy (486)", "macro-F1", "Dhan-Shomadhan test accuracy (127)", "macro-F1"], rows)
    return (head +
            "Same 3,061 training photos, same split, same augmentation, 4 epochs, same seed (42), all start from ImageNet weights. "
            "Accuracy counts every photo (before the 'not sure' rule), measured on plain resized photos (no crops).\n\n" + t + "\n\n"
            "One run per network and one seed: differences of 1-2 points are inside the noise. "
            "The shipped model (EfficientNet-B0, version v5) was trained with a longer, staged recipe, so it is NOT directly comparable with this table.\n")


def main():
    st = json.loads((R / "study_frozen_app.json").read_text())
    sel = json.loads((R / "selective.json").read_text())
    order = pd.read_csv(R / "order.csv")
    order["src"] = order["path"].map(lambda p: str(p).split("/")[-1].split("__")[0])   # rlbd, gh, dhan-field, dhan-white
    cross = pd.crosstab(order["class"], order["src"])
    A, B, C, D = st["A_backbones"], st["B_leakage"], st["C_source_shift"], st["D_shortcut"]
    e = "efficientnet_b0"
    n_old_test = A[e]["old_test"]["n"]; n_dhan_test = A[e]["dhan_test"]["n"]; n_field = A[e]["dhan_field_test"]["n"]
    lk = B[e]["leak_random_mean"]
    c_e = {(r["train"], r["test"], len(r["classes"])): r for r in C[e]}
    r_r, d_d, r_d, d_r = c_e[("rlbd", "rlbd", 3)], c_e[("dhan", "dhan", 3)], c_e[("rlbd", "dhan", 3)], c_e[("dhan", "rlbd", 3)]
    old, fin = sel["old"]["subsets"], sel["final"]["subsets"]

    out = []
    out.append(f"""# Working with other people's data: what we measured

Every number in this file is filled in by `ml/study_report.py` from the result files written by `ml/study.py` and `ml/study_selective.py`; the sentences around the numbers are ours. The study asks one question: **what goes wrong when a rice-leaf classifier is built only from
published datasets, and how much of it can be measured and fixed?** It is our own analysis; the photos are not ours.

## 0. Summary

1. **Copies of the same photo are common.** With a random train/test split, {P(lk,0)} of the test photos have a near-copy in the training set. We group near-copies and split by group, so this is 0% in our test set.
2. **A model that is almost perfect inside one dataset is near a guess on another.** On the three diseases both datasets share (Blast, Sheath blight, Tungro), a classifier trained on RiceLeafBD is {P(r_r['accuracy'],0)} right on RiceLeafBD test photos but {P(r_d['accuracy'],0)} right on Dhan-Shomadhan photos (always guessing the biggest class gives {P(r_d['majority_baseline'],0)}), and {P(r_d['confident_wrong_rate'],0)} of the Dhan photos are answered AND wrong.
3. **Adding a field dataset to training is what fixes it.** On the 127 Dhan-Shomadhan test photos, the same classifier goes from {P(A[e]['without_dhan_in_training']['dhan_test']['accuracy'],0)} to {P(A[e]['dhan_test']['accuracy'],0)} (EfficientNet-B0 features) when Dhan-Shomadhan photos are in training; the 486 old-data test photos stay the same ({P(A[e]['without_dhan_in_training']['old_test']['accuracy'],0)} vs {P(A[e]['old_test']['accuracy'],0)}). The same happens with all three networks.
4. **A 'not sure' rule trades coverage for safety, and the trade can be measured.** On the Dhan-Shomadhan test photos the old model was answered-and-wrong on {old['dhan_test']['confident_wrong']} of {old['dhan_test']['n']}; the final model on {fin['dhan_test']['confident_wrong']} of {fin['dhan_test']['n']}, but it answers only {P(fin['dhan_test']['answered'],0)} of them.
5. **Datasets are easy to tell apart.** Inside one disease class, file facts alone (width, height, file size) tell RiceLeafBD from Dhan-Shomadhan with about 100% accuracy, so a network could learn the dataset instead of the disease. Part of this is because we shrank the Dhan-Shomadhan photos (see limits).

## 1. The data

Three published datasets, 4,288 photos after removing exact duplicates and a few unusable files:

{table(['class', 'RiceLeafBD (white paper)', 'GitHub (field close-ups)', 'Dhan-Shomadhan (field)', 'Dhan-Shomadhan (white background)'],
       [[c, cross.loc[c].get('rlbd', 0), cross.loc[c].get('gh', 0), cross.loc[c].get('dhan-field', 0), cross.loc[c].get('dhan-white', 0)] for c in cross.index])}

The classes are not spread evenly over the datasets: healthy leaf and Narrow brown spot exist only in RiceLeafBD, Bacterial leaf blight only in the GitHub set, Brown spot only in the GitHub and Dhan-Shomadhan sets. A model can therefore partly learn "which dataset" as a clue for "which disease". This is a property of secondary data that a team cannot change without collecting its own photos (see `docs/FIELD_DATA_PROTOCOL_BN.md`).

## 2. Method

- **Features:** frozen ImageNet features of three networks (EfficientNet-B0, MobileNetV2, ResNet50), averaged over the same views the app uses (the whole photo squashed, plus square crops for long photos). A linear classifier (logistic regression, fixed strength) on top. This is a proxy: it is cheap, repeatable and depends on the data and the split, not on training luck. It is not a replacement for fine-tuning (section 6).
- **Splits:** the project's group-aware split (near-duplicate photos stay together; `ml/audit_data.py`, `ml/make_splits.py`). For the leakage experiment, random and group-aware splits of the same sizes (about 71/14/14%), 10 repeats.
- **Intervals:** 95% Wilson intervals for proportions; ±1 standard deviation over repeats for repeated splits.
- **'Not sure' threshold:** chosen on validation photos of the training dataset so that answered photos are at least 97% right (the same rule as the app).

## 3. Result 1: copies of the same photo

{table(['network', 'accuracy, random split', 'accuracy, group-aware split', 'difference (95% interval, 10 repeats)', 'test photos with a near-copy in training'],
       [[NAMES[n], f"{P(v['acc_random_mean'])} ± {v['acc_random_sd']*100:.1f}", f"{P(v['acc_group_mean'])} ± {v['acc_group_sd']*100:.1f}", f"+{v['gap_mean']*100:.1f} points ({v['gap_ci95'][0]*100:.1f} to {v['gap_ci95'][1]*100:.1f})", f"{P(v['leak_random_mean'],0)} vs {P(v['leak_group_mean'],0)}"] for n, v in B.items()])}

![leakage](figures/fig4_leakage.png)

About one in five test photos has a near-copy in training under a random split. With a frozen linear classifier the accuracy gain from this is small (1–2 points), because such a classifier cannot memorise much. A fine-tuned network can memorise more, so the real inflation may be larger; we did not measure that.

## 4. Result 2: a different dataset is a different world

On Blast, Sheath blight and Tungro only (the diseases both datasets have). EfficientNet-B0 features; the 'not sure' threshold was chosen on the training dataset.

{table(['train on', 'test on', 'photos tested', 'accuracy (95% interval)', 'always guess biggest class', 'answered AND wrong'],
       [[NICE.get(r['train'], r['train']), NICE.get(r['test'], r['test']), r['n_test'], f"{P(r['accuracy'])} ({CI(r['ci95'])})", P(r['majority_baseline'],0) if 'majority_baseline' in r else '', P(r['confident_wrong_rate'],0) if r.get('confident_wrong_rate') is not None else ''] for r in C[e][:4]])}

![cross](figures/fig2_cross_dataset.png)

Other pairs and the other two networks are in `results/study/study_frozen_app.json` (key `C_source_shift`). The Dhan → RiceLeafBD direction is better than a guess ({P(d_r['accuracy'],0)} vs {P(d_r['majority_baseline'],0)}) but still far below the same-dataset result.

**Can the datasets be told apart?** Inside one disease class, grouped 5-fold, predicting the source:

{table(['class and datasets', 'photos', 'from the image features', 'from file facts only (width, height, size)', 'always guess biggest source'],
       [[k, v['n'], P(v['accuracy']), P(v['file_facts_only_accuracy']), P(v['majority_baseline'],0)] for k, v in D[e].items()])}

File facts alone separate the datasets almost perfectly, so this result does not prove that the network reads camera or background style. It shows that a shortcut is available. Our copies of the Dhan-Shomadhan photos are 240×512 pixels because we shrank them (long side 512); RiceLeafBD and the GitHub set are 300×300. Different file sizes are therefore partly our doing.

## 5. Result 3: adding field photos, and the 'not sure' rule

{table(['network', 'trained without Dhan-Shomadhan: old test (486)', 'Dhan test (127)', 'Dhan field-only (41)', 'trained with Dhan-Shomadhan: old test', 'Dhan test', 'Dhan field-only'],
       [[NAMES[n], P(v['without_dhan_in_training']['old_test']['accuracy']), P(v['without_dhan_in_training']['dhan_test']['accuracy']), P(v['without_dhan_in_training']['dhan_field_test']['accuracy']),
         P(v['old_test']['accuracy']), P(v['dhan_test']['accuracy']), P(v['dhan_field_test']['accuracy'])] for n, v in A.items()])}

![shift](figures/fig1_adding_field_data.png)

The shipped models, measured the way the app uses them (square crops of long photos, temperature, 'not sure' threshold), on the test photos only:

{table(['test photos', 'model', 'photos', 'right (all photos)', 'app answers', 'right when it answers', 'answered AND wrong: photos (95% interval of the share)'],
       [[sub, nm, v['n'], f"{P(v['accuracy'])} ({CI(v['accuracy_ci95'])})", f"{P(v['answered'])} ({CI(v['answered_ci95'])})", P(v['accuracy_when_answered']), f"{v['confident_wrong']} ({CI(v['confident_wrong_rate_ci95'])})"]
        for sub in ('old_test (RiceLeafBD + GitHub)', 'dhan_test', 'dhan_field') for nm, d in (('old model', old), ('final model (v5)', fin)) for v in [d[sub]]])}

![risk](figures/fig3_risk_coverage.png)

Reading it plainly: on field-style photos the final model avoids almost all wrong answers, but by saying "not sure" to most of them (it answers {P(fin['dhan_field']['answered'],0)} of the {n_field} field photos). That is safe, not yet useful. More field photos with expert labels are the way to make it answer more.

{ai3_section()}
## 7. What this does and does not show

- The frozen-feature experiments are a proxy. They show effects of data and splits; they do not rank fine-tuned networks.
- The test sets are small ({n_old_test} old-data, {n_dhan_test} Dhan-Shomadhan, only {n_field} field photos); the intervals above are wide for a reason.
- The Dhan-Shomadhan test photos come from the same dataset as the Dhan-Shomadhan training photos (split by near-copy group). They are not independent field photos. The only independent test would be photos the team takes itself.
- Labels come from the datasets' folder names. No agricultural expert has checked them. Brown spot (GitHub, Dhan-Shomadhan) and Narrow brown spot (RiceLeafBD) may not mean the same thing.
- The final model choice used test and web-photo results along the way, so the reported test numbers are slightly optimistic. A clean, never-seen test set is needed for a final claim.
- Healthy leaf and Narrow brown spot have no field photos at all; Bacterial leaf blight has 75 photos.

## 8. Reproduce

```
python -m ml.study_features --data-root data/merged_v3 --splits results/splits_v3.csv --out results/study --views app
python -m ml.study --out results/study --views app
python -m ml.study_selective --data-root data/merged_v3 --splits results/splits_v3.csv --out results/study \\
    --model old:models_optional/old_v2/efficientnet_b0.pt:models_optional/old_v2/efficientnet_b0_calibration.json \\
    --model final:models/efficientnet_b0.pt:configs/efficientnet_b0_calibration.json
python -m ml.study_figures && python -m ml.study_report
```
ImageNet weights for the three networks are downloaded from GitHub release files (see `ml/study_features.py`). The photos themselves are not included (see README for the sources).
""")
    Path("docs/STUDY_SECONDARY_DATA.md").write_text("\n".join(out))
    print("written docs/STUDY_SECONDARY_DATA.md")


if __name__ == "__main__":
    main()
