"""prongs.profile (jkit/prongs.py): parameter merging, sections, centreline laws, error codes, one loft (fast, no gate)."""
import math
import numpy as np
import pytest
from jkit import parts, prongs as PR, tools


def _head(prong_d=1.1, ov=0.25):
    _, gd = parts.gem_round_brilliant(6.5, 0.0)
    return PR.Head(gd, prong_d, ov, None, None, 0.35, parts.pavilion_radius_at, parts.crown_radius_at)


def _P(**blocks):
    return PR.merged(blocks)


def _cl(H, P, z_v=-2.0):
    stem_r = H.R + H.pd / 2 - H.ov
    return PR.centreline(H, P, (H.R + 1.2, -3.5), np.array([0.0, 1.0]), stem_r, z_v, H.pd)


def test_merged_defaults_and_optional_blocks():
    P = PR.merged(None)
    assert P["split"] is None and P["rail"] is None
    assert P["tip"]["style"] == "ball" and P["cross_section"]["shape"] == "round"
    P = PR.merged({"tip": {"style": "claw"}, "split": {"gap": 0.5}, "rail": {}})
    assert P["tip"]["style"] == "claw" and P["tip"]["length"] == PR.PROFILE_DEFAULTS["tip"]["length"]
    assert P["split"]["gap"] == 0.5 and P["split"]["twin_d"] is None and P["split"]["widen"] == PR.SPLIT_DEFAULTS["widen"]
    assert P["rail"] == PR.RAIL_DEFAULTS


@pytest.mark.parametrize("shape", ["round", "oval", "knife_edge", "tapered_square", "flat_tab"])
def test_unit_sections_share_topology(shape):
    U = PR.unit_section(shape, 0.5)
    assert U.shape == (PR.NSEC, 2) and np.all(np.abs(U) <= 1 + 1e-9)
    assert U[0, 0] > 0.9 and abs(U[0, 1]) < 1e-9          # starts at +b
    assert PR.unit_section(shape, 0.5, 28).shape == (28, 2)


def test_knife_edge_has_outer_ridge():
    U = PR.unit_section("knife_edge", 0.8)
    top = U[np.argmax(U[:, 1])]
    bottom = U[np.argmin(U[:, 1])]
    assert abs(top[0]) < 1e-6 and top[1] == pytest.approx(1.0)  # ridge on +n
    width_at = lambda y: np.ptp(U[np.abs(U[:, 1] - y) < 0.2, 0]) if (np.abs(U[:, 1] - y) < 0.2).sum() > 1 else 0
    assert width_at(0.7) < width_at(-0.7)                       # outer half narrower than inner half
    assert bottom[1] == pytest.approx(-1.0)


def test_unknown_section_is_a_profile_error():
    with pytest.raises(PR.ProfileError) as e:
        PR.unit_section("hexagon")
    assert e.value.code == "PRONG_SECTION_UNKNOWN"


def test_fillet_is_tangent():
    X = np.array([1.0, 1.0])
    d1, d2 = np.array([0.0, 1.0]), np.array([-1.0, 0.0])
    arc, A, B = PR._arc(X, d1, d2, 0.5)
    assert np.allclose(arc[0], A) and np.allclose(arc[-1], B)
    C = A + np.array([-0.5, 0.0])
    assert np.allclose(np.linalg.norm(arc - C, axis=1), 0.5)


def test_claw_centreline_marks_and_bend():
    H = _head()
    P = _P(tip={"style": "claw", "length": 0.8, "thickness": 1.2, "point_d": 1.1})
    C = _cl(H, P)
    order = [C.S[k] for k in ("root", "stem_start", "seat_bottom", "seat_top", "bend_end", "end")]
    assert order == sorted(order)
    assert C.P[C.marks["seat_bottom"], 1] == pytest.approx(H.gb)
    assert C.bend_radius_effective >= 0.55 * 1.2 - 1e-9          # never tighter than the claw is thick
    w, h, blend, _ = PR.laws(H, P, C, H.pd)
    assert float(w(C.S["seat_bottom"])) == pytest.approx(H.pd)
    assert float(w(C.s[-1])) == pytest.approx(1.1)
    assert float(blend(C.S["seat_bottom"])) == 0 and float(blend(C.s[-1])) == 1


def test_taper_base_to_seat():
    H = _head()
    P = _P(taper={"base_d": 1.4, "tip_d": 1.0}, tip={"style": "claw"})
    C = _cl(H, P)
    w, _, _, _ = PR.laws(H, P, C, H.pd)
    assert float(w(0.0)) == pytest.approx(1.4)
    assert float(w(C.S["seat_bottom"])) == pytest.approx(H.pd)
    assert float(w(C.S["bend_end"])) == pytest.approx(1.0)


def test_error_codes():
    H = _head()
    with pytest.raises(PR.ProfileError) as e:
        _cl(H, _P(tip={"style": "claw", "length": 0.05}))
    assert e.value.code == "PRONG_TIP_TOO_SHORT"
    with pytest.raises(PR.ProfileError) as e:
        _cl(H, _P(tip={"style": "claw", "length": 3.0}, path={"bend_radius": 1.5}))
    assert e.value.code == "PRONG_TIP_TOO_LOW"
    with pytest.raises(PR.ProfileError) as e:
        PR._build_prong(H, _P(split={}), 0.0, (H.R + 1.2, -3.5), np.array([0.0, 1.0]), -2.0, 0.9)
    assert e.value.code == "PRONG_SPLIT_BALL"
    with pytest.raises(PR.ProfileError) as e:
        PR._build_prong(H, _P(path={"splay_deg": 5}), 0.0, (H.R + 1.2, -3.5), np.array([0.0, 1.0]), -2.0, 0.9, halo=True)
    assert e.value.code == "PRONG_SPLAY_WITH_HALO"


def test_stations_are_dense_and_end_at_the_claw_end():
    H = _head()
    C = _cl(H, _P(tip={"style": "claw"}))
    ss = PR.stations(C, H)
    assert ss[0] == 0 and ss[-1] == pytest.approx(C.s[-1])
    assert np.all(np.diff(ss) > 0.06 - 1e-9) and np.diff(ss).max() < 0.35


def test_one_claw_lofts_to_a_valid_solid():
    H = _head()
    P = _P(tip={"style": "claw", "length": 0.8, "thickness": 1.2, "point_d": 1.1}, taper={"tip_d": 1.15})
    C = _cl(H, P)
    s, line, end = PR.loft_claw(H, P, C, 0.3, H.pd)
    assert s.isValid() and s.Volume() > 1.0
    assert end is not None and end[2] > H.gt                     # the point lies on the crown, above the girdle
    assert end[2] < H.gd["z_table"]                               # ...and below the table


def test_schema_accepts_profile_and_list_types_reports_it(repo):
    import json, os
    s = json.load(open(os.path.join(str(repo), "designs", "ring-01-solitaire", "design.json")))
    s["prongs"] = {"profile": {"cross_section": {"shape": "knife_edge", "aspect": 1.3}, "tip": {"style": "v_tip"}}}
    assert tools.call("validate_design", {"spec": s})["ok"]
    s["prongs"]["profile"]["tip"]["style"] = "hook"
    assert not tools.call("validate_design", {"spec": s})["ok"]
    t = {x["type"]: x for x in tools.call("list_types", {})["types"]}
    assert "prongs" in t["ring.solitaire"]["optional"] and "prongs" in t["ring.engagement"]["defaults"]


def test_schema_accepts_collar_and_round_tongue(repo):
    import json, os
    s = {"id": "collar-test", "type": "ring.engagement", "metal": "pt950",
         "size": {"inner_circumference_mm": 50.9, "declared": {"system": "hk", "value": 12}},
         "stone": {"cut": "round_brilliant", "material": "diamond", "carat": 1.0},
         "head": {"gallery_wire_d": 1.15, "gallery_height": 1.2}}
    s["prongs"] = {"profile": {"tip": {"style": "claw", "section": "round"}}}
    assert tools.call("validate_design", {"spec": s})["ok"]
    s["prongs"]["profile"]["tip"]["section"] = "square"
    assert not tools.call("validate_design", {"spec": s})["ok"]


def test_round_tongue_dome_nose_is_valid():
    P = _P(cross_section={"shape": "knife_edge", "aspect": 1.08, "ridge": 0.25},
           tip={"style": "claw", "section": "round", "length": 0.55, "thickness": 1.0, "point_d": 0.85, "bite": 0.08},
           taper={"tip_d": 0.95})
    H = _head(prong_d=1.08, ov=0.15)
    C = _cl(H, P)
    s, line, end = PR.loft_claw(H, P, C, 0.3, H.pd)
    assert s.isValid() and s.Volume() > 1.0
    assert end is not None and end[2] > H.gt
