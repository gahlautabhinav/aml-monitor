from aml import prereg
from aml.screening import names, perturb


def test_names_deterministic():
    assert names.synth_indian_names(500, 1) == names.synth_indian_names(500, 1)
    assert names.synth_indian_names(500, 1) != names.synth_indian_names(500, 2)


def test_names_count_forms_and_split():
    full = names.synth_indian_names()
    assert len(full) == prereg.INDIAN_NAMES_N
    forms = [("." in x, len(x.split())) for x in full]
    assert forms.count((True, 2)) == 1000 and forms.count((False, 3)) == 2000 and forms.count((False, 2)) == 7000
    assert all(len(set(x.split()[:2])) == 2 for x in full if len(x.split()) == 3)   # Given2 != Given
    val, test = names.split_indian(full)
    assert len(val) == len(test) == 5000 and val + test == full
    # duplicates are kept by design (223 entries, 220 distinct tokens); report the unique share, not a floor
    assert len(set(full)) / len(full) > 0.5


def test_variants_nonempty_and_differ():
    v = perturb.variants("mohammed ali khan")
    assert v == {"original": "mohammed ali khan", "reorder": "khan ali mohammed",
                 "initials": "m ali khan", "translit": "muhammad ali khan"}
    assert perturb.variants("zorven") == {"original": "zorven"}
    assert perturb.variants("phil phelps")["translit"] == "fil felps"   # every occurrence replaced
