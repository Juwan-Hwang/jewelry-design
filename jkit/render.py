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
        for t in range(len(tri)):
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
