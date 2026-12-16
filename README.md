# aml-monitor

> **All transaction data here is synthetic** (IBM AMLworld HI-Small). No real customers, accounts or payments. Sanctions-list names are screened only against synthetic test names.

An AML transaction-monitoring and sanctions-screening engine, built as an analytics project rather than a rules demo:

- **Monitoring.** A SQL rule library (structuring, rapid movement, fan-in/out, high-risk corridor, round-tripping, bipartite bursts) in DuckDB, compared with LightGBM on past-only window features **at the same alert budget**.
- **Screening.** Fuzzy name matching against the OFAC SDN and UN consolidated lists, tuned for alias recall under a false-alert cap on common Indian names.
- **Case workflow.** Alert → case → template narrative → analyst approve or reject, with an append-only audit trail and a small MIS dashboard (Streamlit).

Every target was **pre-registered** before any model was built (git tag [`prereg-v1`](../../tree/prereg-v1), addendum [`prereg-v1.1`](../../tree/prereg-v1.1)). Each test split was read once. Misses are reported as misses, and everything that departs from the pre-registration is in [DEVIATIONS.md](DEVIATIONS.md).

## Results against the pre-registered targets

| ID | Target | Result | Verdict |
|---|---|---|---|
| T1 | Model A account recall ≥ rules + 10 pp, at the rules' realised volume | <!-- m:t1_model_a -->18.0%<!-- /m --> vs <!-- m:t1_rules -->6.4%<!-- /m -->: <!-- m:t1_gap -->+11.6 pp<!-- /m --> (pre-registered); <!-- m:ph_gap -->+10.6 pp<!-- /m --> with rules restricted to active days (post-hoc). Core days: <!-- m:t1_core_gap -->+14.7 pp<!-- /m --> | <!-- m:t1_verdict -->HIT<!-- /m --> |
| T2 | Tuned rules catch ≥ 60% of pattern attempts | <!-- m:t2_attempt -->47.7%<!-- /m --> (core days: <!-- m:t2_core -->26.6%<!-- /m -->) | <!-- m:t2_verdict -->MISS<!-- /m --> |
| T3 | Sanctions alias recall ≥ 90% | <!-- m:t3 -->26.0%<!-- /m --> | <!-- m:t3_verdict -->MISS<!-- /m --> |
| T4 | Synthetic Indian-name alert rate ≤ 2%, namesakes included | <!-- m:t4 -->0.88%<!-- /m --> | <!-- m:t4_verdict -->HIT<!-- /m --> |
| T5 | Model B transaction-level F1 (report only) | <!-- m:t5_f1 -->0.393<!-- /m --> (core days: <!-- m:t5_core_f1 -->0.251<!-- /m -->) | — |

Results are on the full test split (Sep 9–18). "Core days" is the Sep 9–10 view, reported because Sep 11–18 is a generator tail (see caveats). Post-hoc analyses and plan changes: [DEVIATIONS.md](DEVIATIONS.md). Test-split reads are logged in [`results/test_runs.log`](results/test_runs.log).

## 1. Transaction monitoring

**Setup.** Time-based split: train Sep 1–6, validation Sep 7–8, test Sep 9–18 (2022, synthetic). An alert is an (account, day). It is a true positive if that account has a laundering transaction in the 3 days ending that day. Rule thresholds are tuned on validation by coordinate search to a budget of **5 alerts per 1,000 active account-days**. On each test day, model A raises exactly as many alerts as the rules did.

At B = 5 the rules raised <!-- m:alerts_b5 -->2,506<!-- /m --> test alerts (<!-- m:per1k_b5 -->5.06<!-- /m --> per 1k), and model A was matched to that count:

| Alert budget B (per 1k) | Realised test alerts per 1k | Rules: account recall | Model A: account recall | Rules, core days | Model A, core days |
|---|---|---|---|---|---|
| 1 | <!-- m:b1_per1k -->1.06<!-- /m --> | <!-- m:b1_rules -->2.3%<!-- /m --> | <!-- m:b1_model_a -->8.5%<!-- /m --> | <!-- m:b1_rules_core -->3.1%<!-- /m --> | <!-- m:b1_model_a_core -->10.5%<!-- /m --> |
| 2 | <!-- m:b2_per1k -->1.74<!-- /m --> | <!-- m:b2_rules -->2.4%<!-- /m --> | <!-- m:b2_model_a -->9.9%<!-- /m --> | <!-- m:b2_rules_core -->3.2%<!-- /m --> | <!-- m:b2_model_a_core -->12.5%<!-- /m --> |
| **5 (pre-registered)** | <!-- m:b5_per1k -->5.06<!-- /m --> | <!-- m:b5_rules -->6.4%<!-- /m --> | <!-- m:b5_model_a -->18.0%<!-- /m --> | <!-- m:b5_rules_core -->7.6%<!-- /m --> | <!-- m:b5_model_a_core -->22.3%<!-- /m --> |
| 10 | <!-- m:b10_per1k -->9.28<!-- /m --> | <!-- m:b10_rules -->3.7%<!-- /m --> | <!-- m:b10_model_a -->19.0%<!-- /m --> | <!-- m:b10_rules_core -->4.9%<!-- /m --> | <!-- m:b10_model_a_core -->24.7%<!-- /m --> |
| 20 | <!-- m:b20_per1k -->19.83<!-- /m --> | <!-- m:b20_rules -->10.2%<!-- /m --> | <!-- m:b20_model_a -->31.7%<!-- /m --> | <!-- m:b20_rules_core -->12.0%<!-- /m --> | <!-- m:b20_model_a_core -->39.2%<!-- /m --> |

Precision at B = 5: rules <!-- m:b5_prec_rules -->5.5%<!-- /m -->, model A <!-- m:b5_prec_model_a -->14.1%<!-- /m --> (core days: <!-- m:b5_prec_rules_core -->4.3%<!-- /m --> and <!-- m:b5_prec_model_a_core -->12.6%<!-- /m -->).

![Recall at equal alert volume, rules vs model A](figures/budget_curve.png)

Pattern attempts caught on test (T2 counts the rules column):

| Typology | Rules | Model A | Rules, core days | Model A, core days |
|---|---|---|---|---|
| Bipartite | <!-- m:typ_bipartite_rules -->6 / 15<!-- /m --> | <!-- m:typ_bipartite_model_a -->9 / 15<!-- /m --> | <!-- m:typ_bipartite_rules_core -->3 / 11<!-- /m --> | <!-- m:typ_bipartite_model_a_core -->9 / 11<!-- /m --> |
| Cycle | <!-- m:typ_cycle_rules -->4 / 9<!-- /m --> | <!-- m:typ_cycle_model_a -->7 / 9<!-- /m --> | <!-- m:typ_cycle_rules_core -->4 / 9<!-- /m --> | <!-- m:typ_cycle_model_a_core -->7 / 9<!-- /m --> |
| Fan-in | <!-- m:typ_fan_in_rules -->6 / 9<!-- /m --> | <!-- m:typ_fan_in_model_a -->6 / 9<!-- /m --> | <!-- m:typ_fan_in_rules_core -->4 / 9<!-- /m --> | <!-- m:typ_fan_in_model_a_core -->6 / 9<!-- /m --> |
| Fan-out | <!-- m:typ_fan_out_rules -->3 / 9<!-- /m --> | <!-- m:typ_fan_out_model_a -->7 / 9<!-- /m --> | <!-- m:typ_fan_out_rules_core -->3 / 9<!-- /m --> | <!-- m:typ_fan_out_model_a_core -->7 / 9<!-- /m --> |
| Gather-scatter | <!-- m:typ_gather_scatter_rules -->9 / 16<!-- /m --> | <!-- m:typ_gather_scatter_model_a -->13 / 16<!-- /m --> | <!-- m:typ_gather_scatter_rules_core -->2 / 16<!-- /m --> | <!-- m:typ_gather_scatter_model_a_core -->10 / 16<!-- /m --> |
| Random | <!-- m:typ_random_rules -->2 / 12<!-- /m --> | <!-- m:typ_random_model_a -->6 / 12<!-- /m --> | <!-- m:typ_random_rules_core -->1 / 12<!-- /m --> | <!-- m:typ_random_model_a_core -->6 / 12<!-- /m --> |
| Scatter-gather | <!-- m:typ_scatter_gather_rules -->8 / 10<!-- /m --> | <!-- m:typ_scatter_gather_model_a -->8 / 10<!-- /m --> | <!-- m:typ_scatter_gather_rules_core -->3 / 10<!-- /m --> | <!-- m:typ_scatter_gather_model_a_core -->7 / 10<!-- /m --> |
| Stack | <!-- m:typ_stack_rules -->3 / 6<!-- /m --> | <!-- m:typ_stack_model_a -->3 / 6<!-- /m --> | <!-- m:typ_stack_rules_core -->1 / 3<!-- /m --> | <!-- m:typ_stack_model_a_core -->3 / 3<!-- /m --> |
| **All** | **<!-- m:typ_all_rules -->41 / 86<!-- /m -->** | **<!-- m:typ_all_model_a -->59 / 86<!-- /m -->** | **<!-- m:typ_all_rules_core -->21 / 79<!-- /m -->** | **<!-- m:typ_all_model_a_core -->55 / 79<!-- /m -->** |

**Transaction level (T5).** *Not directly comparable to Altman et al. (2023), which splits by transaction count rather than by day.* Model B F1 is <!-- m:t5_f1 -->0.393<!-- /m --> (precision <!-- m:t5_p -->38.5%<!-- /m -->, recall <!-- m:t5_r -->40.0%<!-- /m -->). The rules' evidence transactions score F1 <!-- m:rules_txn_f1 -->0.021<!-- /m -->.

**Read these numbers with the caveats:**
- **The test split has a generator tail.** Sep 11–18 is nearly all laundering: it holds <!-- m:tail_tx_share -->40.7%<!-- /m --> of test laundering transactions and <!-- m:tail_acct_share -->38.1%<!-- /m --> of involved account-days. On the core days (Sep 9–10) alone, the B = 5 result is <!-- m:t1_core_model_a -->22.3%<!-- /m --> vs <!-- m:t1_core_rules -->7.6%<!-- /m --> (<!-- m:t1_core_gap -->+14.7 pp<!-- /m -->), T2 is <!-- m:t2_core -->26.6%<!-- /m -->, and T5 is <!-- m:t5_core_f1 -->0.251<!-- /m -->.
- **T1 is a narrow hit, and the framing favours model A.** Model A uses windows of up to 7 days, while the rules keep the pre-registered 3-day window. Rule window scores also carry forward, so <!-- m:ph_inactive -->359<!-- /m --> of the rules' test alerts (<!-- m:ph_inactive_share -->14.3%<!-- /m -->) fall on days the account made no transaction, whereas model A scores active days only. Restricting the rules to active days and re-tuning them on validation (post-hoc #1) gives <!-- m:ph_rules -->7.9%<!-- /m --> vs <!-- m:ph_model_a -->18.5%<!-- /m -->, a gap of <!-- m:ph_gap -->+10.6 pp<!-- /m --> (<!-- m:ph_core_gap -->+14.4 pp<!-- /m --> on core).
- **7-day rules do not close the gap.** Sensitivity row (rules with a 7-day window; added after P1 in the v1.1 addendum; no target): the rules reach <!-- m:sens_rules -->2.9%<!-- /m --> against model A's <!-- m:sens_model_a -->21.8%<!-- /m --> at their volume (the 7-day rules scored <!-- m:sens_val_rules -->3.7%<!-- /m --> on validation). Model A's figure there is tail-driven: <!-- m:sens_core_model_a -->15.7%<!-- /m --> on core.
- **T2 is tail-driven too.** The validation figure (<!-- m:t2_val -->17.2%<!-- /m -->) is not comparable, because validation attempts are truncated at Sep 8. Attempts that started before the test split are excluded, as pre-registered.
- **The budget curve is not monotone** (B = 10 is below B = 5), on validation and test. Each budget re-runs the coordinate search, and it lands on different rule mixes.
- **Training rows have partial 7-day windows** (the data starts Sep 1). This is a train/score shift, not leakage.
- **Both models picked the largest config** in the 6-config grid (validation PR-AUC <!-- m:val_prauc_a -->0.262<!-- /m --> for A, <!-- m:val_prauc_b -->0.408<!-- /m --> for B). See [models tried](results/models_tried.md).
- **Where the test run executed.** The single P2 test run ran in a private Kaggle kernel (DuckDB at 16 GB). Its regenerated validation outputs matched the committed ones. An earlier kernel ran out of memory before any test read.

Rule tuning curves (validation only):

![Rule threshold vs alert volume vs missed laundering](figures/rule_tuning_curves.png)

## 2. Sanctions and PEP-style name screening

**Setup.** <!-- m:names_indexed -->43,695<!-- /m --> names from <!-- m:entities -->20,651<!-- /m --> OFAC SDN and UN entities (lists fetched <!-- m:lists_date -->2026-12-16<!-- /m -->; sha256 values recorded, lists not committed).

**Matching.**
- Normalisation, in this order: diacritics stripped and casefolded; s/o, d/o and w/o removed; punctuation dropped; honorifics dropped; connectors (bin, ibn, al and similar) dropped when at least two other tokens remain.
- Score: a weighted blend of Jaro-Winkler, token-set ratio and Jaccard overlap of NYSIIS phonetic codes.
- Tuning on validation picked weights <!-- m:sel_weights -->JW 0.0 / token-set 0.6 / phonetic 0.4<!-- /m --> and threshold <!-- m:sel_threshold -->0.81<!-- /m -->. The rule: the highest alias recall with a validation Indian-name alert rate of 2% or less.

**Alias recall (T3), leave-one-name-out.** Each listed name is used as a query, with its own index entry removed, and must find another name of the same entity. <!-- m:t3_queries -->53,103<!-- /m --> test queries from <!-- m:t3_entities -->4,823<!-- /m --> entities:

| Query | Recall |
|---|---|
| Real list alias, unmodified | <!-- m:t3_original -->34.8%<!-- /m --> (<!-- m:t3_original_no_twins -->33.4%<!-- /m --> without the <!-- m:t3_twins -->359<!-- /m --> queries whose entity holds an identical second name) |
| Synthetic: tokens reversed | <!-- m:t3_reorder -->35.8%<!-- /m --> |
| Synthetic: transliteration rule applied | <!-- m:t3_translit -->24.5%<!-- /m --> |
| Synthetic: first token reduced to an initial | <!-- m:t3_initials -->7.6%<!-- /m --> |
| **Pooled (T3)** | **<!-- m:t3 -->26.0%<!-- /m -->** |

**Why T3 misses** (validation breakdown, post-hoc #2):
- About <!-- m:diag_different -->30.0%<!-- /m --> of alias queries are truly different names: every similarity term is below 0.80 against every other name of the entity.
- About <!-- m:diag_near -->22.3%<!-- /m --> have one similarity term ≥ 0.90 (or are token subsets), yet the blend scores them under the threshold. No blend recovers them within the 2% cap. The best blend with a Jaro-Winkler term reaches <!-- m:best_jw_capped -->26.0%<!-- /m --> under the cap, and recall reaches <!-- m:front_recall -->61%<!-- /m --> only at <!-- m:front_alert -->15%<!-- /m --> Indian-name alerts.
- The remainder (<!-- m:diag_partial -->21.4%<!-- /m -->) are partial matches. There is no legal-form normalisation (ltd/limited and similar), which accounts for part of this.

**False alerts on common Indian names (T4).** <!-- m:t4_alerts -->44 / 5,000<!-- /m --> synthetic test names alert (<!-- m:t4 -->0.88%<!-- /m -->), and <!-- m:namesakes -->0<!-- /m --> are exact namesakes of a list entry.

![Screening trade-off, validation](figures/screening_tradeoff.png)

**Caveats:**
- The Indian names are synthetic draws from 223 token entries (220 distinct tokens). The real-world false-positive rate is not measured, and zero namesakes is expected for synthetic names.
- <!-- m:t4_overlap -->22.9%<!-- /m --> of the Indian test names also occur in the validation half, so T4 is partly in-sample for the threshold choice.
- The result sits next to a cliff: at threshold 0.80, the same weights give a <!-- m:cliff_080 -->6.5%<!-- /m --> validation alert rate, against <!-- m:val_alert_sel -->0.82%<!-- /m --> at 0.81.
- False alerts concentrate on a few name tokens: <!-- m:t4_top5 -->28 of 41<!-- /m --> validation alerts contain one of five tokens (<!-- m:t4_top5_tokens -->ahmed, hussain, abdul, muhammad, khan<!-- /m -->), all common in Muslim names. A real deployment would need a per-group alert-rate check.
- The selected Jaro-Winkler weight is 0. Token-set and phonetic codes ignore word order, so each reversed-token query scores the same as its unmodified query by construction. The two recall rows differ only because the reversed pool holds multi-token names only.
- The synthetic variants are not real-world misspellings.
- Recall is pooled per query, so entities with many names weigh more.
- Results are tied to the list snapshot date.

## 3. Case workflow

![Case workflow demo](docs/demo.gif)

```
.venv/Scripts/python -m aml.cases                         # build the demo case store (validation-split alerts)
.venv/Scripts/python -m streamlit run app/streamlit_app.py
```

- **Queue:** one case per alerted account. The demo queue holds the tuned rules' validation-split alerts.
- **Case detail:** the rules fired, the evidence transactions, an ego-graph of those transactions, and a narrative draft. The draft comes from a fixed template that cites only facts computed from the alert and its evidence. Amounts are counted only on transactions that touch the account (sent at the paid side, received at the received side); other hops of a cycle are counted, not summed. It opens with "Synthetic data. Draft for analyst review."
- **Decisions:** Start review → Approve (escalate) or Reject (false positive). An analyst name is required, and a narrative must be saved first; the decision's audit row records which narrative. This is a demo with no authentication, so the analyst name is as typed.
- **Audit trail:** every creation, attached alert, transition, note and saved narrative goes to an append-only audit log. SQLite triggers reject UPDATE and DELETE on the audit log and on saved narratives, and `python -m aml.cases` refuses to rebuild a store that holds analyst actions unless `--force` is given. Edited narratives are stored with origin `analyst_edit`. There is no LLM path.
- **MIS:**
  - alerts by rule and day;
  - disposition mix, from recorded analyst decisions only;
  - case ageing;
  - precision by rule. That last one is ground truth from synthetic labels, not analyst decisions: R1 <!-- m:prec_R1 -->10.1% (16 / 158)<!-- /m -->, R2 <!-- m:prec_R2 -->0.9% (7 / 782)<!-- /m -->, R3 <!-- m:prec_R3 -->3.9% (50 / 1289)<!-- /m -->, R6 <!-- m:prec_R6 -->85.7% (12 / 14)<!-- /m --> on validation. R4, R5 and R7 were switched off by tuning. R5's geography part is a documented stub: the FATF-listed countries do not occur among the dataset's bank countries, so it can raise no alert of its own.

## Architecture

```mermaid
flowchart LR
  K[Kaggle: AMLworld HI-Small] -->|fetch_data.py + sha256| D[(DuckDB)]
  D --> FX[implied FX to USD]
  FX --> R[SQL rules R1-R7] --> H[rule_hits]
  FX --> F[SQL window features, past only]
  H --> T[coordinate search on validation] --> A[alerts]
  F --> M[LightGBM A: account-day, B: transaction]
  A --> C[compare at equal budget]
  M --> C
  L[OFAC SDN + UN lists] -->|fetch_lists.py + sha256| S[normalise + fuzzy blend]
  N[synthetic Indian names] --> S
  A --> CS[(case store, SQLite)] --> UI[Streamlit: queue, case, MIS]
  C --> RES[results/*.json]
  S --> RES
  RES --> E[aml.eval -> metrics.json] --> RM[README numbers]
```

Design notes and rule rationale: [docs/design.md](docs/design.md). Typology glossary mapped to FATF and Indian (RBI/PMLA) terms: [docs/glossary.md](docs/glossary.md).

## Reproduce

Python 3.10. On Windows use `py -3.10`; the commands below use the project venv.

```
py -3.10 -m venv .venv && .venv/Scripts/python -m pip install -e .[dev]
.venv/Scripts/python -m pytest -q                       # fixture-only tests, no dataset needed
.venv/Scripts/python scripts/fetch_data.py               # needs a Kaggle token; checks checksums.sha256
.venv/Scripts/python scripts/fetch_lists.py              # OFAC + UN lists, writes a sha256 manifest
.venv/Scripts/python scripts/build_db.py                 # DuckDB from the raw files
.venv/Scripts/python -m aml.eval_rules                   # rule tuning on validation
.venv/Scripts/python -m aml.model                        # features + LightGBM, selection on validation
.venv/Scripts/python -m aml.compare --split val          # validation dry run of the comparison
.venv/Scripts/python -m aml.screening.diagnose           # validation-only screening miss breakdown
.venv/Scripts/python -m aml.cases                        # case store + validation precision by rule
.venv/Scripts/python scripts/plot_budget.py              # redraw figures/budget_curve.png from results/
.venv/Scripts/python scripts/plot_screening.py           # redraw figures/screening_tradeoff.png from results/
.venv/Scripts/python -m aml.eval                         # collect results/ into results/metrics.json
.venv/Scripts/python scripts/render_readme.py            # write those numbers into this README
```

The test-split steps (`aml.compare`, `aml.posthoc`, `aml.screening.eval`) refuse to run again once their result file exists, because each test split is read once. `aml.eval` therefore collects the committed results rather than recomputing them. Seeds are fixed. The P2 test run needs about 16 GB for DuckDB, and `scripts/kaggle_run.py` runs it in a Kaggle kernel.

## Environment

Built on a Windows laptop with 1–3 GB of free RAM. DuckDB's buffer pool is capped at 1 GB (`AML_MEMORY_LIMIT`; results do not depend on it), and CSVs are streamed. Peak process memory goes slightly above 1 GB in the feature and model steps, because the cap covers DuckDB only. The single P2 test run needed DuckDB at 16 GB and ran in a Kaggle kernel; see [DEVIATIONS.md](DEVIATIONS.md).

## Data and licences

- **IBM Transactions for Anti Money Laundering (AMLworld),** HI-Small, from Kaggle. Licence: CDLA-Sharing-1.0. E. Altman et al., *Realistic Synthetic Financial Transactions for Anti-Money Laundering Models*, NeurIPS 2023 Datasets and Benchmarks. The data is synthetic and is not redistributed here.
- **OFAC SDN list,** US Treasury: a US government work. **UN Security Council Consolidated List:** under the UN terms of use. Both are fetched by script and not committed.
- **Indian name tokens:** common given-name and surname tokens compiled for this project. They are not records of people.

Details: [data_sources.md](data_sources.md).

## AI assistance

Claude helped with code and drafts; Abhinav owns design decisions and reviews.

## Licence

MIT (code). Data licences above.
