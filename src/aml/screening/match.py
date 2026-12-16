"""Blended fuzzy matcher: w_jw * Jaro-Winkler + w_ts * token-set ratio + w_ph * Jaccard(NYSIIS token codes).

All on normalised strings; an empty string never matches. Screener scores queries against the whole
name table in batches of BATCH (ponytail: batch bounds RAM to 3 float64 matrices of BATCH x n_names,
about 70 MB each for 43k names). The phonetic term is computed for every pair at once from an inverted
index of NYSIIS codes (bincount of postings). With `floor`, token-set is pruned by score_cutoff and made
exact again wherever a blend could reach the floor. Scores are float64 rounded to ROUND decimals before
any `>= threshold` test, so a blend that equals a threshold counts as a hit.
"""
import jellyfish
import numpy as np
import pandas as pd
from rapidfuzz import fuzz, process
from rapidfuzz.distance import JaroWinkler

from aml.screening.normalize import normalize

BATCH = 200
WORKERS = 8  # ponytail: cdist threads; results do not depend on it
ROUND = 9


def codes(norm: str) -> frozenset:
    return frozenset(jellyfish.nysiis(t) for t in norm.split())


def blend(q: str, c: str, weights) -> float:
    q, c = normalize(q), normalize(c)
    if not q or not c:
        return 0.0
    a, b = codes(q), codes(c)
    ph = len(a & b) / len(a | b)
    w_jw, w_ts, w_ph = weights
    return w_jw * JaroWinkler.normalized_similarity(q, c) + w_ts * fuzz.token_set_ratio(q, c) / 100 + w_ph * ph


class Screener:
    def __init__(self, names_df: pd.DataFrame, weights=(1 / 3, 1 / 3, 1 / 3), threshold: float = 0.9):
        self.weights, self.threshold = np.asarray(weights, dtype=np.float64), threshold
        norm = names_df["name"].map(normalize)
        keep = norm.str.len() > 0                      # an empty normalised name is never indexed
        self.names = names_df.loc[keep].reset_index(drop=True).assign(norm=norm[keep].to_numpy())
        self.norm = self.names["norm"].tolist()
        self.pos_of_name_id = dict(zip(self.names["name_id"], range(len(self.names))))
        sets = [codes(s) for s in self.norm]
        self.sizes = np.array([len(s) for s in sets], dtype=np.float64)
        post: dict[str, list[int]] = {}
        for i, s in enumerate(sets):
            for c in s:
                post.setdefault(c, []).append(i)
        self.post = {c: np.array(v, dtype=np.int64) for c, v in post.items()}

    def components(self, qnorm: list[str], exclude_pos=None, floor: float | None = None):
        """(jw, ts, ph) float64 matrices, len(qnorm) x n_names; empty queries and excluded pairs are -1,
        so they stay below every threshold >= 0 for any weights on the simplex.

        floor: if given, token-set is exact only where it matters for thresholds >= floor: computed with
        score_cutoff, then recomputed exactly for pairs that jw or ph already lift to >= floor. A pair with all
        three terms < floor has every simplex blend < floor, so its (inexact) values never reach a threshold.
        """
        kw = {"dtype": np.float64, "workers": WORKERS, "processor": None}
        jw = process.cdist(qnorm, self.norm, scorer=JaroWinkler.normalized_similarity, **kw)
        cut = {} if floor is None else {"score_cutoff": 100 * floor}
        ts = process.cdist(qnorm, self.norm, scorer=fuzz.token_set_ratio, **kw, **cut) / 100.0
        ph = np.zeros_like(jw)
        n = len(self.norm)
        for i, q in enumerate(qnorm):
            qc = [c for c in codes(q) if c in self.post] if q else []
            if qc:
                shared = np.bincount(np.concatenate([self.post[c] for c in qc]), minlength=n).astype(np.float64)
                ph[i] = shared / (len(codes(q)) + self.sizes - shared)
        if floor is not None:
            lo = floor - 10 ** -ROUND
            qi, ci = np.nonzero((ts < lo) & ((jw >= lo) | (ph >= lo)))
            for i, c in zip(qi, ci):
                ts[i, c] = fuzz.token_set_ratio(qnorm[i], self.norm[c]) / 100
        for i, q in enumerate(qnorm):
            if not q:
                jw[i] = ts[i] = ph[i] = -1
        if exclude_pos is not None:
            rows = [i for i, p in enumerate(exclude_pos) if p is not None]
            cols = [exclude_pos[i] for i in rows]
            jw[rows, cols] = ts[rows, cols] = ph[rows, cols] = -1
        return jw, ts, ph

    def screen(self, queries: list[str], exclude_name_ids=None) -> pd.DataFrame:
        out = []
        w = self.weights
        for s in range(0, len(queries), BATCH):
            qn = [normalize(q) for q in queries[s:s + BATCH]]
            ex = None if exclude_name_ids is None else \
                [self.pos_of_name_id.get(x) if x is not None else None for x in exclude_name_ids[s:s + BATCH]]
            jw, ts, ph = self.components(qn, ex)
            score = np.round(w[0] * jw + w[1] * ts + w[2] * ph, ROUND)
            qi, ci = np.nonzero(score >= self.threshold)
            out.append(pd.DataFrame({"query_idx": qi + s, "entity_id": self.names["entity_id"].to_numpy()[ci],
                                     "name_id": self.names["name_id"].to_numpy()[ci], "score": score[qi, ci]}))
        return pd.concat(out, ignore_index=True) if out else \
            pd.DataFrame(columns=["query_idx", "entity_id", "name_id", "score"])
