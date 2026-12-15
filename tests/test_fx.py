import pytest

from aml import db, fx


def _rate(con, cur):
    return con.execute("select usd_per_unit from fx where cur = ?", [cur]).fetchone()[0]


def test_usd_is_one(fixture_con):
    fx.build_fx(fixture_con)
    assert _rate(fixture_con, "US Dollar") == 1.0


def test_fixture_rupee_rate(fixture_con):
    fx.build_fx(fixture_con)
    # a val-day Rupee pair at 5000/83000 exists in the fixture; train-only FX ignores it
    assert _rate(fixture_con, "Rupee") == pytest.approx(1000.0 / 83000.0, abs=1e-9)
    assert _rate(fixture_con, "Euro") == pytest.approx(1.1, abs=1e-9)


def test_tx_usd_amounts(fixture_con):
    fx.build_fx(fixture_con)
    usd = fixture_con.sql("select usd_paid, usd_recv from tx_usd where cur_paid = 'Rupee' and day = date '2022-09-02'").fetchone()
    assert usd == pytest.approx((1000.0, 1000.0))


def test_missing_currency_raises(fixture_dir, tmp_path):
    con = db.connect(tmp_path / "z.duckdb", tmp_dir=tmp_path / "spill")
    db.load_raw(con, fixture_dir)
    con.execute("""insert into tx select tx_id + 100000, ts, day, from_bank, from_acct, src, to_bank, to_acct, dst,
                   amt_recv, 'Zorkmid', amt_paid, 'Zorkmid', fmt from tx limit 1""")
    with pytest.raises(ValueError, match="Zorkmid"):
        fx.build_fx(con)
