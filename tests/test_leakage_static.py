import re
from pathlib import Path

SQL = Path(__file__).resolve().parents[1] / "sql"
LABEL_TABLES = re.compile(r"(?i)tx_label|is_laundering|pattern_tx|acct_launder_day")


def test_leakage_static():
    files = list((SQL / "rules").glob("*.sql")) + list((SQL / "features").glob("*.sql"))
    assert files, "no rule/feature SQL found"
    offenders = [f.name for f in files if LABEL_TABLES.search(f.read_text())]
    assert offenders == []


def test_rule_python_never_reads_labels():
    src = (SQL.parent / "src" / "aml" / "rules.py").read_text()
    assert not LABEL_TABLES.search(src)
