# Typology glossary

The project's typologies mapped to FATF material and to Indian (PMLA / RBI / FIU-IND) hooks.

- **The first eight typologies** are the IBM AMLworld pattern names from Altman et al. (2023), §3.2 and Fig. 2. The paper credits them to AMLSim.
- **The last three** are classic red flags that the rule library covers without a pattern in the dataset.
- **The mappings are interpretive.** No regulator uses the AMLworld graph names. Each row points to the closest published wording, and "closest" is our judgement. Rows whose match is a judgement rather than a direct term are marked *(mapping only)*.
- **Synthetic data.** The patterns in this project are synthetic; real cases are messier.

| Typology | Plain definition | Rule here | FATF wording (source) | Indian hook (source) |
|---|---|---|---|---|
| Fan-in | Many accounts pay into one account | R3 | "Funnel accounts" (PML 2018, Box 20). "Incoming transactions from many unrelated wallets in relatively small amounts (accumulation of funds)" (VA RFI 2020) | "multiple small deposits (generally in cash) across the country in one bank account" to be reported (RBI KYC MD, para 37, Explanation). "Cash deposits in a bank account at multiple locations" (FIU-IND 2010, Ch. 7) |
| Fan-out | One account pays many accounts | R4 | "Transferring VAs immediately to multiple VASPs" (VA RFI 2020). Mules "quickly transferred the money to other US accounts as well as accounts around the world" (PML 2018, Box 20) | "Unexplained transfers between multiple accounts with no rationale" (FIU-IND 2010, Ch. 7). "Unusual patterns" (RBI KYC MD, para 36(1)) |
| Cycle | Money passes through a chain and returns to the account it started from | R6 | Cyclical transactions where "outgoing funds are being returned with little loss (aka 'round-robin' transactions)" (FATF–Egmont CBO 2018, Annex E, indicator 22). FATF calls this "round-robin", not "round-tripping" | "Substantial inter-account transfers between related accounts … without any economic rationale" (FIU-IND 2010, Ch. 8). STR grounds of "unusual or unjustified complexity" and "no economic rationale or bona fide purpose" (PML Rules, rule 2(1)(g)) |
| Stack | A bipartite pattern with an additional bipartite layer, i.e. successive layers of intermediaries (Altman et al.) | R2 (partly) | Layering: "wire the funds through a series of accounts at various banks across the globe" (FATF FAQ). "Funds are moved through a complex chain of accounts" (PML 2018, Proxy Networks) | "Large and complex transactions … with unusual patterns … which have no apparent economic rationale" (RBI KYC MD, para 36(1)) |
| Scatter-gather | One account splits funds across intermediaries, which then pay a single destination | R2, R4 | Layering through money-mule networks (PML 2018, "Money Mule Networks" and Box 4) *(mapping only)* | "Cash transactions spilt across accounts to avoid reporting" (FIU-IND 2010, Ch. 8) |
| Gather-scatter | Many accounts pay a hub, which then pays many accounts | R3 | Victims "wire money into funnel accounts held by … money mules, who then quickly transferred the money" onward (PML 2018, Box 20) | As fan-in (RBI KYC MD, para 37; FIU-IND 2010, Ch. 7) |
| Bipartite | A set of input accounts pays a set of output accounts, many-to-many | R7 | "funds from different clients are mixed within the same accounts" (PML 2018, Proxy Networks) *(mapping only)* | "Doubtful large number of accounts having a common account holder, introducer or authorized signatory with no rationale" (FIU-IND 2010, Ch. 7) *(mapping only)* |
| Random | The dataset's eighth pattern, with no fixed shape (Altman et al., Fig. 2) | none directly | General layering (FATF FAQ) *(mapping only)* | Unusual patterns (RBI KYC MD, para 36(1)) *(mapping only)* |
| Structuring / smurfing | Splitting a large sum into transactions that each stay under a reporting threshold | R1 | "breaking up large amounts of cash into less conspicuous smaller sums" (FATF FAQ). Structuring and cuckoo smurfing (PML 2018, Box 2). Structuring VA transactions "in amounts under record-keeping or reporting thresholds" (VA RFI 2020) | Cash reports cover cash over ₹10 lakh (PML Rules, rule 3(1)(A)) and a series of integrally connected cash transactions within one month aggregating over ₹10 lakh (rule 3(1)(B)). "Multiple transactions of value just under the reporting threshold amount" (FIU-IND 2010, Ch. 7) |
| Rapid movement (pass-through) | Money arrives and leaves again almost at once | R2 | "Depositing VAs at an exchange and then often immediately … withdrawing" (VA RFI 2020). Mules "quickly transferred" funds (PML 2018, Box 20) | "High account turnover inconsistent with the size of the balance maintained" (RBI KYC MD, para 36(3)). "Large value cheques deposits in bank account followed by immediate cash withdrawals" (FIU-IND 2010, Ch. 8) |
| High-risk corridor | Flows involving higher-risk jurisdictions, unusual currencies or virtual assets | R5 | R.19 "Higher-risk countries" and R.15 "New technologies" (FATF Recommendations). "Red Flag Indicators Related to Geographical Risks" (VA RFI 2020) | Use of FATF Statements to identify jurisdictions that "do not or insufficiently apply the FATF Recommendations" (RBI KYC MD, Ch. IX, para 54). Cross-border wire transfers over ₹5 lakh reported (PML Rules, rule 3(1)(E)) |

Further hooks:
- **Suspicious transaction reporting.** FATF R.20 requires prompt reporting to the FIU on suspicion. INR.10 para 20 asks institutions to examine "all complex, unusual large transactions, and all unusual patterns of transactions, which have no apparent economic or lawful purpose".
- **In India.** PMLA s.12 sets the reporting entity's record and reporting duties. The STR definition is in PML Rules rule 2(1)(g). RBI KYC MD Ch. VI Part V (paras 35–37) covers ongoing monitoring, and Ch. VIII (from para 47) covers reporting to FIU-IND. Para 50 asks for robust software "throwing alerts".

## Sources

- **Altman et al. (2023).** E. Altman, J. Blanuša, L. von Niederhäusern, B. Egressy, A. Anghel, K. Atasu, *Realistic Synthetic Financial Transactions for Anti-Money Laundering Models*, NeurIPS 2023 Datasets and Benchmarks.
  - Proceedings: https://proceedings.neurips.cc/paper_files/paper/2023/hash/5f38404edff6f3f642d6fa5892479c42-Abstract-Datasets_and_Benchmarks.html
  - arXiv: https://arxiv.org/abs/2306.16424
- **FATF FAQ.** FATF, *Frequently Asked Questions*, "How is money laundered?" https://www.fatf-gafi.org/en/pages/frequently-asked-questions.html
- **PML 2018.** FATF, *Professional Money Laundering*, July 2018. https://www.fatf-gafi.org/en/publications/Methodsandtrends/Professional-money-laundering.html
- **VA RFI 2020.** FATF, *Virtual Assets Red Flag Indicators of Money Laundering and Terrorist Financing*, September 2020. https://www.fatf-gafi.org/en/publications/Methodsandtrends/Virtual-assets-red-flag-indicators.html
- **FATF Recommendations.** FATF, *International Standards on Combating Money Laundering and the Financing of Terrorism & Proliferation – The FATF Recommendations*, 2012, as updated. https://www.fatf-gafi.org/en/publications/Fatfrecommendations/Fatf-recommendations.html
- **CBO 2018.** FATF–Egmont Group, *Concealment of Beneficial Ownership*, July 2018, Annex E. https://egmontgroup.org/wp-content/uploads/2021/10/FATF-Egmont-Concealment-beneficial-ownership-annex-E.pdf
- **RBI KYC MD.** RBI, *Master Direction – Know Your Customer (KYC) Direction, 2016*, as updated. https://www.rbi.org.in/Scripts/BS_ViewMasDirections.aspx?id=11566
- **PMLA.** *The Prevention of Money-Laundering Act, 2002*, FIU-IND copy. https://fiuindia.gov.in/files/AML_Legislation/pmla_2002.html
- **PML Rules.** *Prevention of Money-laundering (Maintenance of Records) Rules, 2005*, FIU-IND copy as amended. https://fiuindia.gov.in/files/AML_Legislation/notification.html
- **FIU-IND 2010.** FIU-IND, *STR Trend Analysis Report*, 2010. https://fiuindia.gov.in/pdfs/downloads/STR%20Trend%20Analysis%20Report%20Final.pdf
  - It is old, so its examples are illustrative.
  - FIU-IND's current red-flag indicators are shared with reporting entities and are not published.

Paragraph and box numbers refer to the versions read on 2026-12-16.
