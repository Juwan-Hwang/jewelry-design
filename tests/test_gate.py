"""Gate behaviour on real built geometry (slow: CadQuery build + gate)."""
import json, os, shutil
import pytest
from jkit.build import build
from jkit.gate import run_gate

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DESIGN = os.path.join(ROOT, "designs", "ring-01-solitaire", "design.json")


def _place(tmp_path, spec):
    # inside the repo tree is not needed: find_rules_dir falls back to <package>/../rules
    d = tmp_path / spec["id"]
    d.mkdir()
    p = d / "design.json"
    p.write_text(json.dumps(spec))
    return str(p)


@pytest.mark.slow
def test_gate_catches_thin_prongs(tmp_path):
    spec = json.load(open(DESIGN))
    spec["head"].update({"prong_d": 0.8, "tip_d": 0.8})  # thin prong; tip measures < 0.8 after the seat/tip cut
    p = _place(tmp_path, spec)
    build(p, renders=False, draw=False)
    r = run_gate(p)
    assert r["ok"] is False
    ids = {f.split("@")[0] for f in r["failed"]}
    assert "wall.prong_tip_ge_1ct" in ids or "wall.prong_tip" in ids
    assert any(c["id"] == "wall.prong_tip" and c["status"] == "fail" for c in r["checks"])


@pytest.mark.slow
def test_gate_detects_stale_build(tmp_path):
    spec = json.load(open(DESIGN))
    p = _place(tmp_path, spec)
    build(p, renders=False, draw=False)
    spec["band"]["width"] = 2.1
    open(p, "w").write(json.dumps(spec))
    r = run_gate(p)
    assert "build.fresh" in r["failed"]


@pytest.mark.slow
def test_repo_design_passes(tmp_path):
    spec = json.load(open(DESIGN))
    p = _place(tmp_path, spec)
    r = run_gate(p, build_first=True)
    assert r["ok"], r["failed"]
