import pytest

from aml import db, labels
from fixture import write_fixture


@pytest.fixture(scope="session")
def fixture_dir(tmp_path_factory):
    d = tmp_path_factory.mktemp("raw")
    write_fixture(d)
    return d


@pytest.fixture(scope="session")
def fixture_con(fixture_dir, tmp_path_factory):
    tmp = tmp_path_factory.mktemp("db")
    con = db.connect(tmp / "t.duckdb", tmp_dir=tmp / "spill")
    db.load_raw(con, fixture_dir)
    labels.load_patterns(con, fixture_dir / "HI-Small_Patterns.txt")
    labels.build_involvement(con)
    yield con
    con.close()
