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


def test_merged_keeps_optional_keys_only_when_given():
    base = PR.merged({"tip": {"style": "claw"}})
    assert "surface" not in base and "root_flare" not in base and "rise" not in base["path"]
    p = PR.merged({"surface": "fair", "root_flare": {"width": 0.2, "depth": 0.1, "length": 0.5},
                   "path": {"rise": "line", "turn_radius": 0.7}})
    assert p["surface"] == "fair" and p["root_flare"]["width"] == 0.2
    assert p["path"]["rise"] == "line" and p["path"]["turn_radius"] == 0.7
