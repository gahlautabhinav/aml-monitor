"""Rule library runner, alert selection and suppression.

Each rule in sql/rules/ returns (acct, day, rule_id, score, evidence) at its loosest pre-registered
threshold, for every day in `days` (window rules score the W days ending d; R2 and R5 are per-day by
definition). Tuning later filters `score >= threshold`. Parameters come from prereg as DuckDB $named
params. Rules read tx_usd, accounts and days only. Rules have no fitted parameters, so they run on every
day; evaluation code decides which split's hits it reads.
"""
import re
from pathlib import Path

import numpy as np
import pandas as pd

from aml import prereg

SQL_DIR = Path(__file__).resolve().parents[2] / "sql" / "rules"
RULE_IDS = ("R1", "R2", "R3", "R4", "R5", "R6", "R7")
FILES = {"R1": "r1_structuring.sql", "R2": "r2_rapid_movement.sql", "R3": "r3_fan_in.sql",
         "R4": "r4_fan_out.sql", "R5": "r5_high_risk.sql", "R6": "r6_cycle.sql", "R7": "r7_bipartite.sql"}
_PARAM = re.compile(r"\$([a-z_]+)")
_COMMENT = re.compile(r"--[^\n]*")


def _params(rule_id: str, w: int = prereg.W_DAYS) -> dict:
    return {
        "w": w,
        "floor": float(min(prereg.RULE_GRIDS[rule_id])),
        "lo": prereg.STRUCT_USD * (1 - prereg.STRUCT_BAND),
        "hi": prereg.STRUCT_USD,
        "hours": prereg.RAPID_HOURS,
        "ratio": prereg.RAPID_MIN_RATIO,
        "min_usd": prereg.RAPID_MIN_USD,
        "high_risk": list(prereg.HIGH_RISK_COUNTRIES),
        "hub_cap": prereg.BIPARTITE_HUB_CAP,
    }


def _run(con, sql: str, values: dict, table: str = "rule_hits") -> None:
    sql = _COMMENT.sub("", sql)
    used = dict.fromkeys(_PARAM.findall(sql))
    con.execute(f"INSERT INTO {table} " + sql, {k: values[k] for k in used})


def _run_r6(con, sql: str, values: dict, table: str = "rule_hits") -> None:
    assert prereg.CYCLE_MAX_LEN == 4, "r6_cycle.sql enumerates lengths 2..4 explicitly"
    days = [r[0] for r in con.sql("SELECT day FROM days ORDER BY 1").fetchall()]
    for d in days:
        con.execute("""
            CREATE OR REPLACE TEMP TABLE w6 AS
            SELECT tx_id, src, dst, ts, day, usd_paid FROM tx_usd
            WHERE src <> dst AND day BETWEEN CAST(? AS DATE) - CAST(? AS INTEGER) AND CAST(? AS DATE)""",
                    [d, values["w"] - 1, d])
        while True:  # prune edges that cannot lie on a cycle inside this window
            before = con.sql("SELECT count(*) FROM w6").fetchone()[0]
            con.execute("""
                DELETE FROM w6 WHERE src NOT IN (SELECT dst FROM w6) OR dst NOT IN (SELECT src FROM w6)""")
            if con.sql("SELECT count(*) FROM w6").fetchone()[0] == before:
                break
        _run(con, sql, {**values, "d": d}, table)
    con.execute("DROP TABLE IF EXISTS w6")


def run_rules(con, rule_ids=RULE_IDS, w: int = prereg.W_DAYS, table: str = "rule_hits") -> None:
    """w != W_DAYS only for the v1.1 sensitivity row (R2/R5 are per-day and ignore w)."""
    con.execute(f"""CREATE OR REPLACE TABLE {table}
                   (acct VARCHAR, day DATE, rule_id VARCHAR, score DOUBLE, evidence BIGINT[])""")
    for rid in rule_ids:
        sql = (SQL_DIR / FILES[rid]).read_text()
        (_run_r6 if rid == "R6" else _run)(con, sql, _params(rid, w), table)


def suppress(df: pd.DataFrame, w: int) -> pd.DataFrame:
    """Keep a row only if its account has no KEPT row on days d-w+1 .. d-1 (days walked in order)."""
    if df.empty:
        return df
    df = df.sort_values(["acct", "day"], kind="stable").reset_index(drop=True)
    acct = df["acct"].to_numpy()
    day = pd.to_datetime(df["day"]).to_numpy().astype("datetime64[D]").astype(np.int64)
    keep = np.zeros(len(df), dtype=bool)
    last_acct, last_kept = None, None
    for i in range(len(df)):
        if acct[i] != last_acct:
            last_acct, last_kept = acct[i], None
        if last_kept is None or day[i] - last_kept >= w:
            keep[i] = True
            last_kept = day[i]
    return df[keep].reset_index(drop=True)


def select_alerts(hits: pd.DataFrame, thresholds: dict, w: int, detail: bool = True) -> pd.DataFrame:
    """Threshold each rule (None = off), dedupe to one alert per (acct, day), then suppress.

    detail=True returns acct, day, rules (sorted rule ids), evidence (sorted tx ids);
    detail=False returns acct, day only (fast path for tuning).
    """
    on = {r: t for r, t in thresholds.items() if t is not None}
    cols = ["acct", "day"] + (["rules", "evidence"] if detail else [])
    if not on or hits.empty:
        return pd.DataFrame(columns=cols)
    thr = hits["rule_id"].map(on)
    h = hits[thr.notna() & (hits["score"] >= thr)]
    if h.empty:
        return pd.DataFrame(columns=cols)
    if not detail:
        return suppress(h[["acct", "day"]].drop_duplicates(), w)[cols]
    g = h.groupby(["acct", "day"], sort=False)
    out = g["rule_id"].agg(lambda s: sorted(set(s))).rename("rules").to_frame()
    out["evidence"] = g["evidence"].agg(lambda s: sorted({int(x) for ev in s for x in ev}))
    return suppress(out.reset_index(), w)[cols]
