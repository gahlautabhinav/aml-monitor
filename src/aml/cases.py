"""Case store (SQLite): alert -> case, state machine, narratives, append-only audit trail.

Data is synthetic (IBM AMLworld). One case per account; every alert on that account is attached to it.
Build the demo store from validation-split rule alerts: .venv/Scripts/python -m aml.cases
"""
import json
import sqlite3
from datetime import datetime, timezone

from aml import config

STATES = ("open", "in_review", "approved", "rejected")
ALLOWED = {("open", "in_review"), ("in_review", "approved"), ("in_review", "rejected"), ("in_review", "open")}
ORIGINS = ("template", "analyst_edit")   # no LLM path in v1

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS cases (
  case_id INTEGER PRIMARY KEY, acct TEXT UNIQUE NOT NULL,
  state TEXT NOT NULL CHECK (state IN {STATES}), opened_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS case_alerts (
  case_id INTEGER NOT NULL REFERENCES cases, day TEXT NOT NULL, rules TEXT NOT NULL, evidence TEXT NOT NULL,
  UNIQUE (case_id, day));
CREATE TABLE IF NOT EXISTS evidence (
  tx_id INTEGER PRIMARY KEY, ts TEXT, src TEXT, dst TEXT, usd REAL, currency TEXT, fmt TEXT);
CREATE TABLE IF NOT EXISTS narratives (
  narrative_id INTEGER PRIMARY KEY, case_id INTEGER NOT NULL REFERENCES cases, text TEXT NOT NULL,
  origin TEXT NOT NULL CHECK (origin IN {ORIGINS}), created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit_log (
  id INTEGER PRIMARY KEY, ts TEXT NOT NULL, actor TEXT NOT NULL, case_id INTEGER,
  action TEXT NOT NULL, before TEXT, after TEXT);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_log
  BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_log
  BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def init(path=config.CASES_DB) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn


def _audit(conn, actor, case_id, action, before=None, after=None) -> None:
    conn.execute("INSERT INTO audit_log (ts, actor, case_id, action, before, after) VALUES (?, ?, ?, ?, ?, ?)",
                 [_now(), actor, case_id, action, before, after])


def case_id(conn, acct: str) -> int:
    return conn.execute("SELECT case_id FROM cases WHERE acct = ?", [acct]).fetchone()[0]


def create_from_alerts(conn, alerts, actor: str = "system") -> int:
    """One case per account (idempotent); attach each (acct, day) alert once. Returns new cases."""
    new = 0
    with conn:
        for r in alerts.itertuples():
            if conn.execute("INSERT OR IGNORE INTO cases (acct, state, opened_at) VALUES (?, 'open', ?)",
                            [r.acct, _now()]).rowcount:
                new += 1
                _audit(conn, actor, case_id(conn, r.acct), "create", None, "open")
            conn.execute("INSERT OR IGNORE INTO case_alerts (case_id, day, rules, evidence) VALUES (?, ?, ?, ?)",
                         [case_id(conn, r.acct), str(r.day)[:10], json.dumps(list(r.rules)),
                          json.dumps([int(x) for x in r.evidence])])
    return new


def transition(conn, cid: int, to_state: str, actor: str, note: str = "") -> None:
    if not actor.strip():
        raise ValueError("actor is required")
    row = conn.execute("SELECT state FROM cases WHERE case_id = ?", [cid]).fetchone()
    if row is None:
        raise ValueError(f"no case {cid}")
    if (row[0], to_state) not in ALLOWED:
        raise ValueError(f"illegal transition {row[0]} -> {to_state}")
    with conn:
        conn.execute("UPDATE cases SET state = ? WHERE case_id = ?", [to_state, cid])
        _audit(conn, actor.strip(), cid, "transition", row[0], to_state)
        if note.strip():
            _audit(conn, actor.strip(), cid, "note", None, note.strip())


def save_narrative(conn, cid: int, text: str, origin: str, actor: str) -> None:
    with conn:
        conn.execute("INSERT INTO narratives (case_id, text, origin, created_at) VALUES (?, ?, ?, ?)",
                     [cid, text, origin, _now()])
        _audit(conn, actor, cid, "narrative_saved", None, origin)


def latest_narrative(conn, cid: int):
    return conn.execute("SELECT text, origin FROM narratives WHERE case_id = ? ORDER BY narrative_id DESC LIMIT 1",
                        [cid]).fetchone()


def main(split: str = "val") -> dict:
    """Demo store from the tuned rules' alerts on one split (validation by default; never reads test labels)."""
    import pandas as pd

    from aml import db, eval_rules, metrics, prereg, rules

    tuned = json.loads((config.RESULTS_DIR / "rules_val.json").read_text())["thresholds"]
    duck = db.connect(read_only=True)
    days, hits, launder, active = eval_rules.load_split(duck, split)
    alerts = rules.select_alerts(hits, tuned, prereg.W_DAYS)
    # label-based precision per rule (ground truth from synthetic labels, not analyst decisions)
    prec = {}
    for r in rules.RULE_IDS:
        sub = alerts[alerts["rules"].map(lambda rs: r in rs)]
        if len(sub):
            m = metrics.account_metrics(sub, launder, days, active, prereg.W_DAYS)
            prec[r] = {"alerts": m["alerts"], "true_positives": m["tp"], "precision": m["precision"]}
    (config.RESULTS_DIR / f"precision_by_rule_{split}.json").write_text(json.dumps(
        {"note": "synthetic labels (IBM AMLworld); alerts from the tuned rules at B=5; a rule's alerts are those "
                 "it fired on, so multi-rule alerts count for each rule", "split": split, "rules": prec}, indent=2))
    ids = sorted({int(t) for ev in alerts["evidence"] for t in ev})
    duck.register("ids", pd.DataFrame({"tx_id": ids}))
    ev = duck.execute("SELECT tx_id, strftime(ts, '%Y-%m-%d %H:%M') AS ts, src, dst, usd_paid AS usd, "
                      "cur_paid AS currency, fmt FROM tx_usd JOIN ids USING (tx_id) ORDER BY tx_id").df()
    duck.close()
    config.CASES_DB.unlink(missing_ok=True)
    conn = init(config.CASES_DB)
    n = create_from_alerts(conn, alerts)
    with conn:
        conn.executemany("INSERT INTO evidence VALUES (?, ?, ?, ?, ?, ?, ?)", ev.itertuples(index=False))
    conn.close()
    return {"split": split, "alerts": len(alerts), "cases": n, "evidence_tx": len(ev)}


if __name__ == "__main__":
    print(main())
