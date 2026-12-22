"""Dependency-light software renderer (numpy z-buffer). Deterministic, headless, no GPU.

render(objects, view) -> HxWx3 float image.  objects: list of (trimesh, material).
"""
import numpy as np


def _look(dir_vec, up=(0, 0, 1)):
    f = np.asarray(dir_vec, float); f /= np.linalg.norm(f)          # camera looks along f
    up = np.asarray(up, float)
    if abs(np.dot(f, up)) > 0.99:
        up = np.array([0, 1, 0.0])
    r = np.cross(f, up); r /= np.linalg.norm(r)
    u = np.cross(r, f)
    return r, u, f


def rasterize(objects, view_dir, up=(0, 0, 1), size=900, margin=0.08, scale=None, center=None):
    """Orthographic rasterisation. Returns buffers + mapping info (mm per pixel, centre)."""
    r, u, f = _look(view_dir, up)
    allv = np.vstack([m.vertices for m, _ in objects])
    P = np.stack([allv @ r, allv @ u], 1)
    lo, hi = P.min(0), P.max(0)
    if center is None:
        center = (lo + hi) / 2
    if scale is None:
        scale = (1 - 2 * margin) * size / max(hi - lo)  # px per mm
    W = H = size
    zbuf = np.full((H, W), np.inf)
    oid = np.full((H, W), -1, np.int32)
    fid = np.full((H, W), -1, np.int64)
    bary = np.zeros((H, W, 3))
    for k, (mesh, _) in enumerate(objects):
        v = mesh.vertices
        sx = (v @ r - center[0]) * scale + W / 2
        sy = H / 2 - (v @ u - center[1]) * scale
        sz = v @ f
        tri = mesh.faces
        X, Y, Z = sx[tri], sy[tri], sz[tri]
        big = _raster_small(X, Y, Z, k, zbuf, oid, fid, bary, W, H, B=SMALL_BBOX)
        for t in np.nonzero(big)[0]:
            x, y, z = X[t], Y[t], Z[t]
            x0, x1 = int(max(np.floor(x.min()), 0)), int(min(np.ceil(x.max()), W - 1))
            y0, y1 = int(max(np.floor(y.min()), 0)), int(min(np.ceil(y.max()), H - 1))
            if x0 > x1 or y0 > y1:
                continue
            den = (y[1] - y[2]) * (x[0] - x[2]) + (x[2] - x[1]) * (y[0] - y[2])
            if abs(den) < 1e-12:
                continue
            gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            w0 = ((y[1] - y[2]) * (gx - x[2]) + (x[2] - x[1]) * (gy - y[2])) / den
            w1 = ((y[2] - y[0]) * (gx - x[2]) + (x[0] - x[2]) * (gy - y[2])) / den
            w2 = 1 - w0 - w1
            inside = (w0 >= -1e-9) & (w1 >= -1e-9) & (w2 >= -1e-9)
            if not inside.any():
                continue
            zz = w0 * z[0] + w1 * z[1] + w2 * z[2]
            sub = zbuf[y0:y1 + 1, x0:x1 + 1]
            upd = inside & (zz < sub)
            if not upd.any():
                continue
            sub[upd] = zz[upd]
            oid[y0:y1 + 1, x0:x1 + 1][upd] = k
            fid[y0:y1 + 1, x0:x1 + 1][upd] = t
            b = bary[y0:y1 + 1, x0:x1 + 1]
            b[upd] = np.stack([w0[upd], w1[upd], w2[upd]], 1)
    return {"z": zbuf, "oid": oid, "fid": fid, "bary": bary, "r": r, "u": u, "f": f,
            "scale": scale, "center": center, "size": size}


SMALL_BBOX = 6  # px; triangles with a bbox up to this are rasterised vectorised (0 = per-triangle loop only)


def _raster_small(X, Y, Z, k, zbuf, oid, fid, bary, W, H, B=6, chunk=60000):
    """Vectorised rasterisation of every triangle whose pixel bbox fits in B x B (almost all of a fine
    tessellation). Same coverage rule and depth test as the per-triangle loop (pixel centres, barycentric >= 0,
    nearest z wins; ties -> lowest face id), so images are identical, ~50x faster. Returns mask of the
    triangles left for the loop."""
    x0 = np.floor(X.min(1)).clip(0, W - 1).astype(np.int64)
    y0 = np.floor(Y.min(1)).clip(0, H - 1).astype(np.int64)
    x1 = np.ceil(X.max(1)).clip(0, W - 1).astype(np.int64)
    y1 = np.ceil(Y.max(1)).clip(0, H - 1).astype(np.int64)
    valid = (x0 <= x1) & (y0 <= y1)
    small = valid & (x1 - x0 < B) & (y1 - y0 < B)
    if B <= 0:
        return valid
    idx = np.nonzero(small)[0]
    oy, ox = np.meshgrid(np.arange(B), np.arange(B), indexing="ij")
    ox, oy = ox.ravel(), oy.ravel()
    for s in range(0, len(idx), chunk):
        t = idx[s:s + chunk]
        x, y, z = X[t], Y[t], Z[t]
        den = (y[:, 1] - y[:, 2]) * (x[:, 0] - x[:, 2]) + (x[:, 2] - x[:, 1]) * (y[:, 0] - y[:, 2])
        okd = np.abs(den) >= 1e-12
        t, x, y, z, den = t[okd], x[okd], y[okd], z[okd], den[okd]
        px = x0[t][:, None] + ox[None, :]
        py = y0[t][:, None] + oy[None, :]
        inb = (px <= x1[t][:, None]) & (py <= y1[t][:, None])
        gx, gy = px + 0.5, py + 0.5
        w0 = ((y[:, 1, None] - y[:, 2, None]) * (gx - x[:, 2, None]) + (x[:, 2, None] - x[:, 1, None]) * (gy - y[:, 2, None])) / den[:, None]
        w1 = ((y[:, 2, None] - y[:, 0, None]) * (gx - x[:, 2, None]) + (x[:, 0, None] - x[:, 2, None]) * (gy - y[:, 2, None])) / den[:, None]
        w2 = 1 - w0 - w1
        ins = inb & (w0 >= -1e-9) & (w1 >= -1e-9) & (w2 >= -1e-9)
        ti, pj = np.nonzero(ins)
        if not len(ti):
            continue
        zz = w0[ti, pj] * z[ti, 0] + w1[ti, pj] * z[ti, 1] + w2[ti, pj] * z[ti, 2]
        pix = py[ti, pj] * W + px[ti, pj]
        order = np.lexsort((t[ti], zz, pix))
        pix, zz, ti2, pj2 = pix[order], zz[order], ti[order], pj[order]
        first = np.r_[True, pix[1:] != pix[:-1]]
        pix, zz, ti2, pj2 = pix[first], zz[first], ti2[first], pj2[first]
        zf = zbuf.reshape(-1)
        win = zz < zf[pix]
        pix, zz, ti2, pj2 = pix[win], zz[win], ti2[win], pj2[win]
        zf[pix] = zz
        oid.reshape(-1)[pix] = k
        fid.reshape(-1)[pix] = t[ti2]
        bary.reshape(-1, 3)[pix] = np.stack([w0[ti2, pj2], w1[ti2, pj2], w2[ti2, pj2]], 1)
    return valid & ~small


def _env(d):
    """Bright white studio cyclorama (jewellery product lighting): light-grey floor, white sky, two large
    softboxes, a rim strip, and a few dark 'flags' so polished metal keeps contrast. d: (...,3) unit vectors."""
    z = d[..., 2]
    base = 0.70 + 0.40 * np.clip(z, 0, 1) ** 0.5 - 0.12 * np.clip(-z, 0, 1)
    sb1 = np.exp(-np.sum((d - np.array([0.6, -0.5, 0.62])) ** 2, -1) / 0.10)
    sb2 = np.exp(-np.sum((d - np.array([-0.7, -0.3, 0.65])) ** 2, -1) / 0.14)
    rim = np.exp(-np.sum((d - np.array([0.0, 0.9, 0.4])) ** 2, -1) / 0.06)
    flag = np.exp(-np.sum((d - np.array([0.95, 0.2, 0.05])) ** 2, -1) / 0.05) + \
        np.exp(-np.sum((d - np.array([-0.9, 0.35, -0.1])) ** 2, -1) / 0.05)
    return base + 1.2 * sb1 + 0.8 * sb2 + 0.6 * rim - 0.65 * flag


MATERIALS = {
    "white_gold": {"kind": "metal", "tint": np.array([0.93, 0.93, 0.91])},
    "yellow_gold": {"kind": "metal", "tint": np.array([1.0, 0.80, 0.45])},
    "rose_gold": {"kind": "metal", "tint": np.array([0.98, 0.72, 0.62])},
    "platinum": {"kind": "metal", "tint": np.array([0.90, 0.91, 0.93])},
    "silver": {"kind": "metal", "tint": np.array([0.96, 0.96, 0.97])},
    "diamond": {"kind": "gem", "tint": np.array([0.95, 0.98, 1.0])},
    "drawing": {"kind": "flat", "tint": np.array([0.85, 0.85, 0.85])},
}


def shade(buf, objects, background=(0.97, 0.97, 0.96)):
    H = W = buf["size"]
    img = np.ones((H, W, 3)) * np.array(background)
    view = buf["f"]
    for k, (mesh, matname) in enumerate(objects):
        mat = MATERIALS[matname]
        mask = buf["oid"] == k
        if not mask.any():
            continue
        fids = buf["fid"][mask]
        if mat["kind"] in ("gem",):
            n = mesh.face_normals[fids]
        else:
            vn = mesh.vertex_normals[mesh.faces[fids]]  # (N,3,3)
            n = np.einsum("nk,nkd->nd", buf["bary"][mask], vn)
            n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
        ndv = np.clip(-(n @ view), 0, 1)
        refl = view - 2 * (n @ view)[:, None] * n
        if mat["kind"] == "metal":
            # polished metal: mostly env reflection + a little diffuse so it never collapses to black
            fres = 0.88 + 0.12 * (1 - ndv) ** 5
            l = np.array([0.35, -0.45, 0.82]); l /= np.linalg.norm(l)
            lam = np.clip(n @ l, 0, 1)
            e = np.clip(_env(refl), 0.05, None)
            c = (0.82 * e * fres + 0.18 * (0.35 + 0.65 * lam))[:, None] * mat["tint"]
            c = 1 - np.exp(-1.6 * c)  # filmic-ish tone map, keeps highlights white
            c = c / (1 - np.exp(-1.6 * 1.3))
        elif mat["kind"] == "gem":
            e = _env(refl)
            # pseudo-brilliance: facet-dependent fire from normal hash
            h = np.sin(fids * 12.9898) * 43758.5453
            spark = (h - np.floor(h))
            inner = np.where(spark > 0.55, 1.6, 0.25) * (0.5 + 0.5 * ndv)
            c = (0.45 * e + inner)[:, None] * mat["tint"]
            disp = np.stack([np.sin(fids * 1.3), np.sin(fids * 1.7 + 1), np.sin(fids * 2.1 + 2)], 1) * 0.06
            c = c / (1 + c) * 1.3 + disp * (spark > 0.8)[:, None]
        else:  # flat technical shading
            l = np.array([0.3, -0.4, 0.85]); l /= np.linalg.norm(l)
            lam = np.clip(n @ (-buf["f"] * 0.5 + l * 0.5) / 1.0, 0, 1)
            c = (0.62 + 0.36 * lam)[:, None] * np.ones(3)
        img[mask] = np.clip(c, 0, 1)
    return img


def edges(buf, depth_jump=0.4):
    """Silhouette + crease lines from depth / object discontinuities (for drawings)."""
    z = buf["z"].copy()
    bg = ~np.isfinite(z)
    z[bg] = 1e6
    e = np.zeros_like(z, bool)
    for ax in (0, 1):
        dz = np.abs(np.diff(z, axis=ax))
        do = np.diff(buf["oid"], axis=ax) != 0
        jump = (dz > depth_jump) | do
        if ax == 0:
            e[1:, :] |= jump; e[:-1, :] |= jump
        else:
            e[:, 1:] |= jump; e[:, :-1] |= jump
    return e


def render_png(objects, view_dir, path, up=(0, 0, 1), size=900, ss=2):
    from PIL import Image
    buf = rasterize(objects, view_dir, up=up, size=size * ss)
    img = shade(buf, objects)
    im = Image.fromarray((img * 255).astype(np.uint8)).resize((size, size), Image.LANCZOS)
    im.save(path)
    return path


# ---------------------------------------------------------------- presentation renders (hero)
def brilliant_mesh(d, center=(0, 0, 0), axis=(0, 0, 1)):
    """Faceted 57-facet round brilliant for RENDERING ONLY (gate/STEP keep the smooth solid of revolution):
    convex hull of table corners, star tips, a 16-point girdle (top/bottom), lower-half tips and culet, with the
    jkit default proportions (table 56 %, crown 15.5 %, girdle 3 %, pavilion 43.1 %)."""
    import trimesh
    from . import data
    p = data.ROUND_BRILLIANT
    R = d / 2
    rt, hc, g, hp = p["table"] * d / 2, p["crown_height"] * d, p["girdle"] * d, p["pavilion_depth"] * d
    zt = g / 2 + hc
    pts = []
    for k in range(8):  # table corners at 22.5 + 45k
        a = np.radians(22.5 + 45 * k)
        pts.append((rt * np.cos(a), rt * np.sin(a), zt))
    rs = rt + 0.5 * (R - rt)
    for k in range(8):  # star tips at 45k, on a shallower (~22 deg) plane than the bezels
        a = np.radians(45 * k)
        z = zt - (rs - rt * np.cos(np.radians(22.5))) * np.tan(np.radians(21.5))
        pts.append((rs * np.cos(a), rs * np.sin(a), z))
    for j in range(32):  # girdle, 32 points top and bottom
        a = np.radians(11.25 * j)
        pts += [(R * np.cos(a), R * np.sin(a), g / 2), (R * np.cos(a), R * np.sin(a), -g / 2)]
    rl = 0.24 * R
    for k in range(8):  # lower-half tips at 45k, slightly outside the main cone
        a = np.radians(45 * k)
        z = -g / 2 - hp * (1 - rl / R) * 0.985
        pts.append((rl * np.cos(a), rl * np.sin(a), z))
    pts.append((0, 0, -g / 2 - hp))
    m = trimesh.convex.convex_hull(np.array(pts))
    a = np.asarray(axis, float)
    a /= np.linalg.norm(a)
    T = np.eye(4)
    z = np.array([0, 0, 1.0])
    if np.linalg.norm(np.cross(z, a)) > 1e-9:
        T[:3, :3] = trimesh.geometry.align_vectors(z, a)[:3, :3]
    elif a[2] < 0:
        T[:3, :3] = np.diag([1, -1, -1])
    T[:3, 3] = center
    m.apply_transform(T)
    return m


def _env_studio(d):
    """Jewellery studio: bright white sweep, two big softboxes, top light, dark flags for contrast on metal."""
    z = d[..., 2]
    base = 0.95 + 0.45 * np.clip(z, 0, 1) ** 0.6 - 0.3 * np.clip(-z, 0, 1)
    sb = lambda c, w, s: s * np.exp(-np.sum((d - _unit(np.array(c))) ** 2, -1) / w)
    lights = sb([0.7, -0.6, 0.45], 0.08, 2.2) + sb([-0.8, -0.35, 0.5], 0.12, 1.4) + sb([0.0, 0.2, 1.0], 0.18, 1.2) + \
        sb([0.1, 0.95, 0.25], 0.05, 0.9)
    flags = sb([0.95, 0.25, -0.05], 0.05, 0.9) + sb([-0.9, 0.4, -0.15], 0.05, 0.9) + sb([0.0, -0.95, -0.3], 0.08, 0.6)
    return np.clip(base + lights - flags, 0.02, None)


def brep_mesh(shape, tol=0.006, ang=0.1, fine_ang=None, fine_area=4.0):
    """Render tessellation of a B-rep (much finer than the STL's 0.01 mm / 0.1 rad on curved faces) with the EXACT
    surface normal at every node (BRepLib_ToolTriangulatedShape::ComputeNormals). Nodes are not shared between B-rep
    faces, so creases (seat edges, bead feet, claw/rail junctions) stay crisp while each face shades smoothly: no
    averaged normals across an edge (dark smears) and no faceting/banding along lofts. Deterministic for a given
    shape (OCCT's mesher is). Returns a trimesh (process=False) with `.jk_normals` (N x 3)."""
    import trimesh
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED
    from OCP.TopoDS import TopoDS
    from OCP.BRep import BRep_Tool
    from OCP.TopLoc import TopLoc_Location
    from OCP.BRepLib import BRepLib_ToolTriangulatedShape
    from OCP.BRepTools import BRepTools
    shape = shape.val() if hasattr(shape, "val") else shape
    s = shape.wrapped if hasattr(shape, "wrapped") else shape
    BRepTools.Clean_s(s)  # never reuse a coarser triangulation already attached to the shape
    BRepMesh_IncrementalMesh(s, tol, False, ang, False)
    if fine_ang is not None:
        # large B-spline faces (a fair shank, fair claws) re-meshed at fine_ang: at 0.1 rad their triangles run ~1 mm
        # along the ring and linear interpolation of the exact node normals between them draws saw-toothed edges on
        # the highlights (stepped side highlights in a close-up). Render-only; nodes are not shared between faces anyway.
        from OCP.BRepGProp import BRepGProp
        from OCP.GProp import GProp_GProps
        from OCP.BRepAdaptor import BRepAdaptor_Surface
        from OCP.GeomAbs import GeomAbs_BSplineSurface
        exf = TopExp_Explorer(s, TopAbs_FACE)
        while exf.More():
            f = TopoDS.Face_s(exf.Current())
            exf.Next()
            if BRepAdaptor_Surface(f).GetType() != GeomAbs_BSplineSurface:
                continue
            g = GProp_GProps()
            BRepGProp.SurfaceProperties_s(f, g)
            if g.Mass() >= fine_area:
                BRepTools.Clean_s(f)
                BRepMesh_IncrementalMesh(f, tol, False, fine_ang, False)
    V, N, F, off = [], [], [], 0
    ex = TopExp_Explorer(s, TopAbs_FACE)
    while ex.More():
        f = TopoDS.Face_s(ex.Current())
        ex.Next()
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(f, loc)
        if tri is None:
            continue
        if not tri.HasNormals():
            BRepLib_ToolTriangulatedShape.ComputeNormals_s(f, tri)
        nb, nt = tri.NbNodes(), tri.NbTriangles()
        v, n, t = np.empty((nb, 3)), np.empty((nb, 3)), np.empty((nt, 3), np.int64)
        Node, Nrm, Tri = tri.Node, tri.Normal, tri.Triangle
        for i in range(1, nb + 1):
            p = Node(i)
            v[i - 1] = (p.X(), p.Y(), p.Z())
            d = Nrm(i)
            n[i - 1] = (d.X(), d.Y(), d.Z())
        for i in range(1, nt + 1):
            t[i - 1] = Tri(i).Get()
        if not loc.IsIdentity():
            tr = loc.Transformation()
            M = np.array([[tr.Value(r, c) for c in range(1, 5)] for r in range(1, 4)])
            v, n = v @ M[:, :3].T + M[:, 3], n @ M[:, :3].T
        if f.Orientation() == TopAbs_REVERSED:
            t, n = t[:, [0, 2, 1]], -n
        V.append(v); N.append(n); F.append(t - 1 + off)
        off += nb
    V, N, F = np.vstack(V), np.vstack(N), np.vstack(F)
    N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-12
    m = trimesh.Trimesh(V, F, process=False)
    m.jk_normals = N
    return m


def _vertex_normals(mesh):
    n = getattr(mesh, "jk_normals", None)
    return n if n is not None else mesh.vertex_normals


def _sstep(x, w):
    """Logistic step 0 -> 1 across x = 0 over a width ~w (crisp but anti-aliased edges of studio sources)."""
    return 1 / (1 + np.exp(-np.clip(x / w, -60, 60)))


def _env_platinum(d, cam):
    """Polished-platinum product studio (v5, 2026-12-20; benchmark: Tiffany's white-background close-ups). Polished
    metal shows its form through MIRROR reflections of a studio with crisp-edged sources, not through soft shading:
      - a white sweep under and in front of the piece, brighter straight down (faces turned to the camera reflect it),
      - a big overhead soft box with a crisp lower edge,
      - a DARK HORIZON band (studio walls / black flags at eye level): the crisp dark line that runs along every
        rounded claw and shank flank,
      - a tall strip box camera-left and a black card camera-right (asymmetric: a rounded claw reads white on one
        flank, dark on the other -- modelled, not two tubes),
      - darker surroundings behind the piece (crisp dark silhouette lines).
    World z for the horizon (it is a physical studio), camera right for the strip and card. d: (..., 3) reflection
    directions; cam = (r, u, f). The v4 soft tent (every value 0.7-1.6, smooth) read as satin/matte metal.
    v10: crisper edges, stronger strip, kicker strip camera-right (see below)."""
    r, u, f = (np.asarray(x, float) for x in cam)
    a, b = d @ (-f), d @ r
    z = d[..., 2]
    ss = _sstep
    # v10 (2026-12-22): crisper source edges (photographic product light), a brighter strip, deeper flags and a thin
    # kicker strip camera-right (the bright rim line along every claw in Tiffany's close-ups); darker base fill so the
    # metal reads as polished mirror, not satin
    e = 0.62 + 0.65 * np.clip(-z, 0, 1) ** 0.8 + 0.25 * np.clip(z, 0, 1)        # sweep (below) / sky (above)
    e = e + 1.00 * ss(z - 0.30, 0.015)                                         # overhead soft box
    e = e - 0.95 * ss(z + 0.12, 0.012) * ss(0.10 - z, 0.012)                   # dark horizon band
    e = e + 1.90 * ss(b + 0.70, 0.01) * ss(-0.45 - b, 0.01) * ss(z + 0.12, 0.012) * ss(0.32 - z, 0.012)  # strip, camera-left
    e = e - 0.85 * ss(b - 0.42, 0.012) * ss(0.62 - b, 0.012) * ss(0.30 - z, 0.02)   # black card, camera-right
    e = e + 1.40 * ss(b - 0.70, 0.01) * ss(0.82 - b, 0.01) * ss(z - 0.12, 0.012) * ss(0.30 - z, 0.012)  # kicker strip
    e = e - 0.35 * ss(-a - 0.35, 0.06) * ss(0.30 - z, 0.03)                     # darker behind the piece
    return np.clip(e, 0.06, None)


def _unit(v):
    return v / np.linalg.norm(v)


def _refract(v, n, eta):
    c = -np.sum(v * n, -1, keepdims=True)
    k = 1 - eta ** 2 * (1 - c ** 2)
    t = eta * v + (eta * c - np.sqrt(np.clip(k, 0, None))) * n
    return t / (np.linalg.norm(t, axis=-1, keepdims=True) + 1e-12)


GEM_EXPOSURE = 1.5
GEM_IOR = (2.40, 2.42, 2.46)   # R, G, B; real diamond 2.407/2.417/2.451 (dispersion 0.044), nudged for visible fire


def _env_gem(d, view):
    """What a stone 'sees' in a jewellery studio: a dark tent with bright softboxes, a top light and a white
    floor card, plus the dark camera/lens obstruction around -view (the source of a brilliant's contrast pattern)."""
    z = d[..., 2]
    base = 0.14 + 0.35 * np.clip(z, 0, 1) + 0.18 * np.clip(-z, 0, 1)
    sb = lambda c, w, s: s * np.exp(-np.sum((d - _unit(np.array(c, float))) ** 2, -1) / w)
    lights = sb([0.7, -0.6, 0.45], 0.10, 3.2) + sb([-0.8, -0.35, 0.5], 0.12, 2.4) + sb([0.0, 0.2, 1.0], 0.10, 2.8) + \
        sb([0.1, 0.95, 0.25], 0.05, 1.6) + sb([-0.3, 0.6, -0.7], 0.15, 0.9) + sb([0.55, 0.5, 0.6], 0.04, 2.0)
    head = np.exp(-np.sum((d + view) ** 2, -1) / 0.12)
    return np.clip((base + lights) * (1 - 0.92 * head), 0.0, None)


def _planes(mesh):
    """Unique face planes (n, d) of a convex mesh: n.x <= d inside."""
    n = mesh.face_normals
    dd = np.einsum("ij,ij->i", n, mesh.vertices[mesh.faces[:, 0]])
    key = np.round(np.c_[n, dd], 5)
    _, idx = np.unique(key, axis=0, return_index=True)
    return n[idx], dd[idx]


def _shade_gem(mesh, fids, bary, view, bounces=6, chunk=40000):
    """Faceted stone, traced: refract in at the pixel's own entry point, follow the ray through the convex
    brilliant (total internal reflection + Fresnel-split partial exits, up to `bounces`), and look up the studio
    at every exit; one trace per colour channel with its own index, so fire comes out of the geometry."""
    view = np.asarray(view, float)
    N, Dp = _planes(mesh)
    pts = np.einsum("nk,nkd->nd", bary, mesh.vertices[mesh.faces[fids]])
    n0 = mesh.face_normals[fids]
    out = np.zeros((len(fids), 3))
    for s0 in range(0, len(fids), chunk):
        P0, n = pts[s0:s0 + chunk], n0[s0:s0 + chunk]
        vv = np.broadcast_to(view, n.shape)
        cosi = np.clip(-np.sum(vv * n, -1), 0, 1)
        refl = vv + 2 * cosi[:, None] * n
        for ch, ior in enumerate(GEM_IOR):
            r0 = ((ior - 1) / (ior + 1)) ** 2
            Fin = r0 + (1 - r0) * (1 - cosi) ** 5
            col = Fin * _env_gem(refl, view)
            t = _refract(vv, n, 1 / ior)
            P = P0.copy()
            w = 1 - Fin
            live = np.ones(len(P), bool)
            for _ in range(bounces):
                idx = np.nonzero(live & (w > 0.01))[0]
                if not len(idx):
                    break
                tp, pp = t[idx], P[idx]
                den = tp @ N.T
                dist = (Dp[None, :] - pp @ N.T) / np.where(den > 1e-9, den, 1)
                dist = np.where((den > 1e-9) & (dist > 1e-7), dist, np.inf)
                j = np.argmin(dist, 1)
                dmin = dist[np.arange(len(idx)), j]
                ok = np.isfinite(dmin)
                live[idx[~ok]] = False
                idx, tp, pp, j, dmin = idx[ok], tp[ok], pp[ok], j[ok], dmin[ok]
                nj = N[j]
                pp = pp + dmin[:, None] * tp
                c = np.clip(np.sum(tp * nj, -1), 0, 1)            # cos to the exit face's outward normal
                k = 1 - ior ** 2 * (1 - c ** 2)
                ex = k > 0
                ct = np.sqrt(np.clip(k, 0, None))
                F = np.where(ex, r0 + (1 - r0) * (1 - ct) ** 5, 1.0)   # Schlick on the outside angle
                tout = ior * tp + (ct - ior * c)[:, None] * nj
                tout /= np.linalg.norm(tout, axis=1, keepdims=True) + 1e-12
                e = np.where(ex, _env_gem(tout, view), 0.0)
                col[idx] += w[idx] * (1 - F) * e
                w[idx] *= F
                t[idx] = tp - 2 * c[:, None] * nj
                P[idx] = pp
            col += w * 0.15
            out[s0:s0 + chunk, ch] = col
    out = out * GEM_EXPOSURE
    out = out / (1 + 0.3 * out)
    return np.clip(out ** 1.1 * 1.15, 0, 1)



def shade_hero(buf, objects, axes):
    """Presentation shading: polished metal (studio env, Fresnel, screen-space occlusion) and faceted diamonds
    (one internal bounce, per-channel refraction for fire). axes[k] = stone axis for gem objects (or None)."""
    H = W = buf["size"]
    img = np.zeros((H, W, 3))
    alpha = np.zeros((H, W))
    view = buf["f"]
    z = buf["z"].copy()
    fin = np.isfinite(z)
    # screen-space occlusion from the depth buffer (crevices between prongs, beads, halo)
    from scipy.ndimage import gaussian_filter
    zf = np.where(fin, z, np.nanmax(np.where(fin, z, np.nan)) + 2.0)
    occ = np.clip((zf - gaussian_filter(zf, sigma=max(2, H / 180))) * buf["scale"] / (H / 60), 0, 1)
    for k, (mesh, matname) in enumerate(objects):
        mat = MATERIALS[matname]
        mask = buf["oid"] == k
        if not mask.any():
            continue
        fids = buf["fid"][mask]
        if mat["kind"] == "gem":
            c = _shade_gem(mesh, fids, buf["bary"][mask], view)
        elif mat["kind"] == "metal":
            vn = _vertex_normals(mesh)[mesh.faces[fids]]
            n = np.einsum("nk,nkd->nd", buf["bary"][mask], vn)
            n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
            ndv = np.clip(-(n @ view), 0, 1)
            refl = view - 2 * (n @ view)[:, None] * n
            fres = 0.86 + 0.14 * (1 - ndv) ** 5
            if getattr(mesh, "jk_normals", None) is not None:  # exact normals: product-shot environment
                e = _env_platinum(refl, (buf["r"], buf["u"], buf["f"]))
            else:  # STL vertex normals (older builds): the original studio, unchanged output
                e = _env_studio(refl)
            c = (0.9 * e * fres)[:, None] * mat["tint"]
            c = c * (1 - 0.55 * occ[mask])[:, None]
            c = 1 - np.exp(-1.1 * c)  # v10: gentler shoulder, highlights reach white
            c = c / (1 - np.exp(-1.1 * 1.25))
        else:
            c = np.full((mask.sum(), 3), 0.8)
        img[mask] = np.clip(c, 0, 1)
        alpha[mask] = 1
    return img, alpha


def render_hero(objects, view_dir, path, size=1200, up=(0, 0, 1), axes=None, ss=2, shadow=True, glints=True, frame=None):
    """Presentation render: studio background, soft contact shadow, polished platinum/gold, faceted diamonds.
    frame=(centre_xyz, width_mm): close-up framing (that point in the image centre, width_mm across); default fits all."""
    from PIL import Image
    from scipy.ndimage import gaussian_filter, map_coordinates
    axes = axes or [None] * len(objects)
    S = size * ss
    if frame is None:
        buf = rasterize(objects, view_dir, up=up, size=S, margin=0.12)
    else:
        r_, u_, _ = _look(view_dir, up)
        c3 = np.asarray(frame[0], float)
        buf = rasterize(objects, view_dir, up=up, size=S, center=np.array([c3 @ r_, c3 @ u_]), scale=S / float(frame[1]))
    img, alpha = shade_hero(buf, objects, axes)
    yy, xx = np.mgrid[0:S, 0:S] / S
    rr = (xx - 0.5) ** 2 + (yy - 0.42) ** 2  # v10: soft radial white sweep (near-white centre, gentle vignette)
    bg = (0.995 - 0.16 * rr - 0.03 * yy)[..., None] * np.array([1.0, 0.997, 0.992])
    if shadow:  # soft contact shadow on the ground plane under the piece
        allv = np.vstack([m.vertices for m, _ in objects])
        z0 = allv[:, 2].min()
        top = rasterize(objects, (0, 0, -1), up=(0, 1, 0), size=512, margin=0.25)
        foot = gaussian_filter((top["oid"] >= 0).astype(float), 14)
        r, u, f = buf["r"], buf["u"], buf["f"]
        sx = (np.arange(S) + 0.5 - S / 2) / buf["scale"] + buf["center"][0]
        sy = (S / 2 - (np.arange(S) + 0.5)) / buf["scale"] + buf["center"][1]
        PX, PY = np.meshgrid(sx, sy)
        base = PX[..., None] * r + PY[..., None] * u
        t = (z0 - base[..., 2]) / (f[2] if abs(f[2]) > 1e-6 else 1e-6)
        G = base + t[..., None] * f
        tr, tu = top["r"], top["u"]
        gx = (G @ tr - top["center"][0]) * top["scale"] + 256
        gy = 256 - (G @ tu - top["center"][1]) * top["scale"]
        sh = map_coordinates(foot, [gy.ravel(), gx.ravel()], order=1, mode="constant").reshape(S, S)
        bg = bg * (1 - 0.32 * sh)[..., None]
    out = img * alpha[..., None] + bg * (1 - alpha[..., None])
    gem = np.isin(buf["oid"], [k for k, (_, m) in enumerate(objects) if MATERIALS[m]["kind"] == "gem"])
    if glints and gem.any():  # a few soft four-point stars on the brightest facet exits (photographic glare)
        lum = img.mean(-1) * gem
        hot = np.clip(lum - 0.97, 0, None) / 0.03
        hot = gaussian_filter(hot, 0.6 * ss) ** 3
        L = S / 90
        star = gaussian_filter(hot, (0.5 * ss, L)) + gaussian_filter(hot, (L, 0.5 * ss)) + gaussian_filter(hot, 1.2 * ss)
        out = out + (0.55 * star / (star.max() + 1e-9))[..., None] * np.array([1.0, 1.0, 1.0])
    im = Image.fromarray((np.clip(out, 0, 1) * 255).astype(np.uint8)).resize((size, size), Image.LANCZOS)
    im.save(path)
    return path


def render_zebra(mesh, view_dir, path, size=900, up=(0, 0, 1), frame=None, freq=14, ss=2):
    """Zebra (surface-quality) render of the metal only: the reflection of horizontal stripes. Stripes that run
    continuous and evenly spaced = smooth (G2) surface; stripes that kink = curvature jumps (G1); stripes that break =
    tangent breaks or edges; islands / wobble = ripple of an approximated loft. Exact vertex normals of the B-rep
    tessellation (brep_mesh), so the stripes read the CAD surface, not the mesh. Deterministic."""
    from PIL import Image
    S = size * ss
    if frame is None:
        buf = rasterize([(mesh, "platinum")], view_dir, up=up, size=S, margin=0.08)
    else:
        r_, u_, _ = _look(view_dir, up)
        c3 = np.asarray(frame[0], float)
        buf = rasterize([(mesh, "platinum")], view_dir, up=up, size=S, center=np.array([c3 @ r_, c3 @ u_]),
                        scale=S / float(frame[1]))
    img = np.ones((S, S, 3)) * np.array([0.80, 0.82, 0.86])
    mask = buf["oid"] == 0
    vn = _vertex_normals(mesh)[mesh.faces[buf["fid"][mask]]]
    n = np.einsum("nk,nkd->nd", buf["bary"][mask], vn)
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    f = buf["f"]
    refl = f - 2 * (n @ f)[:, None] * n
    t = np.arcsin(np.clip(refl[:, 2], -1, 1))
    s = 0.5 + 0.5 * np.tanh(6 * np.sin(freq * t))
    img[mask] = (0.04 + 0.92 * s)[:, None] * np.ones(3)
    im = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).resize((size, size), Image.LANCZOS)
    im.save(path)
    return path
