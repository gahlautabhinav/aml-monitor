"""Name normalisation, in the order pinned by PREREGISTRATION.md section 6.

Never uses prereg.TRANSLIT_RULES (those only build test variants; reusing them here would leak).
"""
import re
import unicodedata

from aml import prereg

_SO = re.compile(r"\b[sdw]/o\b")
_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def normalize(name: str) -> str:
    s = unicodedata.normalize("NFKD", name or "")
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).casefold()   # 1
    s = _SO.sub(" ", s)                                                         # 2
    toks = _NON_ALNUM.sub(" ", s).split()                                       # 3
    toks = [t for t in toks if t not in prereg.HONORIFICS]                      # 4
    rest = [t for t in toks if t not in prereg.CONNECTORS]
    if len(rest) >= 2:                                                          # 5
        toks = rest
    return " ".join(toks)
