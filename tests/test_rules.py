from datetime import date

import pandas as pd
import pytest

from aml import fx, prereg, rules


@pytest.fixture(scope="module")
def hits(fixture_con):
    fx.build_fx(fixture_con)
    rules.run_rules(fixture_con)
    return fixture_con.sql("select * from rule_hits").df()


def _hit(hits, rule, acct, day):
    h = hits[(hits.rule_id == rule) & (hits.acct == acct) & (hits.day == pd.Timestamp(day))]
    return h.iloc[0] if len(h) else None


def test_r3_fan_in_fixture(hits):
    assert _hit(hits, "R3", "1:F1", "2022-09-07").score == 6


def test_r6_cycle_members(hits):
    for a in ("2:C1", "2:C2", "2:C3"):
        h = _hit(hits, "R6", a, "2022-09-08")
        assert h is not None and h.score == 4800.0


def test_r1_structuring(hits):
    assert _hit(hits, "R1", "3:S1", "2022-09-09").score == 4


def test_r2_pass_through(hits):
    # C1 -> C2 $5,000 at 01:00, C2 -> C3 $4,900 at 02:00: ratio 0.98, gap 1 h
    assert _hit(hits, "R2", "2:C2", "2022-09-08").score >= 1


def test_r4_fan_out(hits):
    assert _hit(hits, "R4", "3:S1", "2022-09-09").score == 4


def test_window_rules_score_every_day_in_window(hits):
    # literal PREREGISTRATION 4: the Sep 7 fan-in is still inside the window ending Sep 9
    for d in ("2022-09-08", "2022-09-09"):
        assert _hit(hits, "R3", "1:F1", d).score == 6
    assert _hit(hits, "R3", "1:F1", "2022-09-10") is None
    assert _hit(hits, "R6", "2:C1", "2022-09-10").score == 4800.0


def test_r5_bitcoin_and_cross_currency(hits):
    assert _hit(hits, "R5", "8:K1", "2022-09-10").score == pytest.approx(20000.0)
    assert _hit(hits, "R5", "20:B5", "2022-09-03").score == pytest.approx(20000.0)
    assert _hit(hits, "R5", "20:B1", "2022-09-02") is None  # $1,000 cross-currency, below the floor


def test_r7_bipartite_and_hub_cap(hits):
    for s in ("7:BP1", "7:BP2", "7:BP3"):
        assert _hit(hits, "R7", s, "2022-09-09").score == 2
    assert _hit(hits, "R7", "9:H0", "2022-09-09") is None


def test_self_transfer_ignored(hits, fixture_con):
    self_ids = {r[0] for r in fixture_con.sql("select tx_id from tx where src = dst").fetchall()}
    assert self_ids
    assert not any(set(ev) & self_ids for ev in hits.evidence)


def test_evidence_inside_window_and_touches_account(hits, fixture_con):
    tx = fixture_con.sql("select tx_id, src, dst, day from tx").df().set_index("tx_id")
    for h in hits.itertuples():
        ev = tx.loc[list(h.evidence)]
        assert len(ev)
        lo = h.day - pd.Timedelta(days=prereg.W_DAYS - 1)
        assert ev.day.between(lo, h.day).all(), h
        if h.rule_id != "R2":  # R2 inbound leg may sit up to 24 h before, still inside the window
            assert ((ev.src == h.acct) | (ev.dst == h.acct)).any(), h


def test_scores_at_or_above_floor(hits):
    for rid, g in hits.groupby("rule_id"):
        assert (g.score >= min(prereg.RULE_GRIDS[rid])).all()


def test_suppress_w3():
    df = pd.DataFrame({"acct": ["a"] * 4 + ["b"], "day": [date(2022, 9, d) for d in (1, 2, 3, 4, 2)]})
    kept = rules.suppress(df, 3)
    assert sorted(zip(kept.acct, kept.day)) == [("a", date(2022, 9, 1)), ("a", date(2022, 9, 4)),
                                                ("b", date(2022, 9, 2))]


def test_select_dedupes():
    hits = pd.DataFrame({"acct": ["x", "x", "y"], "day": [date(2022, 9, 7)] * 3, "rule_id": ["R4", "R3", "R3"],
                         "score": [9.0, 9.0, 1.0], "evidence": [[2, 3], [1, 2], [5]]})
    out = rules.select_alerts(hits, {"R3": 5, "R4": 5}, w=3)
    assert len(out) == 1
    row = out.iloc[0]
    assert row.acct == "x" and list(row.rules) == ["R3", "R4"] and list(row.evidence) == [1, 2, 3]


def test_select_rule_off_and_threshold():
    hits = pd.DataFrame({"acct": ["x", "y"], "day": [date(2022, 9, 7)] * 2, "rule_id": ["R3", "R4"],
                         "score": [4.0, 9.0], "evidence": [[1], [2]]})
    out = rules.select_alerts(hits, {"R3": 5, "R4": None}, w=3)
    assert out.empty
    out = rules.select_alerts(hits, {"R3": 4, "R4": None}, w=3)
    assert list(out.acct) == ["x"]


def test_window_parameter_for_sensitivity(fixture_con):
    from aml import rules
    rules.run_rules(fixture_con, ("R3", "R6"), w=7, table="rule_hits_w7")
    h = fixture_con.sql("SELECT rule_id, acct, day, score FROM rule_hits_w7").df()
    r3 = h[(h.rule_id == "R3") & (h.acct == "1:F1")]
    assert len(r3) == 7 and set(r3.score) == {6.0}  # Sep 7 fan-in visible on Sep 7..13
    assert (h.rule_id == "R6").any()
    fixture_con.execute("DROP TABLE rule_hits_w7")
