# Models tried

Synthetic data (IBM AMLworld HI-Small). Selection on the validation split only (Sep 7-8),
by PR-AUC over the pre-registered 6-config grid; every config is listed, selected or dropped.

## Model A: account-day (headline)

| config | num_leaves | learning_rate | n_estimators | val PR-AUC | status |
|---|---|---|---|---|---|
| 0 | 15 | 0.05 | 400 | 0.2365 | dropped |
| 1 | 15 | 0.03 | 800 | 0.2432 | dropped |
| 2 | 31 | 0.05 | 400 | 0.2478 | dropped |
| 3 | 31 | 0.03 | 800 | 0.2574 | dropped |
| 4 | 63 | 0.05 | 400 | 0.2542 | dropped |
| 5 | 63 | 0.03 | 800 | 0.2623 | selected |

## Model B: transaction

| config | num_leaves | learning_rate | n_estimators | val PR-AUC | status |
|---|---|---|---|---|---|
| 0 | 15 | 0.05 | 400 | 0.3252 | dropped |
| 1 | 15 | 0.03 | 800 | 0.3913 | dropped |
| 2 | 31 | 0.05 | 400 | 0.3628 | dropped |
| 3 | 31 | 0.03 | 800 | 0.3956 | dropped |
| 4 | 63 | 0.05 | 400 | 0.3780 | dropped |
| 5 | 63 | 0.03 | 800 | 0.4082 | selected |

Model B transaction threshold (max validation F1): 0.684101 (val F1 0.4428).
No other model family was tried.
