# Pre-registration v1: aml-monitor

**Frozen at git tag `prereg-v1`.** The same choices, in machine-readable form, are in `src/aml/prereg.py`. Any change made after the tag is reported in the README as a deviation, with its reason. Targets that are missed are reported as misses.

All data is **synthetic** (IBM AMLworld HI-Small). See `data_sources.md`.

## 1. What I looked at before writing this

- **Before the targets were fixed, I looked at:**
  - row counts by day;
  - column formats;
  - the typology counts in the pattern file;
  - the per-split counts below, produced by `scripts/prereg_counts.py` → `results/prereg_counts.json`.
- **Not looked at:**
  - any relationship between a feature and the label;
  - any rule or model output.

| Split | Days (2022) | Transactions | Laundering tx | Involved accounts | Active account-days | Pattern attempts |
|---|---|---|---|---|---|---|
| train | Sep 1–6 | 3,248,921 | 2,530 | 3,471 | 1,534,411 | 220 |
| val | Sep 7–8 | 965,524 | 1,036 | 1,497 | 450,244 | 64 |
| test | Sep 9–18 | 863,900 | 1,611 | 1,940 | 495,630 | 86 |

Test pattern attempts by typology:

| Typology | Attempts |
|---|---|
| Bipartite | 15 |
| Cycle | 9 |
| Fan-in | 9 |
| Fan-out | 9 |
| Gather-scatter | 16 |
| Random | 12 |
| Scatter-gather | 10 |
| Stack | 6 |

An attempt belongs to the split of its first transaction's day.

**Generator tail.** Sep 11–18 holds only 1,108 transactions, and 655 of them (59%) are laundering. That is 41% of all test laundering transactions. The primary test metrics still use the full test split, so nothing is cherry-picked. A **test-core** view (Sep 9–10 only) is also reported as a sensitivity check, and has no target.

**Unpatterned laundering.** 1,968 of the 5,177 laundering transactions belong to no pattern in the pattern file.
- Account-level metrics use **all** laundering transactions.
- Typology recall uses pattern attempts only.

## 2. Split

The split is by time, on day boundaries, with inclusive dates:
- **train:** 2022-09-01 00:00 to 2022-09-06 23:59;
- **validation:** 2022-09-07 00:00 to 2022-09-08 23:59;
- **test:** 2022-09-09 00:00 to 2022-09-18 23:59.

**Tuning uses validation only:** rule thresholds, model selection, and screening weights and threshold. The test split is evaluated **once** per family, rules plus models in P2 and screening in P3, after everything has been frozen.

Features for a day may use any earlier transactions, including ones in train. That is past data, not leakage.

## 3. Unit and metrics

### Headline: account level

- **Alert:** one alert is an (account, day) pair.
- **Involved account:** the sender or receiver of at least one laundering transaction.
- **W:** 3 days.
- **True positive:** alert (a, d) is a true positive if account a has a laundering transaction on a day in [d − 2, d].
- **Suppression:** after a kept alert on d, the same account cannot alert again on d + 1 or d + 2. The same rule applies to rules and models.
- **Precision:** true-positive alerts divided by alerts.
- **Account recall:** among the accounts involved on a day in the split, the share that get at least one true-positive alert dated in the split.
- **Volume:** alerts per 1,000 active account-days, pooled over the split. An active account-day is one where the account sent or received at least one transaction that day.
- **Typology recall:** an attempt counts as caught if any of its (account, day) pairs is covered by a true-positive alert. It is reported per typology and overall.
- **Undefined ratios:** a ratio with a zero denominator is reported as "n/a".

### Second table: transaction level

- **Metrics:** minority-class precision, recall and F1.
- **Rules:** a transaction counts as flagged if it is in the evidence of a kept alert.
- **Model B:** the threshold is the one that maximises F1 on validation.
- **Comparability:** this table is labelled not directly comparable to Altman et al. (2023). Our split cuts on day boundaries, while theirs splits by transaction count.

## 4. Alert budget and the rule-tuning protocol

- **Budget:** B = 5 alerts per 1,000 active account-days, pooled over a split. Curves are drawn at B ∈ {1, 2, 5, 10, 20}.
- **Tuned parameter:** each rule has one tuned score threshold, chosen from the grid below or "off". Every other rule parameter is fixed in advance.
- **Search:** a coordinate search on validation.
  1. Start with every rule off.
  2. Take each rule in order R1→R7 and try "off" and each grid value.
  3. Keep the value that gives the highest account recall subject to volume ≤ B. Ties go to the lower volume, then the stricter value.
  4. Repeat the pass until nothing changes, for at most 5 passes.
- **If the search switches a rule off,** that is reported, not overridden.
- **Equal budget on test:** on each test day, model A raises exactly as many alerts as the rule library did that day, ranked by score after suppression.

### Rules

**Self-transfers are excluded from every rule.** "Window" below means the W = 3 days ending on d.

| Rule | Who it alerts | Score | Fixed parameters | Threshold grid (strict → loose) |
|---|---|---|---|---|
| R1 structuring | sender | count of payments of [9,000, 10,000) USD in the window | threshold $10,000, band 10% | 6, 5, 4, 3, 2 |
| R2 rapid movement | pass-through account | in→out pairs on day d (the day of the out-transaction): out comes ≤ 24 h after in, out/in in [0.8, 1.0], in ≥ $1,000 | — | 5, 4, 3, 2, 1 |
| R3 fan-in | receiver | distinct senders in the window | — | 50, 30, 20, 15, 10, 8, 6, 5, 4, 3 |
| R4 fan-out | sender | distinct receivers in the window | — | 50, 30, 20, 15, 10, 8, 6, 5, 4, 3 |
| R5 high-risk corridor | sender | USD sum on day d of payments that are Bitcoin, cross-currency, to a counterparty at the dataset's crypto pseudo-bank (country "Crytpo"), or to a FATF-listed country | FATF lists after the Oct 2026 plenary; their overlap with dataset countries is empty | 10M, 5M, 1M, 500k, 100k, 50k, 10k |
| R6 round-trip / cycle | every member | minimum hop USD of a time-ordered cycle of length 2 to 4 within the window | max length 4 | 1M, 500k, 100k, 50k, 10k, 1k, 0 |
| R7 bipartite burst | sender | number of other senders that share ≥ 2 receivers with it within the window | receivers with more than 50 senders are ignored | 10, 8, 6, 5, 4, 3, 2, 1 |

**Converting to USD:** rates are implied from the dataset's own cross-currency rows: the median received-USD/paid ratio, with one hop through Euro allowed. A currency with no rate stops the run.

## 5. Models

- **Feature rule:** every feature is SQL over a documented window of days ending at d, or ending at d − 1 for transaction features. A static test fails if any rule or feature SQL file references a label table. A second test checks that adding future transactions leaves earlier features unchanged.
- **Model A (headline):** LightGBM on account-day rows. The label: the account has a laundering transaction that day.
- **Model B (second table):** LightGBM on transactions.
  - Features: the transaction's own fields, plus the sender's and receiver's account-day features as of d − 1.
- **Training data:** the train split only, keeping every positive and 10% of negatives (seed 20221211).
- **Model selection:** by validation PR-AUC over a 6-config grid: `num_leaves` ∈ {15, 31, 63} × (`learning_rate`, `n_estimators`) ∈ {(0.05, 400), (0.03, 800)}. Fixed settings:
  - subsample 0.8;
  - colsample 0.8;
  - `min_child_samples` 100.
- **Models tried:** every model or config tried, including ones dropped, goes into `results/models_tried.md`.

## 6. Screening protocol

- **Lists:** OFAC SDN (with aliases) and the UN consolidated list, fetched once. The fetch date and sha256 are recorded.
- **Score:** a weighted blend of:
  - Jaro-Winkler similarity;
  - token-set ratio;
  - NYSIIS phonetic token agreement (Jaccard).

  Names are normalised first: casefold, diacritics stripped, punctuation removed. Honorifics are dropped. Connectors (bin/ibn/bint/ould/s/o/d/o/al/el) are dropped when at least 2 other tokens remain. A name that normalises to empty never matches.
- **Alias recall:**
  1. Take every entity with ≥ 2 names and split it into validation or test by `sha256(entity_id) mod 2`.
  2. Query with each alias, plus synthetic variants: token reorder, initials, transliteration swaps.
  3. Remove the query's own name from the index (leave-one-name-out).
  4. A hit means the right entity scores ≥ threshold.
- **Indian-name set:**
  - 10,000 synthetic full names (seed 20221211) built from the in-repo token lists. The forms are "Given Surname" (70%), "Given Given2 Surname" (20%) and "G. Surname" (10%).
  - The set is split 50/50 into validation and test.
  - **Alert rate:** the share of names with at least one hit ≥ threshold. Namesakes (an exact normalised full-name match to a list name) are included in that rate, and also shown on a separate line.
- **Tuning:** weights on a 0.1 simplex grid and threshold ∈ {0.80, 0.81, …, 0.98}. Pick the pair that maximises validation alias recall subject to a validation Indian alert rate ≤ 2%. Report test once.

## 7. Targets

| ID | Target | Measured on |
|---|---|---|
| T1 | Model A account recall ≥ rule-library recall + 10 pp, at equal budget B = 5 | full test |
| T2 | The tuned rule library catches ≥ 60% of pattern attempts | full test (86 attempts) |
| T3 | Alias recall ≥ 90% at the tuned threshold | test alias slice |
| T4 | Indian-name alert rate ≤ 2% at the tuned threshold, namesakes included | test half of the synthetic names |
| T5 | Model B transaction-level F1 | report only, no target |

Test-core results (Sep 9–10) and per-typology recall are reported, not targeted.
