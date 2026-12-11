"""Paths and engine settings. Values here are plumbing, not pre-registered choices (see prereg.py)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
DB_PATH = DATA_DIR / "aml.duckdb"
TMP_DIR = DATA_DIR / "tmp"
LIST_DIR = DATA_DIR / "lists"
CASES_DB = DATA_DIR / "cases.sqlite"
RESULTS_DIR = ROOT / "results"
FIG_DIR = ROOT / "figures"

MEMORY_LIMIT = "1GB"
THREADS = 2
