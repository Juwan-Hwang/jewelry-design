"""Annotation resolve on the committed sample, built in a temp copy (never mutates the repo's out/)."""
import os, shutil
import pytest
from jkit.build import build
from jkit.annotate import resolve

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "designs", "ring-01-solitaire")


@pytest.mark.slow
def test_resolve_sample(tmp_path):
    d = tmp_path / "ring-01-solitaire"
    shutil.copytree(D, d, ignore=shutil.ignore_patterns("out"))
    build(str(d / "design.json"), renders=False, draw=False)
    r = resolve(str(d / "design.json"), str(d / "annotations" / "sample.json"))
    assert r["ok"]
    it = r["items"][0]
    assert it["nearest_part"]["id"].startswith("prong")
    assert it["spec"]["primary_path"] == "head.prong_d"
