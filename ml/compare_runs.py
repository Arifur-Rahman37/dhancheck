"""Collect results/runs/*/metrics.json into one table (results/model_comparison.md)."""
import json
from pathlib import Path

import pandas as pd

rows = []
for f in sorted(Path("results/runs").glob("*/metrics.json")):
    r = json.loads(f.read_text())
    rows.append({"model": r["model"], "val_macro_f1": round(r["best_val_macro_f1"], 4),
                 "test_acc": round(r["test"]["accuracy"], 4), "test_macro_f1": round(r["test"]["macro_f1"], 4),
                 "test_ECE": round(r["test"]["ece_uncalibrated"], 4), "smoke_test": r["smoke_test"]})
df = pd.DataFrame(rows)
print(df.to_string(index=False))
Path("results").mkdir(exist_ok=True)
Path("results/model_comparison.md").write_text(df.to_markdown(index=False) if len(df) else "no runs")
