import pandas as pd
import pytest

from aml.screening import match
from aml.screening.normalize import normalize

W = (0.4, 0.4, 0.2)
NAMES = pd.DataFrame({"entity_id": ["E1", "E1", "E2", "E3"], "name_id": [0, 1, 2, 3],
                      "name": ["Rajesh Kumar", "R. Kumar", "ALPHA TRADING CO.", "Mohammed Al-Zorven"]})


def test_diacritics():
    assert normalize("José Núñez") == "jose nunez"


def test_normalize_order():
    assert normalize("Al-Qaida") == "al qaida"                    # connector kept: < 2 other tokens
    assert normalize("Mr. Ahmed bin Zorven") == "ahmed zorven"   # honorific + connector dropped
    assert normalize("Ravi s/o Kumar") == "ravi kumar"
    assert normalize("Mr.") == "" and normalize("-") == ""


def test_empty_after_normalize_no_hits():
    s = match.Screener(NAMES, W, 0.0)
    assert s.screen(["Mr.", "-", ""]).empty
    assert match.blend("Mr.", "Rajesh Kumar", W) == 0.0


def test_token_reorder_matches():
    # token-set and phonetic terms are order-free (Jaro-Winkler is not), so they carry reordering
    assert match.blend("kumar rajesh", "rajesh kumar", (0.0, 0.5, 0.5)) == pytest.approx(1.0)
    assert match.blend("kumar rajesh", "rajesh kumar", W) > match.blend("kumar rajesh", "rakesh sharma", W)


def test_transliteration_variant():
    assert match.blend("mohammed", "muhammad", (0.0, 0.0, 1.0)) == 1.0       # same NYSIIS code
    assert match.blend("mohammed", "muhammad", (1.0, 0.0, 0.0)) >= 0.85      # Jaro-Winkler 0.85


def test_screener_scores_equal_blend():
    s = match.Screener(NAMES, W, 0.5)
    hits = s.screen(["kumar rajesh"])
    got = dict(zip(hits.name_id, hits.score))
    assert got[0] == pytest.approx(match.blend("kumar rajesh", "Rajesh Kumar", W), abs=1e-5)


def test_exclude_self():
    s = match.Screener(NAMES, W, 0.5)
    hits = s.screen(["Rajesh Kumar"], exclude_name_ids=[0])
    assert 0 not in set(hits.name_id)
    assert 0 in set(s.screen(["Rajesh Kumar"]).name_id)


def test_floor_matches_exact_above_floor():
    import numpy as np
    s = match.Screener(NAMES)
    q = ["kumar rajesh", "alpha trading", "muhammad al zorven", "zzz"]
    a = s.components(q)
    b = s.components(q, floor=0.8)
    for x, y in zip(a, b):
        hi = np.maximum.reduce(a) >= 0.8
        assert np.allclose(x[hi], y[hi])


def test_exact_threshold_tie_is_a_hit():
    # token-set ratio 2*9/20 = 0.90 exactly; with weights (0, 1, 0) it must pass threshold 0.90
    from rapidfuzz import fuzz
    assert fuzz.token_set_ratio("abcdefghi", "abcdefghixy") == 90
    names = pd.DataFrame({"entity_id": ["E"], "name_id": [0], "name": ["abcdefghixy"]})
    assert len(match.Screener(names, (0.0, 1.0, 0.0), 0.90).screen(["abcdefghi"])) == 1
