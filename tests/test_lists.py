import shutil
from pathlib import Path

import pytest

from aml.screening import lists

DATA = Path(__file__).parent / "data"


@pytest.fixture(scope="module")
def ents(tmp_path_factory):
    d = tmp_path_factory.mktemp("lists")
    shutil.copy(DATA / "sdn_sample.csv", d / "sdn.csv")
    shutil.copy(DATA / "alt_sample.csv", d / "alt.csv")
    shutil.copy(DATA / "un_sample.xml", d / "consolidated.xml")
    return lists.load_entities(d)


def test_ofac_alias_joined(ents):
    a = ents[ents.entity_id == "OFAC:9001"]
    assert a.is_primary.sum() == 1 and (~a.is_primary).sum() == 2
    assert set(a.kind) == {"entity"}
    assert ents.loc[ents.entity_id == "OFAC:9003", "kind"].item() == "vessel"


def test_un_individual_name_assembled(ents):
    u = ents[ents.entity_id == "UN:TSi.001"]
    assert u[u.is_primary].name.item() == "QORAN VELDT MOSSA"
    assert sorted(u.quality.dropna()) == ["Good", "Low", "Low"] and len(u) == 4  # ";" split, empty dropped
    assert "Abu Q." in set(u.name)
    assert set(ents[ents.entity_id == "UN:TSe.001"].kind) == {"entity"}


def test_name_ids_unique_and_eof_skipped(ents):
    assert ents.name_id.is_unique and len(ents) == 3 + 3 + 4 + 2
