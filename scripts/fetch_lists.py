"""Fetch the public sanctions lists into data/lists/ (gitignored) and record a manifest.

OFAC SDN primary names (SDN.CSV) and aliases (ALT.CSV) from the Sanctions List Service exports; the UN
Security Council consolidated list (XML). Public-domain / public-use data; see data_sources.md.
Writes data/lists/lists_manifest.json: url, fetched_at (UTC), sha256, bytes per file.
Run: .venv/Scripts/python scripts/fetch_lists.py
"""
import hashlib
import json
import urllib.request
from datetime import datetime, timezone

from aml import config

URLS = {
    "sdn.csv": "https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/SDN.CSV",
    "alt.csv": "https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/ALT.CSV",
    "consolidated.xml": "https://scsanctions.un.org/resources/xml/en/consolidated.xml",
}


def main() -> dict:
    config.LIST_DIR.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for name, url in URLS.items():
        req = urllib.request.Request(url, headers={"User-Agent": "aml-monitor/0.1 (research)"})
        with urllib.request.urlopen(req, timeout=180) as r:
            data = r.read()
        (config.LIST_DIR / name).write_bytes(data)
        manifest[name] = {"url": url, "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                          "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
    (config.LIST_DIR / "lists_manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
