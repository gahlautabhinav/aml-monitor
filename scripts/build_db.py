"""Build data/aml.duckdb from the raw HI-Small files (run scripts/fetch_data.py first).

Loads tx / accounts / days, the pattern labels and acct_launder_day. Prints the load counts.
Run: .venv/Scripts/python scripts/build_db.py
"""
from aml import config, db, labels


def main() -> dict:
    con = db.connect()
    db.load_raw(con, config.RAW_DIR)
    unmatched = labels.load_patterns(con, config.RAW_DIR / "HI-Small_Patterns.txt")
    labels.build_involvement(con)
    out = {"tx": con.sql("SELECT count(*) FROM tx").fetchone()[0],
           "laundering_tx": con.sql("SELECT count(*) FROM tx_label WHERE is_laundering = 1").fetchone()[0],
           "pattern_rows_unmatched": unmatched}
    con.close()
    return out


if __name__ == "__main__":
    print(main())
