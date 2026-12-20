"""ring-03 v5 tooling: shank.cathedral.merge (shoulders sweeping up into the collar), the crowned_ridge claw section,
prongs.profile.root_fillet (real fillets at the claw roots) and the polished-platinum render environment."""
import json, math, os
import numpy as np
import pytest

from jkit import engagement as E, prongs as PR, render, sizes, tools

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPEC03 = os.path.join(ROOT, "tests", "fixtures", "ring-03-six-claw-v3.json")
MERGE = {"ro": 2.08, "ri": 1.08, "inset": 0.03, "z_top": 9.6 + 0.7, "flare_exp": 2.0, "flare_top": 0.6, "lip": 0.9,
         "row_deg": 1.0, "nsec": 72}


def _shank(merge=None):
    spec = json.load(open(SPEC03))
    r_in = sizes.inner_circumference(spec["size"]) / (2 * math.pi)
    sh = E._merged(E.SHANK_DEFAULTS, spec["shank"])
    return E.Shank(r_in, sh, arch_peak=(8.82, 10.3043), surface="fair", merge=merge)


def test_merge_absent_leaves_the_fair_shank_unchanged():
    a, b = _shank(), _shank()
    assert a.merge is None and not hasattr(a, "gf")
    assert np.array_equal(a.fair_rows(), b.fair_rows())
    assert a.fair_rows().shape == (180, a.FAIR_NSEC, 3)


def test_merge_flares_the_top_and_keeps_the_centreline():
    plain, m = _shank(), _shank(MERGE)
    rows = m.fair_rows()
    assert rows.shape == (360, 72, 3)
    top = rows[0]                                   # theta 0: section under the head
    assert np.abs(top[:, 1]).max() > 1.85       # flanks flare out to the collar outline (~ro - inset)
    assert np.abs(rows[180][:, 1]).max() == pytest.approx(np.abs(plain.fair_rows()[90][:, 1]).max(), abs=0.02)  # back
    for th in (0.0, 5.0, 20.0, 90.0):                # pave / crest centreline untouched
        assert m.r_out(th) == plain.r_out(th) and m.width(th) == plain.width(th)
    assert float(m.hh(0.0)) > 0.3 and float(m.hh(30.0)) == pytest.approx(0.0, abs=1e-3)   # lips only under the head
    # lips stay below the collar top (z_top + 0.15 here): nothing stands proud of the collar
    assert rows[:40, :, 2].max() < MERGE["z_top"] + 0.15 + 0.05


def test_merge_needs_a_collar_and_a_fair_shank():
    spec = json.load(open(SPEC03))
    spec["shank"]["cathedral"]["merge"] = {}
    spec["shank"]["surface"] = "loft"
    with pytest.raises(E.BuildError) as ei:
        E.ring_engagement(spec)
    assert ei.value.payload["code"] == "SHANK_MERGE_UNSUPPORTED"


def test_crowned_ridge_section():
    for ns in (32, 48):
        flat = PR.unit_section("crowned_ridge", ridge=1.0, nsec=ns)
        assert np.allclose(flat, PR.unit_section("crowned", nsec=ns))   # ridge 1 = plain crowned
        k = PR.unit_section("crowned_ridge", ridge=0.6, nsec=ns)
        out = k[:, 1] > 0
        assert np.all(np.abs(k[out, 0]) <= np.abs(flat[out, 0]) + 1e-12)   # outer half pinched towards a crest
        assert np.allclose(k[~out], flat[~out])                            # bearing face unchanged
        assert np.abs(k[:, 0]).max() == pytest.approx(1.0) and k[:, 1].max() == pytest.approx(1.0)


def test_schema_accepts_the_v5_keys():
    spec = json.load(open(SPEC03))
    spec["shank"]["cathedral"]["merge"] = {"inset": 0.03, "rise": 0.7}
    spec["prongs"]["profile"]["cross_section"]["shape"] = "crowned_ridge"
    spec["prongs"]["profile"]["root_fillet"] = 0.1
    r = tools.call("validate_design", {"spec": spec})
    assert r["ok"] and r.get("valid", True), r


def test_polished_env_has_crisp_dark_horizon_and_bright_sources():
    cam = render._look((-0.55, 0.75, -0.35))
    d = lambda v: np.asarray(v, float) / np.linalg.norm(v)
    horizon = render._env_platinum(d([1.0, 0.3, 0.0]), cam)
    floor = render._env_platinum(d([0.0, 0.0, -1.0]), cam)
    sky = render._env_platinum(d([0.0, 0.3, 1.0]), cam)
    assert horizon < 0.3 and floor > 1.0 and sky > 1.5          # high contrast: dark line vs white sources
    g = np.random.default_rng(1).normal(size=(5000, 3))
    g /= np.linalg.norm(g, axis=1, keepdims=True)
    e1, e2 = render._env_platinum(g, cam), render._env_platinum(g, cam)
    assert np.array_equal(e1, e2) and e1.min() >= 0.06


@pytest.mark.slow
def test_v5_ring_merge_ridge_fillet_builds_and_passes_gate(repo):
    """ring-03 v5 recipe: merged shoulders, crowned_ridge claws, real root fillets. One solid, fillet applied on every
    claw/collar edge, full gate passes with the talons >= 0.80 mm measured."""
    import shutil
    spec5 = os.path.join(ROOT, "tests", "fixtures", "ring-03-six-claw-v5.json")
    d = repo / "designs" / "ring-03-six-claw"
    d.mkdir(parents=True, exist_ok=True)
    shutil.copy(spec5, d / "design.json")
    b = tools.call("build", {"id": "ring-03-six-claw"})
    assert b["ok"], b
    assert b["mesh_check"]["bodies"] == 1
    parts = json.load(open(d / "out" / "parts.json"))
    parts = parts["parts"] if isinstance(parts, dict) else parts
    rf = [p["derived"]["root_fillet"] for p in parts if p["id"].startswith("prong[")]
    assert len(rf) == 6 and rf[0]["applied"] > 0 and rf[0]["edges"] >= 6
    g = tools.call("gate", {"id": "ring-03-six-claw"})
    assert g["ok"], g["failed"]
    rep = json.load(open(d / "out" / "gate_last.json"))
    tips = [c["measured"] for c in rep["checks"] if c["id"] == "wall.prong_tip_centre"]
    assert len(tips) == 6 and min(tips) >= 0.80
