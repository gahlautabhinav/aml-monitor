from datetime import date, timedelta

import pandas as pd
import pytest

from aml import labels, metrics


def _df(pairs):
    return pd.DataFrame(pairs, columns=["acct", "day"])


SEP = [date(2022, 9, d) for d in range(7, 11)]


def test_tp_window():
    alerts = _df([("a", date(2022, 9, 9)), ("a", date(2022, 9, 10))])
    launder = _df([("a", date(2022, 9, 7))])
    m = metrics.account_metrics(alerts, launder, SEP, active_account_days=1000, w=3)
    assert m["tp"] == 1 and m["alerts"] == 2 and m["precision"] == 0.5
    assert m["recall"] == 1.0 and m["n_involved"] == 1 and m["alerts_per_1k"] == 2.0


def test_tp_needs_laundering_inside_split():
    alerts = _df([("a", date(2022, 9, 9))])
    launder = _df([("a", date(2022, 9, 8))])  # previous split
    m = metrics.account_metrics(alerts, launder, [date(2022, 9, 9), date(2022, 9, 10)], 1000, w=3)
    assert m["tp"] == 0 and m["recall"] is None


def test_alerts_outside_days_ignored():
    alerts = _df([("a", date(2022, 9, 20))])
    m = metrics.account_metrics(alerts, _df([("a", date(2022, 9, 8))]), SEP, 1000, w=3)
    assert m["alerts"] == 0 and m["recall"] == 0.0


def test_empty_alerts_none():
    m = metrics.account_metrics(_df([]), _df([("a", date(2022, 9, 8))]), SEP, 1000, w=3)
    assert m["precision"] is None and m["recall"] == 0.0 and m["alerts_per_1k"] == 0.0


def test_no_positives_none():
    m = metrics.account_metrics(_df([("a", date(2022, 9, 8))]), _df([]), SEP, 1000, w=3)
    assert m["recall"] is None and m["precision"] == 0.0


def test_zero_active_none():
    m = metrics.account_metrics(_df([]), _df([]), SEP, 0, w=3)
    assert m["alerts_per_1k"] is None and m["precision"] is None and m["recall"] is None


def test_typology_recall_fixture(fixture_con):
    pad = labels.pattern_acct_days(fixture_con)
    split_of = labels.attempt_split(fixture_con)
    for split, days, expect in (("val", SEP[:2], {"FAN-IN", "CYCLE"}),
                                ("test", [date(2022, 9, 9) + timedelta(days=i) for i in range(10)],
                                 {"STRUCTURING", "STACK"})):
        perfect = pad[["acct", "day"]].drop_duplicates()
        perfect["day"] = pd.to_datetime(perfect["day"]).dt.date
        tr = metrics.typology_recall(perfect, pad, split_of, split, days, w=3)
        by = tr.set_index("typology")
        assert set(by.index) == expect | {"ALL"}
        assert (by.recall == 1.0).all()
        none = metrics.typology_recall(_df([]), pad, split_of, split, days, w=3).set_index("typology")
        assert (none.caught == 0).all()


def test_txn_f1():
    m = metrics.txn_metrics({1, 2}, pd.Series({1: 1, 2: 0, 3: 1}))
    assert m == pytest.approx({"precision": 0.5, "recall": 0.5, "f1": 0.5})


def test_txn_empty_flagged():
    m = metrics.txn_metrics(set(), pd.Series({1: 1}))
    assert m["precision"] is None and m["recall"] == 0.0 and m["f1"] is None
