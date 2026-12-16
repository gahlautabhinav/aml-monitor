"""Redraw figures/screening_tradeoff.png from results/screening_val.csv (validation only; reads no test data).

Only `selected` (weights, threshold) is taken from results/screening_test.json; it was chosen on validation.
Run: .venv/Scripts/python scripts/plot_screening.py
"""
import json

import pandas as pd

from aml import config
from aml.screening.eval import plot_tradeoff

if __name__ == "__main__":
    sel = json.loads((config.RESULTS_DIR / "screening_test.json").read_text())["selected"]
    plot_tradeoff(pd.read_csv(config.RESULTS_DIR / "screening_val.csv"), sel, config.FIG_DIR / "screening_tradeoff.png")
