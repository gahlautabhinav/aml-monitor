"""Equal-budget comparison and THE single test run (PREREGISTRATION.md sections 3-4, 7; v1.1 section 3-4).

Everything is frozen on validation first: rule thresholds per budget (W = 3 library, and the v1.1 7-day
sensitivity library), model A, and model B with its threshold (aml.model). Then test is read once.
Each test call appends a line to results/test_runs.log; any run after the first is a deviation.
Outputs: results/compare_test.json, figures/budget_curve.png.
Run: .venv/Scripts/python -m aml.compare            (THE test read)
     .venv/Scripts/python -m aml.compare --split val  (dry run on validation: no log, writes data/dryrun/)
     add --no-rebuild to reuse tables built in the same session (e.g. right after the dry run)
"""
import json
import os
import subprocess
from datetime import datetime

import sys

import lightgbm as lgb
import numpy as np
import pandas as pd

from aml import config, db, eval_rules, labels, metrics, model, prereg, rules

W = prereg.W_DAYS
TXN_HEADING = "not directly comparable to Altman et al. 2023 (day-boundary split)"
BLUE, ORANGE, INK, INK2, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e6e6e6"


def budget_alerts(scored: pd.DataFrame, per_day_n: dict, w: int) -> pd.DataFrame:
    """Walk days in order; drop accounts suppressed by kept alerts (kept on d-w+1..d-1); keep top per_day_n[d].

    Ties in score break by account id, so the result is deterministic. A day with fewer eligible accounts
    than per_day_n[d] yields all of them (reported via `per_day_counts`).
    """
    last: dict = {}
    out = []
    for d in sorted(per_day_n):
        n = per_day_n[d]
        c = scored[scored["day"] == d]
        if n <= 0 or c.empty:
            continue
        c = c[np.array([(a not in last) or (d - last[a]).days >= w for a in c["acct"]], dtype=bool)]
        top = c.sort_values(["score", "acct"], ascending=[False, True], kind="stable").head(n)
        for a in top["acct"]:
            last[a] = d
        out.append(top[["acct", "day", "score"]])
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=["acct", "day", "score"])


def _per_day(alerts: pd.DataFrame) -> dict:
    return alerts.groupby("day").size().to_dict() if len(alerts) else {}


def per_day_counts(rule_alerts, model_alerts, scored) -> dict:
    r, m, c = _per_day(rule_alerts), _per_day(model_alerts), scored.groupby("day").size().to_dict()
    return {str(d): {"rules": int(r.get(d, 0)), "model_a": int(m.get(d, 0)), "model_a_candidates": int(c.get(d, 0))}
            for d in sorted(set(r) | set(c))}


def _active(con, days) -> int:
    return con.execute("""SELECT count(*) FROM (SELECT src AS acct, day FROM tx UNION SELECT dst, day FROM tx)
                          WHERE day BETWEEN ? AND ?""", [days[0], days[-1]]).fetchone()[0]


def _git(*args) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, cwd=config.ROOT).stdout.strip()


def _log_run() -> int:
    log = config.RESULTS_DIR / "test_runs.log"
    on_kaggle = bool(os.environ.get("AML_COMMIT")) and os.path.isdir("/kaggle")  # kernel runs `git archive HEAD`
    head = os.environ["AML_COMMIT"] if on_kaggle else _git("rev-parse", "--short", "HEAD")
    dirty = "" if on_kaggle else _git("status", "--porcelain")
    n = len(log.read_text().splitlines()) + 1 if log.exists() else 1
    with log.open("a") as f:
        f.write(f"run {n}: {datetime.now().isoformat(timespec='seconds')} at commit {head}"
                f"{' (DIRTY TREE)' if dirty else ''}"
                f"{'' if n == 1 else ' -- POST-TEST RE-RUN, report as deviation'}\n")
    return n


def _views(alerts_by_name: dict, launder, views: dict, active: dict) -> dict:
    return {name: {v: metrics.account_metrics(a, launder, days, active[v], W) for v, days in views.items()}
            for name, a in alerts_by_name.items()}


def _typology(alerts, pad, attempts, views, split):
    out = {}
    for v, days in views.items():
        ids = set(pad.loc[pd.to_datetime(pad["day"]).dt.date.isin(set(days)), "attempt_id"])
        att = {a: s for a, s in attempts.items() if a in ids}
        out[v] = metrics.typology_recall(alerts, pad, att, split, days, W).to_dict(orient="records")
    return out


def _all_recall(typ_rows):
    return next(r["recall"] for r in typ_rows if r["typology"] == "ALL")


def _hits(con, table, days, evidence=True):
    cols = "acct, day, rule_id, score" + (", evidence" if evidence else "")
    h = con.execute(f"SELECT {cols} FROM {table} WHERE day BETWEEN ? AND ?", [days[0], days[-1]]).df()
    h["day"] = pd.to_datetime(h["day"]).dt.date
    return h


def check_boosters(con, bst_a, bst_b, mval) -> None:
    """The loaded (gitignored) boosters must reproduce the committed validation PR-AUC of the selected config."""
    va = model.acct_frame(con, "val")
    got_a = model.pr_auc(va["y"], model.score(bst_a, va))
    del va
    ys, ss = [], []
    for b in model.txn_batches(con, "val")():
        ys.append(b["y"].to_numpy())
        ss.append(model.score(bst_b, b).to_numpy())
    got_b = model.pr_auc(np.concatenate(ys), np.concatenate(ss))
    for k, got in (("model_a", got_a), ("model_b", got_b)):
        want = next(t["val_pr_auc"] for t in mval[k]["tried"] if t["selected"])
        assert abs(got - want) < 1e-9, f"{k}: loaded booster val PR-AUC {got} != committed {want}"


def plot_budget(rows: list, sens: dict, path, split_label: str) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter, NullFormatter

    fig, ax = plt.subplots(figsize=(7.5, 4.6))
    for key, color, name in (("rules", BLUE, "Rule library (W = 3, re-tuned per B)"),
                             ("model_a", ORANGE, "Model A (matched per day)")):
        x = [r[key]["full"]["alerts_per_1k"] for r in rows]
        y = [r[key]["full"]["recall"] for r in rows]
        ax.plot(x, y, color=color, lw=2, marker="o", ms=6, label=name, zorder=3)
        if all("core" in r[key] for r in rows):     # test-core view (Sep 9-10), hollow markers, same colour
            ax.plot([r[key]["core"]["alerts_per_1k"] for r in rows], [r[key]["core"]["recall"] for r in rows],
                    color=color, lw=1, ls="--", marker="o", ms=6, mfc="white", zorder=2,
                    label=f"{name.split(' (')[0]}, core days only")
        if key == "model_a":                         # budget labels beside the upper curve, so none is clipped
            for i, (r, xi, yi) in enumerate(zip(rows, x, y)):
                last = i == len(rows) - 1
                ax.annotate(f"B={r['budget']:g}", (xi, yi), textcoords="offset points",
                            xytext=(-8, 0) if last else (7, -9), ha="right" if last else "left",
                            va="center", fontsize=7, color=INK2)
    sx, sy = sens["rules"]["full"]["alerts_per_1k"], sens["rules"]["full"]["recall"]
    ax.plot([sx], [sy], "D", color=INK2, ms=6, zorder=4, label="Rules, 7-day window (sensitivity, B = 5)")
    ax.set_xscale("log")
    ax.set_ylim(bottom=0)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
    ax.xaxis.set_minor_formatter(NullFormatter())
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0%}"))
    ax.set_xlabel(f"alerts per 1,000 active account-days, {split_label} (log)", color=INK2)
    ax.set_ylabel("laundering accounts caught (recall)", color=INK2)
    ax.grid(True, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=INK2)
    ax.legend(frameon=False, fontsize=8, loc="upper left")
    ax.set_title(f"{split_label.capitalize()} split: recall at equal alert volume", loc="left", fontsize=11,
                 color=INK)
    fig.text(0.01, 0.01, f"Synthetic data (IBM AMLworld HI-Small), {split_label} split. Thresholds and models frozen "
             "on validation.\nDashed, hollow: core days only (Sep 9-10). B = alert budget per 1,000 active "
             "account-days.", fontsize=7, color=INK2)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150, facecolor="white")
    plt.close(fig)


def main(split: str = "test", rebuild: bool = True) -> dict:
    assert split in ("test", "val")
    con = db.connect()
    if rebuild:
        model.rebuild(con)
        rules.run_rules(con, w=prereg.SENSITIVITY_RULE_WINDOW, table="rule_hits_w7")

    # ---- freeze on validation: rule thresholds per B (W = 3) and at B = 5 (7-day sensitivity), models
    vdays, vhits, vlaunder, vactive = eval_rules.load_split(con, "val")
    tuned = {b: eval_rules.tune_at(vhits, vlaunder, vdays, vactive, b) for b in prereg.BUDGET_CURVE}
    committed = json.loads((config.RESULTS_DIR / "rules_val.json").read_text())["thresholds"]
    assert tuned[prereg.BUDGET_PER_1K] == committed, "val tuning no longer matches results/rules_val.json"
    del vhits
    vh7 = _hits(con, "rule_hits_w7", vdays, evidence=False)
    tuned7 = eval_rules.tune_at(vh7, vlaunder, vdays, vactive, prereg.BUDGET_PER_1K)
    sens_val = metrics.account_metrics(rules.select_alerts(vh7, tuned7, W, detail=False), vlaunder, vdays, vactive, W)
    del vh7
    mval = json.loads((config.RESULTS_DIR / "models_val.json").read_text())
    bst_a = lgb.Booster(model_file=str(model.MODEL_DIR / "model_a.txt"))
    bst_b = lgb.Booster(model_file=str(model.MODEL_DIR / "model_b.txt"))
    check_boosters(con, bst_a, bst_b, mval)
    thr_b = mval["model_b"]["txn_threshold"]

    # ---- THE test read (or the validation dry run)
    run_no = _log_run() if split == "test" else None
    days = eval_rules.split_days(con, split)
    core = [d for d in days if prereg.TEST_CORE[0] <= str(d) <= prereg.TEST_CORE[1]] if split == "test" else days
    views = {"full": days, "core": core}
    active = {"full": _active(con, days), "core": _active(con, core)}
    hits = _hits(con, "rule_hits", days)
    hits7 = _hits(con, "rule_hits_w7", days, evidence=False)
    launder = con.execute("SELECT acct, day FROM acct_launder_day WHERE day BETWEEN ? AND ?",
                          [days[0], days[-1]]).df()
    fa = model.acct_frame(con, split)
    fa["day"] = pd.to_datetime(fa["day"]).dt.date
    scored = pd.DataFrame({"acct": fa["acct"], "day": fa["day"], "score": model.score(bst_a, fa)})
    del fa

    curve = []
    for b in prereg.BUDGET_CURVE:
        ra = rules.select_alerts(hits, tuned[b], W, detail=False)
        ma = budget_alerts(scored, _per_day(ra), W)
        curve.append({"budget": b, "thresholds": tuned[b], **_views({"rules": ra, "model_a": ma}, launder, views, active),
                      "per_day": per_day_counts(ra, ma, scored)})
    head = next(r for r in curve if r["budget"] == prereg.BUDGET_PER_1K)

    r5 = rules.select_alerts(hits, tuned[prereg.BUDGET_PER_1K], W)
    m5 = budget_alerts(scored, _per_day(r5), W)
    r7 = rules.select_alerts(hits7, tuned7, W, detail=False)
    m7 = budget_alerts(scored, _per_day(r7), W)
    del hits, hits7
    sens = {"label": "rules, 7-day window (sensitivity, added after P1, no target)", "thresholds": tuned7,
            "val_rules": sens_val,
            **_views({"rules": r7, "model_a": m7}, launder, views, active), "per_day": per_day_counts(r7, m7, scored)}

    pad = labels.pattern_acct_days(con, split)
    attempts = labels.attempt_split(con, split)
    typ = {name: _typology(a, pad, attempts, views, split)
           for name, a in (("rules", r5), ("model_a", m5), ("rules_w7_sensitivity", r7))}

    # ---- transaction level (model B vs the rules' evidence transactions)
    lab = model.txn_labels(con, split).set_index("tx_id")["y"]
    tday = con.execute("SELECT tx_id, day FROM tx WHERE day BETWEEN ? AND ?", [days[0], days[-1]]).df() \
              .set_index("tx_id")["day"]
    tday = pd.to_datetime(tday).dt.date
    flagged_b = set()
    for bt in model.txn_batches(con, split)():
        sc = model.score(bst_b, bt)
        flagged_b |= set(sc.index[sc.to_numpy() >= thr_b])
    core_set = set(core)
    flagged_r = {t for ev in r5["evidence"] for t in ev}
    flagged_r_core = {t for d, ev in zip(r5["day"], r5["evidence"]) if d in core_set for t in ev}
    core_ids = tday.index[tday.isin(core_set)]
    txn = {"heading": TXN_HEADING, "model_b_threshold": thr_b,
           "model_b": {"full": metrics.txn_metrics(flagged_b, lab),
                       "core": metrics.txn_metrics(flagged_b, lab.loc[core_ids])},
           "rules": {"full": metrics.txn_metrics(flagged_r, lab),
                     "core": metrics.txn_metrics(flagged_r_core, lab.loc[core_ids]),
                     "note": "flagged = evidence transactions of kept B=5 alerts (core: alerts dated in core)"}}

    tail_days = set(days) - core_set
    pos_tx = lab[lab == 1]
    tail = {"tail_days": sorted(str(d) for d in tail_days),
            "laundering_tx_share": float(tday.loc[pos_tx.index].isin(tail_days).mean()) if len(pos_tx) else None,
            "laundering_tx": int(len(pos_tx)),
            "involved_acct_days_share": float(pd.to_datetime(launder["day"]).dt.date.isin(tail_days).mean())
            if len(launder) else None}

    rec_r, rec_a = head["rules"]["full"]["recall"], head["model_a"]["full"]["recall"]
    cr, ca = head["rules"]["core"]["recall"], head["model_a"]["core"]["recall"]
    t1_gap = None if rec_r is None or rec_a is None else rec_a - rec_r
    t2 = _all_recall(typ["rules"]["full"])
    gain, t2_target = prereg.TARGETS["T1_recall_gain_pp"], prereg.TARGETS["T2_attempt_recall"]
    targets = {
        "T1": {"target": f"model A recall >= rules recall + {gain} pp", "rules_recall": rec_r, "model_a_recall": rec_a,
               "gap_pp": None if t1_gap is None else 100 * t1_gap,
               "hit": t1_gap is not None and 100 * t1_gap >= gain,
               "framing": "model A uses windows up to 7 days; the rule library is restricted to the pre-registered W=3",
               "core_gap_pp": None if cr is None or ca is None else 100 * (ca - cr)},
        "T2": {"target": f"rules catch >= {t2_target:.0%} of pattern attempts", "attempt_recall": t2,
               "hit": t2 is not None and t2 >= t2_target, "core_attempt_recall": _all_recall(typ["rules"]["core"])},
        "T5": {"target": "report only", "model_b_f1": txn["model_b"]["full"]["f1"],
               "core_f1": txn["model_b"]["core"]["f1"]},
    }
    out = {"note": f"synthetic data (IBM AMLworld HI-Small); {split} split, frozen models and rules"
                   + (" (single test run)" if split == "test" else " (DRY RUN, not a result)"),
           "test_run": run_no, "days": {"full": [str(d) for d in days], "core": [str(d) for d in core]},
           "active_account_days": active, "model_a_params": mval["model_a"]["params"],
           "realised_volume_b5": {k: {v: head[k][v]["alerts"] for v in views} for k in ("rules", "model_a")},
           "budget_curve": curve, "sensitivity_w7": sens, "typology_recall": typ, "txn_level": txn,
           "tail": tail, "targets": targets}
    res_dir, fig_dir = ((config.RESULTS_DIR, config.FIG_DIR) if split == "test"
                        else (config.DATA_DIR / "dryrun", config.DATA_DIR / "dryrun"))
    res_dir.mkdir(parents=True, exist_ok=True)
    (res_dir / f"compare_{split}.json").write_text(json.dumps(out, indent=2, default=str))
    plot_budget(curve, sens, fig_dir / "budget_curve.png", split)
    return out


if __name__ == "__main__":
    a = sys.argv[1:]
    sp = a[a.index("--split") + 1] if "--split" in a else "test"
    print(json.dumps(main(sp, rebuild="--no-rebuild" not in a)["targets"], indent=2, default=str))
