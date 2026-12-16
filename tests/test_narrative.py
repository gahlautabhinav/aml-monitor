import re

import pandas as pd

from aml import narrative

EVIDENCE = pd.DataFrame({"tx_id": [3, 1, 2], "ts": ["2022-09-07 10:00", "2022-09-07 09:00", "2022-09-08 11:30"],
                         "src": ["1:A", "5:X", "1:A"], "dst": ["6:Y", "1:A", "7:Z"],
                         "usd": [9500.0, 12000.5, 9400.25], "currency": ["US Dollar", "Euro", "US Dollar"],
                         "fmt": ["Cash", "Wire", "Cash"]})
ALERTS = pd.DataFrame({"day": ["2022-09-07", "2022-09-08"], "rules": [["R1"], ["R1", "R2"]]})


def test_narrative_numbers_from_facts():
    f = narrative.facts("1:A", ALERTS, EVIDENCE)
    text = narrative.render(f)
    assert text.startswith("Synthetic data. Draft for analyst review.")
    for tok in re.findall(r"\d[\d,.:-]*\d|\d", text):
        assert tok in str(f), tok


def test_narrative_deterministic():
    a = narrative.render(narrative.facts("1:A", ALERTS, EVIDENCE))
    b = narrative.render(narrative.facts("1:A", ALERTS.iloc[::-1], EVIDENCE.iloc[::-1]))
    assert a == b


def test_facts_values():
    f = narrative.facts("1:A", ALERTS, EVIDENCE)
    assert f["n_tx"] == "3" and f["usd_total"] == "30,900.75" and f["rules"] == ["R1", "R2"]
    assert f["n_counterparties"] == "3" and f["inbound"] == "1" and f["outbound"] == "2"
