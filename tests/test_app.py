from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

from aml import cases

APP = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")


def _store(tmp_path):
    path = tmp_path / "c.sqlite"
    c = cases.init(path)
    cases.create_from_alerts(c, pd.DataFrame({"acct": ["1:A", "1:A"], "day": ["2022-09-07", "2022-09-08"],
                                              "rules": [["R1"], ["R1", "R3"]], "evidence": [[1, 2], [2]]}))
    c.executemany("INSERT INTO evidence VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                  [(1, "2022-09-07 09:00", "1:A", "2:B", 9500.0, "US Dollar", 9500.0, "US Dollar", "Cash"),
                   (2, "2022-09-07 10:00", "1:A", "3:C", 9400.0, "US Dollar", 9400.0, "US Dollar", "Cash")])
    c.commit()
    c.close()
    return path


def test_app_loads(tmp_path, monkeypatch):
    monkeypatch.setenv("AML_CASES_DB", str(_store(tmp_path)))
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert any("Synthetic data (IBM AMLworld). Not real customers." in w.value for w in at.warning)


def test_case_detail_and_mis_render(tmp_path, monkeypatch):
    monkeypatch.setenv("AML_CASES_DB", str(_store(tmp_path)))
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.radio[0].set_value("Case detail").run()
    assert not at.exception
    assert "Synthetic data. Draft for analyst review." in at.text_area[0].value
    at.sidebar.radio[0].set_value("MIS").run()
    assert not at.exception


def test_approve_flow_writes_audit(tmp_path, monkeypatch):
    path = _store(tmp_path)
    monkeypatch.setenv("AML_CASES_DB", str(path))
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.radio[0].set_value("Case detail").run()
    at.text_input[0].input("ana").run()
    at.button[1].click().run()                       # Start review
    assert at.button[2].disabled                     # Approve needs a saved narrative first
    at.button[0].click().run()                       # Save draft
    at.button[2].click().run()                       # Approve
    assert not at.exception
    c = cases.init(path)
    assert c.execute("SELECT state FROM cases").fetchone()[0] == "approved"
    trail = c.execute("SELECT actor, before, after FROM audit_log WHERE action = 'transition' ORDER BY id").fetchall()
    assert trail == [("ana", "open", "in_review"), ("ana", "in_review", "approved")]
    at.sidebar.radio[0].set_value("MIS").run()
    assert not at.exception
    assert not [e for e in at.main if getattr(e, "type", "") == "help_info"]   # no Streamlit "magic" object dump
