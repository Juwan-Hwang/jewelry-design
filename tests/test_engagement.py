"""ring.engagement: registry/schema behaviour (fast) and build + gate on real geometry (slow)."""
import copy, json, os, shutil
import numpy as np
import pytest
from jkit import tools

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# frozen copy of the ring-02 spec so the tests do not depend on the design (or its delivery state) being in the tree
SPEC02 = os.path.join(ROOT, "tests", "fixtures", "ring-02-cathedral-halo.json")


def _spec():
    return json.load(open(SPEC02))


def test_list_types_has_engagement(repo):
    r = tools.call("list_types", {})
    t = {x["type"]: x for x in r["types"]}
    assert r["ok"] and "ring.engagement" in t and "ring.solitaire" in t
    assert set(t["ring.engagement"]["defaults"]) == {"shank", "head", "hidden_halo", "pave", "prongs"}
    assert "pave_stone[i]" in t["ring.engagement"]["parts"]


def test_wrong_block_for_type_is_explained(repo):
    s = _spec()
    s["band"] = {"width": 2}
    s["head"]["bogus"] = 1
    r = tools.call("validate_design", {"spec": s})
    assert not r["ok"]
    by = {e["path"]: e for e in r["errors"]}
    assert "shank" in by["band"]["hint"] and "pave" in by["band"]["allowed_blocks"]
    assert "gallery_radius" in by["head"]["allowed_keys"]
    s2 = json.load(open(os.path.join(ROOT, "designs", "ring-01-solitaire", "design.json")))
    s2["pave"] = {}
    r2 = tools.call("validate_design", {"spec": s2})
    assert any(e["path"] == "pave" for e in r2["errors"])


def test_builder_error_codes(repo):
    s = _spec()
    s["hidden_halo"]["count"] = 13
    os.makedirs(repo / "designs" / "ring-02-cathedral-halo", exist_ok=True)
    assert tools.call("write_design", {"id": "ring-02-cathedral-halo", "spec": s})["ok"]
    r = tools.call("build", {"id": "ring-02-cathedral-halo"})
    assert r["ok"] is False and r["error"] == "HALO_COUNT" and "hint" in r


def test_sphere_fit_on_half_buried_bead():
    import trimesh
    from jkit.gate import _sphere_fit
    m = trimesh.creation.icosphere(4, 0.275)
    pts, fi = trimesh.sample.sample_surface_even(m, 600, seed=0)
    n = m.face_normals[fi]
    cap = pts[:, 2] > 0.05  # only the exposed cap, like a bead fused into a shank
    c, r, k = _sphere_fit(pts[cap], n[cap])
    assert abs(2 * r - 0.55) < 0.01 and k > 50


@pytest.mark.slow
def test_ring02_v1_builds_and_gate_finds_halo_rail_skins(repo):
    """ring-02-v1 (frozen spec) builds; the gate passes every rule except wall.halo_rail: the rail top over each halo
    seat and the lip under it are 0.07-0.2 mm skins, which the part-wide p10 on nearest-vertex labels used to hide."""
    d = repo / "designs" / "ring-02-cathedral-halo"
    d.mkdir(parents=True, exist_ok=True)
    shutil.copy(SPEC02, d / "design.json")
    b = tools.call("build", {"id": "ring-02-cathedral-halo"})
    assert b["ok"], b
    g = tools.call("gate", {"id": "ring-02-cathedral-halo"})
    assert g["ok"] is False and g["failed"] == ["wall.halo_rail@halo_rail"], g["failed"]
    rep = json.load(open(d / "out" / "gate_last.json"))
    rail = rep["measured"]["walls"]["halo_rail"]["all"]
    assert rail["min"] < 0.2 and rail["stat"] < 0.8
    ids = {c["id"] for c in rep["checks"]}
    for rid in ("stones.min_spacing", "melee.girdle_below_surface", "melee.girdle_overlap", "bead.min_diameter",
                "melee.seat_floor", "melee.outside_wall", "shank.min_width", "shank.min_thickness",
                "shank.bridge_height", "wall.cathedral", "wall.halo_rail", "weight.range_ext"):
        assert rid in ids, rid
    assert not any(c.get("pending_ratification") for c in rep["checks"] if c["id"] == "stones.min_spacing")  # ratified 2026-12-20


@pytest.mark.slow
def test_ring02_open_rail_passes_gate(repo):
    """The hidden-halo rail fix (hidden_halo.rail_top open + rail_bottom_margin, lower gallery) passes the full gate."""
    s = _spec()
    s["hidden_halo"].update({"rail_top": "open", "rail_bottom_margin": 0.85})
    s["head"]["gallery_drop"] = 3.1
    s["pave"]["start_deg"] = 23
    d = repo / "designs" / "ring-02-cathedral-halo"
    d.mkdir(parents=True, exist_ok=True)
    assert tools.call("write_design", {"id": "ring-02-cathedral-halo", "spec": s})["ok"]
    assert tools.call("build", {"id": "ring-02-cathedral-halo"})["ok"]
    g = tools.call("gate", {"id": "ring-02-cathedral-halo"})
    assert g["ok"], g["failed"]
    rail = json.load(open(d / "out" / "gate_last.json"))["measured"]["walls"]["halo_rail"]["all"]
    assert rail["local"]["worst"]["stat"] >= 0.8


def test_rail_options_validate(repo):
    s = _spec()
    s["hidden_halo"]["rail_top"] = "open"
    assert tools.call("validate_design", {"spec": s})["ok"]
    s["hidden_halo"]["rail_top"] = "flush"
    assert not tools.call("validate_design", {"spec": s})["ok"]


@pytest.mark.slow
def test_gate_catches_crowded_pave(repo):
    s = _spec()
    s.pop("hidden_halo")
    s["pave"].update({"gap": 0.08, "end_deg": 40, "sides": 1})  # girdles 0.08 mm apart < 0.15
    d = repo / "designs" / "ring-02-cathedral-halo"
    d.mkdir(parents=True, exist_ok=True)
    assert tools.call("write_design", {"id": "ring-02-cathedral-halo", "spec": s})["ok"]
    assert tools.call("build", {"id": "ring-02-cathedral-halo"})["ok"]
    g = tools.call("gate", {"id": "ring-02-cathedral-halo"})
    assert not g["ok"]
    assert any(f.startswith("stones.min_spacing@") for f in g["failed"])
