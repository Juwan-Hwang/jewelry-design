"""Fused claw junctions (rules/gate.json change 2026-12-21): the crotch profile measure of jkit/gate.py
(_crotch_profiles) on synthetic notches with known geometry, the rule wiring, and the head.stem builder option."""
import json, os
import numpy as np
import pytest
import cadquery as cq
import trimesh

from jkit import gate as GT, engagement as E

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _notch_mesh(tmp_path, profile):
    """A 4 x 4 x 3 mm block with a notch cut from its top along X; `profile` = (y, z) polygon of the notch section."""
    blk = cq.Workplane("XY").box(4, 4, 3).translate((0, 0, -1.5))
    cut = cq.Workplane("YZ").polyline(profile).close().extrude(6).translate((-3, 0, 0))
    s = blk.cut(cut).val()
    p = str(tmp_path / "n.stl")
    cq.exporters.export(s, p, exportType="STL", tolerance=0.002, angularTolerance=0.05)
    return trimesh.load(p, force="mesh")


def _measure(mesh, y_wall, z, half):
    """Profile from a point on the notch's -y wall at height z (normal +y, gap 2 * half)."""
    P = np.array([[0.0, y_wall, z]])
    N = np.array([[0.0, 1.0, 0.0]])
    return GT._crotch_profiles(mesh, P, N, np.array([2 * half]), 0.75, 0.5)


def test_flat_floored_slot_radius_is_half_its_width(tmp_path):
    # slot 0.4 wide, 0.3 deep, opening into air above: largest circle touching the floor = 0.2
    m = _notch_mesh(tmp_path, [(-0.2, -0.3), (0.2, -0.3), (0.2, 0.5), (-0.2, 0.5)])
    floor, rad, mouth, depth, A = _measure(m, -0.2, -0.15, 0.2)
    assert floor[0] and abs(A[0][2] + 0.3) < 0.01
    assert abs(rad[0] - 0.2) < 0.02
    assert mouth[0] < 0.45            # never reaches the 0.5 mm opening before its walls end


def test_sharp_v_has_no_radius_and_wide_v_opens(tmp_path):
    # V notch, 90 deg, apex 0.6 below the top: radius ~ 0; 0.5 mm wide 0.25 above the apex
    m = _notch_mesh(tmp_path, [(0.0, -0.6), (0.8, 0.2), (-0.8, 0.2)])
    floor, rad, mouth, depth, _ = _measure(m, -0.1, -0.5, 0.1)
    assert floor[0]
    assert rad[0] < 0.03
    assert mouth[0] >= 0.5 and abs(depth[0] - 0.25) < 0.03


def test_rolling_ball_floor_measures_its_radius(tmp_path):
    # U notch: walls 0.5 apart with a full round bottom of radius 0.25
    t = np.linspace(np.pi, 2 * np.pi, 40)
    prof = [(0.25 * np.cos(a), 0.25 * np.sin(a)) for a in t] + [(0.25, 0.5), (-0.25, 0.5)]
    m = _notch_mesh(tmp_path, prof)
    floor, rad, _, _, _ = _measure(m, -0.25, 0.1, 0.25)
    assert floor[0] and abs(rad[0] - 0.25) < 0.02


def test_rules_carry_the_crotch_rules_and_change_record():
    r = json.load(open(os.path.join(ROOT, "rules", "gate.json")))
    ids = {x["id"]: x for x in r["rules"]}
    assert ids["openings.min_gap"]["limit"] == 0.5
    assert ids["openings.crotch_radius"]["limit"] == 0.15 and ids["openings.crotch_mouth"]["limit"] == 0.5
    assert ids["openings.crotch_mouth"]["probe_mm"] == 0.75
    assert any(c["date"] == "2026-12-21" and "crotch" in c["what"] for c in r["changes"])


def test_stem_option_is_off_by_default_and_needs_a_collar():
    assert "stem" in E.HEAD_OPTIONAL
    hd = {"gallery_radius": 1.58, "gallery_wire_d": 1.0}
    with pytest.raises(E.BuildError) as e:
        E._stem_root({"head": {"stem": {}}}, {"z_culet": 10.0}, hd, (1.58, 10.0), None, False)
    assert "STEM_NEEDS_COLLAR" in str(e.value.args)
    assert E._stem_root({"head": {}}, {"z_culet": 10.0}, hd, (1.58, 10.0), 10.4, False) == (1.58, 10.0)


def test_stem_solid_is_a_post_with_a_bowl_round_the_culet():
    hd = {"gallery_radius": 1.08, "gallery_wire_d": 1.06, "gallery_skirt": 0.55, "gallery_skirt_taper": 0.05,
          "stem": dict(E.STEM_DEFAULTS, dish=0.7, z_culet=10.25)}
    s = E._stem_solid(hd, 9.95, 0.85)
    assert s.isValid() and len(s.Solids()) == 1
    bb = s.BoundingBox()
    assert abs(bb.xmax - (1.08 + 0.53)) < 1e-3 and abs(bb.zmax - (9.95 - 0.53 + 0.85)) < 1e-3
    # the culet keeps the bowl's clearance
    v = cq.Vertex.makeVertex(0, 0, 10.25)
    assert abs(s.distance(v) - 0.7) < 1e-3
