from aml import labels


def test_parse_patterns_fixture(fixture_dir):
    df = labels.parse_patterns(fixture_dir / "HI-Small_Patterns.txt")
    assert sorted(df.typology.unique()) == ["CYCLE", "FAN-IN", "STACK", "STRUCTURING"]
    assert len(df) == 6 + 3 + 4 + 2
    assert df.attempt_id.nunique() == 4


def test_patterns_all_matched(fixture_con, fixture_dir):
    assert labels.load_patterns(fixture_con, fixture_dir / "HI-Small_Patterns.txt") == 0
    dup = fixture_con.sql("select count(*) - count(distinct tx_id) from pattern_tx").fetchone()[0]
    assert dup == 0
    assert fixture_con.sql("select count(*) from pattern_tx").fetchone()[0] == 15


def test_identical_duplicates_get_distinct_tx_ids(fixture_con):
    ids = fixture_con.sql("""
        select p.tx_id from pattern_tx p join tx t using (tx_id) where t.src = '6:P1'""").fetchall()
    assert len(ids) == 2 and ids[0] != ids[1]


def test_involvement_both_ends(fixture_con):
    got = {r[0] for r in fixture_con.sql(
        "select acct from acct_launder_day where day = date '2022-09-08'").fetchall()}
    assert {"2:C1", "2:C2", "2:C3"} <= got


def test_attempt_split_first_day(fixture_con):
    typ = dict(fixture_con.sql("select attempt_id, any_value(typology) from pattern_tx group by 1").fetchall())
    split = labels.attempt_split(fixture_con)
    by_typ = {typ[a]: s for a, s in split.items()}
    assert by_typ == {"FAN-IN": "val", "CYCLE": "val", "STRUCTURING": "test", "STACK": "test"}


def test_attempt_split_filtered(fixture_con):
    assert set(labels.attempt_split(fixture_con, "test").values()) == {"test"}
    assert len(labels.attempt_split(fixture_con, "val")) == 2


def test_pattern_acct_days_both_ends(fixture_con):
    df = labels.pattern_acct_days(fixture_con)
    fan = df[df.typology == "FAN-IN"]
    assert set(fan.acct) == {"1:F1"} | {f"4:FI{h}" for h in range(1, 7)}


def test_active_account_days_counts_both_ends(fixture_con):
    n = labels.active_account_days(fixture_con, "val")
    direct = fixture_con.sql("""
        select count(*) from (select src a, day from tx union select dst, day from tx) u
        where day between date '2022-09-07' and date '2022-09-08'""").fetchone()[0]
    assert n == direct > 0
