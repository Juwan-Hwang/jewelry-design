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


def test_brep_mesh_exact_normals():
    """Render tessellation of a B-rep: exact surface normals per node, consistent with the triangle winding, and much
    finer than the STL on curved faces (a torus shades smoothly instead of in facets)."""
    import cadquery as cq
    import numpy as np
    from jkit.render import brep_mesh
    t = cq.Solid.makeTorus(3.0, 0.5)
    m = brep_mesh(t, tol=0.005, ang=0.1)
    fn = m.face_normals
    vn = m.jk_normals[m.faces].mean(1)
    assert np.mean(np.sum(fn * vn, 1) > 0) > 0.999
    # every node normal is the true torus normal (points from the tube's centre circle to the node)
    v = m.vertices
    rho = np.hypot(v[:, 0], v[:, 1])
    c = np.stack([3.0 * v[:, 0] / rho, 3.0 * v[:, 1] / rho, np.zeros(len(v))], 1)
    true = (v - c) / np.linalg.norm(v - c, axis=1, keepdims=True)
    assert np.min(np.sum(true * m.jk_normals, 1)) > 0.999
    assert len(m.faces) > 5000


def test_platinum_env_view_relative_and_bounded():
    import numpy as np
    from jkit.render import _env_platinum
    d = np.random.default_rng(0).normal(size=(2000, 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    cam = (np.array([1.0, 0, 0]), np.array([0, 0, 1.0]), np.array([0, 1.0, 0]))
    e = _env_platinum(d, cam)
    assert e.min() >= 0.05 and e.max() < 3.0
    # rotating the camera with the directions leaves the lighting unchanged (lit relative to the camera)
    R = np.array([[0, -1.0, 0], [1.0, 0, 0], [0, 0, 1.0]])
    e2 = _env_platinum(d @ R.T, tuple(R @ x for x in cam))
    assert np.allclose(e, e2)


def test_platinum_env_one_crest_on_a_rounded_face():
    """A vertical round wire seen from above (the head close-up): its crest is the brightest part of the face and the
    reflection darkens monotonically towards the flanks out to ~26 deg (beyond, the rim strips light the edge) - no dark line either side of the crest and no
    dark lens spot on it (v3's narrow cards at |b| 0.5 drew a crest as two parallel tubes)."""
    import numpy as np
    from jkit.render import _env_platinum
    f = np.array([0.0, 0.94, -0.35]); f /= np.linalg.norm(f)
    r = np.array([1.0, 0, 0]); u = np.cross(r, f)
    th = np.radians(np.linspace(-26, 26, 53))
    n = np.stack([np.sin(th), -np.cos(th), np.zeros_like(th)], 1)          # normals across the wire, facing the camera
    refl = f - 2 * (n @ f)[:, None] * n
    e = _env_platinum(refl, (r, u, f))
    k = int(np.argmax(e))
    assert abs(np.degrees(th[k])) <= 4                                      # the crest (the soft box sits a touch left)
    assert np.all(np.diff(e[k:]) <= 1e-9) and np.all(np.diff(e[:k + 1]) >= -1e-9)
