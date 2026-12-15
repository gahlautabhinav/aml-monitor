# Pre-registration addendum v1.1: model features and a window sensitivity row

**Frozen at git tag `prereg-v1.1` once Abhinav approves it.** This adds to `PREREGISTRATION.md` (v1, tag `prereg-v1`) and changes nothing in it. The machine-readable values are in `src/aml/prereg.py` under "v1.1".

## When and why this was written

- **Written on 2026-12-15, after:**
  - the P1 validation results for the rule library;
  - an analysis of pattern spans on train and validation. The median laundering-pattern span is 3–6 days, and only 29% of cycles fit within 3 days.
- **The test split is still unseen.** No rule, model or metric has been evaluated on Sep 9–18.
- **Where the windows came from:** the w ∈ {1, 3, 7} day windows were already in the internal design spec approved on 2026-12-11, before any label was looked at. But v1 §5 only said "SQL over a documented window" and listed no features. So the feature list and windows below are pinned now, **with knowledge of the span analysis**, and the results will say so.
- **Fairness of T1:** model A uses windows of up to 7 days, while the rule library is restricted to the pre-registered W = 3. T1 is reported with that framing, next to the untargeted sensitivity row in section 3, so readers can see how much of any gap comes from the window rather than the model.

## 1. Model A: account-day features (table `feat_acct_day`)

- **Rows:** one per **active account-day** (the account sent or received at least one non-self transaction on day d), for every day Sep 1–18.
- **What features read:** only `tx_usd`, `accounts` and `rule_hits`, using transactions dated in [d − w + 1, d]. Never labels or later days.
- **Self-transfers** are excluded everywhere.
- **Windows:** w ∈ {1, 3, 7} days, and every feature below exists once per window (suffix `_w1`, `_w3`, `_w7`).

| Feature | Definition over the window |
|---|---|
| `out_cnt` / `in_cnt` | number of outgoing / incoming transactions |
| `out_usd_sum` / `in_usd_sum` | USD sum paid out (`usd_paid`) / received (`usd_recv`) |
| `out_usd_max` / `in_usd_max` | largest single outgoing / incoming USD amount |
| `n_receivers` / `n_senders` | distinct counterparties paid / received from |
| `cash_share` | share of the account's transactions (in + out) with format Cash |
| `bitcoin_share` | share with format Bitcoin |
| `xccy_share` | share with paid currency ≠ received currency |
| `min_turnaround_min` | minimum minutes from an incoming to a later (or same-minute) outgoing transaction of the account; NULL if there is none |
| `recv_mean_senders` | mean, over the account's receivers in the window, of each receiver's distinct-sender count in the same window (2-hop fan-in) |

Plus two features at the rules' W = 3 only, read from `rule_hits` at each rule's loosest pre-registered threshold:
- `r6_cycle_min_usd_w3`: R6 score for (acct, d), 0 if no cycle.
- `r2_pairs_d`: R2 score for (acct, d), 0 if none.

**Dropped:** a high-risk-country share. It would be constant 0, because the FATF list doesn't overlap the dataset's countries.

## 2. Model B: transaction features (table `feat_txn`)

- **The transaction's own fields:** `log1p(usd_paid)`, payment format (categorical), a cross-currency flag, hour of day, and paid currency (categorical).
- **Account context:** all of the sender's and receiver's `feat_acct_day` columns **as of day d − 1** (prefixes `src_` and `dst_`). These are strictly before the transaction's day, and are NULL when the account was not active on d − 1.

## 3. Sensitivity row: rules with a 7-day window (added after P1; no target)

- **What changes:** R1, R3, R4, R6 and R7 compute their scores over the 7 days ending d instead of 3. R2 and R5 are per-day and unchanged.
- **What doesn't:** the grids, the true-positive window (W = 3), suppression (W = 3), the budget and the tuning protocol are all unchanged.
- **Procedure:**
  1. Re-tune on validation at B = 5 with the v1 coordinate search.
  2. Apply the result to test in the same single test run as the v1 comparison.
  3. Model A is also matched per day to these rules' test volume.
- **Labelling:** reported as "rules, 7-day window (sensitivity, added after P1, no target)".

## 4. Test-split rule (restated)

- Test is evaluated once, in `aml.compare`, after models A and B and both rule libraries (W = 3 and the 7-day sensitivity) are frozen on validation.
- Any re-run of test after seeing results is logged as a deviation.
