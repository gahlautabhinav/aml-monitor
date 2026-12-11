"""Per-split counts looked at BEFORE fixing the pre-registered targets (spec 7.1).

Counts only: no feature-label relation, no modelling. Output: results/prereg_counts.json.
"""
import json
from collections import Counter

from aml import config, db, labels


def main() -> dict:
    con = db.connect(read_only=True)
    split_of = labels.attempt_split(con)
    typ = dict(con.sql("SELECT attempt_id, any_value(typology) FROM pattern_tx GROUP BY 1").fetchall())
    out = {}
    for split in ("train", "val", "test"):
        n_tx, n_l = con.execute("""
            SELECT count(*), count(*) FILTER (WHERE l.is_laundering)
            FROM tx JOIN tx_label l USING (tx_id) JOIN days d USING (day) WHERE d.split = ?""", [split]).fetchone()
        n_inv = con.execute("""
            SELECT count(DISTINCT acct) FROM acct_launder_day JOIN days d USING (day) WHERE d.split = ?""",
            [split]).fetchone()[0]
        out[split] = {
            "n_tx": n_tx,
            "n_laundering_tx": n_l,
            "n_involved_accts": n_inv,
            "active_account_days": labels.active_account_days(con, split),
            "attempts_by_typology": dict(sorted(Counter(typ[a] for a, s in split_of.items() if s == split).items())),
        }
    tail = con.sql("""
        SELECT count(*), count(*) FILTER (WHERE l.is_laundering) FROM tx JOIN tx_label l USING (tx_id)
        WHERE day >= DATE '2022-09-11'""").fetchone()
    out["test_tail_sep11_18"] = {"n_tx": tail[0], "n_laundering_tx": tail[1]}
    out["countries"] = [r[0] for r in con.sql(
        "SELECT DISTINCT country FROM accounts WHERE country IS NOT NULL ORDER BY 1").fetchall()]
    config.RESULTS_DIR.mkdir(exist_ok=True)
    (config.RESULTS_DIR / "prereg_counts.json").write_text(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
