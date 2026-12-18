"""The gate's bounded-segment caster must return exactly trimesh's first hit (fast, no CAD)."""
import numpy as np
import trimesh
from jkit.raycast import SegmentCaster
from jkit.gate import wall_rays, gap_rays


def _ref_first(mesh, o, d):
    loc, ir, it = mesh.ray.intersects_location(o, d, multiple_hits=False)
    t = np.full(len(o), np.nan)
    f = np.full(len(o), -1)
    t[ir] = np.linalg.norm(loc - o[ir], axis=1)
    f[ir] = it
    return t, f


def test_caster_matches_trimesh_first_hit():
    m = trimesh.creation.torus(major_radius=8.5, minor_radius=0.9, major_sections=96, minor_sections=24)
    m = trimesh.util.concatenate([m, trimesh.creation.icosphere(3, 1.2).apply_translation([0, 0, 10.5])])
    pts, fi = trimesh.sample.sample_surface_even(m, 1500, seed=1)
    n = m.face_normals[fi]
    o = pts - n * 1e-4
    t0, _ = _ref_first(m, o, -n)
    t1, _ = SegmentCaster(m).first_hit(o, -n, 40.0)
    both = ~np.isnan(t0)
    assert np.array_equal(np.isnan(t0), np.isnan(t1))
    assert np.allclose(t0[both], t1[both], atol=1e-9)


def test_wall_and_gap_rays_stats():
    m = trimesh.creation.torus(major_radius=8.5, minor_radius=0.9, major_sections=96, minor_sections=24)
    pts, fi = trimesh.sample.sample_surface_even(m, 800, seed=0)
    w = wall_rays(m, pts, m.face_normals[fi], -0.7)
    assert abs(np.nanmedian(w) - 1.8) < 0.05          # wire diameter
    g = gap_rays(m, pts, m.face_normals[fi], -0.7)
    assert np.isnan(g).all()                          # nothing opposite within 3 mm on a lone torus
