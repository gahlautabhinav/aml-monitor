"""Deterministic template narrative. Cites only facts computed from the case's alerts and evidence rows.

No LLM. Every number in the text is a string already present in facts().
"""
import pandas as pd

RULE_WORDS = {"R1": "structuring (several payments just under the reporting amount)",
              "R2": "rapid movement (funds received and sent on quickly)",
              "R3": "fan-in (many senders to one account)", "R4": "fan-out (one account to many receivers)",
              "R5": "high-risk currency or corridor", "R6": "round-tripping (funds return through a cycle)",
              "R7": "bipartite layering (a group of senders paying a shared group of receivers)"}


def facts(acct: str, alerts: pd.DataFrame, evidence: pd.DataFrame) -> dict:
    """alerts: day, rules (list). evidence: tx_id, ts, src, dst, usd, currency, fmt."""
    ev = evidence.sort_values("tx_id")
    rules = sorted({r for rs in alerts["rules"] for r in rs})
    days = sorted({str(d)[:10] for d in alerts["day"]})
    out_n, in_n = int((ev["src"] == acct).sum()), int((ev["dst"] == acct).sum())
    cps = set(ev.loc[ev["src"] == acct, "dst"]) | set(ev.loc[ev["dst"] == acct, "src"])
    cps.discard(acct)
    return {
        "acct": acct, "rules": rules, "alert_days": days, "n_alerts": str(len(days)),
        "n_tx": str(len(ev)), "usd_total": f"{ev['usd'].sum():,.2f}",
        "first_ts": str(ev["ts"].min()), "last_ts": str(ev["ts"].max()),
        "outbound": str(out_n), "inbound": str(in_n), "n_counterparties": str(len(cps)),
        "formats": sorted(set(ev["fmt"])), "currencies": sorted(set(ev["currency"])),
    }


def render(f: dict) -> str:
    rule_lines = "\n".join(f"- {r}: {RULE_WORDS.get(r, r)}" for r in f["rules"])
    return (
        "Synthetic data. Draft for analyst review.\n\n"
        f"Account {f['acct']} raised {f['n_alerts']} alert day(s) ({', '.join(f['alert_days'])}).\n"
        f"Rules fired:\n{rule_lines}\n\n"
        f"Evidence: {f['n_tx']} transaction(s) between {f['first_ts']} and {f['last_ts']}, "
        f"USD {f['usd_total']} in total ({f['outbound']} outbound, {f['inbound']} inbound, "
        f"{f['n_counterparties']} distinct counterparties). "
        f"Payment formats: {', '.join(f['formats'])}. Currencies: {', '.join(f['currencies'])}.\n\n"
        "Analyst assessment: [to be completed by the reviewing analyst]."
    )
