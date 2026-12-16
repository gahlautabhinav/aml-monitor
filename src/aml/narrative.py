"""Deterministic template narrative. Cites only facts computed from the case's alerts and evidence rows.

No LLM. Every number in the text is a string already present in facts().
"""
import pandas as pd

RULE_WORDS = {"R1": "structuring (several payments just under the reporting amount)",
              "R2": "rapid movement (funds received and sent on quickly)",
              "R3": "fan-in (many senders to one account)", "R4": "fan-out (one account to many receivers)",
              "R5": "high-risk currency or corridor", "R6": "round-tripping (funds return through a cycle)",
              "R7": "bipartite burst (other senders paying two or more of the same receivers)"}


def facts(acct: str, alerts: pd.DataFrame, evidence: pd.DataFrame) -> dict:
    """alerts: day, rules (list). evidence: tx_id, ts, src, dst, usd_paid, cur_paid, usd_recv, cur_recv, fmt.

    Amounts are counted only on rows that touch the account: sent rows at the paid side, received rows at the
    received side. Evidence rows between other accounts (e.g. other hops of a cycle) are counted, not summed.
    """
    ev = evidence.sort_values("tx_id")
    out, inn = ev[ev["src"] == acct], ev[(ev["dst"] == acct) & (ev["src"] != acct)]
    other = ev[(ev["src"] != acct) & (ev["dst"] != acct)]
    mine = pd.concat([out, inn])
    days = sorted({str(d)[:10] for d in alerts["day"]})
    cps = (set(out["dst"]) | set(inn["src"])) - {acct}
    return {
        "acct": acct, "rules": sorted({r for rs in alerts["rules"] for r in rs}), "alert_days": days,
        "n_alerts": str(len(days)), "n_tx": str(len(mine)), "n_other_hops": str(len(other)),
        "first_ts": str(mine["ts"].min()) if len(mine) else "n/a", "last_ts": str(mine["ts"].max()) if len(mine) else "n/a",
        "outbound": str(len(out)), "usd_out": f"{out['usd_paid'].sum():,.2f}",
        "inbound": str(len(inn)), "usd_in": f"{inn['usd_recv'].sum():,.2f}",
        "n_counterparties": str(len(cps)), "formats": sorted(set(mine["fmt"])),
        "currencies": sorted(set(out["cur_paid"]) | set(inn["cur_recv"])),
    }


def render(f: dict) -> str:
    rule_lines = "\n".join(f"- {r}: {RULE_WORDS.get(r, r)}" for r in f["rules"])
    hops = f" The evidence also holds {f['n_other_hops']} transaction(s) between other accounts (e.g. other hops " \
           "of a cycle); they are not summed here." if f["n_other_hops"] != "0" else ""
    return (
        "Synthetic data. Draft for analyst review.\n\n"
        f"Account {f['acct']} raised {f['n_alerts']} alert day(s) ({', '.join(f['alert_days'])}).\n"
        f"Rules fired:\n{rule_lines}\n\n"
        f"Evidence involving this account: {f['n_tx']} transaction(s) between {f['first_ts']} and {f['last_ts']}. "
        f"Sent: {f['outbound']} transaction(s), USD {f['usd_out']}. Received: {f['inbound']} transaction(s), "
        f"USD {f['usd_in']}. Distinct counterparties: {f['n_counterparties']}.{hops} "
        f"Payment formats: {', '.join(f['formats'])}. Currencies on this account's side: {', '.join(f['currencies'])}."
        "\n\nAnalyst assessment: [to be completed by the reviewing analyst]."
    )
