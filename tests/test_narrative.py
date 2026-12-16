import re

import pandas as pd

from aml import narrative

EVIDENCE = pd.DataFrame({"tx_id": [3, 1, 2, 4], "ts": ["2022-09-07 10:00", "2022-09-07 09:00", "2022-09-08 11:30",
                                                     "2022-09-08 12:00"],
                         "src": ["1:A", "5:X", "1:A", "6:Y"], "dst": ["6:Y", "1:A", "7:Z", "5:X"],
                         "usd_paid": [9500.0, 13000.0, 9400.25, 8000.0],
                         "cur_paid": ["US Dollar", "Euro", "US Dollar", "US Dollar"],
                         "usd_recv": [9500.0, 12000.5, 9400.25, 8000.0],
                         "cur_recv": ["US Dollar", "Yen", "US Dollar", "US Dollar"],
                         "fmt": ["Cash", "Wire", "Cash", "ACH"]})
ALERTS = pd.DataFrame({"day": ["2022-09-07", "2022-09-08"], "rules": [["R1"], ["R1", "R6"]]})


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


def test_facts_count_only_own_rows_and_own_side():
    f = narrative.facts("1:A", ALERTS, EVIDENCE)
    assert f["n_tx"] == "3" and f["n_other_hops"] == "1"            # 6:Y -> 5:X is another hop, not summed
    assert f["usd_out"] == "18,900.25" and f["usd_in"] == "12,000.50"  # inbound at the received side
    assert f["currencies"] == ["US Dollar", "Yen"]                  # Euro was the sender's side
    assert f["n_counterparties"] == "3" and f["inbound"] == "1" and f["outbound"] == "2"
    assert "between other accounts" in narrative.render(f)
