"""prongs.profile.surface fair: one interpolating B-spline surface per claw (jkit/fairclaw.py)."""
import math
import numpy as np
import pytest

from jkit import fairclaw as F
from jkit import prongs as PR


def _tube(m=40, n=32):
    th = 2 * np.pi * np.arange(n) / n
    rows = []
    for z in np.linspace(0, 5, m):
        r = 1 + 0.3 * math.sin(z)
        rows.append(np.stack([r * np.cos(th) + 0.2 * z * z, r * np.sin(th), np.full(n, z)], 1))
    return np.array(rows)


def test_surface_interpolates_every_row_point():
    rows = _tube()
    S, _ = F.surface(rows)
    d = np.linalg.norm(np.diff(rows, axis=0), axis=2).mean(1)
    vp = np.r_[0, np.cumsum(d)]
    err = 0.0
    for i in range(0, len(rows), 3):
        for j in range(0, rows.shape[1], 3):
            p = S.Value(float(j), float(vp[i]))
            err = max(err, float(np.linalg.norm(np.array([p.X(), p.Y(), p.Z()]) - rows[i, j])))
    assert err < 1e-9


def test_solid_from_rows_is_one_valid_closed_solid():
    rows = _tube()
    s = F.solid_from_rows(rows)
    assert s.isValid()
    # volume of the tube: integral of pi r(z)^2 dz (sections are perpendicular to z here)
    z = np.linspace(0, 5, 4001)
    vol = np.trapezoid(np.pi * (1 + 0.3 * np.sin(z)) ** 2, z)
    assert abs(s.Volume() - vol) / vol < 0.01


def test_knife_section_crest_is_round_not_a_corner():
    U = F.knife_section(0.25, 64)
    top = U[16]  # theta = 90 deg
    assert abs(top[0]) < 1e-12 and abs(top[1] - 1) < 1e-12
    # the crest's neighbours approach it with a horizontal tangent (|db| >> |dn|), unlike the corner of
    # prongs.unit_section('knife_edge') where db/dn stays finite
    a, b = U[15], U[17]
    assert abs(a[1] - 1) < 0.2 * abs(a[0]) and abs(b[1] - 1) < 0.2 * abs(b[0])
    c = PR.unit_section("knife_edge", 0.25, 64)[15]  # the loft's knife edge: a corner (dn comparable to db)
    assert abs(c[1] - 1) > 0.5 * abs(c[0])


def test_cushion_section_is_closed_and_symmetric():
    U = PR.unit_section("cushion", nsec=32)
    assert U.shape == (32, 2)
    assert np.allclose(U[8], [0, 1]) and np.allclose(U[24], [0, -1])
    assert abs(U[0, 0] - 0.96) < 1e-12 and abs(U[16, 0] + 0.96) < 1e-12  # equator: 4 % in from the inner face


def test_crowned_section_single_crest():
    """crowned: outer half a plain half-ellipse (one crest, curvature never zero -> one highlight), inner half a soft
    superellipse; closed, mirror-symmetric, continuous at the equator."""
    U = PR.unit_section("crowned", nsec=64)
    assert U.shape == (64, 2)
    assert np.allclose(U[0], [1, 0]) and np.allclose(U[32], [-1, 0], atol=1e-12)
    assert np.allclose(U[16], [0, 1]) and np.allclose(U[48], [0, -1])
    outer = U[1:32]
    t = 2 * np.pi * np.arange(1, 32) / 64
    assert np.allclose(outer, np.stack([np.cos(t), np.sin(t)], 1))       # exactly elliptical outside
    inner = U[33:64]
    assert np.all(np.abs(inner[:, 0]) >= np.abs(np.cos(2 * np.pi * np.arange(33, 64) / 64)) - 1e-12)  # fuller inside
    assert np.allclose(inner[:, 0], -inner[::-1, 0])                      # mirror-symmetric about the n axis


def test_merged_keeps_optional_keys_only_when_given():
    base = PR.merged({"tip": {"style": "claw"}})
    assert "surface" not in base and "root_flare" not in base and "rise" not in base["path"]
    p = PR.merged({"surface": "fair", "root_flare": {"width": 0.2, "depth": 0.1, "length": 0.5},
                   "path": {"rise": "line", "turn_radius": 0.7}})
    assert p["surface"] == "fair" and p["root_flare"]["width"] == 0.2
    assert p["path"]["rise"] == "line" and p["path"]["turn_radius"] == 0.7


def _head(prong_d=1.1, ov=0.15):
    from jkit import parts
    _, gd = parts.gem_round_brilliant(6.5, 0.0)
    return PR.Head(gd, prong_d, ov, None, None, 0.45, parts.pavilion_radius_at, parts.crown_radius_at)


def test_line_rise_fair_claw_with_root_flare_is_valid_and_smooth():
    H = _head()
    P = PR.merged({"surface": "fair", "taper": {"base_d": 1.06, "tip_d": 1.0},
                   "path": {"rise": "line", "rise_deg": 41, "stem_drop": 0.45},
                   "cross_section": {"shape": "cushion"},
                   "tip": {"style": "claw", "section": "round", "length": 0.42, "thickness": 0.93,
                           "point_d": 0.95, "bite": 0.07},
                   "root_flare": {"width": 0.25, "depth": 0.15, "length": 0.6}})
    root = (1.58, H.gb - 2.95 - 0.5 + 0.85 - 3 * 0.85 / 8)
    P["_root_flare"] = dict(P["root_flare"], z=root[1] + 3 * 0.85 / 8)
    stem_r = H.R + H.pd / 2 - H.ov
    C = PR.centreline(H, P, root, np.array([0.0, 1.0]), stem_r, H.gb - 0.45, H.pd)
    assert C.rise_deg_effective == 41
    # the straight rise: the first part of the centreline is a line at 41 deg
    d = C.P[3] - C.P[0]
    assert math.degrees(math.atan2(d[1], d[0])) == pytest.approx(41, abs=0.01)
    rows, line, end = F.claw_rows(H, P, C, 0.5, H.pd)
    s = F.solid_from_rows(rows)
    assert s.isValid() and s.Volume() > 2.0
    assert end[2] > H.gt
    # fairness: the section centres' turning angle per row changes gradually (no curvature jumps from the joins)
    L = np.array(line[:-9])
    T = np.diff(L, axis=0)
    T /= np.linalg.norm(T, axis=1)[:, None]
    turn = np.degrees(np.arccos(np.clip((T[1:] * T[:-1]).sum(1), -1, 1)))
    assert np.abs(np.diff(turn)).max() < 1.5
    # the flare widens the claw only near the collar
    w0 = np.ptp(rows[0] @ np.array([-math.sin(0.5), math.cos(0.5), 0]))
    wm = np.ptp(rows[len(rows) // 2] @ np.array([-math.sin(0.5), math.cos(0.5), 0]))
    assert w0 > wm + 0.15

