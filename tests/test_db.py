import importlib.util
from pathlib import Path

from aml import config

ROOT = Path(__file__).resolve().parents[1]


def _fetch_module():
    spec = importlib.util.spec_from_file_location("fetch_data", ROOT / "scripts" / "fetch_data.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_padded_bank_ids_canonical(fixture_con):
    keys = {r[0] for r in fixture_con.sql("select src from tx where from_acct in ('X1','X2')").fetchall()}
    assert keys == {"10:X1", "10:X2"}


def test_every_tx_account_in_accounts_table(fixture_con):
    missing = fixture_con.sql("""
        select count(*) from (select src a from tx union select dst from tx)
        where a not in (select acct from accounts)""").fetchone()[0]
    assert missing == 0


def test_tx_has_no_label_column(fixture_con):
    cols = [c[0] for c in fixture_con.sql("describe tx").fetchall()]
    assert "is_laundering" not in cols


def test_tx_ids_follow_csv_order(fixture_con, fixture_dir):
    import csv
    with open(fixture_dir / "HI-Small_Trans.csv", newline="") as f:
        csv_rows = list(csv.reader(f))[1:]
    got = fixture_con.sql("select strftime(ts, '%Y/%m/%d %H:%M'), from_acct, to_acct from tx order by tx_id").fetchall()
    assert [tuple(r) for r in got] == [(r[0], r[2], r[4]) for r in csv_rows]
    assert [r[0] for r in csv_rows] != sorted(r[0] for r in csv_rows)  # fixture is not time-sorted


def test_accounts_country_parsed(fixture_con):
    country = fixture_con.sql("select country from accounts where acct = '3:S1'").fetchone()[0]
    assert country == "India"
    unparsed = fixture_con.sql("select country from accounts where acct = '5:R1'").fetchone()[0]
    assert unparsed is None


def test_days_cover_splits(fixture_con):
    rows = dict(fixture_con.sql("select split, count(*) from days group by 1").fetchall())
    assert rows == {"train": 6, "val": 2, "test": 10}


def test_sha256_known(tmp_path):
    p = tmp_path / "abc.txt"
    p.write_bytes(b"abc")
    assert _fetch_module().sha256(p) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_checksum_file_lists_three_files():
    names = [ln.split()[1] for ln in (ROOT / "checksums.sha256").read_text().splitlines() if ln.strip()]
    assert sorted(names) == ["HI-Small_Patterns.txt", "HI-Small_Trans.csv", "HI-Small_accounts.csv"]
    assert config.RAW_DIR.name == "raw"
