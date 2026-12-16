"""Case workflow and MIS dashboard. Run: .venv/Scripts/python -m streamlit run app/streamlit_app.py

Reads the case store built by `python -m aml.cases` (or AML_CASES_DB). Synthetic data only.
"""
import json
import os
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import matplotlib
import networkx as nx
import pandas as pd
import streamlit as st

from aml import cases, config, narrative

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

BANNER = "Synthetic data (IBM AMLworld). Not real customers."
DB = Path(os.environ.get("AML_CASES_DB", config.CASES_DB))
PREC = Path(os.environ.get("AML_PRECISION_JSON", config.RESULTS_DIR / "precision_by_rule_val.json"))

st.set_page_config(page_title="AML case workflow", layout="wide")
st.warning(BANNER)
if not DB.exists():
    st.error(f"No case store at {DB}. Build it with `python -m aml.cases`.")
    st.stop()


@st.cache_resource
def _conn(path: str):
    return cases.init(path)


conn = _conn(str(DB))


def q(sql, params=()):
    return pd.read_sql(sql, conn, params=list(params))


def case_frames(cid: int, acct: str):
    al = q("SELECT day, rules, evidence FROM case_alerts WHERE case_id = ? ORDER BY day", [cid])
    al["rules"] = al["rules"].map(json.loads)
    ids = sorted({t for e in al["evidence"] for t in json.loads(e)})
    ev = q(f"SELECT * FROM evidence WHERE tx_id IN ({','.join('?' * len(ids))}) ORDER BY ts", ids) if ids \
        else pd.DataFrame(columns=["tx_id", "ts", "src", "dst", "usd_paid", "cur_paid", "usd_recv", "cur_recv", "fmt"])
    return al, ev


def ego_graph(acct: str, ev: pd.DataFrame):
    g = nx.DiGraph()
    for r in ev.itertuples():
        g.add_edge(r.src, r.dst)
    fig, ax = plt.subplots(figsize=(5, 4))
    pos = nx.spring_layout(g, seed=7)
    colors = ["#f47230" if n == acct else "#257de0" for n in g.nodes]
    nx.draw_networkx(g, pos, ax=ax, node_color=colors, node_size=220, font_size=6, edge_color="#999999",
                     arrowsize=8, with_labels=len(g) <= 25)
    ax.set_axis_off()
    ax.set_title("Evidence transactions only (orange: this account)", fontsize=8)
    return fig


page = st.sidebar.radio("Page", ["Queue", "Case detail", "MIS"])

if page == "Queue":
    st.header("Alert queue")
    state = st.selectbox("State", ["open", "in_review", "approved", "rejected"])
    df = q("SELECT c.case_id, c.acct, c.state, c.opened_at, COUNT(a.day) AS alert_days, "
           "GROUP_CONCAT(a.rules, '|') AS rules FROM cases c JOIN case_alerts a USING (case_id) "
           "WHERE c.state = ? GROUP BY c.case_id ORDER BY c.case_id", [state])
    df["rules"] = df["rules"].map(lambda s: ", ".join(sorted({r for part in s.split("|") for r in json.loads(part)})))
    st.caption(f"{len(df):,} case(s)")
    st.dataframe(df, hide_index=True, use_container_width=True)

elif page == "Case detail":
    cid = int(st.number_input("Case id", min_value=1, value=int(st.session_state.get("cid", 1)), step=1))
    st.session_state["cid"] = cid
    row = conn.execute("SELECT acct, state, opened_at FROM cases WHERE case_id = ?", [cid]).fetchone()
    if row is None:
        st.info("No such case.")
        st.stop()
    acct, state, opened = row
    st.header(f"Case {cid}: account {acct}")
    st.write(f"State: **{state}** · opened {opened}")
    al, ev = case_frames(cid, acct)
    left, right = st.columns([3, 2])
    with left:
        st.subheader("Rules fired")
        st.dataframe(al.assign(rules=al["rules"].map(", ".join))[["day", "rules"]], hide_index=True)
        st.subheader("Evidence")
        st.dataframe(ev.round({"usd_paid": 2, "usd_recv": 2}), hide_index=True, use_container_width=True)
    with right:
        if len(ev):
            st.pyplot(ego_graph(acct, ev))
    st.subheader("Narrative draft")
    saved = cases.latest_narrative(conn, cid)
    draft = saved[0] if saved else narrative.render(narrative.facts(acct, al, ev))
    st.caption(f"Origin: {saved[1] if saved else 'template (not yet saved)'}")
    text = st.text_area("Narrative", draft, height=260)
    actor = st.text_input("Analyst name (recorded in the audit trail)", key="actor")
    st.caption("Demo app: no authentication, so the name is as typed.")
    nkey = f"note_{st.session_state.get('note_n', 0)}"          # new key after each use clears the note
    note = st.text_input("Note (optional)", key=nkey)
    ready = bool(actor.strip())
    can_decide = state == "in_review" and ready and saved is not None
    if state == "in_review" and saved is None:
        st.caption("Save the narrative before approving or rejecting; the decision records which narrative.")

    def act(to_state=None):
        try:
            if to_state is None:
                template = narrative.render(narrative.facts(acct, al, ev))
                cases.save_narrative(conn, cid, text, "template" if text == template else "analyst_edit", actor)
            else:
                cases.transition(conn, cid, to_state, actor, note)
                st.session_state["note_n"] = st.session_state.get("note_n", 0) + 1
        except ValueError as e:
            st.session_state["err"] = str(e)

    b1, b2, b3, b4 = st.columns(4)
    b1.button("Save draft", disabled=not ready, on_click=act)
    b2.button("Start review", disabled=state != "open" or not ready, on_click=act, args=("in_review",))
    b3.button("Approve (escalate)", disabled=not can_decide, on_click=act, args=("approved",))
    b4.button("Reject (false positive)", disabled=not can_decide, on_click=act, args=("rejected",))
    if st.session_state.get("err"):
        st.error(st.session_state.pop("err"))
    st.subheader("Audit history")
    st.dataframe(q("SELECT ts, actor, action, before, after FROM audit_log WHERE case_id = ? ORDER BY id", [cid]),
                 hide_index=True, use_container_width=True)

else:
    st.header("MIS")
    al = q("SELECT day, rules FROM case_alerts")
    rows = [(d, r) for d, rs in zip(al["day"], al["rules"]) for r in json.loads(rs)]
    st.subheader("Alerts by rule and day")
    if rows:
        st.bar_chart(pd.DataFrame(rows, columns=["day", "rule"]).value_counts().unstack(fill_value=0))
    st.subheader("Disposition mix (analyst decisions recorded in the audit trail)")
    dec = q("SELECT after AS decision, COUNT(*) AS n FROM audit_log WHERE action = 'transition' "
            "AND after IN ('approved', 'rejected') GROUP BY after")
    if len(dec):
        st.dataframe(dec, hide_index=True)
    else:
        st.caption("No decisions yet.")
    st.subheader("Precision by rule: ground truth from synthetic labels, not analyst decisions")
    if PREC.exists():
        p = json.loads(PREC.read_text())
        st.dataframe(pd.DataFrame(p["rules"]).T, use_container_width=True)
        st.caption(p["note"] + f" (split: {p['split']})")
    st.subheader("Case ageing")
    # closed cases age until their decision; open ones until now
    c = q("SELECT c.state, c.opened_at, MAX(a.ts) AS decided_at FROM cases c LEFT JOIN audit_log a "
          "ON a.case_id = c.case_id AND a.action = 'transition' AND a.after IN ('approved', 'rejected') "
          "GROUP BY c.case_id")
    now = datetime.now(timezone.utc).isoformat()
    c["age_days"] = [(datetime.fromisoformat(d if s in cases.DECISIONS and d else now)
                      - datetime.fromisoformat(o)).total_seconds() / 86400
                     for s, o, d in zip(c["state"], c["opened_at"], c["decided_at"])]
    st.dataframe(c.groupby("state")["age_days"].agg(["count", "median", "max"]).round(2), use_container_width=True)
    st.caption(f"States: {dict(Counter(c['state']))}")
