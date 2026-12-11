# Data sources and licences

All transaction data in this project is **synthetic**. No real customer data is used.

## IBM Transactions for Anti Money Laundering (AMLworld), HI-Small

- **Where:** Kaggle, `ealtman2019/ibm-transactions-for-anti-money-laundering-aml`, owner Erik Altman, version 8 (last updated 2025-07-08).
- **Licence:** Community Data License Agreement – Sharing – Version 1.0 (CDLA-Sharing-1.0).
- **Paper:** E. Altman et al., *Realistic Synthetic Financial Transactions for Anti-Money Laundering Models*, NeurIPS 2023 Datasets and Benchmarks.
- **Files used:**
  - `HI-Small_Trans.csv`
  - `HI-Small_accounts.csv`
  - `HI-Small_Patterns.txt`
- **Fetching:** the files are fetched by `scripts/fetch_data.py` and verified against `checksums.sha256`. They are not redistributed in this repo.

## FATF lists (rule R5, high-risk geography)

- **Lists:** "High-Risk Jurisdictions subject to a Call for Action" and "Jurisdictions under Increased Monitoring", after the FATF plenary of October 2026.
  - Primary page: https://www.fatf-gafi.org/en/topics/high-risk-and-other-monitored-jurisdictions.html. It refused automated fetching (HTTP 403) on 2026-12-11.
  - The contents were taken from secondary compliance summaries on the same date, for example:
    - https://regreportingdesk.com/fatf-october-2026-plenary-list-updates/
    - https://complyadvantage.com/insights/fatf-plenary-october-2026-four-grey-list-exits-a-virtual-asset-review-and-a-new-focus-on-scam-compounds/
- **Call for action:** DPRK, Iran, Myanmar.
- **Increased monitoring (18):** Angola, Bolivia, Bosnia and Herzegovina, Cameroon, Haiti, Iraq, Kenya, Kuwait, Lao PDR, Lebanon, Nepal, Papua New Guinea, South Sudan, Syria, Venezuela, Vietnam, Virgin Islands (UK), Yemen.
- **Overlap with the dataset's 33 bank countries:** none, so the geography part of R5 is empty by construction.

## Sanctions lists (phase P3)

- **OFAC Specially Designated Nationals (SDN) list,** US Treasury.
  - Page: https://ofac.treasury.gov/specially-designated-nationals-and-blocked-persons-list-sdn-human-readable-lists
  - Terms: a work of the US government, which is not subject to copyright in the US (17 U.S.C. § 105). It is published for public use.
  - It is fetched by `scripts/fetch_lists.py`, and the fetch date and sha256 are recorded. It is not committed.
- **UN Security Council Consolidated List.**
  - Page: https://main.un.org/securitycouncil/en/content/un-sc-consolidated-list
  - XML: https://scsanctions.un.org/resources/xml/en/consolidated.xml
  - Terms: published by the UN for public use, under the UN website terms of use (https://www.un.org/en/about-us/terms-of-use).
  - It is fetched by script and not committed. Only names and entity references are used.
- **Use:** list names are screened only against synthetic test names, never against real private individuals.

## Indian name tokens (screening false-positive test)

- **Files:** `src/aml/screening/data/indian_given.txt` (143 tokens) and `indian_surnames.txt` (80 tokens).
- **Source:** compiled for this project by the author. They are common given-name and surname **tokens** across regions and communities, not records of people.
- **Use:** test names are random combinations of these tokens with a fixed seed, so they are synthetic, and no real individual is screened.
