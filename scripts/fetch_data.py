"""Download IBM AMLworld HI-Small (synthetic) from Kaggle and verify sha256 checksums.

Dataset: "IBM Transactions for Anti Money Laundering (AML)", Kaggle ealtman2019.
Auth: Kaggle API token from $KAGGLE_API_TOKEN or ~/.kaggle/access_token (sent as a Bearer
header; never printed). Files land in data/raw/, which is gitignored.
"""
import hashlib
import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
URL = "https://www.kaggle.com/api/v1/datasets/download/ealtman2019/ibm-transactions-for-anti-money-laundering-aml/{}"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def expected() -> dict[str, str]:
    lines = (ROOT / "checksums.sha256").read_text().splitlines()
    return {name: digest for digest, name in (ln.split() for ln in lines if ln.strip())}


def _token() -> str:
    tok = os.environ.get("KAGGLE_API_TOKEN")
    if not tok:
        p = Path.home() / ".kaggle" / "access_token"
        if not p.exists():
            sys.exit("No Kaggle token: set KAGGLE_API_TOKEN or create ~/.kaggle/access_token")
        tok = p.read_text().strip()
    return tok


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    ok = 0
    for name, digest in expected().items():
        dest = RAW_DIR / name
        if not (dest.exists() and sha256(dest) == digest):
            part = dest.with_suffix(dest.suffix + ".part")
            req = urllib.request.Request(URL.format(name), headers={"Authorization": f"Bearer {_token()}"})
            with urllib.request.urlopen(req) as r, open(part, "wb") as f:
                while chunk := r.read(1 << 20):
                    f.write(chunk)
            if sha256(part) != digest:
                part.unlink()
                sys.exit(f"checksum mismatch: {name}")
            part.replace(dest)
        ok += 1
    print(f"{ok} files OK")


if __name__ == "__main__":
    main()
