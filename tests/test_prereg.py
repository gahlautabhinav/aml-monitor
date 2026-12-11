from datetime import date, timedelta

from aml import prereg


def test_splits_contiguous_and_ordered():
    spans = [tuple(map(date.fromisoformat, prereg.SPLITS[s])) for s in ("train", "val", "test")]
    for (lo, hi), (nlo, _) in zip(spans, spans[1:]):
        assert lo <= hi and nlo == hi + timedelta(days=1)


def test_rule_grids_strict_to_loose():
    assert set(prereg.RULE_GRIDS) == {f"R{i}" for i in range(1, 8)}
    for grid in prereg.RULE_GRIDS.values():
        assert list(grid) == sorted(grid, reverse=True) and len(set(grid)) == len(grid)


def test_model_and_screen_grids():
    assert len(prereg.LGBM_GRID) == 6
    assert prereg.SCREEN_THRESHOLDS[0] == 0.80 and prereg.SCREEN_THRESHOLDS[-1] == 0.98
    assert prereg.BUDGET_PER_1K in prereg.BUDGET_CURVE
