"""Draw the four study figures (PNG, English labels) from results/study/*.json and selective_probs.npz.

    python -m ml.study_figures --out results/study --figs docs/figures

Colours: first slots of a validated categorical palette (blue, orange); direct value labels on every bar because
the orange is below 3:1 contrast on white (the 'relief rule'). Series identity never depends on colour alone.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Patch

from .study_selective import risk_coverage

BLUE, ORANGE, INK, MUTED, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e3e3e3"
NAMES = {"efficientnet_b0": "EfficientNet-B0", "mobilenet_v2": "MobileNetV2", "resnet50": "ResNet50"}


def style(ax, ylab=None, pct=True):
    ax.set_axisbelow(True)
    ax.grid(axis="y", color=GRID, lw=0.8)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#bbbbbb")
    ax.tick_params(colors=MUTED, length=0)
    ax.set_ylabel(ylab or "", color=MUTED)
    if pct:
        ax.set_ylim(0, 1.16)
        ax.set_yticks(np.arange(0, 1.01, 0.2))
        ax.set_yticklabels([f"{round(v*100)}%" for v in np.arange(0, 1.01, 0.2)])


def label(ax, x, y, text, color=INK, dy=0.02, size=9):
    ax.text(x, y + dy, text, ha="center", va="bottom", fontsize=size, color=color)


def bars_with_ci(ax, x, d, color, width, hatch=None):
    lo, hi = d["ci95"]
    ax.bar(x, d["accuracy"], width, color=color, hatch=hatch, edgecolor="white", linewidth=1, zorder=2)
    ax.plot([x, x], [lo, hi], color=INK, lw=1, zorder=3)
    label(ax, x, hi, f"{d['accuracy']*100:.0f}%", dy=0.01)


def fig_shift(res, out):
    A = res["A_backbones"]
    fig, axs = plt.subplots(1, 2, figsize=(9.2, 4), sharey=True, dpi=200)
    for ax, key, title in ((axs[0], "old_test", "RiceLeafBD + GitHub test photos (486)"), (axs[1], "dhan_test", "Dhan-Shomadhan test photos (127)")):
        for i, net in enumerate(A):
            bars_with_ci(ax, i - 0.2, A[net]["without_dhan_in_training"][key], ORANGE, 0.36, hatch="//")
            bars_with_ci(ax, i + 0.2, A[net][key], BLUE, 0.36)
        ax.set_xticks(range(len(A)))
        ax.set_xticklabels([NAMES[n] for n in A], color=INK)
        ax.set_title(title, fontsize=10.5, color=INK, loc="left")
        style(ax, "accuracy (all photos, ignoring 'not sure')" if ax is axs[0] else None)
    axs[1].legend(handles=[Patch(facecolor=ORANGE, hatch="//", edgecolor="white", label="trained WITHOUT Dhan-Shomadhan photos"),
                           Patch(facecolor=BLUE, edgecolor="white", label="trained WITH Dhan-Shomadhan photos")],
                  loc="upper left", frameon=False, fontsize=8.5, labelcolor=INK, bbox_to_anchor=(0.0, 1.0))
    fig.suptitle("Adding the field dataset to training lifts Dhan-Shomadhan test accuracy from 17-28% to 73-78%; the other test photos barely change", fontsize=10.5, x=0.01, ha="left", color=INK)
    fig.text(0.01, 0.005, "Frozen ImageNet features + linear classifier; whiskers = 95% Wilson interval.", fontsize=8, color=MUTED)
    fig.tight_layout(rect=(0, 0.03, 1, 0.95)); fig.savefig(out, facecolor="white"); plt.close(fig)


def fig_cross(res, out):
    rows = res["C_source_shift"]["efficientnet_b0"][:4]
    names = ["RiceLeafBD\n→ RiceLeafBD", "Dhan\n→ Dhan", "RiceLeafBD\n→ Dhan", "Dhan\n→ RiceLeafBD"]
    fig, ax = plt.subplots(figsize=(7.6, 4), dpi=200)
    for i, r in enumerate(rows):
        same = r["train"] == r["test"]
        bars_with_ci(ax, i, r, BLUE if same else ORANGE, 0.55, hatch=None if same else "//")
        ax.plot([i - 0.32, i + 0.32], [r["majority_baseline"]] * 2, color=INK, lw=1.4, ls=(0, (3, 2)), zorder=4)
        if not same:
            label(ax, i, r["ci95"][1] + 0.07, f"{r['confident_wrong_rate']*100:.0f}% of photos\nanswered AND wrong", color=INK, size=8.5)
    ax.set_xticks(range(4)); ax.set_xticklabels(names, color=INK)
    style(ax, "accuracy, three shared diseases")
    ax.set_ylim(0, 1.3); ax.set_yticks(np.arange(0, 1.01, 0.2))
    from matplotlib.lines import Line2D
    ax.legend(handles=[Line2D([], [], color=INK, lw=1.4, ls=(0, (3, 2)), label="always guess the biggest class"),
                       Patch(facecolor=BLUE, edgecolor="white", label="train and test on the same dataset"),
                       Patch(facecolor=ORANGE, hatch="//", edgecolor="white", label="train on one dataset, test on the other")],
              loc="upper right", frameon=False, fontsize=8.5, labelcolor=INK, bbox_to_anchor=(1.0, 1.0))
    ax.set_title("83-99% right inside its own dataset, but only 40-53% on the other one", fontsize=10.5, color=INK, loc="left")
    fig.text(0.01, 0.005, "EfficientNet-B0 frozen features. Blast, Sheath blight, Tungro only. 'Not sure' threshold chosen on the training dataset.", fontsize=8, color=MUTED)
    fig.tight_layout(rect=(0, 0.03, 1, 1)); fig.savefig(out, facecolor="white"); plt.close(fig)


def fig_risk(npz, sel, out):
    z = np.load(npz, allow_pickle=True)
    classes, labels, src = z["classes"], z["labels"], z["src"]
    fig, axs = plt.subplots(1, 2, figsize=(9.2, 4.2), dpi=200)
    for ax, mask, title in ((axs[0], np.isin(src, ["rlbd", "gh"]), "RiceLeafBD + GitHub test photos (486)"), (axs[1], src == "dhan", "Dhan-Shomadhan test photos (127)")):
        for name, color, lab in (("old", ORANGE, "old model (trained on white-paper photos)"), ("final", BLUE, "final model (v5)")):
            p = z[f"probs_{name}"][mask]
            ok = classes[p.argmax(1)] == labels[mask]
            cov, risk = risk_coverage(p.max(1), ok)
            ax.plot(cov, risk, color=color, lw=2, label=lab)
            s = sel[name]["subsets"]["dhan_test" if ax is axs[1] else "old_test (RiceLeafBD + GitHub)"]
            ax.plot([s["answered"]], [1 - s["accuracy_when_answered"]], "o", ms=8, color=color, mec="white", mew=2, zorder=5)
        ax.set_title(title, fontsize=10.5, color=INK, loc="left")
        ax.set_xlabel("coverage: share of photos the app answers (most confident first)", color=MUTED, fontsize=8.5)
        style(ax, "risk: share of answered photos that are wrong", pct=False)
        top = 0.10 if ax is axs[0] else 0.9
        step = 0.02 if ax is axs[0] else 0.1
        ax.set_xlim(0, 1.0); ax.set_ylim(0, top)
        ax.set_xticks(np.arange(0, 1.01, 0.2)); ax.set_xticklabels([f"{round(v*100)}%" for v in np.arange(0, 1.01, 0.2)])
        ax.set_yticks(np.arange(0, top + 0.001, step)); ax.set_yticklabels([f"{round(v*100)}%" for v in np.arange(0, top + 0.001, step)])
    from matplotlib.lines import Line2D
    fig.legend(handles=[Line2D([], [], color=ORANGE, lw=2, label="old model (trained on white-paper photos)"),
                        Line2D([], [], color=BLUE, lw=2, label="final model (v5)"),
                        Line2D([], [], color=MUTED, lw=0, marker="o", ms=7, label="dot = where the app's 'not sure' rule stops")],
               loc="upper right", ncol=3, frameon=False, fontsize=8.5, labelcolor=INK, bbox_to_anchor=(1.0, 0.955))
    fig.suptitle("Final model: near-zero risk on field-style photos, by answering fewer of them", fontsize=10.5, x=0.01, ha="left", color=INK)
    fig.text(0.01, 0.005, "Note the different y-axis scales (left 0-10%, right 0-90%). App inference path, temperature-scaled probabilities.", fontsize=8, color=MUTED)
    fig.tight_layout(rect=(0, 0.03, 1, 0.9)); fig.savefig(out, facecolor="white"); plt.close(fig)


def fig_leak(res, out):
    B = res["B_leakage"]
    fig, axs = plt.subplots(1, 2, figsize=(9.2, 3.8), dpi=200, gridspec_kw={"width_ratios": [1, 2]})
    any_net = next(iter(B.values()))
    ax = axs[0]
    for i, (v, color, hatch, tag) in enumerate(((any_net["leak_random_mean"], ORANGE, "//", "random split"), (any_net["leak_group_mean"], BLUE, None, "group-aware split"))):
        ax.bar(i, v, 0.55, color=color, hatch=hatch, edgecolor="white", zorder=2)
        label(ax, i, v, f"{v*100:.0f}%")
    ax.set_xticks([0, 1]); ax.set_xticklabels(["random split", "group-aware\nsplit"], color=INK)
    style(ax, "test photos with a near-copy in training")
    ax.set_ylim(0, 0.4); ax.set_yticks(np.arange(0, 0.41, 0.1)); ax.set_yticklabels([f"{round(v*100)}%" for v in np.arange(0, 0.41, 0.1)])
    ax = axs[1]
    for i, net in enumerate(B):
        for dx, key, color, hatch in ((-0.2, "acc_random_mean", ORANGE, "//"), (0.2, "acc_group_mean", BLUE, None)):
            sd = B[net][key.replace("mean", "sd")]
            ax.bar(i + dx, B[net][key], 0.36, color=color, hatch=hatch, edgecolor="white", zorder=2)
            ax.plot([i + dx] * 2, [B[net][key] - sd, B[net][key] + sd], color=INK, lw=1, zorder=3)
            label(ax, i + dx, B[net][key] + sd, f"{B[net][key]*100:.1f}%", dy=0.005, size=8.5)
    ax.set_xticks(range(len(B))); ax.set_xticklabels([NAMES[n] for n in B], color=INK)
    style(ax, "accuracy (10 repeated splits, ±1 sd)")
    fig.legend(handles=[Patch(facecolor=ORANGE, hatch="//", edgecolor="white", label="random split"), Patch(facecolor=BLUE, edgecolor="white", label="group-aware split")],
               loc="upper right", ncol=2, frameon=False, fontsize=8.5, labelcolor=INK, bbox_to_anchor=(1.0, 0.95))
    fig.suptitle("A random split leaves a near-copy of about 1 in 5 test photos in training; the accuracy gain here is only 1-2 points", fontsize=10.5, x=0.01, ha="left", color=INK)
    fig.text(0.01, 0.005, "Frozen features + linear classifier cannot memorise much; a fine-tuned network may inflate more (not measured).", fontsize=8, color=MUTED)
    fig.tight_layout(rect=(0, 0.04, 1, 0.9)); fig.savefig(out, facecolor="white"); plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("results/study"))
    ap.add_argument("--figs", type=Path, default=Path("docs/figures"))
    a = ap.parse_args()
    a.figs.mkdir(parents=True, exist_ok=True)
    res = json.loads((a.out / "study_frozen_app.json").read_text())
    sel = json.loads((a.out / "selective.json").read_text())
    fig_shift(res, a.figs / "fig1_adding_field_data.png")
    fig_cross(res, a.figs / "fig2_cross_dataset.png")
    fig_risk(a.out / "selective_probs.npz", sel, a.figs / "fig3_risk_coverage.png")
    fig_leak(res, a.figs / "fig4_leakage.png")
    print("saved to", a.figs)


if __name__ == "__main__":
    main()
