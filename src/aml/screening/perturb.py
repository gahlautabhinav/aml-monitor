"""Deterministic alias-query variants (PREREGISTRATION.md section 6, T3). No randomness."""
from aml import prereg


def variants(norm_name: str) -> dict[str, str]:
    """original; reorder and initials for >= 2 tokens; translit = first TRANSLIT_RULES source found, all replaced."""
    toks = norm_name.split()
    out = {"original": norm_name}
    if len(toks) >= 2:
        out["reorder"] = " ".join(reversed(toks))
        out["initials"] = " ".join([toks[0][0]] + toks[1:])
    for src, dst in prereg.TRANSLIT_RULES:
        if src in norm_name:
            out["translit"] = norm_name.replace(src, dst)
            break
    return out
