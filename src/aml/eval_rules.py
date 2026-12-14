"""Rule library on VALIDATION: tuning at the budget, per-rule tuning curves, budget curve.

Never reads test-split labels or metrics: hits, labels and patterns are filtered to the requested
split in SQL (test is evaluated once, in P2's aml.compare). rule_hits is rebuilt on every run
(rules are fixed SQL with no fitting, so they are computed for all days).
Outputs: results/rules_val.json, results/rule_curves_val.csv, figures/rule_tuning_curves.png.
Run: .venv/Scripts/python -m aml.eval_rules
"""
import json

import pandas as pd

from aml import config, db, fx, labels, metrics, prereg, rules, tune

W = prereg.W_DAYS
CAPTION = "Synthetic data (IBM AMLworld HI-Small), validation split Sep 7-8 2022"
BLUE, ORANGE, INK, INK2, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e6e6e6"


def split_days(con, split: str) -> list:
    return [r[0] for r in con.execute("SELECT day FROM days WHERE split = ? ORDER BY 1", [split]).fetchall()]


def rebuild_rule_hits(con) -> None:
    """Always rebuild, so results never come from a stale or partial rule_hits table."""
    fx.build_fx(con)
    rules.run_rules(con)


def load_split(con, split: str):
    days = split_days(con, split)
    hits = con.execute("SELECT acct, day, rule_id, score, evidence FROM rule_hits WHERE day BETWEEN ? AND ?",
                       [days[0], days[-1]]).df()
    hits["day"] = pd.to_datetime(hits["day"]).dt.date
    launder = con.execute("SELECT acct, day FROM acct_launder_day WHERE day BETWEEN ? AND ?",
                          [days[0], days[-1]]).df()
    return days, hits, launder, labels.active_account_days(con, split)


def make_evaluator(hits, launder, days, active):
    def evaluate(state):
        m = metrics.account_metrics(rules.select_alerts(hits, state, W, detail=False), launder, days, active, W)
        return m["recall"], m["alerts_per_1k"]
    return evaluate


def tune_at(hits, launder, days, active, budget: float) -> dict:
    grids = {r: prereg.RULE_GRIDS[r] for r in rules.RULE_IDS}
    return tune.coordinate_search(grids, make_evaluator(hits, launder, days, active), budget)


def rule_curves(hits, launder, days, active) -> pd.DataFrame:
    rows = []
    for r in rules.RULE_IDS:
        for v in prereg.RULE_GRIDS[r]:
            m = metrics.account_metrics(rules.select_alerts(hits, {r: v}, W, detail=False), launder, days, active, W)
            rows.append({"rule": r, "threshold": v, **m,
                         "missed_share": None if m["recall"] is None else 1 - m["recall"]})
    return pd.DataFrame(rows)


def r5_geography(con, days, alerts, hits, r5_threshold) -> dict:
    """R5's FATF-geography component on its own (documented stub: empty list for HI-Small).

    Counts kept alerts where R5 fired AND would not have fired without geography-only transactions
    (listed-country counterparty, not Bitcoin, same currency).
    """
    hr = list(prereg.HIGH_RISK_COUNTRIES)
    geo = dict(con.execute("""
        SELECT t.tx_id, t.usd_paid FROM tx_usd t JOIN accounts a ON a.acct = t.dst
        WHERE t.day BETWEEN ? AND ? AND list_contains(CAST(? AS VARCHAR[]), a.country)
          AND t.fmt <> 'Bitcoin' AND t.cur_paid = t.cur_recv""", [days[0], days[-1], hr]).fetchall())
    r5 = hits[hits["rule_id"] == "R5"].merge(alerts[["acct", "day", "rules"]], on=["acct", "day"])
    r5 = r5[r5["rules"].apply(lambda rs: "R5" in rs)]
    needed = 0
    if len(r5) and r5_threshold is not None:
        for score, ev in zip(r5["score"], r5["evidence"]):
            geo_usd = sum(geo.get(int(t), 0.0) for t in ev)
            needed += bool(geo_usd) and (score - geo_usd) < r5_threshold
    return {"high_risk_countries": hr, "geography_only_tx_in_split": len(geo),
            "alerts_needing_geography": int(needed)}


def plot_curves(curves: pd.DataFrame, budget_rows: list, tuned: dict, path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter, NullFormatter

    fig, axes = plt.subplots(2, 4, figsize=(15, 7.2), sharey=True)
    plt.rcParams.update({"font.size": 9})
    names = {"R1": "R1 structuring", "R2": "R2 rapid movement", "R3": "R3 fan-in", "R4": "R4 fan-out",
             "R5": "R5 high-risk corridor", "R6": "R6 cycle", "R7": "R7 bipartite"}
    panels = [(names[r], curves[curves.rule == r]) for r in rules.RULE_IDS]
    lib = pd.DataFrame([{"threshold": f"B={b['budget']:g}", "alerts_per_1k": b["alerts_per_1k"],
                         "missed_share": None if b["recall"] is None else 1 - b["recall"]} for b in budget_rows])
    panels.append(("Rule library, re-tuned per budget B", lib))
    for ax, (title, df) in zip(axes.flat, panels):
        df = df[df["alerts_per_1k"].fillna(0) > 0]
        ax.plot(df["alerts_per_1k"], df["missed_share"], color=BLUE, lw=2, marker="o", ms=5, zorder=3)
        rid = title.split()[0]
        ends = df.iloc[[0, -1]].drop_duplicates() if len(df) else df
        for _, row in ends.iterrows():
            t = row["threshold"]
            if rid in tuned and t == tuned[rid]:
                continue
            label = t if isinstance(t, str) else f"{t:,.0f}"
            ax.annotate(label, (row["alerts_per_1k"], row["missed_share"]), textcoords="offset points",
                        xytext=(4, 4), fontsize=8, color=INK2)
        if rid in tuned and tuned[rid] is not None:
            pt = df[df["threshold"] == tuned[rid]]
            ax.plot(pt["alerts_per_1k"], pt["missed_share"], "o", ms=9, color=ORANGE, mec="white", mew=2, zorder=4)
            ax.annotate(f"tuned {tuned[rid]:,.0f}", (pt["alerts_per_1k"].iloc[0], pt["missed_share"].iloc[0]),
                        textcoords="offset points", xytext=(6, -12), fontsize=8, color=INK)
        elif rid in tuned:
            ax.text(0.03, 0.05, "switched off by tuning", transform=ax.transAxes, fontsize=8, color=INK2)
        ax.axvline(prereg.BUDGET_PER_1K, color=INK2, lw=1, ls="--", zorder=1)
        ax.set_xscale("log")
        ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:g}"))
        ax.xaxis.set_minor_formatter(NullFormatter())
        ax.set_title(title, fontsize=10, color=INK, loc="left")
        ax.grid(True, color=GRID, lw=0.8)
        ax.set_axisbelow(True)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.tick_params(colors=INK2)
    for ax in axes[1]:
        ax.set_xlabel("alerts per 1,000 active account-days (log)", color=INK2)
    for ax in axes[:, 0]:
        ax.set_ylabel("laundering accounts missed (share)", color=INK2)
    fig.suptitle("Rule tuning: alert volume vs missed laundering (dashed line: budget B = 5)",
                 x=0.01, ha="left", fontsize=12, color=INK)
    fig.text(0.01, 0.005, CAPTION + ". Labels: rule threshold.", fontsize=8, color=INK2)
    fig.tight_layout(rect=(0, 0.02, 1, 0.96))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150, facecolor="white")
    plt.close(fig)


def _jsonable(o):
    return o.item() if hasattr(o, "item") else str(o)


def main(split: str = "val") -> dict:
    if split == "test":
        raise ValueError("P1 never reads the test split; the single test run is aml.compare (P2)")
    con = db.connect()
    rebuild_rule_hits(con)
    days, hits, launder, active = load_split(con, split)

    budget_rows, tuned = [], None
    for b in prereg.BUDGET_CURVE:
        th = tune_at(hits, launder, days, active, b)
        m = metrics.account_metrics(rules.select_alerts(hits, th, W, detail=False), launder, days, active, W)
        budget_rows.append({"budget": b, "thresholds": th, **m})
        if b == prereg.BUDGET_PER_1K:
            tuned = th

    alerts = rules.select_alerts(hits, tuned, W)
    head = metrics.account_metrics(alerts, launder, days, active, W)
    pad = labels.pattern_acct_days(con, split)
    split_of = {a: s for a, s in labels.attempt_split(con).items() if s == split}
    typ = metrics.typology_recall(alerts, pad, split_of, split, days, W)
    lab = con.execute("""SELECT l.tx_id, l.is_laundering FROM tx_label l JOIN tx USING (tx_id)
                         WHERE tx.day BETWEEN ? AND ?""", [days[0], days[-1]]).df().set_index("tx_id")["is_laundering"]
    flagged = {t for ev in alerts["evidence"] for t in ev}
    per_rule = {r: int(sum(r in rs for rs in alerts["rules"])) for r in rules.RULE_IDS}
    only = {r: int(sum(rs == [r] for rs in alerts["rules"])) for r in rules.RULE_IDS}

    curves = rule_curves(hits, launder, days, active)
    config.RESULTS_DIR.mkdir(exist_ok=True)
    curves.to_csv(config.RESULTS_DIR / f"rule_curves_{split}.csv", index=False)
    plot_curves(curves, budget_rows, tuned, config.FIG_DIR / "rule_tuning_curves.png")

    out = {
        "note": "synthetic data (IBM AMLworld HI-Small); validation only",
        "split": split, "days": [str(d) for d in days], "active_account_days": active,
        "budget_per_1k": prereg.BUDGET_PER_1K, "thresholds": tuned,
        "rules_switched_off": [r for r, v in tuned.items() if v is None],
        "account_metrics": head, "alerts_by_rule": per_rule, "alerts_by_rule_only": only,
        "typology_recall": typ.to_dict(orient="records"),
        "txn_metrics": metrics.txn_metrics(flagged, lab),
        "r5_geography": r5_geography(con, days, alerts, hits, tuned["R5"]),
        "budget_curve": budget_rows,
    }
    (config.RESULTS_DIR / f"rules_{split}.json").write_text(json.dumps(out, indent=2, default=_jsonable))
    return out


if __name__ == "__main__":
    print(json.dumps(main(), indent=2, default=_jsonable))
