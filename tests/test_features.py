import shutil

import pandas as pd
import pytest

from aml import db, features, fx, labels, rules


def _build(fixture_dir, path, extra_rows=()):
    con = db.connect(path, tmp_dir=path.parent / "spill")
    db.load_raw(con, fixture_dir)
    next_id = con.sql("SELECT max(tx_id) + 1 FROM tx").fetchone()[0]
    for i, (ts, src, dst, amt) in enumerate(extra_rows):
        con.execute("""INSERT INTO tx VALUES (?, CAST(? AS TIMESTAMP), CAST(CAST(? AS TIMESTAMP) AS DATE),
                       '1', 'X', ?, '1', 'Y', ?, ?, 'US Dollar', ?, 'US Dollar', 'Wire')""",
                    [next_id + i, ts, ts, src, dst, amt, amt])
    fx.build_fx(con)
    rules.run_rules(con)
    features.build_features(con)
    return con


@pytest.fixture(scope="module")
def built(fixture_dir, tmp_path_factory):
    con = _build(fixture_dir, tmp_path_factory.mktemp("f0") / "a.duckdb")
    yield con
    con.close()


def test_feature_doc_complete(built):
    for table in ("feat_acct_day", "feat_txn"):
        cols = [r[0] for r in built.sql(f"DESCRIBE {table}").fetchall()]
        missing = [c for c in cols if c not in ("acct", "day", "tx_id") and c not in features.FEATURE_DOC]
        assert missing == []
    assert all("window" in v for v in features.FEATURE_DOC.values())
    assert set(features.ACCT_FEATURES) <= {r[0] for r in built.sql("DESCRIBE feat_acct_day").fetchall()}


def test_rows_are_active_account_days(built):
    n = built.sql("SELECT count(*) FROM feat_acct_day").fetchone()[0]
    act = built.sql("""SELECT count(*) FROM (SELECT src a, day FROM tx WHERE src <> dst
                       UNION SELECT dst, day FROM tx WHERE src <> dst)""").fetchone()[0]
    assert n == act


def test_known_values(built):
    f = built.sql("SELECT * FROM feat_acct_day WHERE acct = '1:F1'").df().set_index("day")
    d7 = pd.Timestamp("2022-09-07")
    assert f.loc[d7, "n_senders_w1"] == 6 and f.loc[d7, "in_cnt_w7"] == 6
    s1 = built.sql("SELECT * FROM feat_acct_day WHERE acct = '3:S1'").df().iloc[0]
    assert s1["cash_share_w1"] == 1.0 and s1["out_usd_sum_w3"] == pytest.approx(38000.0)
    c2 = built.sql("SELECT min_turnaround_min_w1, r6_cycle_min_usd_w3, r2_pairs_d FROM feat_acct_day "
                   "WHERE acct = '2:C2'").fetchone()
    assert c2[0] == 60 and c2[1] == pytest.approx(4800.0) and c2[2] >= 1


def _snapshot(con, cutoff):
    a = con.execute("SELECT * FROM feat_acct_day WHERE day <= ? ORDER BY acct, day", [cutoff]).df()
    t = con.execute("SELECT * FROM feat_txn WHERE day <= ? ORDER BY tx_id", [cutoff]).df()
    return a, t


def test_future_invariance(built, fixture_dir, tmp_path_factory):
    cutoff = pd.Timestamp("2022-09-08").date()
    extra = [(f"2022-09-{d:02d} 12:00", "1:F1", f"77:Z{d}", 9.9e8) for d in (9, 10, 11, 12)] + \
            [("2022-09-09 01:00", "77:Q", "2:C1", 5e8)]
    con = _build(fixture_dir, tmp_path_factory.mktemp("f1") / "b.duckdb", extra)
    for before, after in zip(_snapshot(built, cutoff), _snapshot(con, cutoff)):
        pd.testing.assert_frame_equal(before, after)
    con.close()


def test_txn_uses_previous_day(built, fixture_dir, tmp_path_factory):
    day = pd.Timestamp("2022-09-08").date()
    con = _build(fixture_dir, tmp_path_factory.mktemp("f2") / "c.duckdb", [("2022-09-08 23:00", "2:C2", "2:C3", 7e7)])
    new_id = con.sql("SELECT max(tx_id) FROM tx").fetchone()[0]
    q = "SELECT * FROM feat_txn WHERE day = ? AND tx_id < ? ORDER BY tx_id"
    a, b = built.execute(q, [day, new_id]).df(), con.execute(q, [day, new_id]).df()
    assert len(a) > 0
    pd.testing.assert_frame_equal(a, b)
    con.close()
