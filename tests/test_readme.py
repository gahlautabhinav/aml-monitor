import importlib.util
from pathlib import Path

import pytest

from aml import eval as aml_eval

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("render_readme", ROOT / "scripts" / "render_readme.py")
rr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rr)


def test_readme_markers_resolve():
    m = aml_eval.collect()["m"]
    keys = rr.MARK.findall((ROOT / "README.md").read_text(encoding="utf-8"))
    assert keys and all(k in m for k in keys)


def test_readme_numbers_match_results():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert rr.render(text, aml_eval.collect()["m"]) == text


def test_render_idempotent_and_strict():
    m = {"a": "1.0%", "b": "x"}
    once = rr.render("<!-- m:a -->old<!-- /m --> and <!-- m:b --><!-- /m -->", m)
    assert once == "<!-- m:a -->1.0%<!-- /m --> and <!-- m:b -->x<!-- /m -->"
    assert rr.render(once, m) == once
    with pytest.raises(KeyError):
        rr.render("<!-- m:zzz --><!-- /m -->", m)
