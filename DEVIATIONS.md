# Deviations and post-hoc analyses

This file records everything that departs from `PREREGISTRATION.md` (tag `prereg-v1`) and `PREREGISTRATION_v1.1.md` (tag `prereg-v1.1`), plus every analysis that was not pre-registered. The pre-registration files themselves stay unchanged. Data is synthetic (IBM AMLworld HI-Small).

## Deviations from the pre-registration

None so far. Pre-registered targets are judged only from the single test run (`results/test_runs.log`, run 1).

## Plan-test changes (build plan only; the pre-registration is unchanged)

The internal build plan listed some unit tests that disagreed with `PREREGISTRATION.md` or with the pinned generator. The tests follow the pre-registration:

- **`test_empty_after_normalize_no_hits`** screens `["Mr.", "-", ""]`, not `["Mr.", "-", "bin"]`. Under §6 a connector is dropped only when at least 2 other tokens remain, so a lone "bin" normalises to "bin" and is not empty.
- **Unique-name share of the synthetic Indian set.** The plan asked for ≥ 0.9. The pre-registered generator (§6: uniform draws with replacement from the in-repo lists, duplicates kept) draws from 223 token entries (220 distinct tokens) and gives 0.78 (7,819 unique of 10,000), so the test asserts > 0.5 and the share is reported, not used as a floor.
- **Vocabulary wording.** Earlier text said "223-token vocabulary". The lists hold 223 entries and 220 distinct tokens, because 3 tokens are both a given name and a surname. Code and docs now say so. `results/screening_test.json` keeps the old wording, because it is the output of the single test run (run at fcc5876, committed in b7fbcad) and is not hand-edited.

## Build-plan changes in the case workflow and reporting (no effect on results)

- **`python -m aml.eval` collects; it does not recompute.** The plan had it re-run the whole pipeline from an empty `results/`. That would re-read the test splits, which are read once, and the P2 test step needs about 16 GB. It now builds `results/metrics.json` from the committed result files, and the README "Reproduce" section lists the step that produced each file. A test fails if any README number drifts from `results/`.
- **The demo case queue uses validation-split alerts** from the tuned rules, not test-period alerts. The case workflow then never touches the test split.
- **Narrative origins.** The plan allowed only `template`. An analyst's edit is now saved with origin `analyst_edit`, so a drafted text can be told apart from an edited one. There is still no LLM origin.
- **`narrative.facts` takes the case's alert and evidence rows** rather than a DuckDB connection. The case store copies the evidence rows, so the app does not need the 650 MB database.

## Engineering exceptions (no effect on results)

- **Memory.** Peak RSS goes above the 1 GB working rule. DuckDB's `memory_limit` caps only its buffer pool, so the extra is Python and LightGBM.
- **Where the test run executed.** The single P2 test run ran in a private Kaggle kernel with DuckDB `memory_limit` at 16 GB.
  - The kernel ran `git archive` of commit d482e35, with pinned library versions and the dataset's sha256 checked.
  - Its regenerated validation outputs equalled the committed ones, apart from line endings.
  - An earlier kernel version ran out of memory during the validation dry run, before any test read.

## Post-hoc analyses (not pre-registered; run after the test read)

### #1: rules restricted to active account-days (`results/posthoc_active_day.json`, test run 2)

**Why.** Rule window scores carry forward, so the pre-registered rules can alert an account on a day it made no transaction. In test run 1, 359 of the 2,506 B = 5 rule alerts (14.3%) fall on such days. A true positive needs the laundering day inside the split, so many of these alerts cannot score. Model A scores only active account-days. This asymmetry favours model A in T1, whose pre-registered margin was +11.6 pp against a 10 pp bar.

**What was run.**
1. Rule hits were filtered to active account-days, meaning at least one non-self transaction that day.
2. The rules were re-tuned on validation at B = 5 with the pre-registered coordinate search. Tuning chose R1 ≥ 4, R2 ≥ 3, R3 ≥ 8, R4 ≥ 10 and R6 ≥ $10,000, with R5 and R7 off. On validation that gave recall 6.5% at 4.83 alerts per 1k.
3. The result was applied once to test, with model A (the frozen booster) matched per day.
4. Abhinav approved this second test read on 2026-12-16. It was logged before the read.

**Result on test** (test-core, Sep 9–10, in brackets):

| | Rules, active days only | Model A, matched |
|---|---|---|
| Alerts | 2,888 (5.83 / 1k) [2,847] | 2,888 [2,847] |
| Account recall | 7.9% [8.9%] | 18.5% [23.3%] |
| Pattern attempts caught | 48 / 86 [22 / 79] | 62 / 86 [59 / 79] |

- **Gap:** +10.6 pp on full test and +14.4 pp on core, so it still clears 10 pp. The margin shrinks from 11.6 to 10.6 pp on full test.
- **Volume:** the re-tuned rules realise more test volume (5.83 per 1k) than the pre-registered run (5.06 per 1k), because the volume budget is met on validation, not on test.
- **Verdict:** the pre-registered T1 verdict (HIT, +11.6 pp) is unchanged. This analysis is reported beside it, not in place of it.

### #2: screening diagnostics, validation only (`results/screening_val_diagnostics.json`)

**Why.** T3 missed by a wide margin (26.0% against 90%). This splits the validation misses by cause. It reads no test results: it takes only the selected weights and threshold, which were chosen on validation. The Indian test half is used only for a name-overlap count, with no screening.

**Result** (validation alias queries at weights JW 0, token-set 0.6, phonetic 0.4 and threshold 0.81; 52,518 queries):

| Category | All variants | Real aliases ("original") |
|---|---|---|
| Hit | 26.2% | 35.1% |
| Different name: every term < 0.80 against every other name of the entity | 30.1% | 21.5% |
| Token subset: one name's tokens contain the other's (token-set = 1.0), yet the blend misses | 3.8% | 5.2% |
| One term ≥ 0.90 (token-set < 1.0), yet the blend misses | 18.5% | 22.0% |
| Partial: the rest | 21.4% | 16.2% |
| Unwinnable: empty query or no other name | 0.02% | 0.04% |

- "One term ≥ 0.90" counts Jaro-Winkler too, although its selected weight is 0. Typical entity cases are near-spellings and partial overlaps, e.g. "tunisian combat group" vs "tunisian combatant group" (blend 0.76) and "tropic tours gmbh" vs "tropicana tours gmbh" (0.75). With no character-level term in the selected blend, these fall under 0.81.
- Token subsets (e.g. a short name contained in a longer alias) score exactly 0.80 when NYSIIS overlap is 0.5, one grid step under the selected threshold; they are 3.8 pp of all queries.
- **Indian-name alerts** concentrate on a few tokens: 41 of 5,000 validation names alert, and the tokens "ahmed" (11 of 102 names), "hussain" (8 of 60), "abdul" (6 of 40), "muhammad" (6 of 54) and "khan" (4 of 57) lead. 28 of the 41 alerted names hold one of these five tokens; one name can hold several.
- **Overlap:** 22.9% of the Indian test names (1,147 of 5,000) also occur in the validation half; the test half holds 4,381 distinct names. T4 is therefore partly in-sample for the threshold choice.
