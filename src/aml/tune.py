"""Rule-threshold tuning under an alert budget (PREREGISTRATION.md section 4)."""
from typing import Callable


def coordinate_search(grids: dict[str, tuple], evaluate: Callable[[dict], tuple], budget: float,
                      max_passes: int = 5) -> dict:
    """Coordinate search from all-off.

    For each rule in `grids` order, try None (off) and each grid value (ordered strict -> loose),
    keep the one with the highest recall subject to volume <= budget; ties -> lower volume, then
    the stricter value (off is strictest). Passes repeat until nothing changes.
    `evaluate(state) -> (recall | None, volume_per_1k)`; None recall counts as worst.
    """
    state = {r: None for r in grids}
    cache: dict = {}

    def ev(s):
        key = tuple(sorted(s.items()))
        if key not in cache:
            cache[key] = evaluate(dict(s))
        return cache[key]

    for _ in range(max_passes):
        changed = False
        for r, grid in grids.items():
            best_key, best_v = None, state[r]
            for rank, v in enumerate((None, *grid)):
                rec, vol = ev({**state, r: v})
                if vol is None or vol > budget:
                    continue
                key = (-1.0 if rec is None else rec, -vol, -rank)
                if best_key is None or key > best_key:
                    best_key, best_v = key, v
            if best_v != state[r]:
                state[r], changed = best_v, True
        if not changed:
            break
    return state
