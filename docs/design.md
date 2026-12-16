# Design notes

All data is synthetic (IBM AMLworld HI-Small). The binding choices, with their exact parameters, are in [PREREGISTRATION.md](../PREREGISTRATION.md), [PREREGISTRATION_v1.1.md](../PREREGISTRATION_v1.1.md) and `src/aml/prereg.py`. This note explains why they were made.

## Approach: SQL-first

| Option | Trade-off | Verdict |
|---|---|---|
| **SQL-first:** DuckDB holds the rules and the past-only window features; LightGBM is trained on the feature table; NetworkX is used only for small per-case ego-graphs | Peak RAM stays bounded on a laptop, there is one SQL dialect, and each feature's time window is a visible clause. Whole-graph metrics such as PageRank are given up. | Chosen |
| Graph-first in pandas + NetworkX | Richer graph metrics, but 5M edges need several GB, and staying leak-free means rebuilding the graph per window | Dropped (memory) |
| GNN, as in the dataset paper | Strongest published scores, but needs a GPU stack and moves the project away from monitoring analytics | Dropped (off-goal) |

DuckDB was preferred to SQLite, which is weak at windowed SQL over 5M rows, and to Postgres, which would need a server and CI service containers.

## Evaluation unit and split

- **Unit.** An alert is an (account, day), because that is what an analyst works on. It is a true positive if the account has a laundering transaction in the 3 days ending that day. Account recall is the share of laundering-involved accounts that get at least one true-positive alert. A transaction-level table (minority-class F1) is kept for comparison with the dataset paper, labelled not directly comparable because the split differs.
- **Split.** Time-based on day boundaries: train Sep 1–6, validation Sep 7–8, test Sep 9–18. All tuning (rule thresholds, model configs, screening weights) uses validation. Each test split was read once, and the reads are logged.
- **Tail.** Sep 11–18 is almost all laundering, a generator artefact. It stays in the headline numbers, so nothing is cherry-picked, and a Sep 9–10 "core" view is reported beside the headline test numbers.

## Alert budget and a fair baseline

- **Budget.** Volume is pooled per split as alerts per 1,000 active account-days. A per-day budget would round the thin tail days down to zero alerts.
- **Suppression.** After an alert, the same account cannot alert again for the next 2 days. This applies to rules and models alike, and stops one account being counted again and again.
- **Strongest fair rules.** Each rule has one tuned threshold from a pre-declared grid, or "off". A coordinate search on validation maximises account recall within the budget. If the search switches a rule off, that is reported rather than overridden; at B = 5 it switched off R4, R5 and R7.
- **Equal budget on test.** On each test day, model A raises exactly as many alerts as the rules did, ranked by score after suppression. The comparison is therefore at the rules' realised volume, not at a rescaled one.

## Rule library

Each rule is one SQL file in `sql/rules/`. It returns (account, day, rule, score, evidence transaction ids). The evidence ids are what the case narrative cites.

| Rule | Logic | Typologies it targets | Why this form |
|---|---|---|---|
| R1 structuring | Count of payments of $9,000–9,999 in the window | none in the pattern file; standard red flag | Just-under-threshold payments are the classic structuring signal. The count is tuned and the band is fixed. |
| R2 rapid movement | In→out pairs on a pass-through account: out within 24 h of in, out/in in [0.8, 1.0], in ≥ $1,000 | stack, scatter-gather | Layering through mule accounts shows up as money that leaves almost as soon as it arrives. |
| R3 fan-in | Distinct senders in the window | fan-in, gather-scatter | Collection accounts receive from many parties. |
| R4 fan-out | Distinct receivers in the window | fan-out, scatter-gather | Distribution accounts pay many parties. |
| R5 high-risk corridor | USD sum on the day of payments that are Bitcoin, cross-currency, or to a FATF-listed country | risk-based | A risk-based rule. The FATF list has no overlap with the dataset's bank countries, so its geography part is empty by construction, and that is reported. |
| R6 round-trip | Smallest hop amount of a time-ordered cycle of 2–4 hops back to the account | cycle | Funds that return to their origin are a strong layering signal. Hop order is enforced so that coincidental cycles are excluded. |
| R7 bipartite burst | Number of other senders that share ≥ 2 receivers with this sender | bipartite | Many-to-many transfers between small sets of accounts. Receivers with more than 50 senders are ignored, so that merchants and other hubs do not dominate. |

**Amounts.** Amounts are converted to USD at rates implied by the dataset's own cross-currency rows. External FX rates would misstate synthetic amounts. A currency with no implied rate fails loudly.

## Features and models

- **Features.** Account-day features over windows of 1, 3 and 7 days ending at day d: counts, USD sums and maxima, distinct counterparties, cash/Bitcoin/cross-currency shares, in→out turnaround and receiver concentration. Two are derived from rule scores: R6's cycle amount and R2's pair count.
- **Model B features.** The transaction's own fields plus the sender's and receiver's account-day features as of d − 1.
- **Leakage guard.**
  - Feature SQL never reads a label table, and a static test enforces this.
  - A second test checks that adding future transactions leaves earlier features unchanged.
  - Every feature's window is documented in `src/aml/features.py`.
- **Training and selection.** LightGBM is trained on the train split with all positives and 10% of negatives (fixed seed). The config is chosen by validation PR-AUC over a 6-config grid, and every config tried is listed in `results/models_tried.md`.

## Screening

- **Normalisation.** Diacritics stripped, casefolded, s/o d/o w/o removed, punctuation dropped, honorifics dropped. Connectors (bin, ibn, al and similar) are dropped only when at least two other tokens remain, so "Al-Qaida" stays "al qaida".
- **Score.** A weighted blend of three views of similarity:
  - Jaro-Winkler, for spelling;
  - token-set ratio, for word order and subsets;
  - NYSIIS phonetic-code overlap, for transliteration.
  The weights and threshold are tuned on validation.
- **Alias recall, leave-one-name-out.** A query cannot find its own index entry, so it must reach another name of the same entity. Synthetic variants (reordered, initials, transliterated) are reported separately from the real aliases.
- **False-alert cap.** The validation alert rate on synthetic common Indian names must stay at 2% or less. Exact namesakes count as alerts, and they are also reported on a separate line.
- **What the result shows.** Under a 2% cap on short, common names, a character-level term costs more false alerts than it buys recall, and many listed aliases are entirely different names (acronyms, former names, unrelated aliases). Alias recall of 90% was not reachable under that cap. The miss and its breakdown are in the README.

## Case workflow

- **States.** open → in_review → approved (escalate) or rejected (false positive). A case can return from in_review to open. Every transition needs an analyst name and is written to the audit log.
- **Audit trail.** Append-only: SQLite triggers abort any UPDATE or DELETE on `audit_log`.
- **Narrative.** A deterministic template that cites only facts computed from the alert and its evidence transactions. There is no LLM path. An edited narrative is stored with origin `analyst_edit`, so a drafted text can always be told apart from an edited one.
- **MIS.** Dispositions come only from recorded analyst clicks; there is no simulated analyst. Precision by rule is shown separately and labelled as ground truth from synthetic labels, not analyst decisions.

## Reproducibility

- **Numbers.** Every README number is a marker filled from `results/metrics.json`, which `python -m aml.eval` builds from the committed result files. A test fails if the README drifts from the results.
- **Tests.** They run on a small in-repo synthetic fixture, so CI never downloads the dataset or the lists.
- **Data.** Datasets and lists are fetched by script and checked by sha256. They are not committed.
