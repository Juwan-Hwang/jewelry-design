"""Bounded-segment ray casting for the gate (pure numpy, deterministic, no embree).

trimesh's default ray engine walks each ray through the R-tree for its whole (infinite) length; on a ring that
means every inward ray crosses the finger hole and tests most of the model (~3 s / 1000 rays on 120 k triangles,
2 vCPU). The gate only ever needs the FIRST hit within a known distance (walls: a few mm; gaps: 3 mm), so we
march each ray through a uniform voxel grid over its segment [0, L] and run a vectorised Moller-Trumbore test on
the candidate triangles only.

Exactness: each triangle is registered in every cell overlapped by its AABB grown by h/2; rays are sampled every
h/2, so a ray point inside a triangle's AABB is <= h/4 from a sample, whose cell therefore lists the triangle.
The candidate set is a superset of the triangles the segment can hit, so the first hit within L is identical to
the unbounded caster's first hit whenever that hit lies within L. (Algorithm: standard uniform-grid broad phase +
Moller & Trumbore 1997, "Fast, minimum storage ray-triangle intersection"; own code.)
"""
import numpy as np


class SegmentCaster:
    def __init__(self, mesh, cell=None):
        self.V = np.asarray(mesh.vertices, float)
        self.F = np.asarray(mesh.faces, np.int64)
        self.FN = np.asarray(mesh.face_normals, float)
        tri = self.V[self.F]
        self.A, self.E1, self.E2 = tri[:, 0], tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
        lo, hi = tri.min(1), tri.max(1)
        if cell is None:
            ext = float(np.median((hi - lo).max(1)))
            cell = float(np.clip(1.2 * ext, 0.1, 0.3))  # measured sweet spot: index build vs pairs per ray
        self.h = h = cell
        self.o = mesh.bounds[0] - h
        self.n = np.ceil((mesh.bounds[1] - mesh.bounds[0] + 2 * h) / h).astype(np.int64) + 1
        c0 = np.floor((lo - h / 2 - self.o) / h).astype(np.int64).clip(0, self.n - 1)
        c1 = np.floor((hi + h / 2 - self.o) / h).astype(np.int64).clip(0, self.n - 1)
        span = c1 - c0
        keys, tids = [], []
        for dx in range(int(span[:, 0].max()) + 1):
            for dy in range(int(span[:, 1].max()) + 1):
                for dz in range(int(span[:, 2].max()) + 1):
                    m = (span[:, 0] >= dx) & (span[:, 1] >= dy) & (span[:, 2] >= dz)
                    if not m.any():
                        continue
                    c = c0[m] + np.array([dx, dy, dz])
                    keys.append(self._lin(c))
                    tids.append(np.nonzero(m)[0])
        keys = np.concatenate(keys)
        tids = np.concatenate(tids)
        order = np.lexsort((tids, keys))
        self.keys, self.tids = keys[order], tids[order]
        self.ukeys, self.start, self.count = np.unique(self.keys, return_index=True, return_counts=True)

    def _lin(self, c):
        return (c[..., 0] * self.n[1] + c[..., 1]) * self.n[2] + c[..., 2]

    def _cells(self, P):
        c = np.floor((P - self.o) / self.h).astype(np.int64)
        ok = np.all((c >= 0) & (c < self.n), axis=-1)
        return np.where(ok, self._lin(np.clip(c, 0, self.n - 1)), -1)

    def first_hit(self, origins, dirs, max_dist, chunk=400):
        """-> (t, face) per ray: distance to the first triangle hit with 0 < t <= max_dist, else (nan, -1)."""
        origins = np.asarray(origins, float)
        dirs = np.asarray(dirs, float)
        dirs = dirs / np.linalg.norm(dirs, axis=1, keepdims=True)
        N = len(origins)
        T = np.full(N, np.nan)
        FI = np.full(N, -1, np.int64)
        steps = np.arange(0.0, max_dist + self.h / 2, self.h / 2)
        for s in range(0, N, chunk):
            o, d = origins[s:s + chunk], dirs[s:s + chunk]
            n = len(o)
            P = o[:, None, :] + d[:, None, :] * steps[None, :, None]
            cells = self._cells(P)                                   # (n, S)
            ray = np.repeat(np.arange(n), cells.shape[1])
            cells = cells.ravel()
            pos = np.searchsorted(self.ukeys, cells)
            pos = np.clip(pos, 0, len(self.ukeys) - 1)
            hit = (cells >= 0) & (self.ukeys[pos] == cells)
            ray, pos = ray[hit], pos[hit]
            st, ct = self.start[pos], self.count[pos]
            # expand cell -> its triangle list
            tot = int(ct.sum())
            if tot == 0:
                continue
            rr = np.repeat(ray, ct)
            off = np.arange(tot) - np.repeat(np.cumsum(ct) - ct, ct)
            tt = self.tids[np.repeat(st, ct) + off]
            pair = np.unique(rr * len(self.F) + tt)
            rr, tt = pair // len(self.F), pair % len(self.F)
            t = self._mt(o[rr], d[rr], tt)
            good = (t > 1e-9) & (t <= max_dist)
            if not good.any():
                continue
            rr, tt, t = rr[good], tt[good], t[good]
            # first hit per ray (ties -> lowest face id, deterministic)
            order = np.lexsort((tt, t, rr))
            rr, tt, t = rr[order], tt[order], t[order]
            first = np.r_[True, rr[1:] != rr[:-1]]
            T[s + rr[first]] = t[first]
            FI[s + rr[first]] = tt[first]
        return T, FI

    def _mt(self, o, d, tt):
        e1, e2, a = self.E1[tt], self.E2[tt], self.A[tt]
        p = np.cross(d, e2)
        det = np.einsum("ij,ij->i", e1, p)
        ok = np.abs(det) > 1e-14
        inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
        tv = o - a
        u = np.einsum("ij,ij->i", tv, p) * inv
        q = np.cross(tv, e1)
        v = np.einsum("ij,ij->i", d, q) * inv
        t = np.einsum("ij,ij->i", e2, q) * inv
        eps = 1e-9
        inside = ok & (u >= -eps) & (v >= -eps) & (u + v <= 1 + eps)
        return np.where(inside, t, np.nan)
