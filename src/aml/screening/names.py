"""Synthetic Indian names for the screening false-positive set (PREREGISTRATION.md section 6, T4).

Tokens come from the in-repo public-frequency lists (src/aml/screening/data); no person records.
"""
import random
from pathlib import Path

from aml import prereg

DATA = Path(__file__).parent / "data"


def _tokens(fname: str) -> list[str]:
    lines = (DATA / fname).read_text(encoding="utf-8").splitlines()
    return [t.strip() for t in lines if t.strip() and not t.startswith("#")]


def synth_indian_names(n: int = prereg.INDIAN_NAMES_N, seed: int = prereg.SEED) -> list[str]:
    """Pre-registered counts per form when n == INDIAN_NAMES_N (else scaled), generated in order, then shuffled."""
    given, sur = _tokens("indian_given.txt"), _tokens("indian_surnames.txt")
    c = prereg.INDIAN_FORM_COUNTS
    k1 = round(c["given_surname"] * n / prereg.INDIAN_NAMES_N)
    k2 = round(c["given_given2_surname"] * n / prereg.INDIAN_NAMES_N)
    k3 = n - k1 - k2
    rng = random.Random(seed)
    out = [f"{rng.choice(given)} {rng.choice(sur)}" for _ in range(k1)]
    for _ in range(k2):
        g, g2 = rng.choice(given), rng.choice(given)
        while g2 == g:
            g2 = rng.choice(given)
        out.append(f"{g} {g2} {rng.choice(sur)}")
    out += [f"{rng.choice(given)[0]}. {rng.choice(sur)}" for _ in range(k3)]
    rng.shuffle(out)
    return out


def split_indian(names: list[str]) -> tuple[list[str], list[str]]:
    half = len(names) // 2
    return names[:half], names[half:]
