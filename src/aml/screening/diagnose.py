"""Validation-only diagnostics for the selected screener (not pre-registered; reads no test data).

1. Why alias queries miss: per validation query at the selected (weights, threshold), against the other names
   of its own entity: hit / "different" (every component < 0.80) / "token_subset" (token-set = 1.0, i.e. one name's tokens
   contain the other's, yet the blend misses) / "one_term_ge_0.90" (any term >= 0.90, JW included, token-set < 1.0) /
   "partial" (the rest).
2. Where Indian-name alerts land: validation alerts per name token (tokens in >= 20 validation names), and the
   share of alerted names that hold one of the top tokens.
3. Overlap of the Indian test half with the validation half (names only; no screening).
Writes results/screening_val_diagnostics.json. Run: .venv/Scripts/python -m aml.screening.diagnose
"""
import json
from collections import Counter

import numpy as np

from aml import config
from aml.screening import eval as sev
from aml.screening import lists, match, names
from aml.screening.normalize import normalize

def main() -> dict:
    sel = json.loads((config.RESULTS_DIR / "screening_test.json").read_text())["selected"]
    w, thr = np.array([sel["w_jw"], sel["w_ts"], sel["w_ph"]]), sel["threshold"]
    ents = lists.load_entities(config.LIST_DIR)
    scr = match.Screener(ents, w, thr)
    q = sev.alias_queries(ents)
    qv = q[q.split == "val"].reset_index(drop=True)
    pos_by_ent: dict[str, list[int]] = {}
    for i, e in enumerate(scr.names["entity_id"]):
        pos_by_ent.setdefault(e, []).append(i)
    kind_of = dict(zip(scr.names["entity_id"], scr.names["kind"]))
    cat, examples = [], []
    for s in range(0, len(qv), match.BATCH):
        b = qv.iloc[s:s + match.BATCH]
        jw, ts, ph = scr.components(b["query"].tolist(), floor=sev.FLOOR)
        for i, r in enumerate(b.itertuples()):
            cols = [c for c in pos_by_ent.get(r.entity_id, []) if c != scr.pos_of_name_id.get(r.name_id)]
            if not r.query or not cols:
                cat.append("unwinnable")
                continue
            comp = np.stack([jw[i, cols], ts[i, cols], ph[i, cols]])
            best = np.round(w @ comp, match.ROUND).max()
            top = comp.max()
            c = ("hit" if best >= thr else "different" if top < sev.FLOOR
                 else "token_subset" if comp[1].max() >= 1 - sev.EPS else "one_term_ge_0.90" if top >= 0.9 else "partial")
            cat.append(c)
            if c == "one_term_ge_0.90" and r.variant == "original" and kind_of[r.entity_id] == "entity" \
                    and len(examples) < 5:
                j = int(comp.max(axis=0).argmax())
                examples.append({"query": r.query, "closest_same_entity_name": scr.norm[cols[j]],
                                 "blend_with_that_name": float(np.round(w @ comp[:, j], match.ROUND))})
    qv = qv.assign(cat=cat)

    def shares(d):
        return {k: round(float(v), 4) for k, v in d["cat"].value_counts(normalize=True).items()}

    ind_val, ind_test = names.split_indian(names.synth_indian_names())
    nv = [normalize(x) for x in ind_val]
    best_all, _ = sev.best_scores(scr, nv, w[None, :])
    alerted = best_all[:, 0] >= thr
    tok_n = Counter(t for n in nv for t in set(n.split()))
    tok_a = Counter(t for n, a in zip(nv, alerted) if a for t in set(n.split()))
    by_tok = sorted(({"token": t, "names": tok_n[t], "alerts": tok_a[t], "alert_rate": round(tok_a[t] / tok_n[t], 4)}
                     for t in tok_n if tok_n[t] >= 20), key=lambda r: -r["alerts"])
    top5 = {r["token"] for r in by_tok[:5]}
    cover = sum(1 for n, a in zip(nv, alerted) if a and top5 & set(n.split()))
    val_set = set(ind_val)
    out = {
        "note": "validation only, selected screener; not pre-registered. Indian names are synthetic.",
        "selected": sel,
        "alias_misses": {"queries": len(qv), "all": shares(qv), "original_only": shares(qv[qv.variant == "original"]),
                         "one_term_ge_0.90_examples_entities": examples},
        "indian_alerts": {"names": len(nv), "alerts": int(alerted.sum()), "top_tokens": by_tok[:10],
                          "alerted_names_with_a_top5_token": cover},
        "indian_test_overlap": {"test_names": len(ind_test), "test_unique": len(set(ind_test)),
                                "test_names_also_in_val": round(float(np.mean([n in val_set for n in ind_test])), 4)},
    }
    (config.RESULTS_DIR / "screening_val_diagnostics.json").write_text(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
