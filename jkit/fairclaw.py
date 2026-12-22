"""Fair claw surfaces (prongs.profile.surface: "fair").

The default claw (prongs.loft_claw) is an OCCT ThruSections loft through ~0.15-0.22 mm spaced sections: an
*approximated* surface whose approximation oscillates between the sections (visible as wavy reflections along polished
claw flanks), on a centreline whose rise / straight stem / bend / tongue pieces meet with jumps in curvature (kinks in
the reflections). A fair claw is built instead as ONE tensor-product B-spline surface that

  * runs along a centreline smoothed to C4 (quintic smoothing spline of the piecewise path, <= ~0.01 mm from it),
  * carries width / depth / section-shape laws smoothed to C2 (Gaussian over SMOOTH_S mm of arc length),
  * INTERPOLATES the resulting smooth section grid exactly (periodic cubic around, natural cubic along; the data
    are smooth, so the interpolant has no ripple), parametrised along by the mean distance between rows,
  * is closed by two planar caps (the root end buried in the gallery, the talon's dome ending in a tiny cap).

Pure geometry: the gate still measures the built claw.
"""
import math
import numpy as np

SMOOTH_S = 0.16      # mm of arc length: Gaussian sigma for the width / depth / blend laws
PATH_TOL = 0.008     # mm: RMS tolerance of the centreline smoothing spline
END_ANCHOR = 0.5     # mm: s_spine claws fit the centreline through the tongue continued this far (stable nose)
ROW_STEP = 0.07      # mm between section rows along the claw (dense: the interpolant follows the smooth data)


def _arr2(P):
    from OCP.TColgp import TColgp_Array2OfPnt
    from OCP.gp import gp_Pnt
    nu, nv = P.shape[:2]
    A = TColgp_Array2OfPnt(1, nu, 1, nv)
    for i in range(nu):
        for j in range(nv):
            A.SetValue(i + 1, j + 1, gp_Pnt(*map(float, P[i, j])))
    return A


def _real1(x):
    from OCP.TColStd import TColStd_Array1OfReal
    a = TColStd_Array1OfReal(1, len(x))
    for i, v in enumerate(x):
        a.SetValue(i + 1, float(v))
    return a


def _int1(x):
    from OCP.TColStd import TColStd_Array1OfInteger
    a = TColStd_Array1OfInteger(1, len(x))
    for i, v in enumerate(x):
        a.SetValue(i + 1, int(v))
    return a


def _periodic_poles(n):
    """Matrix M (n x n): poles = M @ points for a uniform periodic cubic B-spline through n points at its knots
    (OCCT convention, verified numerically in surface())."""
    A = np.zeros((n, n))
    for k in range(n):
        A[k, (k - 1) % n] = 1 / 6
        A[k, k] = 4 / 6
        A[k, (k + 1) % n] = 1 / 6
    return np.linalg.inv(A)


def surface(rows, v_par=None):
    """rows: (m, n, 3) closed section loops (same point count, consistent start/orientation) -> Geom_BSplineSurface,
    U periodic (around), V natural cubic interpolating every row."""
    from scipy.interpolate import make_interp_spline
    from OCP.Geom import Geom_BSplineSurface
    rows = np.asarray(rows, float)
    m, n, _ = rows.shape
    M = _periodic_poles(n)
    Pu = np.einsum("ij,rjd->rid", M, rows)          # (m, n, 3) poles around, per row
    if v_par is None:
        d = np.linalg.norm(np.diff(rows, axis=0), axis=2).mean(1)
        v_par = np.r_[0, np.cumsum(d)]
    sp = make_interp_spline(v_par, Pu, k=3, bc_type="natural")
    t, c = sp.t, sp.c                                # c: (m + 2, n, 3)
    vk, vm = np.unique(t, return_counts=True)
    uk = np.arange(n + 1, dtype=float)
    um = np.ones(n + 1, int)
    poles = np.transpose(c, (1, 0, 2))               # (n, m+2, 3): U index first
    S = Geom_BSplineSurface(_arr2(poles), _real1(uk), _real1(vk), _int1(um), _int1(vm), 3, 3, True, False)
    # OCCT's periodic pole/knot alignment: roll the poles until row 0's point j sits at U = j
    for _ in range(n):
        p0 = S.Value(0.0, float(vk[0]))
        j = int(np.argmin(np.linalg.norm(rows[0] - np.array([p0.X(), p0.Y(), p0.Z()]), axis=1)))
        if j == 0:
            break
        poles = np.roll(poles, j, axis=0)
        S = Geom_BSplineSurface(_arr2(poles), _real1(uk), _real1(vk), _int1(um), _int1(vm), 3, 3, True, False)
    return S, (float(vk[0]), float(vk[-1]))


def solid_from_rows(rows, v_par=None, tol=1e-6):
    """Closed solid: the fair surface + planar caps at both ends."""
    from OCP.BRepBuilderAPI import (BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeWire,
                                    BRepBuilderAPI_Sewing, BRepBuilderAPI_MakeSolid)
    from OCP.TopoDS import TopoDS
    from OCP.ShapeFix import ShapeFix_Solid
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    import cadquery as cq
    S, (v0, v1) = surface(rows, v_par)
    side = BRepBuilderAPI_MakeFace(S, 0.0, float(len(rows[0])), v0, v1, 1e-7).Face()
    caps = []
    for v in (v0, v1):
        iso = S.VIso(v)
        e = BRepBuilderAPI_MakeEdge(iso).Edge()
        w = BRepBuilderAPI_MakeWire(e).Wire()
        f = BRepBuilderAPI_MakeFace(w, True)
        if not f.IsDone():
            raise ValueError("fair claw: end section not planar")
        caps.append(f.Face())
    sew = BRepBuilderAPI_Sewing(1e-5)
    for f in [side] + caps:
        sew.Add(f)
    sew.Perform()
    sh = sew.SewedShape()
    from OCP.TopAbs import TopAbs_SHELL
    from OCP.TopExp import TopExp_Explorer
    ex = TopExp_Explorer(sh, TopAbs_SHELL)
    shell = TopoDS.Shell_s(ex.Current())
    so = BRepBuilderAPI_MakeSolid(shell).Solid()
    fx = ShapeFix_Solid(so)
    fx.Perform()
    so = TopoDS.Solid_s(fx.Solid())
    g = GProp_GProps()
    BRepGProp.VolumeProperties_s(so, g)
    if g.Mass() < 0:
        so = TopoDS.Solid_s(so.Reversed())
    return cq.Solid(so)


def knife_section(ridge, nsec):
    """Smooth knife-edge (fair claws): inner half elliptical, outer half an ogive b = cos t (1 - a sin t) whose crest is
    ROUND (radius (1 - a)^2 of the half width) instead of the corner of prongs.unit_section('knife_edge'), which a
    smooth surface can only follow with wiggles. ridge 0 -> sharpest (a = 0.8), 1 -> elliptical."""
    t = 2 * math.pi * np.arange(nsec) / nsec
    c, s = np.cos(t), np.sin(t)
    a = 0.8 * (1 - float(np.clip(ridge, 0, 1)))
    b = np.where(s > 0, c * (1 - a * s), c)
    return np.stack([b, s], 1)


def claw_rows(H, P, C, phi, seat_w, nose_rows=9):
    """Smooth section grid for one claw (lateral 0) -> (rows (m, n, 3), centreline points, talon end point, v_par)."""
    from scipy.interpolate import splprep, splev
    from scipy.ndimage import gaussian_filter1d
    from . import prongs as PR
    w, h, blend, _ = PR.laws(H, P, C, seat_w)
    cs, tp = P["cross_section"], P["tip"]
    ns = P.get("_nsec") or PR.NSEC
    U_stem = knife_section(cs["ridge"], ns) if cs["shape"] == "knife_edge" else PR.unit_section(cs["shape"], cs["ridge"], ns)
    tsh = PR.TIP_SHAPE[tp["style"]]
    U_tip = PR.unit_section(tsh or cs["shape"], cs["ridge"] if tsh is None else 0.75, ns)
    if tp.get("section", "auto") in ("round", "oval") or (tp["style"] == "claw" and cs["shape"] in ("round", "oval")):
        U_tip = PR.unit_section("round", nsec=ns)
    if tsh is None and cs["shape"] == "knife_edge" and tp.get("section", "auto") not in ("round", "oval"):
        U_tip = U_stem
    # centreline: resample + quintic smoothing spline
    s_end = float(C.s[-1])
    sg = np.linspace(0, s_end, max(int(s_end / 0.01), 50))
    Pg, _ = C.at(sg)
    if (P.get("path") or {}).get("rise") == "s_spine":
        # v9: the smoothing spline's END tangent (it sets the talon nose's direction) swings by up to 50 deg with the
        # claw's length and the smoothing budget (seen on long S-spine claws: the nose rose and folded over itself);
        # anchor it: fit through the tongue continued END_ANCHOR mm straight on, use the curve up to the tongue end
        d_e = Pg[-1] - Pg[-2]
        d_e /= np.linalg.norm(d_e)
        se = np.arange(1, int(round(END_ANCHOR / 0.01)) + 1) * 0.01
        ug, Qg = np.r_[sg, s_end + se], np.vstack([Pg, Pg[-1] + se[:, None] * d_e])
        tck, _ = splprep([Qg[:, 0], Qg[:, 1]], u=ug, k=5, s=len(ug) * PATH_TOL ** 2)
    else:
        tck, _ = splprep([Pg[:, 0], Pg[:, 1]], u=sg, k=5, s=len(sg) * PATH_TOL ** 2)
    # laws, smoothed
    ds = 0.005
    sl = np.arange(0, s_end + ds / 2, ds)
    sig = SMOOTH_S / ds
    W = gaussian_filter1d(w(sl), sig, mode="nearest")
    Hh = gaussian_filter1d(h(sl), sig, mode="nearest")
    L = gaussian_filter1d(blend(sl), sig, mode="nearest")
    fl = P.get("_root_flare")
    if fl:  # fillet-like flare where the claw leaves the collar top: C2 into the claw ((1 - y/L)^3), held below
        zf = splev(sl, tck)[1]
        y = np.clip((zf - fl["z"]) / fl["length"], 0, 1)
        g = (1 - y) ** 3
        W = W + fl["width"] * g
        Hh = Hh + fl["depth"] * g
    ss = np.linspace(0, s_end, max(int(round(s_end / ROW_STEP)), 8) + 1)
    x, z = splev(ss, tck)
    dx, dz = splev(ss, tck, der=1)
    er = np.array([math.cos(phi), math.sin(phi), 0.0])
    b = np.array([-math.sin(phi), math.cos(phi), 0.0])
    ez = np.array([0, 0, 1.0])
    rows, line = [], []
    for i, s in enumerate(ss):
        c3 = x[i] * er + z[i] * ez
        T = dx[i] * er + dz[i] * ez
        T /= np.linalg.norm(T)
        n = np.cross(b, T)
        ww, hh, lam = (float(np.interp(s, sl, A)) for A in (W, Hh, L))
        U = (1 - lam) * U_stem + lam * U_tip
        rows.append(c3 + (U[:, 0] * ww / 2)[:, None] * b + (U[:, 1] * hh / 2)[:, None] * n)
        line.append(c3)
    end = None
    if tp["style"] in PR.NOSE:
        we, he = float(W[-1]), float(Hh[-1])
        k_len, law = PR.NOSE[tp["style"]]
        Ln = k_len * we
        c_end, T_end = line[-1], T
        n_end = np.cross(b, T_end)
        if tp["style"] == "claw":     # dome: centres along the tongue axis, f = cos(theta), along = sin(theta) Ln
            th_cap = math.acos(PR.POINT_CAP)
            tt = [(math.sin(q), math.cos(q)) for q in np.linspace(0, th_cap, nose_rows + 1)[1:]]
        else:
            lo, hi = 0.0, 1.0
            for _ in range(40):
                mid = (lo + hi) / 2
                lo, hi = (mid, hi) if float(law(mid)) > PR.POINT_CAP else (lo, mid)
            tt = [(t, float(law(t))) for t in np.linspace(0, lo, nose_rows + 1)[1:]]
        for t, f in tt:
            c = c_end + T_end * (t * Ln)
            if tp["style"] != "claw":
                c = c - n_end * (he / 2) + n_end * (he * f / 2)
            rows.append(c + (U[:, 0] * we * f / 2)[:, None] * b + (U[:, 1] * he * f / 2)[:, None] * n_end)
            line.append(c)
        end = line[-1] - n_end * (he * tt[-1][1] / 2)
    return np.array(rows), line, end


def fair_claw(H, P, C, phi, seat_w):
    rows, line, end = claw_rows(H, P, C, phi, seat_w)
    sol = solid_from_rows(rows)
    return sol, line, end
