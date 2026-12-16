"""Redraw figures/budget_curve.png from results/compare_test.json (no data access, no test re-read).
Run: .venv/Scripts/python scripts/plot_budget.py
"""
import json

from aml import config
from aml.compare import plot_budget

if __name__ == "__main__":
    d = json.loads((config.RESULTS_DIR / "compare_test.json").read_text())
    plot_budget(d["budget_curve"], d["sensitivity_w7"], config.FIG_DIR / "budget_curve.png", "test")
