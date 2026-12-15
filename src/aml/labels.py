"""Ground-truth tables. Evaluation code only: rule and feature SQL must never reference these
(tx_label, pattern_tx, acct_launder_day). To be enforced by tests/test_leakage_static.py (P1).
"""
import re
from pathlib import Path

import pandas as pd

KEY = ["ts", "from_bank", "from_acct", "to_bank", "to_acct", "amt_recv", "cur_recv", "amt_paid", "cur_paid", "fmt"]
_BEGIN = re.compile(r"^BEGIN LAUNDERING ATTEMPT - ([A-Z-]+)")


def parse_patterns(path: Path) -> pd.DataFrame:
    rows, attempt, typology = [], -1, None
    for line_no, line in enumerate(Path(path).read_text().splitlines()):
        m = _BEGIN.match(line)
        if m:
            attempt, typology = attempt + 1, m.group(1)
        elif line.startswith("END LAUNDERING ATTEMPT"):
            typology = None
        elif line.strip() and typology:
            f = line.split(",")
            rows.append([attempt, typology, line_no, f[0], f[1], f[2], f[3], f[4],
                         float(f[5]), f[6], float(f[7]), f[8], f[9]])
    return pd.DataFrame(rows, columns=["attempt_id", "typology", "line_no", *KEY])


def load_patterns(con, path: Path) -> int:
    """Create pattern_tx(attempt_id, typology, tx_id). Returns the count of unmatched pattern rows.

    Identical duplicate transactions are matched by ordinal within their duplicate group.
    """
    pat = parse_patterns(path)  # noqa: F841 (registered by DuckDB replacement scan)
    con.execute("CREATE OR REPLACE TEMP TABLE pat AS SELECT * FROM pat")
    keys = ", ".join(KEY)
    on = " AND ".join(f"p.{k} = t.{k}" for k in KEY)
    con.execute(f"""
        CREATE OR REPLACE TABLE pattern_tx AS
        WITH p AS (
            SELECT attempt_id, typology, strptime(ts, '%Y/%m/%d %H:%M') AS ts,
                   {", ".join(k for k in KEY if k != "ts")},
                   row_number() OVER (PARTITION BY {keys} ORDER BY attempt_id, line_no) AS rn
            FROM pat),
        t AS (
            SELECT tx_id, {keys},
                   row_number() OVER (PARTITION BY {keys} ORDER BY tx_id) AS rn
            FROM tx WHERE ({keys}) IN (SELECT ({", ".join("p." + k for k in KEY)}) FROM p))
        SELECT p.attempt_id, p.typology, t.tx_id
        FROM p LEFT JOIN t ON {on} AND p.rn = t.rn""")
    unmatched = con.sql("SELECT count(*) FROM pattern_tx WHERE tx_id IS NULL").fetchone()[0]
    con.execute("DELETE FROM pattern_tx WHERE tx_id IS NULL")
    con.execute("DROP TABLE pat")
    return unmatched


def build_involvement(con) -> None:
    con.execute("""
        CREATE OR REPLACE TABLE acct_launder_day AS
        SELECT DISTINCT acct, day FROM (
            SELECT t.src AS acct, t.day FROM tx t JOIN tx_label l USING (tx_id) WHERE l.is_laundering
            UNION ALL
            SELECT t.dst, t.day FROM tx t JOIN tx_label l USING (tx_id) WHERE l.is_laundering)""")


def pattern_acct_days(con, split: str | None = None) -> pd.DataFrame:
    """Both ends of every pattern transaction; with `split`, only pattern rows dated in that split."""
    where = "WHERE t.day IN (SELECT day FROM days WHERE split = $split)" if split else ""
    params = {"split": split} if split else {}
    return con.execute(f"""
        SELECT DISTINCT attempt_id, typology, acct, day FROM (
            SELECT p.attempt_id, p.typology, t.src AS acct, t.day FROM pattern_tx p JOIN tx t USING (tx_id) {where}
            UNION ALL
            SELECT p.attempt_id, p.typology, t.dst, t.day FROM pattern_tx p JOIN tx t USING (tx_id) {where})
        ORDER BY attempt_id, acct, day""", params).df()


def attempt_split(con, split: str | None = None) -> dict[int, str]:
    """attempt_id -> split of its first transaction's day; with `split`, only that split's attempts."""
    where = "WHERE d.split = $split" if split else ""
    rows = con.execute(f"""
        SELECT a.attempt_id, d.split FROM (
            SELECT p.attempt_id, min(t.day) AS first_day FROM pattern_tx p JOIN tx t USING (tx_id) GROUP BY 1) a
        JOIN days d ON d.day = a.first_day {where}""", {"split": split} if split else {}).fetchall()
    return dict(rows)


def active_account_days(con, split: str) -> int:
    return con.execute("""
        SELECT count(*) FROM (
            SELECT src AS acct, day FROM tx UNION SELECT dst, day FROM tx) u
        JOIN days d USING (day) WHERE d.split = ?""", [split]).fetchone()[0]
