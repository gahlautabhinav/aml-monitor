"""Post-hoc analysis #1 (NOT pre-registered; run after the single test read; see DEVIATIONS.md).

Question: does model A still beat the rules when the rules may alert only on ACTIVE account-days
(the account sent or received >= 1 non-self transaction that day, the same rows model A scores)?
Protocol: filter rule_hits to active days, re-tune on validation at B = 5 with the pre-registered
coordinate search, apply once to test, match model A per day (W = 3), report full and core.
The pre-registered T1 verdict in results/compare_test.json is unchanged by this.
Output: results/posthoc_active_day.json. Run: .venv/Scripts/python -m aml.posthoc
"""
import json
from datetime import datetime

import lightgbm as lgb
import pandas as pd

from aml import compare, config, db, eval_rules, labels, metrics, model, prereg, rules

W = prereg.W_DAYS
LABEL = "post-hoc analysis #1 after the test read, not pre-registered: rules alert on active account-days only"


def active_only(hits: pd.DataFrame, active_keys: pd.DataFrame) -> pd.DataFrame:
    """Keep rule hits whose (acct, day) is an active account-day."""
    return hits.merge(active_keys[["acct", "day"]].drop_duplicates(), on=["acct", "day"], how="inner")


def _keys(con, days):
    k = con.execute("SELECT acct, day FROM feat_acct_day WHERE day BETWEEN ? AND ?", [days[0], days[-1]]).df()
    k["day"] = pd.to_datetime(k["day"]).dt.date
    return k


def main() -> dict:
    con = db.connect(read_only=True)  # tables built by aml.model / aml.compare; nothing rebuilt or re-trained

    # ---- validation: re-tune the active-day library at B = 5
    vdays, vhits, vlaunder, vactive = eval_rules.load_split(con, "val")
    vh = active_only(vhits.drop(columns="evidence"), _keys(con, vdays))
    del vhits
    tuned = eval_rules.tune_at(vh, vlaunder, vdays, vactive, prereg.BUDGET_PER_1K)
    val = metrics.account_metrics(rules.select_alerts(vh, tuned, W, detail=False), vlaunder, vdays, vactive, W)
    del vh
    bst_a = lgb.Booster(model_file=str(model.MODEL_DIR / "model_a.txt"))

    # ---- second test read (logged before reading)
    log = config.RESULTS_DIR / "test_runs.log"
    n = len(log.read_text().splitlines()) + 1
    with log.open("a") as f:
        f.write(f"run {n}: {datetime.now().isoformat(timespec='seconds')} at commit "
                f"{compare._git('rev-parse', '--short', 'HEAD')}"
                f"{' (DIRTY TREE)' if compare._git('status', '--porcelain') else ''} -- {LABEL}\n")
    days = eval_rules.split_days(con, "test")
    core = [d for d in days if prereg.TEST_CORE[0] <= str(d) <= prereg.TEST_CORE[1]]
    views = {"full": days, "core": core}
    active = {"full": compare._active(con, days), "core": compare._active(con, core)}
    hits = compare._hits(con, "rule_hits", days, evidence=False)
    keys = _keys(con, days)
    ha = active_only(hits, keys)
    launder = con.execute("SELECT acct, day FROM acct_launder_day WHERE day BETWEEN ? AND ?",
                          [days[0], days[-1]]).df()
    fa = model.acct_frame(con, "test")
    fa["day"] = pd.to_datetime(fa["day"]).dt.date
    scored = pd.DataFrame({"acct": fa["acct"], "day": fa["day"], "score": model.score(bst_a, fa)})
    del fa

    ra = rules.select_alerts(ha, tuned, W, detail=False)
    ma = compare.budget_alerts(scored, compare._per_day(ra), W)
    m = compare._views({"rules": ra, "model_a": ma}, launder, views, active)
    pad, att = labels.pattern_acct_days(con, "test"), labels.attempt_split(con, "test")
    typ = {k: compare._typology(a, pad, att, views, "test") for k, a in (("rules", ra), ("model_a", ma))}

    # sanity: the pre-registered B=5 rules alerts, re-derived, must equal the committed run
    committed = json.loads((config.RESULTS_DIR / "compare_test.json").read_text())
    b5 = next(r for r in committed["budget_curve"] if r["budget"] == prereg.BUDGET_PER_1K)
    pre = rules.select_alerts(hits, b5["thresholds"], W, detail=False)
    assert len(pre) == b5["rules"]["full"]["alerts"], "local rule_hits differ from the committed test run"
    inactive = int(len(pre) - len(active_only(pre, keys)))

    gap = lambda v: None if m["rules"][v]["recall"] is None or m["model_a"][v]["recall"] is None \
        else 100 * (m["model_a"][v]["recall"] - m["rules"][v]["recall"])
    out = {"label": LABEL, "test_run": n,
           "preregistered_t1": committed["targets"]["T1"],
           "preregistered_rules_alerts_on_inactive_days": inactive,
           "thresholds_active_day": tuned, "val_rules_active_day": val,
           **m, "typology_recall": typ, "per_day": compare.per_day_counts(ra, ma, scored),
           "posthoc_gap_pp": {v: gap(v) for v in views},
           "posthoc_gap_meets_10pp": {v: gap(v) is not None and gap(v) >= prereg.TARGETS["T1_recall_gain_pp"]
                                      for v in views}}
    (config.RESULTS_DIR / "posthoc_active_day.json").write_text(json.dumps(out, indent=2, default=str))
    return out


if __name__ == "__main__":
    print(json.dumps({k: v for k, v in main().items() if k not in ("per_day", "typology_recall")},
                     indent=2, default=str))
