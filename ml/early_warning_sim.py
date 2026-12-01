"""Test of the early-warning rule on SIMULATED data (proposal AI9). NOT real-world performance.

Setup (all assumptions, written so they can be argued with):
  * a "series" = weekly report counts of one disease in one upazila; counts ~ Poisson(base rate), base rate drawn
    log-uniformly between 0.5 and 8 reports/week;
  * control series: 16 weeks without an outbreak -> measures false alarms per series-week;
  * outbreak series: the rate is multiplied by m (2, 3, 4 or 6) for 3 weeks starting at week 12 -> detection rate
    and delay (weeks until the first flag), judged within the 3 outbreak weeks.
Rule under test: backend.app.area.decide_flag (Poisson upper tail vs previous 4 weeks, >= k_min reports).
Run:  python -m ml.early_warning_sim
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from backend.app.area import BASELINE_WEEKS, decide_flag


def series_flags(counts, k):
    """Flag level for every week t >= BASELINE_WEEKS."""
    return {t: decide_flag(int(counts[t]), [int(x) for x in counts[t - BASELINE_WEEKS:t]], k)[0] for t in range(BASELINE_WEEKS, len(counts))}


def run(n=2000, k=5, seed=0):
    rng = np.random.default_rng(seed)
    rates = np.exp(rng.uniform(np.log(0.5), np.log(8), n))
    fa_alert = fa_any = weeks = 0
    for lam in rates:                       # control series
        flags = series_flags(rng.poisson(lam, 16), k)
        weeks += len(flags)
        fa_alert += sum(v == "alert" for v in flags.values())
        fa_any += sum(v is not None for v in flags.values())
    out = {"n": n, "k": k, "series_weeks": weeks, "false_alert_per_series_week": fa_alert / weeks, "false_any_per_series_week": fa_any / weeks, "by_multiplier": {}}
    for m in (2, 3, 4, 6):
        det, delays, det_alert = 0, [], 0
        for lam in rates:
            counts = rng.poisson(lam, 16).astype(int)
            counts[12:15] = rng.poisson(lam * m, 3)
            flags = series_flags(counts, k)
            hit = [t - 12 for t in (12, 13, 14) if flags[t] is not None]
            if hit:
                det += 1
                delays.append(hit[0])
            det_alert += any(flags[t] == "alert" for t in (12, 13, 14))
        out["by_multiplier"][m] = {"detected_in_3_weeks": det / n, "alert_in_3_weeks": det_alert / n, "mean_delay_weeks": float(np.mean(delays)) if delays else None}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=2000)
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    r = run(a.n, a.k, a.seed)
    lines = ["# Early-warning rule - SIMULATED evaluation", "",
             "**This is a simulation, not real-world performance.** No real farmer reports exist yet. The numbers only show how the rule behaves",
             "under the stated assumptions (see `ml/early_warning_sim.py`).", "",
             f"Rule: Poisson upper-tail test of this week's count against the previous {BASELINE_WEEKS} weeks, at least k={r['k']} reports needed; alert p<0.01, watch p<0.05.",
             f"Setup: {r['n']} control series (16 weeks, no outbreak) and {r['n']} outbreak series per size; base rate 0.5-8 reports/week (log-uniform); outbreak = rate x m for 3 weeks.", "",
             f"False alarms on control series ({r['series_weeks']} series-weeks): alert {r['false_alert_per_series_week']:.2%}, alert-or-watch {r['false_any_per_series_week']:.2%} per series-week.", "",
             "| outbreak size (x baseline) | detected within 3 weeks (alert or watch) | reached 'alert' | mean delay (weeks) |", "|---|---|---|---|"]
    for m, v in r["by_multiplier"].items():
        lines.append(f"| x{m} | {v['detected_in_3_weeks']:.1%} | {v['alert_in_3_weeks']:.1%} | {v['mean_delay_weeks']:.2f} |" if v["mean_delay_weeks"] is not None else f"| x{m} | 0% | 0% | - |")
    lines += ["", "Reading it honestly:",
              "- Small areas with a low base rate rarely reach k reports, so they are protected by the anonymity rule but also cannot raise a flag: the rule is blind there by design.",
              "- Real reports are not Poisson: farmers report in bursts, near the same fields, and only some opt in. Real false-alarm and detection rates will differ.",
              "- A flag means 'look at this area', never 'there is an outbreak'. An officer must check.",
              f"- Settings used: n={r['n']}, k={r['k']}, seed={a.seed}."]
    Path("docs/EARLY_WARNING_EVAL.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
