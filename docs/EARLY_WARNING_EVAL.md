# Early-warning rule - SIMULATED evaluation

**This is a simulation, not real-world performance.** No real farmer reports exist yet. The numbers only show how the rule behaves
under the stated assumptions (see `ml/early_warning_sim.py`).

Rule: Poisson upper-tail test of this week's count against the previous 4 weeks, at least k=5 reports needed; alert p<0.01, watch p<0.05.
Setup: 2000 control series (16 weeks, no outbreak) and 2000 outbreak series per size; base rate 0.5-8 reports/week (log-uniform); outbreak = rate x m for 3 weeks.

False alarms on control series (24000 series-weeks): alert 0.96%, alert-or-watch 2.86% per series-week.

| outbreak size (x baseline) | detected within 3 weeks (alert or watch) | reached 'alert' | mean delay (weeks) |
|---|---|---|---|
| x2 | 44.4% | 27.9% | 0.54 |
| x3 | 69.7% | 57.5% | 0.32 |
| x4 | 82.0% | 73.9% | 0.23 |
| x6 | 93.4% | 89.1% | 0.15 |

Reading it honestly:
- Small areas with a low base rate rarely reach k reports, so they are protected by the anonymity rule but also cannot raise a flag: the rule is blind there by design.
- Real reports are not Poisson: farmers report in bursts, near the same fields, and only some opt in. Real false-alarm and detection rates will differ.
- A flag means 'look at this area', never 'there is an outbreak'. An officer must check.
- Settings used: n=2000, k=5, seed=0.
