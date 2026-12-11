"""Pre-registered choices. Frozen at tag prereg-v1; any later change is a reported deviation.

Human-readable version: PREREGISTRATION.md.
"""

SEED = 20221211

# Time-based split on day boundaries (inclusive). Test includes the thin Sep 11-18 generator tail.
SPLITS = {
    "train": ("2022-09-01", "2022-09-06"),
    "val": ("2022-09-07", "2022-09-08"),
    "test": ("2022-09-09", "2022-09-18"),
}
