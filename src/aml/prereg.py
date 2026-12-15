"""Pre-registered choices. Frozen at tag prereg-v1; any later change is a reported deviation.

Human-readable version with rationale: PREREGISTRATION.md.
"""

SEED = 20221211

# ---- Split: time-based, day boundaries, inclusive. Test includes the Sep 11-18 generator tail.
SPLITS = {
    "train": ("2022-09-01", "2022-09-06"),
    "val": ("2022-09-07", "2022-09-08"),
    "test": ("2022-09-09", "2022-09-18"),
}
TEST_CORE = ("2022-09-09", "2022-09-10")  # sensitivity view: test without the tail (reported, not targeted)

# ---- Evaluation unit (account-day) and alert budget
W_DAYS = 3                       # TP window and suppression window, days
BUDGET_PER_1K = 5.0              # alerts per 1,000 active account-days, pooled over a split
BUDGET_CURVE = (1, 2, 5, 10, 20)

# ---- Rule parameters fixed in advance (only the score threshold in RULE_GRIDS is tuned)
STRUCT_USD = 10_000.0            # R1 reporting threshold (USD equivalent)
STRUCT_BAND = 0.10               # R1 "just under": [9,000, 10,000) USD
RAPID_HOURS = 24                 # R2 in->out max gap
RAPID_MIN_RATIO = 0.8            # R2 out/in amount ratio lower bound (upper bound 1.0)
RAPID_MIN_USD = 1_000.0          # R2 minimum inbound amount
CYCLE_MAX_LEN = 4                # R6 max hops
BIPARTITE_HUB_CAP = 50           # R7 receivers with more senders than this are ignored (hubs)
# R5: FATF lists after the Oct 2026 plenary intersected with the dataset's 33 bank countries -> empty.
HIGH_RISK_COUNTRIES: tuple[str, ...] = ()

# Score thresholds, ordered strict -> loose; the loosest is the SQL floor. A rule fires when score >= threshold.
# Tuning may also switch a rule off.
RULE_GRIDS: dict[str, tuple[float, ...]] = {
    "R1": (8, 7, 6, 5, 4, 3, 2),                                              # near-threshold payments in window
    "R2": (8, 6, 5, 4, 3, 2, 1),                                              # in->out pass-through pairs on day
    "R3": (50, 30, 20, 15, 10, 8, 6, 5, 4, 3),                          # distinct senders in window
    "R4": (50, 30, 20, 15, 10, 8, 6, 5, 4, 3),                          # distinct receivers in window
    "R5": (10_000_000, 5_000_000, 1_000_000, 500_000, 100_000, 50_000, 10_000),  # risky USD on day
    "R6": (1_000_000, 500_000, 100_000, 50_000, 10_000, 1_000, 0),      # min hop USD of a cycle
    "R7": (10, 8, 6, 5, 4, 3, 2, 1),                                    # co-senders sharing >=2 receivers
}

# ---- Models
NEG_SAMPLE_FRAC = 0.1            # train split only: keep all positives, 10% of negatives
_LGBM_BASE = {"objective": "binary", "subsample": 0.8, "subsample_freq": 1, "colsample_bytree": 0.8,
              "min_child_samples": 100, "verbose": -1}
LGBM_GRID: list[dict] = [
    {**_LGBM_BASE, "num_leaves": nl, "learning_rate": lr, "n_estimators": n}
    for nl in (15, 31, 63) for lr, n in ((0.05, 400), (0.03, 800))
]

# ---- Screening
INDIAN_NAMES_N = 10_000
SCREEN_MAX_ALERT_RATE = 0.02
SCREEN_WEIGHT_STEP = 0.1
SCREEN_THRESHOLDS = tuple(round(0.80 + 0.01 * i, 2) for i in range(19))  # 0.80 .. 0.98
INDIAN_FORM_COUNTS = {"given_surname": 7000, "given_given2_surname": 2000, "initial_surname": 1000}
HONORIFICS = frozenset({"mr", "mrs", "ms", "miss", "dr", "shri", "smt", "sri"})
CONNECTORS = frozenset({"bin", "ibn", "bint", "binti", "ould", "al", "el"})
# Transliteration: one variant per name, from the FIRST rule whose source substring occurs (all occurrences replaced).
TRANSLIT_RULES = (("mohammed", "muhammad"), ("muhammad", "mohammed"), ("mohamad", "muhammad"),
                  ("ou", "u"), ("ee", "i"), ("ph", "f"), ("kh", "k"), ("q", "k"), ("w", "v"))

# ---- Targets (hit/miss reported against these; misses reported as misses)
TARGETS = {
    "T1_recall_gain_pp": 10,       # model A account recall - rules recall, at equal budget, full test
    "T2_attempt_recall": 0.60,     # share of test pattern attempts caught by the tuned rule library
    "T3_alias_recall": 0.90,       # screening, test alias slice
    "T4_indian_alert_rate": 0.02,  # screening, test half of synthetic Indian names, namesakes included
}
# T5 (model B transaction-level F1): report only, no target.

# ==== v1.1 addendum (PREREGISTRATION_v1.1.md), frozen at tag prereg-v1.1 =========================
FEATURE_WINDOWS = (1, 3, 7)          # model A account-day feature windows, days ending d
SENSITIVITY_RULE_WINDOW = 7          # untargeted sensitivity row: R1/R3/R4/R6/R7 window, days
SENSITIVITY_RULES = ("R1", "R3", "R4", "R6", "R7")
