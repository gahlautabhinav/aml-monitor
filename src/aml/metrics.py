"""Evaluation metrics (PREREGISTRATION.md section 3). Ratios with a zero denominator are None.

Account level: alert (a, d) is a TP if a has a laundering day l with d-w+1 <= l <= d AND l inside
the split's days. Recall: share of accounts involved on a split day with >= 1 TP alert in the split.
"""
from datetime import date

import pandas as pd


def _ratio(num, den):
    return None if not den else num / den


def _as_date(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s).dt.date


def _tp_keys(alerts: pd.DataFrame, positives: pd.DataFrame, w: int) -> pd.DataFrame:
    """(acct, day) of alerts covered by a positive (acct, pday) with day-w+1 <= pday <= day."""
    if alerts.empty or positives.empty:
        return pd.DataFrame(columns=["acct", "day"])
    m = alerts.merge(positives.rename(columns={"day": "pday"}), on="acct")
    lag = (pd.to_datetime(m["day"]) - pd.to_datetime(m["pday"])).dt.days
    return m.loc[(lag >= 0) & (lag <= w - 1), ["acct", "day"]].drop_duplicates()


def account_metrics(alerts, launder_days, days: list[date], active_account_days: int, w: int) -> dict:
    days = set(days)
    a = alerts[["acct", "day"]].assign(day=_as_date(alerts["day"])) if len(alerts) else _empty()
    a = a[a["day"].isin(days)].drop_duplicates()
    pos = launder_days[["acct", "day"]].assign(day=_as_date(launder_days["day"])) if len(launder_days) else _empty()
    pos = pos[pos["day"].isin(days)].drop_duplicates()
    tp = _tp_keys(a, pos, w)
    n_inv = pos["acct"].nunique()
    return {
        "alerts": len(a),
        "tp": len(tp),
        "precision": _ratio(len(tp), len(a)),
        "recall": _ratio(tp["acct"].nunique(), n_inv),
        "alerts_per_1k": _ratio(1000 * len(a), active_account_days),
        "n_involved": n_inv,
    }


def _empty() -> pd.DataFrame:
    return pd.DataFrame(columns=["acct", "day"])


def typology_recall(alerts, pattern_acct_days, attempt_split: dict, split: str, days: list[date],
                    w: int) -> pd.DataFrame:
    """Per typology (plus 'ALL'): attempts in the split and how many are caught.

    An attempt is caught if any of its (acct, day) pairs with day inside the split is covered by an
    alert (acct, d) dated in the split, d-w+1 <= day <= d.
    """
    days = set(days)
    ids = {a for a, s in attempt_split.items() if s == split}
    pad = pattern_acct_days[pattern_acct_days["attempt_id"].isin(ids)].copy()
    pad["day"] = _as_date(pad["day"])
    pad = pad[pad["day"].isin(days)]
    a = alerts[["acct", "day"]].assign(day=_as_date(alerts["day"])) if len(alerts) else _empty()
    a = a[a["day"].isin(days)]
    caught = set()
    if len(a) and len(pad):
        m = pad.merge(a.rename(columns={"day": "aday"}), on="acct")
        lag = (pd.to_datetime(m["aday"]) - pd.to_datetime(m["day"])).dt.days
        caught = set(m.loc[(lag >= 0) & (lag <= w - 1), "attempt_id"])
    att = pd.DataFrame({"attempt_id": sorted(ids)})
    att["typology"] = att["attempt_id"].map(pattern_acct_days.drop_duplicates("attempt_id")
                                            .set_index("attempt_id")["typology"])
    att["caught"] = att["attempt_id"].isin(caught)
    out = att.groupby("typology").agg(attempts=("attempt_id", "size"), caught=("caught", "sum")).reset_index()
    out.loc[len(out)] = ["ALL", len(att), int(att["caught"].sum())]
    out["recall"] = [_ratio(c, n) for c, n in zip(out["caught"], out["attempts"])]
    return out


def txn_metrics(flagged: set, labels: pd.Series) -> dict:
    flagged = set(flagged) & set(labels.index)
    pos = labels.astype(bool)
    tp = int(pos.loc[list(flagged)].sum()) if flagged else 0
    p, r = _ratio(tp, len(flagged)), _ratio(tp, int(pos.sum()))
    f1 = None if p is None or r is None or (p + r) == 0 else 2 * p * r / (p + r)
    return {"precision": p, "recall": r, "f1": f1}
