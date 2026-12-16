"""Parse OFAC SDN (sdn.csv + alt.csv) and the UN consolidated list (XML) into one name table.

Columns: entity_id ("OFAC:<ent_num>" | "UN:<reference number>"), source, kind
("individual" | "entity" | "vessel" | "aircraft"), name_id (row number), name, is_primary, quality
(UN alias quality, e.g. "Good" / "Low" / "a.k.a."; None for OFAC, whose CSV has no quality flag).
Every name is used (weak aliases included), as pre-registered.
"""
import csv
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd

OFAC_KIND = {"-0-": "entity", "individual": "individual", "vessel": "vessel", "aircraft": "aircraft"}


def _clean(s: str | None) -> str:
    s = (s or "").strip()
    return "" if s == "-0-" else s


def _ofac(list_dir: Path) -> list[dict]:
    rows, kinds = [], {}
    with open(list_dir / "sdn.csv", encoding="utf-8", newline="") as f:
        for r in csv.reader(f):
            if len(r) < 3 or not _clean(r[1]):
                continue  # trailing EOF marker / empty
            eid = f"OFAC:{r[0].strip()}"
            kinds[eid] = OFAC_KIND.get(r[2].strip(), "entity")
            rows.append({"entity_id": eid, "name": _clean(r[1]), "is_primary": True, "quality": None})
    with open(list_dir / "alt.csv", encoding="utf-8", newline="") as f:
        for r in csv.reader(f):
            if len(r) < 4 or not _clean(r[3]):
                continue
            eid = f"OFAC:{r[0].strip()}"
            if eid in kinds:
                rows.append({"entity_id": eid, "name": _clean(r[3]), "is_primary": False, "quality": None})
    for r in rows:
        r.update(source="OFAC", kind=kinds[r["entity_id"]])
    return rows


def _un(list_dir: Path) -> list[dict]:
    root = ET.parse(list_dir / "consolidated.xml").getroot()
    rows = []
    for group, tag, kind in (("INDIVIDUALS", "INDIVIDUAL", "individual"), ("ENTITIES", "ENTITY", "entity")):
        grp = root.find(group)  # an Element with no children is falsy, so test for None explicitly
        for node in ([] if grp is None else grp):
            eid = f"UN:{_clean(node.findtext('REFERENCE_NUMBER'))}"
            parts = [_clean(node.findtext(k)) for k in ("FIRST_NAME", "SECOND_NAME", "THIRD_NAME", "FOURTH_NAME")]
            primary = " ".join(p for p in parts if p)
            if primary:
                rows.append({"entity_id": eid, "name": primary, "is_primary": True, "quality": None})
            for a in node.findall(f"{tag}_ALIAS"):
                for name in _clean(a.findtext("ALIAS_NAME")).split(";"):  # some fields pack several aliases
                    if name.strip():
                        rows.append({"entity_id": eid, "name": name.strip(), "is_primary": False,
                                     "quality": _clean(a.findtext("QUALITY")) or None})
        for r in rows:
            r.setdefault("kind", kind)
    for r in rows:
        r["source"] = "UN"
    return rows


def load_entities(list_dir) -> pd.DataFrame:
    list_dir = Path(list_dir)
    df = pd.DataFrame(_ofac(list_dir) + _un(list_dir))
    df["name_id"] = range(len(df))
    return df[["entity_id", "source", "kind", "name_id", "name", "is_primary", "quality"]]
