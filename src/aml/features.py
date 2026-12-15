"""Leak-free features (PREREGISTRATION_v1.1.md sections 1-2).

feat_acct_day: one row per active account-day; every feature in windows w in FEATURE_WINDOWS ending d,
plus R6/R2 scores on d from rule_hits (rules read no labels). feat_txn (a view): the transaction's own
fields plus src_/dst_ account-day features as of d-1, strictly before the transaction's day.
Feature SQL never references a label table (tests/test_leakage_static.py).
"""
from pathlib import Path

from aml import prereg

SQL_DIR = Path(__file__).resolve().parents[2] / "sql" / "features"
KEYS = ("acct", "day")
FMTS = ("ACH", "Bitcoin", "Cash", "Cheque", "Credit Card", "Reinvestment", "Wire")
CURS = ("Australian Dollar", "Bitcoin", "Brazil Real", "Canadian Dollar", "Euro", "Mexican Peso", "Ruble",
        "Rupee", "Saudi Riyal", "Shekel", "Swiss Franc", "UK Pound", "US Dollar", "Yen", "Yuan")
CATEGORICAL = ("fmt_code", "cur_code")

BASE_DOC = {
    "out_cnt": "outgoing transactions", "in_cnt": "incoming transactions",
    "out_usd_sum": "USD paid out (usd_paid)", "in_usd_sum": "USD received (usd_recv)",
    "out_usd_max": "largest outgoing USD amount", "in_usd_max": "largest incoming USD amount",
    "n_receivers": "distinct counterparties paid", "n_senders": "distinct counterparties received from",
    "cash_share": "share of the account's transactions (in + out) in Cash",
    "bitcoin_share": "share of the account's transactions (in + out) in Bitcoin",
    "xccy_share": "share of the account's transactions (in + out) with paid currency != received currency",
    "min_turnaround_min": "min minutes from an incoming to a later or same-minute outgoing tx (NULL if none)",
    "recv_mean_senders": "mean distinct-sender count of the account's receivers (2-hop fan-in)",
}
ACCT_DOC = {f"{k}_w{w}": f"{v}; window: {w} day(s) ending d" for w in prereg.FEATURE_WINDOWS
            for k, v in BASE_DOC.items()}
ACCT_DOC["r6_cycle_min_usd_w3"] = "R6 cycle score (min hop USD, 0 if none); window: 3 days ending d"
ACCT_DOC["r2_pairs_d"] = "R2 pass-through pair count (0 if none); window: day d only"
TXN_DOC = {
    "log_usd": "log1p(usd_paid) of the transaction; window: the transaction itself",
    "fmt_code": "payment format (categorical); window: the transaction itself",
    "cur_code": "paid currency (categorical); window: the transaction itself",
    "xccy": "1 if paid currency != received currency; window: the transaction itself",
    "hour": "hour of day of the timestamp; window: the transaction itself",
    **{f"{p}_{k}": f"{who} {v}; as of d-1, window ends d-1" for p, who in (("src", "sender"), ("dst", "receiver"))
       for k, v in ACCT_DOC.items()},
}
FEATURE_DOC = {**ACCT_DOC, **TXN_DOC}
ACCT_FEATURES = list(ACCT_DOC)
TXN_FEATURES = list(TXN_DOC)


def build_features(con) -> None:
    """Needs tx_usd and rule_hits. Creates table feat_acct_day and view feat_txn."""
    tmpl = (SQL_DIR / "account_day.sql").read_text()
    for w in prereg.FEATURE_WINDOWS:
        con.execute(f"CREATE OR REPLACE TEMP TABLE fw{w} AS " + tmpl.replace("{w1}", str(w - 1)).replace("{w}", str(w)))
    w0 = prereg.FEATURE_WINDOWS[0]
    cols = [f"CAST(f{w}.{k} AS FLOAT) AS {k}_w{w}" for w in prereg.FEATURE_WINDOWS for k in BASE_DOC]
    joins = " ".join(f"JOIN fw{w} f{w} USING (acct, day)" for w in prereg.FEATURE_WINDOWS[1:])
    con.execute(f"""
        CREATE OR REPLACE TABLE feat_acct_day AS
        SELECT f{w0}.acct, f{w0}.day, {", ".join(cols)},
               CAST(coalesce(r6.score, 0) AS FLOAT) AS r6_cycle_min_usd_w3,
               CAST(coalesce(r2.score, 0) AS FLOAT) AS r2_pairs_d
        FROM fw{w0} f{w0} {joins}
        LEFT JOIN (SELECT acct, day, score FROM rule_hits WHERE rule_id = 'R6') r6 USING (acct, day)
        LEFT JOIN (SELECT acct, day, score FROM rule_hits WHERE rule_id = 'R2') r2 USING (acct, day)
        ORDER BY day, acct""")
    for w in prereg.FEATURE_WINDOWS:
        con.execute(f"DROP TABLE fw{w}")
    side = ", ".join(f"{a}.{k} AS {a}_{k}" for a in ("src", "dst") for k in ACCT_FEATURES)
    con.execute(f"""
        CREATE OR REPLACE VIEW feat_txn AS
        SELECT t.tx_id, t.day,
               CAST(ln(1 + t.usd_paid) AS FLOAT) AS log_usd,
               list_position({list(FMTS)}, t.fmt) - 1 AS fmt_code,
               list_position({list(CURS)}, t.cur_paid) - 1 AS cur_code,
               CAST(t.cur_paid <> t.cur_recv AS INTEGER) AS xccy,
               hour(t.ts) AS hour, {side}
        FROM tx_usd t
        LEFT JOIN feat_acct_day src ON src.acct = t.src AND src.day = t.day - 1
        LEFT JOIN feat_acct_day dst ON dst.acct = t.dst AND dst.day = t.day - 1""")
