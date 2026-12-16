"""Fill every <!-- m:KEY -->...<!-- /m --> marker in README.md from results/metrics.json. Idempotent.
Run: .venv/Scripts/python -m aml.eval && .venv/Scripts/python scripts/render_readme.py
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARK = re.compile(r"<!-- m:(\w+) -->.*?<!-- /m -->", re.S)


def render(text: str, m: dict) -> str:
    missing = sorted({k for k in MARK.findall(text) if k not in m})
    if missing:
        raise KeyError(f"README markers with no metric: {missing}")
    return MARK.sub(lambda g: f"<!-- m:{g[1]} -->{m[g[1]]}<!-- /m -->", text)


if __name__ == "__main__":
    readme = ROOT / "README.md"
    m = json.loads((ROOT / "results" / "metrics.json").read_text())["m"]
    old = readme.read_text(encoding="utf-8")
    new = render(old, m)
    readme.write_text(new, encoding="utf-8", newline="\n")
    print("README.md unchanged" if new == old else "README.md updated")
    sys.exit(0)
