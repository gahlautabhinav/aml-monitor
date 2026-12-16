"""Collect every committed result into results/metrics.json, the single source of README numbers.

Synthetic data (IBM AMLworld HI-Small). This reads results/ only; it does NOT recompute the test-split numbers.
The test splits are read once per model family (results/test_runs.log), so the pipeline that produced each file
is listed in README "Reproduce" and each step refuses to re-read test. Run: .venv/Scripts/python -m aml.eval
"""
import json

import pandas as pd

from aml import config


def _j(name: str) -> dict:
    return json.loads((config.RESULTS_DIR / name).read_text())


def pct(x: float, d: int = 1) -> str:
    return f"{100 * x:.{d}f}%"


def pp(x: float) -> str:
    return f"{x:+.1f} pp"


def collect() -> dict:
    ct, ph, rv, st = _j("compare_test.json"), _j("posthoc_active_day.json"), _j("rules_val.json"), _j("screening_test.json")
    dg, mv, pr = _j("screening_val_diagnostics.json"), _j("models_val.json"), _j("precision_by_rule_val.json")
    sv = pd.read_csv(config.RESULTS_DIR / "screening_val.csv")
    t, sel = ct["targets"], st["selected"]
    b5 = next(r for r in ct["budget_curve"] if r["budget"] == 5)
    m = {
        "alerts_b5": f"{ct['realised_volume_b5']['rules']['full']:,}",
        "per1k_b5": f"{b5['rules']['full']['alerts_per_1k']:.2f}",
        "t1_rules": pct(t["T1"]["rules_recall"]), "t1_model_a": pct(t["T1"]["model_a_recall"]),
        "t1_gap": pp(t["T1"]["gap_pp"]), "t1_core_gap": pp(t["T1"]["core_gap_pp"]),
        "t1_core_rules": pct(b5["rules"]["core"]["recall"]), "t1_core_model_a": pct(b5["model_a"]["core"]["recall"]),
        "t1_verdict": "HIT" if t["T1"]["hit"] else "MISS",
        "ph_rules": pct(ph["rules"]["full"]["recall"]), "ph_model_a": pct(ph["model_a"]["full"]["recall"]),
        "ph_gap": pp(ph["posthoc_gap_pp"]["full"]), "ph_core_gap": pp(ph["posthoc_gap_pp"]["core"]),
        "ph_inactive": f"{ph['preregistered_rules_alerts_on_inactive_days']:,}",
        "t2_attempt": pct(t["T2"]["attempt_recall"]), "t2_core": pct(t["T2"]["core_attempt_recall"]),
        "t2_verdict": "HIT" if t["T2"]["hit"] else "MISS",
        "t5_f1": f"{t['T5']['model_b_f1']:.3f}", "t5_core_f1": f"{t['T5']['core_f1']:.3f}",
        "t5_p": pct(ct["txn_level"]["model_b"]["full"]["precision"]),
        "t5_r": pct(ct["txn_level"]["model_b"]["full"]["recall"]),
        "rules_txn_f1": f"{ct['txn_level']['rules']['full']['f1']:.3f}",
        "tail_tx_share": pct(ct["tail"]["laundering_tx_share"]),
        "tail_acct_share": pct(ct["tail"]["involved_acct_days_share"]),
        "sens_rules": pct(ct["sensitivity_w7"]["rules"]["full"]["recall"]),
        "sens_model_a": pct(ct["sensitivity_w7"]["model_a"]["full"]["recall"]),
        "val_rules_recall": pct(rv["account_metrics"]["recall"]),
        "val_prauc_a": f"{max(c['val_pr_auc'] for c in mv['model_a']['tried']):.3f}",
        "val_prauc_b": f"{max(c['val_pr_auc'] for c in mv['model_b']['tried']):.3f}",
        "t3": pct(st["targets"]["T3"]["value"]), "t3_verdict": "HIT" if st["targets"]["T3"]["hit"] else "MISS",
        "t3_queries": f"{st['test']['alias_queries']:,}", "t3_entities": f"{st['test']['alias_entities']:,}",
        "t3_original": pct(st["test"]["real_alias_original"]["recall"]),
        "t3_original_no_twins": pct(st["test"]["disclosure"]["original_recall_without_twins"]),
        "t3_twins": f"{st['test']['disclosure']['original_with_identical_twin']:,}",
        "t4": pct(st["targets"]["T4"]["value"], 2), "t4_verdict": "HIT" if st["targets"]["T4"]["hit"] else "MISS",
        "t4_alerts": f"{st['test']['indian_alerts']} / {st['test']['indian_names']:,}",
        "namesakes": str(st["test"]["namesakes"]),
        "sel_weights": f"JW {sel['w_jw']:.1f} / token-set {sel['w_ts']:.1f} / phonetic {sel['w_ph']:.1f}",
        "sel_threshold": f"{sel['threshold']:.2f}",
        "names_indexed": f"{st['names_indexed']:,}", "entities": f"{st['entities']:,}",
        "lists_date": min(v["fetched_at"] for v in st["lists"].values())[:10],
        "diag_hit": pct(dg["alias_misses"]["all"]["hit"]),
        "diag_different": pct(dg["alias_misses"]["all"]["different"]),
        "diag_one_term": pct(dg["alias_misses"]["all"]["one_term_ge_0.90"]),
        "diag_subset": pct(dg["alias_misses"]["all"]["token_subset"]),
        "diag_near": pct(dg["alias_misses"]["all"]["one_term_ge_0.90"] + dg["alias_misses"]["all"]["token_subset"]),
        "diag_partial": pct(dg["alias_misses"]["all"]["partial"]),
        "t4_overlap": pct(dg["indian_test_overlap"]["test_names_also_in_val"]),
        "t4_top5": f"{dg['indian_alerts']['alerted_names_with_a_top5_token']} of {dg['indian_alerts']['alerts']}",
        "t4_top5_tokens": ", ".join(r["token"] for r in dg["indian_alerts"]["top_tokens"][:5]),
    }
    for key in ("rules", "model_a"):
        for view, sfx in (("full", ""), ("core", "_core")):
            for r in ct["typology_recall"][key][view]:
                m[f"typ_{r['typology'].lower().replace('-', '_')}_{key}{sfx}"] = f"{r['caught']} / {r['attempts']}"
    m["t2_val"] = pct(next(r["recall"] for r in rv["typology_recall"] if r["typology"] == "ALL"))
    m["sens_core_model_a"] = pct(ct["sensitivity_w7"]["model_a"]["core"]["recall"])
    m["ph_inactive_share"] = pct(ph["preregistered_rules_alerts_on_inactive_days"] / ct["realised_volume_b5"]["rules"]["full"])
    for v in ("original", "reorder", "translit", "initials"):
        rows = [st["test"]["real_alias_original"]] + st["test"]["synthetic_variants"]
        m[f"t3_{v}"] = pct(next(r["recall"] for r in rows if r["variant"] == v))
    for r in ct["budget_curve"]:
        b = f"{r['budget']:g}"
        for view, sfx in (("full", ""), ("core", "_core")):
            m[f"b{b}_rules{sfx}"] = pct(r["rules"][view]["recall"])
            m[f"b{b}_model_a{sfx}"] = pct(r["model_a"][view]["recall"])
        m[f"b{b}_per1k"] = f"{r['rules']['full']['alerts_per_1k']:.2f}"
    m["b5_prec_rules"], m["b5_prec_model_a"] = pct(b5["rules"]["full"]["precision"]), pct(b5["model_a"]["full"]["precision"])
    m["b5_prec_rules_core"] = pct(b5["rules"]["core"]["precision"])
    m["b5_prec_model_a_core"] = pct(b5["model_a"]["core"]["precision"])
    m["sens_val_rules"] = pct(_j("compare_val_dryrun.json")["sensitivity_w7"]["rules"]["full"]["recall"])
    w = (sv.w_jw == sel["w_jw"]) & (sv.w_ts == sel["w_ts"]) & (sv.w_ph == sel["w_ph"])
    m["cliff_080"] = pct(sv[w & (sv.threshold.round(2) == 0.80)].alert_rate.iloc[0])
    m["val_alert_sel"] = pct(sel["val_indian_alert_rate"], 2)
    capped = sv[sv.alert_rate <= 0.02]
    m["best_jw_capped"] = pct(capped[capped.w_jw > 0].alias_recall.max())
    f60 = sv[sv.alias_recall >= 0.60].sort_values("alert_rate").iloc[0]
    m["front_recall"], m["front_alert"] = pct(f60.alias_recall, 0), pct(f60.alert_rate, 0)
    for rid, p in pr["rules"].items():
        m[f"prec_{rid}"] = f"{pct(p['precision'])} ({p['true_positives']} / {p['alerts']})"
    return {"note": "synthetic data (IBM AMLworld HI-Small); display strings for README markers, from results/",
            "m": m}


def main() -> dict:
    out = collect()
    (config.RESULTS_DIR / "metrics.json").write_text(json.dumps(out, indent=2) + "\n")
    return out


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
