import sqlite3

import pandas as pd
import pytest

from aml import cases

ALERTS = pd.DataFrame({"acct": ["1:A", "1:A", "2:B"], "day": ["2022-09-07", "2022-09-08", "2022-09-07"],
                       "rules": [["R1"], ["R1", "R3"], ["R2"]], "evidence": [[1, 2], [3], [4]]})


@pytest.fixture
def conn(tmp_path):
    c = cases.init(tmp_path / "c.sqlite")
    cases.create_from_alerts(c, ALERTS)
    return c


def test_one_case_per_account_idempotent(conn):
    assert conn.execute("SELECT COUNT(*) FROM cases").fetchone()[0] == 2
    assert conn.execute("SELECT COUNT(*) FROM case_alerts").fetchone()[0] == 3
    assert cases.create_from_alerts(conn, ALERTS) == 0
    assert conn.execute("SELECT COUNT(*) FROM case_alerts").fetchone()[0] == 3


def test_audit_append_only(conn):
    with pytest.raises(sqlite3.DatabaseError):
        conn.execute("UPDATE audit_log SET actor = 'x'")
    with pytest.raises(sqlite3.DatabaseError):
        conn.execute("DELETE FROM audit_log")


def test_illegal_transition(conn):
    cid = cases.case_id(conn, "1:A")
    with pytest.raises(ValueError):
        cases.transition(conn, cid, "approved", "ana")
    with pytest.raises(ValueError):
        cases.transition(conn, cid, "in_review", "")        # actor required


def test_every_transition_audited(conn):
    cid = cases.case_id(conn, "1:A")
    cases.save_narrative(conn, cid, "draft", "template", "ana")
    for to in ("in_review", "open", "in_review", "rejected"):
        cases.transition(conn, cid, to, "ana", note="checked")
    rows = conn.execute("SELECT action, before, after, actor FROM audit_log WHERE case_id = ? AND action = 'transition'"
                        " ORDER BY id", [cid]).fetchall()
    assert [(r[1], r[2]) for r in rows] == [("open", "in_review"), ("in_review", "open"), ("open", "in_review"),
                                            ("in_review", "rejected")]
    assert {r[3] for r in rows} == {"ana"}
    assert conn.execute("SELECT state FROM cases WHERE case_id = ?", [cid]).fetchone()[0] == "rejected"


def test_narrative_saved_and_audited(conn):
    cid = cases.case_id(conn, "2:B")
    cases.save_narrative(conn, cid, "draft text", "template", "ana")
    cases.save_narrative(conn, cid, "edited text", "analyst_edit", "ana")
    assert cases.latest_narrative(conn, cid) == ("edited text", "analyst_edit")
    assert conn.execute("SELECT COUNT(*) FROM audit_log WHERE action = 'narrative_saved'").fetchone()[0] == 2
    with pytest.raises(sqlite3.IntegrityError):
        cases.save_narrative(conn, cid, "x", "llm", "ana")    # no LLM path in v1


def test_decision_needs_saved_narrative_and_records_it(conn):
    cid = cases.case_id(conn, "1:A")
    cases.transition(conn, cid, "in_review", "ana")
    with pytest.raises(ValueError):
        cases.transition(conn, cid, "approved", "ana")
    nid = cases.save_narrative(conn, cid, "final text", "analyst_edit", "ana")
    cases.transition(conn, cid, "approved", "ana")
    got = conn.execute("SELECT after FROM audit_log WHERE action = 'decision_narrative'").fetchone()[0]
    assert got == str(nid)


def test_narratives_append_only_and_actor_required(conn):
    cid = cases.case_id(conn, "2:B")
    cases.save_narrative(conn, cid, "x", "template", "ana")
    with pytest.raises(sqlite3.DatabaseError):
        conn.execute("UPDATE narratives SET text = 'y'")
    with pytest.raises(ValueError):
        cases.save_narrative(conn, cid, "x", "template", " ")


def test_new_alert_on_existing_case_is_audited(conn):
    more = pd.DataFrame({"acct": ["1:A"], "day": ["2022-09-09"], "rules": [["R2"]], "evidence": [[9]]})
    assert cases.create_from_alerts(conn, more) == 0
    assert conn.execute("SELECT COUNT(*) FROM audit_log WHERE action = 'alert_attached'").fetchone()[0] == 4
