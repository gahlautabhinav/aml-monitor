from datetime import date

import pandas as pd

from aml import compare

D1, D2, D3 = date(2022, 9, 9), date(2022, 9, 10), date(2022, 9, 11)


def _scored():
    rows = [("A", d, 0.9) for d in (D1, D2, D3)] + [("B", d, 0.5) for d in (D1, D2, D3)] + \
           [("C", d, 0.4) for d in (D1, D2, D3)] + [("D", D2, 0.1)]
    return pd.DataFrame(rows, columns=["acct", "day", "score"])


def test_budget_matches_rules_per_day():
    per_day = {D1: 2, D2: 1, D3: 0}
    out = compare.budget_alerts(_scored(), per_day, w=3)
    assert out.groupby("day").size().to_dict() == {D1: 2, D2: 1}


def test_budget_respects_suppression():
    out = compare.budget_alerts(_scored(), {D1: 1, D2: 1, D3: 1}, w=3)
    assert list(out["acct"]) == ["A", "B", "C"]  # A suppressed on D2/D3, B on D3
    out1 = compare.budget_alerts(_scored(), {D1: 1, D2: 1}, w=1)
    assert list(out1["acct"]) == ["A", "A"]


def test_budget_skips_day_without_candidates():
    out = compare.budget_alerts(_scored(), {D1: 1, date(2022, 9, 15): 3, D2: 1}, w=3)
    assert list(out["acct"]) == ["A", "B"]


def test_per_day_counts_reports_shortfall():
    sc = _scored()
    rules_alerts = pd.DataFrame({"acct": ["X"] * 5, "day": [D2] * 5})
    ma = compare.budget_alerts(sc, {D2: 5}, w=3)
    c = compare.per_day_counts(rules_alerts, ma, sc)[str(D2)]
    assert c == {"rules": 5, "model_a": 4, "model_a_candidates": 4}


def test_posthoc_active_only_filters_inactive_days():
    from aml import posthoc
    hits = pd.DataFrame({"acct": ["A", "A", "B"], "day": [D1, D2, D1], "rule_id": "R3", "score": 5.0})
    keys = pd.DataFrame({"acct": ["A", "B", "B"], "day": [D1, D1, D2]})
    out = posthoc.active_only(hits, keys)
    assert sorted(zip(out.acct, out.day)) == [("A", D1), ("B", D1)]
