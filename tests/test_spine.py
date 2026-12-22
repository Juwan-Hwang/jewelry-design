"""prongs.profile.path.rise "spine" (ring-03 v8): one continuous arc from the claw root into the straight stem."""
import math
import numpy as np
import pytest
from jkit import prongs as PR


def _ang(v):
    return math.degrees(math.atan2(v[1], v[0]))


@pytest.mark.parametrize("rise", [35.0, 42.0, 48.0])
def test_spine_hits_stem_start_with_given_tangents(rise):
    r0, Vp, d1 = np.array([1.08, 10.5]), np.array([3.645, 14.1]), np.array([0.0, 1.0])
    pts, bias = PR.spine(r0, Vp, math.radians(rise), d1)
    assert np.allclose(pts[0], r0) and np.allclose(pts[-1], Vp, atol=1e-9)
    assert abs(_ang(pts[1] - pts[0]) - rise) < 1.0          # leaves the root at rise_deg
    assert abs(_ang(pts[-1] - pts[-2]) - 90.0) < 0.5         # arrives along the stem
    # monotone steepening: no knee, no S (the tangent angle only grows) and curvature far gentler than a 0.7 mm turn
    a = np.degrees(np.arctan2(*np.diff(pts, axis=0).T[::-1]))
    assert np.all(np.diff(a) > -1e-6)
    assert PR._min_radius(pts) > 1.0
    assert bias > 0


def test_spine_rejects_rise_above_chord():
    with pytest.raises(PR.ProfileError) as e:
        PR.spine(np.array([1.08, 10.5]), np.array([3.645, 14.1]), math.radians(70), np.array([0.0, 1.0]))
    assert e.value.code == "PRONG_SPINE_ANGLE"


def test_spine_curvature_zero_at_ends():
    pts, _ = PR.spine(np.array([1.0, 0.0]), np.array([3.5, 3.5]), math.radians(40), np.array([0.0, 1.0]), n=400)
    th = np.unwrap(np.arctan2(*np.diff(pts, axis=0).T[::-1]))
    ds = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    k = np.abs(np.diff(th)) / ds[1:]
    assert k[:3].max() < 0.25 * k.max() and k[-3:].max() < 0.25 * k.max()   # G2 into the root and the stem


# --- rise "s_spine" (ring-03 v9): a deep root leaving steeply, one S into the stem (the claw rises out of a fluted stem)
def test_s_spine_hits_ends_with_dip():
    r0, Vp, d1 = np.array([0.92, 9.78]), np.array([3.3, 13.3]), np.array([0.0, 1.0])
    pts, D = PR.s_spine(r0, Vp, math.radians(80), d1, n=400)
    assert np.allclose(pts[0], r0) and np.allclose(pts[-1], Vp, atol=1e-9)
    assert abs(_ang(pts[1] - pts[0]) - 80.0) < 1.0           # leaves the root steeply (rib up the stem)
    assert abs(_ang(pts[-1] - pts[-2]) - 90.0) < 0.5         # arrives along the stem
    a = np.degrees(np.arctan2(*np.diff(pts, axis=0).T[::-1]))
    assert a.min() < _ang(Vp - r0) < 80.0 and D > 0          # flares through a gentler middle (one S)
    assert PR._min_radius(pts) > 0.67


def test_s_spine_rejects_rise_below_chord():
    with pytest.raises(PR.ProfileError) as e:
        PR.s_spine(np.array([0.92, 9.78]), np.array([3.3, 13.3]), math.radians(45), np.array([0.0, 1.0]))
    assert e.value.code == "PRONG_SPINE_ANGLE"
