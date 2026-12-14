"""Implied FX to USD (sql/fx_rates.sql). Fails loudly on a currency with no rate."""
from pathlib import Path

SQL = Path(__file__).resolve().parents[2] / "sql" / "fx_rates.sql"


def build_fx(con) -> None:
    con.execute(SQL.read_text())
    missing = [r[0] for r in con.sql("SELECT cur FROM fx WHERE usd_per_unit IS NULL ORDER BY 1").fetchall()]
    if missing:
        raise ValueError(f"no implied USD rate for currency: {', '.join(missing)}")
