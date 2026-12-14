from aml import tune

GRIDS = {"A": (3, 2, 1), "B": (3, 2, 1), "C": (3, 2, 1)}
VOL = {None: 0.0, 3: 1.0, 2: 2.0, 1: 4.0}
REC = {None: 0.0, 3: 0.1, 2: 0.2, 1: 0.3}


def _eval(state):
    return sum(REC[v] for v in state.values()), sum(VOL[v] for v in state.values())


def test_search_respects_budget():
    assert _eval({r: 1 for r in GRIDS})[1] > 5  # loosest combination is over budget
    best = tune.coordinate_search(GRIDS, _eval, budget=5.0)
    rec, vol = _eval(best)
    assert vol <= 5.0 and rec > 0


def test_search_can_turn_rule_off():
    grids = {**GRIDS, "Z": (3, 2, 1)}

    def ev(state):
        rec, vol = _eval({k: v for k, v in state.items() if k != "Z"})
        return rec, vol + VOL[state["Z"]]  # Z adds volume, never recall

    assert tune.coordinate_search(grids, ev, budget=5.0)["Z"] is None


def test_search_deterministic():
    assert tune.coordinate_search(GRIDS, _eval, 5.0) == tune.coordinate_search(GRIDS, _eval, 5.0)


def test_tie_prefers_lower_volume_then_stricter():
    grids = {"A": (3, 2, 1)}
    # all values give the same recall; 3 and 2 same volume -> stricter (3) wins over 2; 1 has more volume
    ev = lambda s: (0.5 if s["A"] is not None else 0.0, {None: 0, 3: 1, 2: 1, 1: 2}[s["A"]])  # noqa: E731
    assert tune.coordinate_search(grids, ev, 10.0) == {"A": 3}


def test_none_recall_treated_as_worst():
    grids = {"A": (1,)}
    ev = lambda s: (None, 0.0) if s["A"] is None else (0.0, 1.0)  # noqa: E731
    assert tune.coordinate_search(grids, ev, 10.0) == {"A": 1}
