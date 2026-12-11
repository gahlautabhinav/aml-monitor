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
- **Split boundaries:**
  - Each split is simulated on its own. Alert generation and suppression start fresh on the split's first day.
  - A true positive needs its laundering day to fall **inside the same split**, within [d − 2, d]. This applies to both precision and recall, so an alert on the first test day cannot score from validation laundering.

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
- **Equal budget on test:**
  - The rules run on test with their validation-tuned thresholds. Their test volume is whatever those thresholds produce; it is reported, and **not** rescaled to 5 per 1k.
  - On each test day, model A raises exactly as many alerts as the rules did that day, ranked by score after suppression.
  - T1 is judged at that matched volume.
- **Curves:** for each B ∈ {1, 2, 5, 10, 20}, the coordinate search is **re-run on validation** with that budget. The resulting thresholds are applied to test, and model A is matched per day.

### Rules

**Rule semantics:**
- Self-transfers are excluded from every rule.
- "Window" below means the W = 3 days ending on d.
- A rule fires when its score is **≥ threshold**.
- Amounts:
  - R1, R4, R5, R6 and R7 use the sender-side `usd_paid`.
  - R2 compares the inbound `usd_recv` with the outbound `usd_paid`.
- Timestamps have one-minute resolution, so ties happen.
  - R2 allows a gap of 0 minutes: out.ts ≥ in.ts and out.ts − in.ts ≤ 24 h, with distinct transactions.
  - R6 hops must be non-decreasing in time, each hop a distinct transaction.
  - `tx_id` is CSV row order, which is **not** time order in this dataset, so it is never used as a time tie-break.

| Rule | Who it alerts | Score | Fixed parameters | Threshold grid (strict → loose) |
|---|---|---|---|---|
| R1 structuring | sender | count of payments of [9,000, 10,000) USD in the window | threshold $10,000, band 10% | 8, 7, 6, 5, 4, 3, 2 |
| R2 rapid movement | pass-through account | in→out pairs on day d (the day of the out-transaction): out comes ≤ 24 h after in, out/in in [0.8, 1.0], in ≥ $1,000 | — | 8, 6, 5, 4, 3, 2, 1 |
| R3 fan-in | receiver | distinct senders in the window | — | 50, 30, 20, 15, 10, 8, 6, 5, 4, 3 |
| R4 fan-out | sender | distinct receivers in the window | — | 50, 30, 20, 15, 10, 8, 6, 5, 4, 3 |
| R5 high-risk corridor | sender | USD sum on day d of payments that are Bitcoin, cross-currency, or to a FATF-listed country | FATF lists after the Oct 2026 plenary; their overlap with dataset countries is empty | 10M, 5M, 1M, 500k, 100k, 50k, 10k |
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

### Lists
- OFAC SDN (`sdn.csv` primary names plus every `alt.csv` row: a.k.a., f.k.a. and n.k.a.) and the UN consolidated list (individuals and entities, every listed alias).
- Each is fetched once, with the fetch date and sha256 recorded.
- **Entity ids are namespaced:** `OFAC:<ent_num>` and `UN:<reference number>`. A name's id is its row in the combined name table.
- **Weak AKAs:** the OFAC CSV export has no name-quality flag, so every name is used. If the UN XML marks a quality, recall is also broken down by it. That changes nothing in the selection.

### Normalisation, in this order
1. NFKD, then strip combining marks, then casefold.
2. Replace `s/o`, `d/o` and `w/o` with a space. This happens before punctuation is handled.
3. Turn every character outside `[a-z0-9]` into a space, then collapse runs of spaces. "Al-Qaida" becomes "al qaida".
4. Drop honorific tokens: `mr mrs ms miss dr shri smt sri`.
5. Drop connector tokens (`bin ibn bint binti ould al el`), but only if at least 2 other tokens remain.

A name that is empty after normalisation never matches anything.

### Score
- The blend is w_jw × Jaro-Winkler(normalised full strings) + w_ts × token-set ratio/100 + w_ph × Jaccard(NYSIIS codes of the tokens).
- The weights sum to 1.
- A hit is a candidate scoring **≥ threshold**.

### Alias recall (T3)
- **Which entities:** every entity with at least 2 names.
- **Split:** validation if `int(sha256(entity_id.encode()).hexdigest(), 16) % 2 == 0`, otherwise test.
- **Queries:** for every name of those entities (the primary name included), on the normalised string:
  - the name itself;
  - **reorder:** tokens reversed (only for names with ≥ 2 tokens);
  - **initials:** first token reduced to its first letter (only for names with ≥ 2 tokens);
  - **transliteration:** the first rule in `TRANSLIT_RULES` whose source substring occurs, with every occurrence replaced. The order is: mohammed→muhammad, muhammad→mohammed, mohamad→muhammad, ou→u, ee→i, ph→f, kh→k, q→k, w→v. No variant is made if no rule applies.

  Variants are deterministic, with no randomness.
- **Leave-one-name-out:** the source name is removed from the index for its own queries.
- **A hit:** any name of the right entity scores ≥ threshold.
- **Recall:** per query, pooled over every query and variant. That pooled figure is T3. It is also broken down by variant type.

### Indian-name set (T4)
- **Generator:** `random.Random(20221211)`. Tokens are drawn uniformly, with replacement, from the in-repo lists.
- **Exact counts per form:**
  - 7,000 "Given Surname";
  - 2,000 "Given Given2 Surname", where Given2 ≠ Given (redrawn if equal);
  - 1,000 "G. Surname", where G is the first letter of a drawn given name.
- **Order:** generated in that order, then shuffled with the same generator. Duplicate full names are kept.
- **Split:** the first 5,000 after the shuffle are validation and the last 5,000 are test.
- **Alert rate:** the share of names with at least one hit ≥ threshold, namesakes included. A **namesake** is an exact match between a normalised full name and a list name, and namesakes are also reported on a separate line.

### Tuning
- **Search space:** weights on the simplex at step 0.1 (66 points) × threshold ∈ {0.80, 0.81, …, 0.98}.
- **Selection:** the pair with the highest validation alias recall among those with validation Indian alert rate ≤ 2%.
- **Ties, in order:**
  1. lower validation alert rate;
  2. higher threshold;
  3. the lexicographically smallest (w_jw, w_ts, w_ph).
- **Test is reported once.**

## 7. Targets

| ID | Target | Measured on |
|---|---|---|
| T1 | Model A account recall ≥ rule-library recall + 10 pp, at the rules' realised test volume, with the rules tuned to B = 5 on validation and model A matched per day | full test |
| T2 | The tuned rule library catches ≥ 60% of pattern attempts | full test (86 attempts) |
| T3 | Alias recall ≥ 90% at the tuned threshold | test alias slice |
| T4 | Indian-name alert rate ≤ 2% at the tuned threshold, namesakes included | test half of the synthetic names |
| T5 | Model B transaction-level F1 | report only, no target |

Test-core results (Sep 9–10) and per-typology recall are reported, not targeted.
