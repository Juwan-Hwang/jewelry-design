"""Presentation renderer: vectorised rasteriser is pixel-identical to the per-triangle loop; faceted brilliant is a
closed render-only mesh with the jkit round-brilliant proportions."""
import numpy as np
import trimesh
from jkit import render


def test_vectorised_raster_equals_loop():
    m = trimesh.creation.torus(8.5, 0.9, 64, 16)
    objs = [(m, "platinum")]
    a = render.rasterize(objs, (-0.4, 0.6, -0.7), size=160)
    old = render.SMALL_BBOX
    try:
        render.SMALL_BBOX = 0
        b = render.rasterize(objs, (-0.4, 0.6, -0.7), size=160)
    finally:
        render.SMALL_BBOX = old
    assert np.array_equal(a["oid"], b["oid"]) and np.array_equal(a["fid"], b["fid"])
    fin = np.isfinite(a["z"])
    assert np.allclose(a["z"][fin], b["z"][fin])


def test_brilliant_mesh_closed_and_oriented():
    d = 6.5
    m = render.brilliant_mesh(d, center=(1.0, 2.0, 3.0), axis=(0, 1, 0))
    assert m.is_watertight and m.volume > 0
    ext = m.bounds[1] - m.bounds[0]
    assert abs(ext[0] - d) < 0.05 and abs(ext[2] - d) < 0.05   # girdle plane is x-z when axis = +Y
    assert 0.55 * d < ext[1] < 0.65 * d                         # total depth ~ 61 %


def test_traced_brilliant_has_contrast_and_fire():
    m = render.brilliant_mesh(6.5)
    buf = render.rasterize([(m, "diamond")], (0, 0, -1), up=(0, 1, 0), size=120)
    mask = buf["oid"] == 0
    c = render._shade_gem(m, buf["fid"][mask], buf["bary"][mask], buf["f"])
    assert c.shape == (mask.sum(), 3) and np.all((c >= 0) & (c <= 1))
    lum = c.mean(1)
    assert lum.std() > 0.1 and (lum > 0.8).mean() > 0.05 and (lum < 0.55).mean() > 0.05   # bright + dark facets
    assert np.abs(c[:, 0] - c[:, 2]).max() > 0.05                                         # dispersion visible
    c2 = render._shade_gem(m, buf["fid"][mask], buf["bary"][mask], buf["f"])
    assert np.array_equal(c, c2)
