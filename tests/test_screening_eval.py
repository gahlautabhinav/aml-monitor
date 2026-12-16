import numpy as np
import pandas as pd
import pytest

from aml.screening import eval as sev
from aml.screening import match

NAMES = pd.DataFrame({"entity_id": ["E1", "E1", "E2", "E3"], "name_id": [0, 1, 2, 3],
                      "name": ["Rajesh Kumar", "Rajesh Kumaar", "ALPHA TRADING CO.", "Mohammed Zorven"]})


def test_simplex_has_66_points():
    w = sev.simplex()
    assert len(w) == 66 and np.allclose(w.sum(axis=1), 1)


def test_best_scores_match_blend_and_exclusion():
    s = match.Screener(NAMES)
    w = np.array([[0.4, 0.4, 0.2], [0.0, 1.0, 0.0]])
    q = ["rajesh kumar", "muhammad zorven"]
    best_all, best_own = sev.best_scores(s, q, w, ["E1", "E3"], [0, None])
    # query 0 excludes its own name 0, so its best own-entity score is against name 1
    assert best_own[0, 0] == pytest.approx(match.blend("rajesh kumar", "Rajesh Kumaar", w[0]), abs=1e-6)
    assert best_all[1, 0] == pytest.approx(match.blend("muhammad zorven", "Mohammed Zorven", w[0]), abs=1e-6)


def test_select_tie_breaks():
    w = sev.simplex()[:2]
    t = [0.8, 0.9]
    recall = np.array([[0.5, 0.5], [0.5, 0.4]])
    alert = np.array([[0.01, 0.01], [0.005, 0.03]])
    assert sev.select(recall, alert, w, t) == (1, 0)          # equal recall -> lower alert rate
    alert2 = np.array([[0.01, 0.01], [0.01, 0.01]])
    assert sev.select(recall, alert2, w, t) == (0, 1)         # then higher threshold


def test_entity_split_is_hash_parity():
    assert sev.entity_split("OFAC:36") in ("val", "test")
    assert sev.entity_split("OFAC:36") == sev.entity_split("OFAC:36")


def test_disclosure_counts_twins_and_unwinnable():
    names = pd.DataFrame({"entity_id": ["A", "A", "B", "B"], "name_id": [0, 1, 2, 3],
                          "name": ["Zed Corp", "ZED CORP.", "Solo Name", "-"]})
    s = match.Screener(names)
    qt = pd.DataFrame({"entity_id": ["A", "B"], "name_id": [0, 2], "variant": ["original", "original"],
                       "query": ["zed corp", "solo name"]})
    d = sev.disclosure(s, qt, np.array([True, False]))
    assert d == {"unwinnable_queries": 1, "original_with_identical_twin": 1, "original_recall_without_twins": 0.0}
