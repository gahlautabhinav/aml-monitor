"""DuckDB connection and raw load.

Labels go to `tx_label`, kept apart from `tx` so rule and feature SQL cannot read them.
Account key: int(bank) || ':' || account. AMLworld pads bank ids inconsistently in the
transactions file ('0015' and '015' are bank 15); the accounts file stores them unpadded.
"""
from pathlib import Path

import duckdb

from aml import config, prereg

TX_COLUMNS = {
    "ts": "VARCHAR", "from_bank": "VARCHAR", "from_acct": "VARCHAR", "to_bank": "VARCHAR",
    "to_acct": "VARCHAR", "amt_recv": "DOUBLE", "cur_recv": "VARCHAR", "amt_paid": "DOUBLE",
    "cur_paid": "VARCHAR", "fmt": "VARCHAR", "is_laundering": "INTEGER",
}


def connect(path: Path = config.DB_PATH, read_only: bool = False, tmp_dir: Path = config.TMP_DIR):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(tmp_dir).mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(path), read_only=read_only)
    con.execute(f"SET memory_limit='{config.MEMORY_LIMIT}'")
    con.execute(f"SET threads={config.THREADS}")
    con.execute(f"SET temp_directory='{Path(tmp_dir).as_posix()}'")
    return con


def load_raw(con, raw_dir: Path) -> None:
    raw_dir = Path(raw_dir)
    trans = (raw_dir / "HI-Small_Trans.csv").as_posix()
    accts = (raw_dir / "HI-Small_accounts.csv").as_posix()
    # Staging table keeps CSV insertion order, so rowid == 0-based CSV row order.
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE raw_tx AS
        SELECT * FROM read_csv('{trans}', header=true, columns={TX_COLUMNS})""")
    con.execute("""
        CREATE OR REPLACE TABLE tx AS
        SELECT rowid AS tx_id,
               strptime(ts, '%Y/%m/%d %H:%M') AS ts,
               CAST(strptime(ts, '%Y/%m/%d %H:%M') AS DATE) AS day,
               from_bank, from_acct,
               CAST(CAST(from_bank AS BIGINT) AS VARCHAR) || ':' || from_acct AS src,
               to_bank, to_acct,
               CAST(CAST(to_bank AS BIGINT) AS VARCHAR) || ':' || to_acct AS dst,
               amt_recv, cur_recv, amt_paid, cur_paid, fmt
        FROM raw_tx ORDER BY rowid""")
    con.execute("""
        CREATE OR REPLACE TABLE tx_label AS
        SELECT rowid AS tx_id, is_laundering = 1 AS is_laundering FROM raw_tx ORDER BY rowid""")
    con.execute("DROP TABLE raw_tx")
    con.execute(f"""
        CREATE OR REPLACE TABLE accounts AS
        SELECT CAST(CAST("Bank ID" AS BIGINT) AS VARCHAR) || ':' || "Account Number" AS acct,
               "Bank Name" AS bank_name,
               regexp_extract("Bank Name", '^(.*) Bank #[0-9]+$', 1) AS _c,
               "Entity ID" AS entity_id
        FROM read_csv('{accts}', header=true, all_varchar=true)""")
    con.execute("""
        CREATE OR REPLACE TABLE accounts AS
        SELECT acct, bank_name, NULLIF(_c, '') AS country, entity_id FROM accounts""")
    parts = [f"SELECT CAST(range AS DATE) AS day, '{s}' AS split "
             f"FROM range(DATE '{lo}', DATE '{hi}' + INTERVAL 1 DAY, INTERVAL 1 DAY)"
             for s, (lo, hi) in prereg.SPLITS.items()]
    con.execute("CREATE OR REPLACE TABLE days AS " + " UNION ALL ".join(parts))
