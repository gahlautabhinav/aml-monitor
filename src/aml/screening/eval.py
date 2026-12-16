"""Screening evaluation (PREREGISTRATION.md section 6): tune on validation, report test once.

T3: alias recall (leave-one-name-out; variants original / reorder / initials / translit) on the test half of
entities with >= 2 names. T4: alert rate on the test half of the synthetic Indian names, namesakes included.
Tuning: weights on the 0.1 simplex x SCREEN_THRESHOLDS; max validation alias recall s.t. validation Indian
alert rate <= SCREEN_MAX_ALERT_RATE; ties: lower alert rate, higher threshold, lexicographically smallest weights.
Every blend for every weight is computed from the same three per-pair terms (Screener.components, floor 0.80),
so each query's best score per weight vector is exact for any threshold >= 0.80.
Outputs: results/screening_val.csv, results/screening_test.json, figures/screening_tradeoff.png.
Run: .venv/Scripts/python -m aml.screening.eval
"""
import hashlib
import json
import re
import sys
from datetime import datetime

import numpy as np
import pandas as pd

from aml import config, prereg
from aml.compare import _git
from aml.screening import lists, match, names, perturb
from aml.screening.normalize import normalize

FLOOR = min(prereg.SCREEN_THRESHOLDS)
EPS = 10 ** -match.ROUND
BLUE, ORANGE, INK, INK2, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e6e6e6"


def simplex(step: float = prereg.SCREEN_WEIGHT_STEP) -> np.ndarray:
    k = round(1 / step)
    return np.array([(a / k, b / k, (k - a - b) / k) for a in range(k + 1) for b in range(k + 1 - a)])


def entity_split(entity_id: str) -> str:
    return "val" if int(hashlib.sha256(entity_id.encode()).hexdigest(), 16) % 2 == 0 else "test"


def alias_queries(ents: pd.DataFrame) -> pd.DataFrame:
    """One row per (source name, variant) for entities with >= 2 names."""
    multi = ents[ents.groupby("entity_id")["name_id"].transform("size") >= 2]
    rows = []
    for r in multi.itertuples():
        for vt, q in perturb.variants(normalize(r.name)).items():
            rows.append({"split": entity_split(r.entity_id), "entity_id": r.entity_id, "name_id": r.name_id,
                         "source": r.source, "quality": r.quality, "variant": vt, "query": q})
    return pd.DataFrame(rows)


def best_scores(scr: match.Screener, qnorm: list[str], weights: np.ndarray, entity=None, exclude=None):
    """Per query and weight vector: best blend over all names, and over the query's own entity (if given).

    Scores below FLOOR are reported as 0 (they are below every threshold).
    """
    nq, nw = len(qnorm), len(weights)
    best_all = np.zeros((nq, nw))
    best_own = np.zeros((nq, nw)) if entity is not None else None
    ent_of = scr.names["entity_id"].to_numpy()
    for s in range(0, nq, match.BATCH):
        e = slice(s, s + match.BATCH)
        ex = None if exclude is None else [scr.pos_of_name_id.get(x) for x in exclude[e]]
        jw, ts, ph = scr.components(qnorm[e], ex, floor=FLOOR)
        qi, ci = np.nonzero((jw >= FLOOR - EPS) | (ts >= FLOOR - EPS) | (ph >= FLOOR - EPS))
        b = np.round(np.stack([jw[qi, ci], ts[qi, ci], ph[qi, ci]], axis=1) @ weights.T, match.ROUND)
        np.maximum.at(best_all[e], qi, b)
        if entity is not None:
            own = ent_of[ci] == np.asarray(entity[e], dtype=object)[qi]
            np.maximum.at(best_own[e], qi[own], b[own])
    return best_all, best_own


def select(recall: np.ndarray, alert: np.ndarray, weights: np.ndarray, thresholds) -> tuple[int, int]:
    """(weight index, threshold index) by the pre-registered rule."""
    cands = [(i, j) for i in range(len(weights)) for j in range(len(thresholds))
             if alert[i, j] <= prereg.SCREEN_MAX_ALERT_RATE]
    if not cands:
        raise RuntimeError("no (weights, threshold) meets the validation alert-rate cap")
    return min(cands, key=lambda ij: (-recall[ij], alert[ij], -thresholds[ij[1]], tuple(weights[ij[0]])))


def _recall_rows(df: pd.DataFrame, hit: np.ndarray, by: str) -> list[dict]:
    d = df.assign(hit=hit)
    return [{by: k, "queries": int(len(g)), "hits": int(g.hit.sum()), "recall": float(g.hit.mean())}
            for k, g in d.groupby(by, dropna=False)]


def plot_tradeoff(val_rows: pd.DataFrame, chosen: dict, path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter

    w = (val_rows.w_jw == chosen["w_jw"]) & (val_rows.w_ts == chosen["w_ts"]) & (val_rows.w_ph == chosen["w_ph"])
    d = val_rows[w].sort_values("threshold")
    # frontier over every (weights, threshold) pair: best recall at or below each alert rate
    f = val_rows.sort_values(["alert_rate", "alias_recall"], ascending=[True, False])
    f = f[f.alias_recall > f.alias_recall.cummax().shift(fill_value=-1)]
    fig, ax = plt.subplots(figsize=(7.2, 4.4))
    ax.scatter(val_rows.alert_rate, val_rows.alias_recall, s=6, color=INK2, alpha=0.25, edgecolors="none", zorder=1,
               label="every weight x threshold pair")
    ax.step(f.alert_rate, f.alias_recall, where="post", color=INK2, lw=1.2, zorder=2,
            label="best recall at each alert rate")
    ax.plot(d.alert_rate, d.alias_recall, color=BLUE, lw=2, marker="o", ms=5, zorder=3, label="selected weights")
    ax.set_xscale("log")
    for _, r in d.iloc[[0, -1]].iterrows():
        ax.annotate(f"{r.threshold:.2f}", (r.alert_rate, r.alias_recall), textcoords="offset points",
                    xytext=(6, 4), fontsize=8, color=INK2)
    c = d[d.threshold == chosen["threshold"]].iloc[0]
    ax.plot([c.alert_rate], [c.alias_recall], "o", ms=9, color=ORANGE, mec="white", mew=2, zorder=4)
    ax.annotate(f"selected {chosen['threshold']:.2f}", (c.alert_rate, c.alias_recall), textcoords="offset points",
                xytext=(8, -12), fontsize=8, color=INK)
    ax.axvline(prereg.SCREEN_MAX_ALERT_RATE, color=INK2, lw=1, ls="--", zorder=1)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v * 100:g}%"))
    ax.legend(loc="upper left", fontsize=7, frameon=False)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0%}"))
    ax.set_xlabel("synthetic Indian names with an alert (validation)", color=INK2)
    ax.set_ylabel("list aliases found (validation)", color=INK2)
    ax.grid(True, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=INK2)
    ax.set_title(f"Screening threshold trade-off, weights (JW {chosen['w_jw']:.1f}, token-set "
                 f"{chosen['w_ts']:.1f}, phonetic {chosen['w_ph']:.1f})", loc="left", fontsize=10, color=INK)
    fig.text(0.01, 0.01, "Validation half only. Log x axis. Dashed line: 2% alert cap. Labels: threshold. Indian "
             "names are synthetic; aliases from OFAC SDN and UN lists.", fontsize=7, color=INK2)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150, facecolor="white")
    plt.close(fig)


def disclosure(scr: match.Screener, qt: pd.DataFrame, hit: np.ndarray) -> dict:
    """Extra report lines (not targets): queries that cannot or trivially hit under leave-one-name-out."""
    norm_of = dict(zip(scr.names["name_id"], scr.norm))
    by_ent: dict[str, list] = {}
    for nid, e, n in zip(scr.names["name_id"], scr.names["entity_id"], scr.norm):
        by_ent.setdefault(e, []).append((nid, n))
    others = [[n for nid, n in by_ent.get(e, []) if nid != src] for e, src in zip(qt.entity_id, qt.name_id)]
    unwinnable = np.array([(not q) or not o for q, o in zip(qt["query"], others)])
    twin = np.array([v == "original" and norm_of.get(src) in set(o)
                     for v, src, o in zip(qt.variant, qt.name_id, others)])
    orig = (qt.variant == "original").to_numpy()
    keep = orig & ~twin
    return {"unwinnable_queries": int(unwinnable.sum()),
            "original_with_identical_twin": int(twin.sum()),
            "original_recall_without_twins": float(hit[keep].mean()) if keep.any() else None}


def main(rerun: bool = False) -> dict:
    out_json = config.RESULTS_DIR / "screening_test.json"
    log = config.RESULTS_DIR / "test_runs.log"
    already = out_json.exists() or (log.exists() and re.search(r"^screening run:", log.read_text(), re.M))
    if already and not rerun:
        sys.exit("the screening test half was already read (results/test_runs.log); a re-run is a deviation")
    dirty = bool(_git("status", "--porcelain"))
    ents = lists.load_entities(config.LIST_DIR)
    manifest = json.loads((config.LIST_DIR / "lists_manifest.json").read_text())
    for fname, m in manifest.items():
        got = hashlib.sha256((config.LIST_DIR / fname).read_bytes()).hexdigest()
        assert got == m["sha256"], f"{fname} on disk does not match lists_manifest.json"
    scr = match.Screener(ents)
    q = alias_queries(ents)
    indian = names.synth_indian_names()
    ind_val, ind_test = names.split_indian(indian)
    W, T = simplex(), np.array(prereg.SCREEN_THRESHOLDS)

    # ---- validation: every weight vector x threshold
    qv = q[q.split == "val"].reset_index(drop=True)
    _, own_v = best_scores(scr, qv["query"].tolist(), W, qv["entity_id"].tolist(), qv["name_id"].tolist())
    ind_v, _ = best_scores(scr, [normalize(x) for x in ind_val], W)
    recall = (own_v[:, :, None] >= T[None, None, :]).mean(axis=0)
    alert = (ind_v[:, :, None] >= T[None, None, :]).mean(axis=0)
    i, j = select(recall, alert, W, T)
    chosen = {"w_jw": float(W[i, 0]), "w_ts": float(W[i, 1]), "w_ph": float(W[i, 2]), "threshold": float(T[j]),
              "val_alias_recall": float(recall[i, j]), "val_indian_alert_rate": float(alert[i, j])}
    val_rows = pd.DataFrame([{"w_jw": W[a, 0], "w_ts": W[a, 1], "w_ph": W[a, 2], "threshold": T[b],
                              "alias_recall": recall[a, b], "alert_rate": alert[a, b]}
                             for a in range(len(W)) for b in range(len(T))])
    config.RESULTS_DIR.mkdir(exist_ok=True)
    val_rows.round(6).to_csv(config.RESULTS_DIR / "screening_val.csv", index=False)
    plot_tradeoff(val_rows, chosen, config.FIG_DIR / "screening_tradeoff.png")
    del own_v, ind_v

    # ---- THE screening test read (logged first)
    with log.open("a") as f:
        f.write(f"screening run: {datetime.now().isoformat(timespec='seconds')} at commit "
                f"{_git('rev-parse', '--short', 'HEAD')}{' (DIRTY TREE)' if dirty else ''}"
                f"{' -- POST-TEST RE-RUN, report as deviation' if rerun else ''}\n")
    w1, thr = W[i:i + 1], chosen["threshold"]
    qt = q[q.split == "test"].reset_index(drop=True)
    _, own_t = best_scores(scr, qt["query"].tolist(), w1, qt["entity_id"].tolist(), qt["name_id"].tolist())
    hit = own_t[:, 0] >= thr
    ind_norm = [normalize(x) for x in ind_test]
    ind_t, _ = best_scores(scr, ind_norm, w1)
    alerted = ind_t[:, 0] >= thr
    listed = set(scr.norm)
    namesake = np.array([n in listed for n in ind_norm])
    by_variant = _recall_rows(qt, hit, "variant")
    t3, t4 = float(hit.mean()), float(alerted.mean())
    out = {
        "note": "list names are real public sanctions-list entries; Indian names are synthetic "
                "(223 entries, 220 distinct tokens)",
        "lists": {k: {"fetched_at": v["fetched_at"], "sha256": v["sha256"]} for k, v in manifest.items()},
        "names_indexed": len(scr.norm), "entities": int(ents.entity_id.nunique()),
        "selected": chosen,
        "test": {
            "alias_queries": int(len(qt)), "alias_entities": int(qt.entity_id.nunique()),
            "alias_recall_pooled": t3,
            "real_alias_original": next(r for r in by_variant if r["variant"] == "original"),
            "synthetic_variants": [r for r in by_variant if r["variant"] != "original"],
            "by_source": _recall_rows(qt, hit, "source"),
            "by_un_alias_quality": _recall_rows(qt[qt.source == "UN"].fillna({"quality": "primary"}),
                                                hit[qt.source.to_numpy() == "UN"], "quality"),
            "disclosure": disclosure(scr, qt, hit),
            "indian_names": int(len(ind_test)), "indian_alert_rate": t4,
            "indian_alerts": int(alerted.sum()),
            "namesakes": int(namesake.sum()), "namesake_rate": float(namesake.mean()),
            "alert_rate_excluding_namesakes": float(alerted[~namesake].mean()) if (~namesake).any() else None,
        },
        "targets": {
            "T3": {"target": f"alias recall >= {prereg.TARGETS['T3_alias_recall']:.0%}", "value": t3,
                   "hit": t3 >= prereg.TARGETS["T3_alias_recall"]},
            "T4": {"target": f"Indian-name alert rate <= {prereg.TARGETS['T4_indian_alert_rate']:.0%}", "value": t4,
                   "hit": t4 <= prereg.TARGETS["T4_indian_alert_rate"]},
        },
        "caveats": ["synthetic variants are not real-world misspellings",
                    "synthetic names from a vocabulary of 223 entries (220 distinct tokens); "
                    "real-world false-positive rate not measured"],
    }
    out_json.write_text(json.dumps(out, indent=2, default=str))
    return out


if __name__ == "__main__":
    print(json.dumps(main("--rerun" in sys.argv), indent=2, default=str))
