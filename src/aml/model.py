"""LightGBM model A (account-day) and model B (transaction); PREREGISTRATION.md section 5 + v1.1.

Train split only (all positives + NEG_SAMPLE_FRAC of negatives, seed SEED); selection by validation
PR-AUC over prereg.LGBM_GRID. Labels are joined here in Python, never in feature SQL. Never reads test.
Outputs: data/models/model_{a,b}.txt (gitignored), results/models_val.json, results/models_tried.md.
Run: .venv/Scripts/python -m aml.model
"""
import json
from collections.abc import Callable, Iterable

import lightgbm as lgb
import numpy as np
import pandas as pd

from aml import config, db, features, fx, prereg, rules

MODEL_DIR = config.DATA_DIR / "models"
BATCH = 200_000


def neg_sample(df: pd.DataFrame, label_col: str, frac: float, seed: int) -> pd.DataFrame:
    pos = df[df[label_col] == 1]
    neg = df[df[label_col] == 0].sample(frac=frac, random_state=seed)
    return pd.concat([pos, neg]).sort_index()


def pr_auc(y, s) -> float:
    """Average precision (step-wise PR-AUC), ties grouped by score; equals sklearn's average_precision_score."""
    y, s = np.asarray(y, dtype=np.int64), np.asarray(s, dtype=np.float64)
    order = np.argsort(-s, kind="mergesort")
    y, s = y[order], s[order]
    last = np.r_[np.nonzero(np.diff(s))[0], len(s) - 1]
    tp = np.cumsum(y)[last]
    if tp[-1] == 0:
        return 0.0
    prec, rec = tp / (last + 1), tp / tp[-1]
    return float(np.sum(np.diff(np.r_[0.0, rec]) * prec))


def best_f1_threshold(y, s) -> tuple[float, float]:
    """(threshold, F1) maximising F1 when flagging score >= threshold; ties -> higher threshold."""
    y, s = np.asarray(y, dtype=np.int64), np.asarray(s, dtype=np.float64)
    order = np.argsort(-s, kind="mergesort")
    y, s = y[order], s[order]
    last = np.r_[np.nonzero(np.diff(s))[0], len(s) - 1]
    tp = np.cumsum(y)[last]
    f1 = 2 * tp / (last + 1 + y.sum())
    i = int(np.argmax(f1))
    return float(s[last[i]]), float(f1[i])


def _train(train: pd.DataFrame, label_col: str, params: dict, seed: int, categorical) -> lgb.Booster:
    p = {k: v for k, v in params.items() if k != "n_estimators"}
    p.update(seed=seed, deterministic=True, force_row_wise=True, num_threads=config.THREADS)
    x = train.drop(columns=[label_col])
    ds = lgb.Dataset(x, label=train[label_col], categorical_feature=[c for c in categorical if c in x], free_raw_data=True)
    return lgb.train(p, ds, num_boost_round=params["n_estimators"])


def score(booster: lgb.Booster, df: pd.DataFrame) -> pd.Series:
    return pd.Series(booster.predict(df[booster.feature_name()]), index=df.index)


def fit_select(train: pd.DataFrame, val, label_col: str, grid: list[dict], seed: int, categorical=()):
    """Train every config on `train`, pick the highest validation PR-AUC (ties: earlier grid entry).

    `val` is a DataFrame or a zero-arg callable yielding DataFrame batches (large validation sets).
    Returns (booster, params, tried) where tried lists every config with its val PR-AUC.
    """
    boosters = [_train(train, label_col, g, seed, categorical) for g in grid]
    batches: Callable[[], Iterable[pd.DataFrame]] = val if callable(val) else (lambda: [val])
    ys, ss = [], [[] for _ in grid]
    for b in batches():
        ys.append(b[label_col].to_numpy())
        for i, bst in enumerate(boosters):
            ss[i].append(score(bst, b).to_numpy())
    y = np.concatenate(ys)
    tried = [{"config": i, **{k: g[k] for k in ("num_leaves", "learning_rate", "n_estimators")},
              "val_pr_auc": pr_auc(y, np.concatenate(s))} for i, (g, s) in enumerate(zip(grid, ss))]
    best = max(range(len(grid)), key=lambda i: (tried[i]["val_pr_auc"], -i))
    for t in tried:
        t["selected"] = t["config"] == best
    return boosters[best], grid[best], tried


def write_models_tried(path, sections: dict[str, list[dict]], notes: list[str]) -> None:
    lines = ["# Models tried", "",
             "Synthetic data (IBM AMLworld HI-Small). Selection on the validation split only (Sep 7-8),",
             "by PR-AUC over the pre-registered 6-config grid; every config is listed, selected or dropped.", ""]
    for name, tried in sections.items():
        lines += [f"## {name}", "", "| config | num_leaves | learning_rate | n_estimators | val PR-AUC | status |",
                  "|---|---|---|---|---|---|"]
        lines += [f"| {t['config']} | {t['num_leaves']} | {t['learning_rate']} | {t['n_estimators']} | "
                  f"{t['val_pr_auc']:.4f} | {'selected' if t['selected'] else 'dropped'} |" for t in tried]
        lines.append("")
    lines += notes
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---- data access (labels joined in Python) ---------------------------------------------------------

def _split_days(con, split):
    return [r[0] for r in con.execute("SELECT day FROM days WHERE split = ? ORDER BY 1", [split]).fetchall()]


def acct_frame(con, split: str, keys: pd.DataFrame | None = None) -> pd.DataFrame:
    """Model A rows of a split with label `y` (acct has a laundering tx that day)."""
    days = _split_days(con, split)
    cols = ", ".join(features.ACCT_FEATURES)
    if keys is None:
        df = con.execute(f"SELECT acct, day, {cols} FROM feat_acct_day WHERE day BETWEEN ? AND ?",
                         [days[0], days[-1]]).df()
    else:
        con.register("_keys", keys[["acct", "day"]])
        df = con.execute(f"SELECT f.acct, f.day, {cols} FROM feat_acct_day f JOIN _keys k USING (acct, day)").df()
        con.unregister("_keys")
    pos = con.execute("SELECT acct, day, 1 AS y FROM acct_launder_day WHERE day BETWEEN ? AND ?",
                      [days[0], days[-1]]).df()
    df = df.merge(pos, on=["acct", "day"], how="left")
    df["y"] = df["y"].fillna(0).astype(np.int8)
    return df.sort_values(["day", "acct"], kind="stable").reset_index(drop=True)


def txn_labels(con, split: str) -> pd.DataFrame:
    days = _split_days(con, split)
    return con.execute("""SELECT tx_id, CAST(l.is_laundering AS TINYINT) AS y FROM tx JOIN tx_label l USING (tx_id)
                          WHERE tx.day BETWEEN ? AND ? ORDER BY tx_id""", [days[0], days[-1]]).df()


def txn_batches(con, split: str, ids: pd.Series | None = None) -> Callable[[], Iterable[pd.DataFrame]]:
    """Model B rows (feat_txn + label y), streamed in batches ordered by tx_id."""
    lab = txn_labels(con, split).set_index("tx_id")["y"]
    if ids is not None:
        lab = lab.loc[ids.sort_values()]
    cols = ", ".join(features.TXN_FEATURES)

    def gen():
        con.register("_ids", pd.DataFrame({"tx_id": lab.index.to_numpy()}))
        reader = con.execute(f"SELECT f.tx_id, {cols} FROM feat_txn f JOIN _ids USING (tx_id) ORDER BY tx_id") \
                    .fetch_record_batch(BATCH)
        for rb in reader:
            b = rb.to_pandas().set_index("tx_id")
            b["y"] = lab.loc[b.index].to_numpy()
            yield b
        con.unregister("_ids")
    return gen


def rebuild(con) -> None:
    """fx -> rule_hits -> features, always fresh (all deterministic)."""
    fx.build_fx(con)
    rules.run_rules(con)
    features.build_features(con)


def main() -> dict:
    con = db.connect()
    rebuild(con)
    seed = prereg.SEED

    # Model A
    keys = con.execute("""SELECT acct, day FROM feat_acct_day JOIN days USING (day)
                                            WHERE split = 'train'""").df()
    pos = con.execute("""SELECT acct, day, 1 AS y FROM acct_launder_day JOIN days USING (day)
                         WHERE split = 'train'""").df()
    keys = keys.merge(pos, on=["acct", "day"], how="left").fillna({"y": 0}).astype({"y": np.int8})
    keys = neg_sample(keys.sort_values(["day", "acct"]).reset_index(drop=True), "y", prereg.NEG_SAMPLE_FRAC, seed)
    train_a = acct_frame(con, "train", keys)
    val_a = acct_frame(con, "val")
    feats_a = features.ACCT_FEATURES
    bst_a, params_a, tried_a = fit_select(train_a[feats_a + ["y"]], val_a[feats_a + ["y"]], "y",
                                          prereg.LGBM_GRID, seed)
    n_a = {"train_rows": len(train_a), "train_pos": int(train_a.y.sum()), "val_rows": len(val_a),
           "val_pos": int(val_a.y.sum())}
    del train_a, val_a

    # Model B
    lab = txn_labels(con, "train")
    ids = neg_sample(lab, "y", prereg.NEG_SAMPLE_FRAC, seed)["tx_id"]
    train_b = pd.concat(list(txn_batches(con, "train", ids)()))
    feats_b = features.TXN_FEATURES
    bst_b, params_b, tried_b = fit_select(train_b[feats_b + ["y"]], txn_batches(con, "val"), "y",
                                          prereg.LGBM_GRID, seed, categorical=features.CATEGORICAL)
    n_b = {"train_rows": len(train_b), "train_pos": int(train_b.y.sum())}
    del train_b
    ys, ss = [], []
    for b in txn_batches(con, "val")():
        ys.append(b["y"].to_numpy())
        ss.append(score(bst_b, b).to_numpy())
    thr_b, f1_b = best_f1_threshold(np.concatenate(ys), np.concatenate(ss))
    n_b.update(val_rows=int(sum(map(len, ys))), val_pos=int(sum(y.sum() for y in ys)))

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    bst_a.save_model(str(MODEL_DIR / "model_a.txt"))
    bst_b.save_model(str(MODEL_DIR / "model_b.txt"))
    out = {"note": "synthetic data (IBM AMLworld HI-Small); validation only",
           "model_a": {"params": params_a, "tried": tried_a, **n_a},
           "model_b": {"params": params_b, "tried": tried_b, **n_b,
                       "txn_threshold": thr_b, "val_f1_at_threshold": f1_b}}
    config.RESULTS_DIR.mkdir(exist_ok=True)
    (config.RESULTS_DIR / "models_val.json").write_text(json.dumps(out, indent=2))
    write_models_tried(config.RESULTS_DIR / "models_tried.md",
                       {"Model A: account-day (headline)": tried_a, "Model B: transaction": tried_b},
                       [f"Model B transaction threshold (max validation F1): {thr_b:.6f} (val F1 {f1_b:.4f}).",
                        "No other model family was tried."])
    return out


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
