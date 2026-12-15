import numpy as np
import pandas as pd
import pytest

from aml import model, prereg


def _toy(n=3000, seed=0):
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(n, 3)).astype(np.float32)
    y = (x[:, 0] + 0.5 * rng.normal(size=n) > 1.5).astype(np.int8)
    return pd.DataFrame({"a": x[:, 0], "b": x[:, 1], "c": x[:, 2], "y": y})


def test_neg_sample_keeps_positives():
    df = _toy()
    s = model.neg_sample(df, "y", 0.1, prereg.SEED)
    assert s.y.sum() == df.y.sum()
    assert abs((s.y == 0).sum() - 0.1 * (df.y == 0).sum()) <= 1
    assert s.equals(model.neg_sample(df, "y", 0.1, prereg.SEED))


def test_pr_auc_matches_definition():
    y, s = np.array([1, 0, 1, 0, 1]), np.array([0.9, 0.8, 0.8, 0.3, 0.1])
    # thresholds 0.9 (P1 R1/3), 0.8 (P2/3 R2/3), 0.3 (P2/4 R2/3), 0.1 (P3/5 R1)
    assert model.pr_auc(y, s) == pytest.approx(1 / 3 * 1 + 1 / 3 * 2 / 3 + 1 / 3 * 3 / 5)


def test_best_f1_threshold():
    thr, f1 = model.best_f1_threshold([1, 1, 0, 0], [0.9, 0.8, 0.7, 0.1])
    assert thr == 0.8 and f1 == 1.0


def test_fit_select_deterministic_and_batched():
    grid = [{**g, "n_estimators": 20, "min_child_samples": 20} for g in prereg.LGBM_GRID[:2]]
    tr, va = _toy(seed=1), _toy(seed=2)
    b1, p1, t1 = model.fit_select(tr, va, "y", grid, prereg.SEED)
    b2, p2, t2 = model.fit_select(tr, lambda: [va.iloc[:1000], va.iloc[1000:]], "y", grid, prereg.SEED)
    assert p1 == p2 and [t["val_pr_auc"] for t in t1] == pytest.approx([t["val_pr_auc"] for t in t2])
    assert np.array_equal(model.score(b1, va).to_numpy(), model.score(b2, va).to_numpy())
    assert sum(t["selected"] for t in t1) == 1 and len(t1) == len(grid)


def test_models_tried_written(tmp_path):
    tried = [{"config": i, "num_leaves": g["num_leaves"], "learning_rate": g["learning_rate"],
              "n_estimators": g["n_estimators"], "val_pr_auc": 0.1 * i, "selected": i == 2}
             for i, g in enumerate(prereg.LGBM_GRID)]
    p = tmp_path / "m.md"
    model.write_models_tried(p, {"Model A": tried}, ["note"])
    rows = [l for l in p.read_text().splitlines() if l.startswith("| ") and l[2].isdigit()]
    assert len(rows) == len(prereg.LGBM_GRID) and sum("selected" in r for r in rows) == 1
