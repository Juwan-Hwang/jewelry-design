"""ring.engagement — composable engagement ring: lofted shank (taper, cathedral arches, comfort fit), multi-prong
centre head, optional hidden halo, optional pavé shoulders. Pure + deterministic: spec(dict) -> builder result
(see designs.py for the Part contract).

Frame (jkit): finger axis +Y, ring top +Z, origin ring centre, mm. Angles on the shank: theta measured from +Z
towards +X (0 = top/head, 180 = back of the shank). Head angles phi: from +X towards +Y, about +Z.

Construction (all exact B-rep, CadQuery/OCCT):
  shank   two mirrored lofts through superellipse sections (theta 0..180), fused on the YZ plane. Each section is
          the rounded profile at that angle: radial extent r_in .. r_out(theta) (front-view outline: bridge under the
          culet, cathedral arch crest under the gallery ring, shoulder, back), width w(theta) (taper), inner side
          domed by `comfort_fit` (comfort-fit interior). Section corners are soft by the superellipse exponent.
  head    n prongs (claw tips, vertical drop under the seat, knee, foot into the lower gallery ring); the lower
          gallery ring sits on the arch crests; the hidden-halo rail (a short cylindrical skirt) is fused to the
          prongs just under the girdle.
  melee   each melee stone gets a seat cutter (clearance bore above the girdle + pavilion cone + optional drilled
          divot); seats are cut into their host (shank / halo rail) BEFORE beads and prongs are fused, then every
          stone (centre + melee) x1.01 is subtracted so beads/prongs hooking over a crown are notched, never inside it.
Errors are raised as BuildError(code, message, hint) so tools can return them as JSON.
"""
import math
import numpy as np
import cadquery as cq
from scipy.interpolate import PchipInterpolator
from . import data, parts
from .parts import V


import os, sys, time
_T0 = [time.time()]


def _dbg(msg):
    if os.environ.get("JKIT_DEBUG"):
        print(f"[engagement] {msg} t={time.time() - _T0[0]:.1f}s", file=sys.stderr, flush=True)


class BuildError(Exception):
    def __init__(self, code, message, hint=None, **extra):
        super().__init__(f"{code}: {message}")
        self.payload = {"code": code, "message": message, **({"hint": hint} if hint else {}), **extra}


# ------------------------------------------------------------------ small geometry helpers
def _unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def orient(shape, origin, axis):
    """Rotate a shape built about +Z (girdle at origin) so +Z -> axis, then move it to origin."""
    a = _unit(axis)
    z = np.array([0.0, 0, 1])
    c = float(np.dot(z, a))
    if c < 1 - 1e-12:
        if c < -1 + 1e-12:
            shape = shape.rotate(V(0, 0, 0), V(1, 0, 0), 180)
        else:
            k = np.cross(z, a)
            ang = math.degrees(math.acos(max(-1.0, min(1.0, c))))
            shape = shape.rotate(V(0, 0, 0), V(*k), ang)
    return shape.translate(V(*origin))


def gem_dims(d):
    p = data.ROUND_BRILLIANT
    return {"d": d, "R": d / 2, "girdle": p["girdle"] * d, "crown": p["crown_height"] * d,
            "pav": p["pavilion_depth"] * d, "table_r": p["table"] * d / 2,
            "depth": (p["girdle"] + p["crown_height"] + p["pavilion_depth"]) * d}


def melee(d, origin, axis, scale=1.0):
    s, _ = parts.gem_round_brilliant(d, 0.0, scale=scale)
    return orient(s, origin, axis)


def seat_cutter(d, origin, axis, clear_h=1.6, oversize=0.02, drill_frac=0.0, drill_depth=0.0):
    """Melee seat: clearance bore (girdle dia x (1+oversize)) from the girdle up `clear_h`, pavilion-angle cone
    below the girdle, optional drilled divot (dia drill_frac x d, `drill_depth` below the culet). Local frame: girdle
    centre at 0, axis +Z."""
    g = gem_dims(d)
    Rp = g["R"] * (1 + oversize)
    gh = g["girdle"] * (1 + oversize) / 2
    pav = g["pav"] * (1 + oversize)
    pts = [(0, clear_h), (Rp, clear_h), (Rp, -gh)]
    if drill_frac > 0 and drill_depth > 0:
        rd = drill_frac * d / 2
        z_cone = -gh - pav * (1 - rd / Rp)
        pts += [(rd, z_cone), (rd, -gh - pav - drill_depth), (0, -gh - pav - drill_depth)]
    else:
        pts += [(0, -gh - pav)]
    prof = cq.Workplane("XZ").polyline(pts).close()
    s = prof.revolve(360, (0, 0, 0), (0, 1, 0)).val()
    return orient(s, origin, axis)


def bead(origin, d):
    return cq.Solid.makeSphere(d / 2, V(*origin), angleDegrees1=-90, angleDegrees2=90)


# ------------------------------------------------------------------ shank
class Shank:
    """Front-view outline r_out(theta), width w(theta), comfort dome; loft builder; path queries for pavé."""

    def __init__(self, r_in, sh, arch_peak=None, surface="loft", merge=None):
        self.r_in = r_in
        self.fair = surface == "fair"
        self.merge = merge
        self.sh = sh
        tb, ts, tbr = sh["thickness_back"], sh["thickness_shoulder"], sh["bridge_thickness"]
        th_s = sh["shoulder_deg"]
        rb, rs, r0 = r_in + tb, r_in + ts, r_in + tbr
        kn = [(0.0, r0)]
        if arch_peak is not None:  # cathedral: crest under the gallery ring
            th_a, r_a = arch_peak
            if not (2.0 < th_a < th_s - 5):
                raise BuildError("ARCH_OUT_OF_RANGE", f"arch crest at {th_a:.1f} deg must lie between 2 deg and "
                                 f"shoulder_deg - 5 = {th_s - 5:.1f} deg", "raise shank.shoulder_deg or move the head")
            sweep = sh["cathedral"].get("sweep", 2.2)
            kn += [(0.35 * th_a, r0 + 0.02), (0.72 * th_a, r0 + 0.62 * (r_a - r0)), (th_a, r_a)]
            for k in (0.18, 0.42, 0.7):
                kn.append((th_a + k * (th_s - th_a), r_a - (r_a - rs) * (1 - (1 - k) ** sweep)))
        kn += [(th_s, rs), (0.5 * (th_s + 180), 0.5 * (rs + rb) + 0.25 * (rs - rb)), (180.0, rb)]
        th = np.array([k[0] for k in kn])
        rr = np.array([k[1] for k in kn])
        self.f = PchipInterpolator(np.r_[-th[::-1][:-1], th, 360 - th[::-1][1:]],
                                   np.r_[rr[::-1][:-1], rr, rr[::-1][1:]])
        wt, ws, wb = sh["width_top"], sh["width_shoulder"], sh["width_back"]
        th_w = th_a if arch_peak is not None else 10.0
        wk = [(0.0, wt), (th_w, wt), (th_s, ws), (0.5 * (th_s + 180), 0.5 * (ws + wb) + 0.15 * (ws - wb)), (180.0, wb)]
        tw = np.array([k[0] for k in wk])
        ww = np.array([k[1] for k in wk])
        self.g = PchipInterpolator(np.r_[-tw[::-1][:-1], tw], np.r_[ww[::-1][:-1], ww])
        self.dome = sh["comfort_fit"]
        self.n_exp = sh["section_exponent"]
        self.knots = [[round(a, 3), round(b, 4)] for a, b in kn]
        if self.fair:
            self._fair_laws()

    # fair shank (shank.surface: "fair"): the outline r_out and width laws are PCHIP (C1: curvature jumps at every
    # knot) and the loft approximates between its 2.5-14 deg sections; both read as stepped side highlights.
    FAIR_SIGMA_DEG = 1.2   # Gaussian smoothing of r_out / width over theta (~0.2 mm along the outline)
    FAIR_LAW_STEP = 0.25   # deg: the smoothed laws become periodic C2 cubic splines through this grid
    FAIR_ROW_DEG = 2.0     # deg between section rows of the fair surface
    FAIR_NSEC = 48         # points per section (equal arc length, from the finger side)

    def _fair_laws(self):
        from scipy.interpolate import CubicSpline
        from scipy.ndimage import gaussian_filter1d
        step = 0.05
        t = np.arange(-180.0, 180.0, step)
        sig = self.FAIR_SIGMA_DEG / step
        r = gaussian_filter1d(self.f(np.abs(t)), sig, mode="wrap")
        w = gaussian_filter1d(self.g(np.abs(t)), sig, mode="wrap")
        k = int(round(self.FAIR_LAW_STEP / step))
        tk = np.r_[t[::k], 180.0]
        self.f = CubicSpline(tk, np.r_[r[::k], r[0]], bc_type="periodic")
        self.g = CubicSpline(tk, np.r_[w[::k], w[0]], bc_type="periodic")
        if self.merge:
            self._merge_laws(t, r, w, sig, k, tk)

    def _merge_laws(self, t, r, w, sig, k, tk):
        """shank.cathedral.merge (fair shank + collar only): near the top the shank's flanks flare out like a trumpet
        to the collar's outline in plan view (width at the top -> 2 (sqrt(ro^2 - x^2) - inset)) and its outer corners
        rise as low horns (lips) up the collar wall (lip tops rise mm above the collar bottom), so the band sweeps up into the
        head instead of a drum standing on it. Laws over theta: flared top width gf and horn height hh (both C2)."""
        from scipy.interpolate import CubicSpline
        from scipy.ndimage import gaussian_filter1d
        m = self.merge
        ro, ri, inset = m["ro"], m["ri"], m["inset"]
        tr = np.radians(t)
        x = np.abs(r * np.sin(tr))
        chord = np.sqrt(np.clip(ro ** 2 - x ** 2, 0, None))
        wt = np.where(np.cos(tr) > 0.5, 2 * (chord - inset), 0.0)   # the head is at the top only
        kk = 0.05
        wf = w + kk * np.logaddexp(0, (wt - w) / kk)             # smooth max(w, wt)
        um = (r + self.r_in) / 2
        r_t = m["z_top"] / np.clip(np.cos(tr), 0.2, None)
        fade = np.clip((ro - x) / max(ro - ri, 1e-6), 0, 1)
        fade = fade * fade * (3 - 2 * fade)
        hh = np.clip(r_t - (um + 0.4 * (r - self.r_in)), 0, None) * fade * (np.cos(tr) > 0)   # lip top -> r_t
        wf = gaussian_filter1d(wf, sig, mode="wrap")
        hh = gaussian_filter1d(hh, sig, mode="wrap")
        self.gf = CubicSpline(tk, np.r_[wf[::k], wf[0]], bc_type="periodic")
        self.hh = CubicSpline(tk, np.r_[hh[::k], hh[0]], bc_type="periodic")

    def r_out(self, th):
        return float(self.f(abs(th)))

    def width(self, th):
        return float(self.g(abs(th)))

    def thickness(self, th):
        return self.r_out(th) - self.r_in

    def surface(self, th):
        """Top centreline point (x, 0, z) and outward unit normal in the XZ plane at angle th (deg)."""
        t = math.radians(th)
        r = self.r_out(th)
        dr = float(self.f.derivative()(abs(th))) * (1 if th >= 0 else -1) * 180 / math.pi
        p = np.array([r * math.sin(t), 0.0, r * math.cos(t)])
        tan = np.array([dr * math.sin(t) + r * math.cos(t), 0.0, dr * math.cos(t) - r * math.sin(t)])
        n = _unit(np.array([tan[2], 0.0, -tan[0]]))
        if np.dot(n, p) < 0:
            n = -n
        return p, n

    def arc_table(self, a0, a1, step=0.05):
        a = np.arange(a0, a1 + step, step)
        P = np.array([self.surface(x)[0] for x in a])
        s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
        return a, s

    def section(self, th, NP=24):
        t = math.radians(th)
        er = np.array([math.sin(t), 0, math.cos(t)])
        ey = np.array([0, 1.0, 0])
        ro, w, ri = self.r_out(th), self.width(th), self.r_in
        T, um = ro - ri, (ro + ri) / 2
        e = 2 / self.n_exp
        pts = []
        for k in range(NP):
            phi = 2 * math.pi * k / NP
            c, s = math.cos(phi), math.sin(phi)
            u = (T / 2) * math.copysign(abs(c) ** e, c)
            v = (w / 2) * math.copysign(abs(s) ** e, s)
            if c < 0:  # inner half: comfort-fit dome, thinner towards the edges
                u += self.dome * (2 * v / w) ** 2 * abs(c) ** e
            pts.append(V(*((um + u) * er + v * ey)))
        return cq.Wire.assembleEdges([cq.Edge.makeSpline(pts, periodic=True)])

    def fair_rows(self):
        """(m, n, 3) section loops of the fair shank: one row every FAIR_ROW_DEG around the whole ring (theta 0..360),
        each the analytic superellipse + comfort dome sampled at FAIR_NSEC points of equal arc length starting on the
        finger side (the U seam lies on the inner centreline, out of the polished outside's highlights)."""
        e = 2 / self.n_exp
        ph = np.pi + np.linspace(0, 2 * np.pi, 4000, endpoint=False)
        c, s = np.cos(ph), np.sin(ph)
        ey = np.array([0, 1.0, 0])
        rows = []
        mg = self.merge
        for th in np.arange(0.0, 360.0, mg["row_deg"] if mg else self.FAIR_ROW_DEG):
            t = math.radians(th)
            er = np.array([math.sin(t), 0, math.cos(t)])
            ro, w, ri = self.r_out(((th + 180) % 360) - 180), self.width(((th + 180) % 360) - 180), self.r_in
            T, um = ro - ri, (ro + ri) / 2
            u = (T / 2) * np.sign(c) * np.abs(c) ** e
            v = (w / 2) * np.sign(s) * np.abs(s) ** e
            u = u + np.where(c < 0, self.dome * (2 * v / w) ** 2 * np.abs(c) ** e, 0.0)
            if mg:  # trumpet flare towards the top + horns at the outer corners (see _merge_laws)
                ta = abs(((th + 180) % 360) - 180)
                wf, hh = float(self.gf(ta)), float(self.hh(ta))
                kf = np.clip((u + T / 2) / (T * mg["flare_top"]), 0, 1) ** mg["flare_exp"]
                v = v * (1 + (wf / w - 1) * kf)
                # horn = a plateau lip `lip` mm wide along the flank (smoothstep in |v|), raised by hh; on the flank
                # below the corner the raise fades out (the flank is stretched, not stepped)
                q = np.abs(2 * v / wf)
                q0 = max(0.0, 1 - 2 * mg["lip"] / wf)
                x_ = np.clip((q - q0) / (1 - q0), 0, 1)
                B = x_ * x_ * x_ * (10 - 15 * x_ + 6 * x_ * x_)
                g = np.where(c >= 0, 1.0, 0.5 * (1 + np.cos(np.pi * np.clip(np.abs(c) / 0.5, 0, 1))))
                u = u + hh * B * g
            L = np.r_[0, np.cumsum(np.hypot(np.diff(np.r_[u, u[0]]), np.diff(np.r_[v, v[0]])))]
            q = np.linspace(0, L[-1], mg["nsec"] if mg else self.FAIR_NSEC, endpoint=False)
            uu, vv = np.interp(q, L, np.r_[u, u[0]]), np.interp(q, L, np.r_[v, v[0]])
            rows.append((um + uu)[:, None] * er + vv[:, None] * ey)
        return np.array(rows)

    def fair_solid(self):
        """ONE doubly periodic bicubic B-spline interpolating fair_rows (no caps, no mirror seam): C2 everywhere."""
        from OCP.Geom import Geom_BSplineSurface
        from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakeSolid
        from OCP.BRep import BRep_Builder
        from OCP.TopoDS import TopoDS_Shell, TopoDS
        from OCP.ShapeFix import ShapeFix_Solid
        from OCP.ShapeUpgrade import ShapeUpgrade_ShapeDivideClosed
        from . import fairclaw as FC
        rows = self.fair_rows()
        m, n, _ = rows.shape
        P = np.einsum("ij,rjd->rid", FC._periodic_poles(n), rows)
        P = np.einsum("ij,jnd->ind", FC._periodic_poles(m), P)
        S = Geom_BSplineSurface(FC._arr2(np.transpose(P, (1, 0, 2))), FC._real1(np.arange(n + 1.0)),
                                FC._real1(np.arange(m + 1.0)), FC._int1(np.ones(n + 1, int)),
                                FC._int1(np.ones(m + 1, int)), 3, 3, True, True)
        face = BRepBuilderAPI_MakeFace(S, 1e-7).Face()
        b, shell = BRep_Builder(), TopoDS_Shell()
        b.MakeShell(shell)
        b.Add(shell, face)
        fx = ShapeFix_Solid(BRepBuilderAPI_MakeSolid(shell).Solid())
        fx.Perform()
        so = TopoDS.Solid_s(fx.Solid())
        # split the doubly closed face into 4 patches (seam halves): OCCT booleans on one face closed in both
        # directions intermittently returned inverted solids (negative volume) for the pave seat cuts
        dv = ShapeUpgrade_ShapeDivideClosed(so)
        dv.SetNbSplitPoints(1)
        dv.Perform()
        so = cq.Solid(TopoDS.Solid_s(dv.Result()))
        if so.Volume() < 0:
            so = cq.Solid(TopoDS.Solid_s(so.wrapped.Reversed()))
        if not so.isValid():
            raise BuildError("SHANK_FAIR_INVALID", "the fair shank surface did not close into a valid solid",
                             "keep thickness/width changes gradual, or shank.surface: loft")
        return so

    def solid(self, arch_deg=None):
        if self.fair:
            return self.fair_solid()
        angs = list(np.arange(0, 30.01, 2.5)) + list(np.arange(40, 180, 14)) + [180.0]
        right = cq.Solid.makeLoft([self.section(a) for a in angs], ruled=False)
        s = right.fuse(right.mirror("YZ")).clean()
        if not s.isValid() or len(s.Solids()) != 1:
            raise BuildError("SHANK_LOFT_INVALID", "the shank loft did not produce one valid solid",
                             "keep thickness/width changes gradual; check shank.* values")
        return s

    def min_inner_dome_z(self):
        return self.r_in


# ------------------------------------------------------------------ defaults
SHANK_DEFAULTS = {"profile": "cathedral", "width_top": 2.3, "width_shoulder": 2.5, "width_back": 1.9,
                  "thickness_back": 1.7, "thickness_shoulder": 2.0, "bridge_thickness": 1.5, "shoulder_deg": 48.0,
                  "comfort_fit": 0.22, "section_exponent": 4.0, "cathedral": {"crest_overlap": 0.25, "sweep": 2.2}}
HEAD_DEFAULTS = {"prongs": 6, "prong_d": 1.05, "prong_rotation_deg": 30.0, "seat_overlap": 0.15,
                 "culet_clearance": 0.65, "tip_over_crown": 0.45, "tip_d": 1.2, "tip_bite": 0.1,
                 "pavilion_offset": None, "gallery_wire_d": 0.9, "gallery_radius": 2.6, "gallery_drop": 2.25}
SHANK_MERGE_DEFAULTS = {"inset": 0.04, "rise": 0.7, "flare_exp": 2.0, "flare_top": 0.6, "lip": 0.9,
                        "row_deg": 1.0, "nsec": 72}
HEAD_OPTIONAL = ("gallery_skirt", "gallery_skirt_taper", "stem")  # read with .get() from the merged head: present only when the spec gives them
HALO_DEFAULTS = {"stone_d": 1.35, "count": 12, "gap": 0.2, "drop": 1.15, "girdle_depth": 0.05, "rail_thickness": 0.9,
                 "rail_face_overlap": 0.15, "rail_top_margin": 0.08, "bead_d": 0.5, "bead_offset": None, "bead_overlap": 0.17, "tilt_deg": 0.0, "min_gap": 0.15}
PAVE_DEFAULTS = {"start_deg": 20.0, "end_deg": 62.0, "d_start": 1.3, "d_end": 1.1, "stones": None, "gap": 0.2,
                 "girdle_depth": 0.1, "bead_d": 0.55, "bead_overlap": 0.17, "bead_pair_gap": -0.1, "bead_sink": 0.08,
                 "drill_frac": 0.45, "drill_depth": 0.3, "sides": 2}


def _merged(defaults, given):
    out = {}
    for k, v in defaults.items():
        if isinstance(v, dict):
            out[k] = _merged(v, (given or {}).get(k) or {})
        else:
            gv = (given or {}).get(k, v)
            out[k] = v if gv is None and v is not None else gv
    return out


def _clean(shape, check):
    """shape.clean(); with shaped (lofted) claws the face-merging pass can leave an invalid shape on B-spline/plane
    junctions, so it is kept only when the result is still valid (legacy round wire: always cleaned, unchanged)."""
    c = shape.clean()
    if not check or c.isValid():
        return c
    return shape


def _seat(solid, cutters):
    """Cut a claw by the stones whose bounding boxes it touches."""
    bb = solid.BoundingBox()
    hit = [c for c in cutters if not (c.BoundingBox().xmin > bb.xmax or c.BoundingBox().xmax < bb.xmin or
                                       c.BoundingBox().ymin > bb.ymax or c.BoundingBox().ymax < bb.ymin or
                                       c.BoundingBox().zmin > bb.zmax or c.BoundingBox().zmax < bb.zmin)]
    if not hit:
        return solid
    out = solid.cut(*hit)
    if not out.isValid():
        raise BuildError("PRONG_SEAT_FAILED", "seating a shaped claw on its stone gave an invalid solid",
                         "change prongs.profile slightly (tip.bite, tip.length, bend_radius)")
    return out


def melee_carat(d, sg):
    """Model carat of one round brilliant from the same solid the gate measures (volume x SG x 5)."""
    s, _ = parts.gem_round_brilliant(d, 0.0)
    return s.Volume() / 1000 * sg * 5


# ------------------------------------------------------------------ prongs.profile (shaped claws)
PROFILE_PATHS = ["prongs.profile.taper.base_d", "prongs.profile.taper.tip_d", "prongs.profile.path.rise_deg",
                 "prongs.profile.path.splay_deg", "prongs.profile.path.bend_radius", "prongs.profile.path.stem_drop",
                 "prongs.profile.cross_section.shape", "prongs.profile.cross_section.aspect",
                 "prongs.profile.tip.style", "prongs.profile.tip.length", "prongs.profile.tip.thickness",
                 "prongs.profile.tip.point_d", "prongs.profile.tip.bite"]


def _flat(d, pre):
    out = {}
    for k, v in (d or {}).items():
        if isinstance(v, dict):
            out.update(_flat(v, f"{pre}.{k}"))
        else:
            out[f"{pre}.{k}"] = v
    return out


def prong_profile_parts(spec, gd, hd, prong_ang, root, z_v, root_max, halo_on, halo_top, prong_paths, rot0,
                        via_fn=None, rise_default=None, halo_zone=None, collar_top=None):
    """Shaped claws (jkit/prongs.py) for every prong angle -> (named parts, rail part or None, solids to fuse).
    A split (double) claw gives two parts per prong: prong[2i] (+tangential twin) and prong[2i+1]; each carries half of
    the shared stem so the gate can segment the fused metal."""
    from . import prongs as PR
    P = PR.merged((spec.get("prongs") or {}).get("profile"))
    if rise_default is not None and "rise_deg" not in (((spec.get("prongs") or {}).get("profile") or {}).get("path") or {}):
        P["path"]["rise_deg"] = rise_default
    P["_halo_top"] = halo_top
    P["_halo_zone"] = halo_zone
    if P.get("root_flare") is not None:
        if collar_top is None or P.get("surface") != "fair":
            raise BuildError("PRONG_FLARE_NEEDS_COLLAR", "prongs.profile.root_flare needs a collar gallery "
                             "(head.gallery_height) and prongs.profile.surface: fair",
                             "set head.gallery_height and prongs.profile.surface fair, or drop root_flare")
        P["_root_flare"] = dict(P["root_flare"], z=collar_top)
    stone_cutter = parts.gem_round_brilliant(gd["diameter"], (gd["z_girdle_bot"] + gd["z_girdle_top"]) / 2, scale=1.01)[0]
    root = _stem_root(spec, gd, hd, root, collar_top, halo_on)
    if (hd.get("stem") or {}).get("flute") is not None:
        hd["stem"]["_ang"] = [float(a) for a in prong_ang]
    H = PR.Head(gd, hd["prong_d"], hd["seat_overlap"], hd.get("tip_d"), hd.get("tip_bite"), hd["tip_over_crown"],
                parts.pavilion_radius_at, parts.crown_radius_at)
    ra = math.radians(P["path"]["rise_deg"])
    rise = (math.cos(ra), math.sin(ra))
    params = {k: hd[k.split(".")[1]] for k in prong_paths if k.split(".")[1] in hd}
    params.update({k: v for k, v in _flat(P, "prongs.profile").items() if not k.split(".")[2].startswith("_")})
    n = len(prong_ang)
    split = P["split"] is not None
    n_parts = 2 * n if split else n
    named, solids, first_C = [], [], None
    try:
        for i, a in enumerate(prong_ang):
            res = PR.build_prong(H, P, a, root, rise, z_v, root_max, halo=halo_on, via=via_fn(a) if via_fn else (),
                                 seat_ok=lambda sol: sol.cut(stone_cutter).isValid())
            claws = [r for r in res if not r[1].get("stem")]
            stem = next((r[0] for r in res if r[1].get("stem")), None)
            solids += [r[0] for r in res]
            for j, (cs, info) in enumerate(claws):
                k = 2 * i + j if split else i
                solid = cs
                if stem is not None:  # this twin's half of the shared stem (tangential half-space)
                    box = cq.Solid.makeBox(40, 20, 60, V(-20, 0 if info["lateral"] > 0 else -20, -30)).rotate(
                        V(0, 0, 0), V(0, 0, 1), math.degrees(a))
                    solid = cs.fuse(stem.intersect(box)).clean()
                C = info["C"]
                first_C = first_C or C
                line = info["centreline"]
                anchors = {}
                for nm in ("root", "stem_start", "seat_bottom", "seat_top", "bend_end"):
                    if nm in C.marks:
                        anchors[nm] = [round(float(c), 4) for c in PR._to3d(C.P[C.marks[nm]], a, info["lateral"])]
                anchors["tip"] = [round(float(c), 4) for c in info["tip"]]
                named.append({"id": f"prong[{k}]", "kind": "metal", "solid": solid,
                              "spec_paths": list(prong_paths) + PROFILE_PATHS
                              + (["prongs.profile.split.gap", "prongs.profile.split.twin_d"] if split else []),
                              "params": dict(params),
                              "derived": {"angle_deg": round(math.degrees(a) % 360, 2),
                                          "residual_after_seat": round(hd["prong_d"] - hd["seat_overlap"], 3),
                                          "profile": {"tip_style": P["tip"]["style"], "section": P["cross_section"]["shape"],
                                                      "split": split, "twin": (["+", "-"][j] if split else None)},
                                          "centreline": [[round(float(c), 4) for c in p] for p in line]},
                              "shared_with": [f"prong[{q}]" for q in range(n_parts) if q != k],
                              "anchors": anchors})
        rail = None
        if P["rail"] is not None:
            if halo_on:
                raise PR.ProfileError("PRONG_RAIL_WITH_HALO", "prongs.profile.rail and hidden_halo both want the space "
                                      "under the girdle", "drop prongs.profile.rail (the halo rail is the basket)")
            Cr = first_C
            rho_at_z = lambda z: float(np.interp(z, Cr.P[Cr.marks["stem_start"]:, 1], Cr.P[Cr.marks["stem_start"]:, 0]))
            rs, rinfo = PR.rail_solid(H, P, n, rot0, rho_at_z)
            rail = {"id": "gallery[1]", "kind": "metal", "solid": rs,
                    "spec_paths": ["prongs.profile.rail.style", "prongs.profile.rail.drop", "prongs.profile.rail.wire_d",
                                   "prongs.profile.rail.sag"],
                    "params": {f"prongs.profile.rail.{k}": v for k, v in P["rail"].items()},
                    "derived": {k: round(v, 3) for k, v in rinfo.items()}, "shared_with": [],
                    "anchors": {"center": [0, 0, round(rinfo["z"], 4)]}}
    except PR.ProfileError as e:
        raise BuildError(e.code, e.message, e.hint)
    return named, rail, _stem_bowl(hd, _root_fillet_solids(spec, hd, solids, named, collar_top, halo_on))


HALO_RAIL_OPTIONS = {"rail_top": "lip", "rail_bottom_margin": 0.12}


def _collar_top(hd, z_l, ch):
    """z of the collar gallery's top: its bottom stays where the round wire's bottom would be."""
    return z_l - hd["gallery_wire_d"] / 2 + ch


def _collar_solid(hd, z_l, ch):
    """Collar gallery: a ring of stadium section gallery_wire_d (radial) x gallery_height, fully rounded ends; upright
    when gallery_height >= gallery_wire_d, flat (wider than tall, rounded inner and outer edges) when lower."""
    if hd.get("stem"):
        return _stem_solid(hd, z_l, ch)
    r_l, gw = hd["gallery_radius"], hd["gallery_wire_d"]
    zc_ = z_l - gw / 2 + ch / 2
    skirt = hd.get("gallery_skirt") or 0.0
    if skirt > 0:
        # pedestal (Tiffany): the collar continues straight down as a tube of the same wall for `skirt` mm into the
        # shank, so the head stands on the shank instead of hovering over the bridge (a ring hovering < 0.5 mm over
        # the bridge is a crevice); top edges rounded by half the collar height, bottom edges by a quarter wall
        ri, ro = r_l - gw / 2, r_l + gw / 2
        zt, zb = z_l - gw / 2 + ch, z_l - gw / 2 - skirt
        dl = hd.get("_collar_inset")
        if dl:  # root_fillet: the body gets a collar core this much inside the real one (see _root_fillet_solids)
            ri, ro, zt, zb = ri + dl, ro - dl, zt - dl, zb + dl
        rt, rb = min(ch / 2, gw / 2), gw / 4
        tp = hd.get("gallery_skirt_taper") or 0.0
        if tp > 0:  # goblet: the outer wall narrows by `tp` from the collar bottom down to the skirt bottom
            z1 = z_l - gw / 2
            rob = ro - tp
            # the narrowing is one smooth S (vertical at the collar, vertical again at the bottom): no crease
            w = (cq.Workplane("XZ").moveTo(ri, zb).lineTo(rob, zb)
                 .spline([(ro, z1)], tangents=[(0, 1), (0, 1)], includeCurrent=True).lineTo(ro, zt - rt)
                 .radiusArc((ro - rt, zt), -rt).lineTo(ri + rt, zt).radiusArc((ri, zt - rt), -rt).close())
            return w.revolve(360, (0, 0, 0), (0, 1, 0)).val()
        w = (cq.Workplane("XZ").moveTo(ri + rb, zb).lineTo(ro - rb, zb)
             .radiusArc((ro, zb + rb), -rb).lineTo(ro, zt - rt).radiusArc((ro - rt, zt), -rt)
             .lineTo(ri + rt, zt).radiusArc((ri, zt - rt), -rt).lineTo(ri, zb + rb).radiusArc((ri + rb, zb), -rb).close())
        return w.revolve(360, (0, 0, 0), (0, 1, 0)).val()
    if ch >= gw:
        sk = cq.Workplane("XZ").pushPoints([(r_l, zc_)]).slot2D(ch, gw, angle=90)
    else:
        sk = cq.Workplane("XZ").pushPoints([(r_l, zc_)]).slot2D(gw, ch, angle=0)
    return sk.revolve(360, (0, 0, 0), (0, 1, 0)).val()


STEM_DEFAULTS = {"dish": 0.6, "root_depth": 0.5, "edge": 0.25}


def _stem_root(spec, gd, hd, root, collar_top, halo_on):
    """head.stem (fused stem, Tiffany): the collar becomes a SOLID post (_stem_solid) whose flat top is the floor of the
    V crotches between the claws, with a spherical bowl of radius stem.dish round the culet; the claws start
    stem.root_depth below that floor at radius head.gallery_radius (buried in the post), so neighbouring claws are fused
    below the floor and separate above it. Without head.stem nothing changes (root returned as given)."""
    st = (spec.get("head") or {}).get("stem")
    if st is None:
        return root
    if collar_top is None or halo_on or (spec.get("head") or {}).get("gallery_height") is None:
        raise BuildError("STEM_NEEDS_COLLAR", "head.stem needs a collar gallery (head.gallery_height), shaped claws "
                         "and no hidden halo", "set head.gallery_height, prongs.profile, or drop head.stem")
    m = {**STEM_DEFAULTS, **st}
    hd["stem"] = dict(m, z_culet=gd["z_culet"])
    if m.get("flute") is not None:  # fluted stem (v9): geometry from the uninset collar, angles set by the caller
        if not m.get("top_deg"):
            raise BuildError("STEM_FLUTE_NEEDS_TOP", "head.stem.flute needs head.stem.top_deg (the cone crotch floor)",
                             "set head.stem.top_deg 25-35")
        hd["stem"]["_zt"] = collar_top
    if m["root_depth"] <= 0.05:
        raise BuildError("STEM_ROOT_HIGH", "head.stem.root_depth must bury the claw roots in the stem (> 0.05 mm)",
                         "head.stem.root_depth 0.4-0.7")
    return (hd["gallery_radius"], collar_top - m["root_depth"])


def _stem_solid(hd, z_l, ch):
    """head.stem: a solid post of outer radius gallery_radius + gallery_wire_d / 2 (the collar's outline, skirt and
    goblet taper included) whose top is FLAT at the collar top (outer edge rounded by stem.edge) -- the crotch floor
    between the claws -- with a spherical bowl of radius stem.dish (+ the collar inset for the body's core) cut round the
    culet, so the culet keeps stem.dish of clearance."""
    st = hd["stem"]
    r_l, gw = hd["gallery_radius"], hd["gallery_wire_d"]
    ro = r_l + gw / 2
    zt = z_l - gw / 2 + ch
    z1 = z_l - gw / 2
    zb = z1 - (hd.get("gallery_skirt") or 0.0)
    dl = hd.get("_collar_inset") or 0.0
    ro, zt, zb = ro - dl, zt - dl, zb + dl
    rt = min(st["edge"], 0.45 * (zt - zb), 0.45 * ro)
    tp = hd.get("gallery_skirt_taper") or 0.0
    if st.get("top_deg"):
        return _stem_solid_sloped(hd, st, ro, zt, z1, zb, rt, tp, dl)
    w = cq.Workplane("XZ").moveTo(0, zb)
    if tp > 0 and zb < z1 - 1e-6:
        w = w.lineTo(ro - tp, zb).spline([(ro, min(z1, zt - rt - 1e-3))], tangents=[(0, 1), (0, 1)], includeCurrent=True)
    else:
        w = w.lineTo(ro, zb)
    w = w.lineTo(ro, zt - rt).radiusArc((ro - rt, zt), -rt).lineTo(0, zt).close()
    post = w.revolve(360, (0, 0, 0), (0, 1, 0)).val()
    return post.cut(_bowl(hd, dl))


def _stem_solid_sloped(hd, st, ro, zt, z1, zb, rt, tp, dl):
    """head.stem.top_deg (v8): the crotch floor is a CONE falling outward at top_deg instead of a flat plate, so between
    two claws it reads as a V trough running down into the stem wall. The floor keeps its height (the collar top) at the
    claw ROOT radius (head.gallery_radius), so root_depth still buries the roots by the same amount there; the rim is
    rounded by stem.edge, tangent to the cone and to the wall."""
    a = math.radians(st["top_deg"])
    r_ref = hd["gallery_radius"]
    zc = zt - math.tan(a) * (ro - r_ref)                # cone meets the wall (sharp corner before rounding)
    z_axis = zt + math.tan(a) * r_ref
    din, dout = np.array([0.0, 1.0]), np.array([-math.cos(a), math.sin(a)])
    turn = math.acos(float(np.clip(din @ dout, -1, 1)))
    L = rt * math.tan(turn / 2)
    A = np.array([ro, zc]) - din * L
    B = np.array([ro, zc]) + dout * L
    ctr = A + np.array([-rt, 0.0])
    mid_dir = (A + B) / 2 - ctr
    M = ctr + rt * mid_dir / np.linalg.norm(mid_dir)
    if A[1] <= zb + 0.05:
        raise BuildError("STEM_TOP_STEEP", f"head.stem.top_deg {st['top_deg']}: the floor cone reaches the post bottom",
                         "lower head.stem.top_deg or raise head.gallery_height")
    w = cq.Workplane("XZ").moveTo(0, zb)
    neck = st.get("neck") or 0.0
    if neck > 0:  # trumpet stem: the wall narrows by `neck` towards the post bottom in ONE S over the whole post
        z_top_wall = float(A[1]) - 1e-3
        w = w.lineTo(ro - neck, zb).spline([(ro, z_top_wall)], tangents=[(0, 1), (0, 1)], includeCurrent=True)
    elif tp > 0 and zb < z1 - 1e-6:
        w = w.lineTo(ro - tp, zb).spline([(ro, min(z1, A[1] - 1e-3))], tangents=[(0, 1), (0, 1)], includeCurrent=True)
    else:
        w = w.lineTo(ro, zb)
    w = (w.lineTo(float(A[0]), float(A[1])).threePointArc((float(M[0]), float(M[1])), (float(B[0]), float(B[1])))
         .lineTo(0, z_axis).close())
    post = w.revolve(360, (0, 0, 0), (0, 1, 0)).val()
    if st.get("flute") is not None:
        st["_wall"] = (ro + dl, float(A[1]) + dl, zb - dl, neck)  # uninset wall: radius, rim start z, bottom z, neck
        if not st.get("_defer_flutes"):
            for c in _flute_cutters(hd, dl):
                post = post.cut(c)
    return post.cut(_bowl(hd, dl))


FLUTE_DEFAULTS = {"radius": 0.22, "floor": 1.1, "floor_bottom": None, "length": 2.0, "top": 0.0}


def _flute_cutters(hd, extra=0.0):
    """head.stem.flute (v9, Tiffany fluted stem): one ball-ended cylinder per gap between two claws (at the angle
    midway between them), cut from the fused stem (post + claws). Its floor (the groove bottom, nearest the stem axis)
    lies `floor` mm from the axis at the top -- the ball centre, at the crotch floor height + `top` -- and `floor_bottom`
    mm `length` lower (null: on the post wall there, so the groove fades out tangentially). With S-spine claws rising
    out of a slim core the groove runs down the crease where two claws meet: the claws read as ribs carried on down
    the stem and the concave flute floor has radius flute.radius (casting: no sharp inner corner, the crotch floor).
    `extra` grows the cutters for the body's inset core (root_fillet) so the core stays inside the real flute."""
    st = hd["stem"]
    fl = {**FLUTE_DEFAULTS, **st["flute"]}
    ro, z_rim, zb, neck = st["_wall"]
    rf = fl["radius"] + extra
    z1 = st["_zt"] + fl["top"]
    r1 = fl["floor"] + fl["radius"]
    z2 = z1 - fl["length"]
    if z2 < zb - 1.0:
        raise BuildError("STEM_FLUTE_LONG", f"head.stem.flute.length {fl['length']} runs past the post bottom",
                         "shorten head.stem.flute.length or raise head.gallery_height")
    if fl["floor_bottom"] is None:
        frac = min(max((z_rim - z2) / max(z_rim - zb, 1e-6), 0.0), 1.0)
        r2 = ro - neck * frac + fl["radius"]
    else:
        r2 = fl["floor_bottom"] + fl["radius"]
    ang = st["_ang"]
    out = []
    for i in range(len(ang)):
        a0, a1 = ang[i], ang[(i + 1) % len(ang)]
        if a1 <= a0:
            a1 += 2 * math.pi
        ph = (a0 + a1) / 2
        u = np.array([math.cos(ph), math.sin(ph), 0.0])
        P1 = r1 * u + np.array([0, 0, z1])
        P2 = r2 * u + np.array([0, 0, z2])
        d = P1 - P2
        L = float(np.linalg.norm(d))
        d /= L
        P0 = P2 - d * 1.5  # run on past the run-out (outside the wall there)
        cyl = cq.Solid.makeCylinder(rf, L + 1.5, V(*P0), V(*d))
        ball = cq.Solid.makeSphere(rf, V(*P1), angleDegrees1=-90, angleDegrees2=90)
        out.append(cyl.fuse(ball).clean())
    return out


def _bowl(hd, extra=0.0):
    st = hd["stem"]
    return cq.Solid.makeSphere(st["dish"] + extra, V(0, 0, st["z_culet"]), angleDegrees1=-90, angleDegrees2=90)


def _stem_bowl(hd, solids):
    """head.stem: claws reaching into the culet bowl are cut back to it (one smooth bowl over post and claws)."""
    if not hd.get("stem"):
        return solids
    b = _bowl(hd)
    if hd["stem"].get("flute") is not None:
        if "_wall" not in hd["stem"]:  # no root_fillet: the post has not been built yet (it records its wall)
            ch = hd["gallery_height"]
            _collar_solid(hd, hd["stem"]["_zt"] - ch + hd["gallery_wire_d"] / 2, ch)
        cs = _flute_cutters(hd)
        out = []
        for s in solids:
            for c in cs:
                s = s.cut(c)
            out.append(_clean(s.cut(b), True))
        return out
    return [_clean(s.cut(b), True) for s in solids]


ROOT_FILLET_STEPS = (1.0, 0.8, 0.6, 0.5)  # fractions of the asked radius tried in turn (OCCT fillet can fail)
COLLAR_CORE_INSET = 0.05  # mm: the body's collar core inside the filleted head's collar (root_fillet)


def _root_fillet_solids(spec, hd, solids, named, collar_top, halo_on):
    """prongs.profile.root_fillet: the claws (still unseated) and the collar are fused and filleted where they meet
    (_root_fillet); the result replaces the claw solids (one head solid; it is seated and fused like a claw). The
    body keeps its own copy of the collar (the fuse merges the identical collar faces). Done here and not in
    _ring_engagement_ext: any edit of that function's code changed ring-02's metal.step bytes (OCCT maps hash shapes by
    address, so the heap layout matters). The applied radius is recorded in each claw part's derived.root_fillet."""
    rf = (((spec.get("prongs") or {}).get("profile")) or {}).get("root_fillet")
    if rf is None:
        return solids
    ch = (spec.get("head") or {}).get("gallery_height")
    if collar_top is None or ch is None or halo_on:
        raise BuildError("PRONG_FILLET_NEEDS_COLLAR", "prongs.profile.root_fillet needs a collar gallery "
                         "(head.gallery_height) and no hidden halo", "set head.gallery_height or drop root_fillet")
    gw = hd["gallery_wire_d"]
    z_l = collar_top - ch + gw / 2
    st_ = hd.get("stem") or {}
    if st_.get("flute") is not None:  # fluted stem: fillet the plain post + claws; the flutes are cut afterwards
        st_["_defer_flutes"] = True
    collar = _collar_solid(hd, z_l, ch)
    st_.pop("_defer_flutes", None)
    head, info = _root_fillet(collar, solids, float(rf), collar_top, hd["gallery_radius"] + gw / 2)
    if head is not None and info["applied"] > 0:
        # the head (real collar + claws + fillets) replaces the claws; the body's own collar (built later from the same
        # hd) becomes a core COLLAR_CORE_INSET inside it -- a second identical collar made OCCT return a null fuse and
        # a head without its collar touched the body on exact faces (invalid metal)
        hd["_collar_inset"] = COLLAR_CORE_INSET
    for p in named:
        p["derived"]["root_fillet"] = info
    return solids if head is None or info["applied"] <= 0 else [head]


def _root_fillet(collar, claws, radius, z_top, r_out):
    """Real rolling-ball fillets where the claws leave the collar (prongs.profile.root_fillet): the collar and the
    seated claws are fused first (simple solids: one revolved collar + six B-spline claws, no shank or pave yet), every
    edge between a claw face (B-spline) and a collar face (plane / torus / cylinder / revolved) near the collar top is
    filleted at `radius`, retried at ROOT_FILLET_STEPS fractions of it when OCCT fails; if none succeeds the head is
    used unfilleted. Returns (head solid, {"asked", "applied", "edges"}). Deterministic (OCCT's fillet is)."""
    from OCP.TopExp import TopExp
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
    from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_BSplineSurface
    from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
    from OCP.TopoDS import TopoDS
    head = _clean(collar.fuse(*claws), True)
    if not head.isValid() or len(head.Solids()) != 1:
        return None, {"asked": radius, "applied": 0.0, "edges": 0, "note": "collar + claws did not fuse cleanly"}
    m = TopTools_IndexedDataMapOfShapeListOfShape()
    TopExp.MapShapesAndAncestors_s(head.wrapped, TopAbs_EDGE, TopAbs_FACE, m)
    edges = []
    for i in range(1, m.Extent() + 1):
        fs = [TopoDS.Face_s(f) for f in m.FindFromIndex(i)]
        if len(fs) != 2:
            continue
        k = [BRepAdaptor_Surface(f).GetType() == GeomAbs_BSplineSurface for f in fs]
        e = TopoDS.Edge_s(m.FindKey(i))
        c = cq.Edge(e).Center()
        if k[0] != k[1] and c.z < z_top + 0.45 and math.hypot(c.x, c.y) < r_out + 0.6:
            edges.append(e)
    for f_ in ROOT_FILLET_STEPS:
        r = round(radius * f_, 4)
        mk = BRepFilletAPI_MakeFillet(head.wrapped)
        for e in edges:
            mk.Add(r, e)
        try:
            mk.Build()
        except Exception:  # OCCT raises StdFail / Standard_Failure on an impossible blend
            continue
        if not mk.IsDone():
            continue
        res = cq.Shape.cast(mk.Shape())
        if res.isValid() and len(res.Solids()) == 1 and res.Volume() > 0.99 * head.Volume():
            return res.Solids()[0], {"asked": radius, "applied": r, "edges": len(edges)}
    return head, {"asked": radius, "applied": 0.0, "edges": len(edges), "note": "OCCT fillet failed at every step"}


def _halo_ext(spec):
    ha = spec.get("hidden_halo") or {}
    return any(k in ha for k in HALO_RAIL_OPTIONS)


# ------------------------------------------------------------------ builder
def ring_engagement(spec):
    if ((spec.get("prongs") or {}).get("profile") is not None or _halo_ext(spec)
            or (spec.get("head") or {}).get("gallery_height") is not None
            or (spec.get("shank") or {}).get("surface", "loft") != "loft"):
        return _ring_engagement_ext(spec)
    from . import sizes
    circ_in = sizes.inner_circumference(spec["size"])
    r_in = circ_in / (2 * math.pi)
    sh = _merged(SHANK_DEFAULTS, spec.get("shank"))
    hd = _merged(HEAD_DEFAULTS, spec.get("head"))
    hd.update({k: spec["head"][k] for k in HEAD_OPTIONAL if (spec.get("head") or {}).get(k) is not None})
    halo_on = spec.get("hidden_halo") is not None
    pave_on = spec.get("pave") is not None
    ha = _merged(HALO_DEFAULTS, spec.get("hidden_halo")) if halo_on else None
    pv = _merged(PAVE_DEFAULTS, spec.get("pave")) if pave_on else None
    st = spec["stone"]
    material = st.get("material", "diamond")
    sg = data.gem_sg(material)
    D = st.get("diameter") or data.round_diameter_for_carat(st["carat"])
    cg = gem_dims(D)
    R = D / 2

    # --- vertical stack: bridge -> culet -> girdle
    z_bridge = r_in + sh["bridge_thickness"]
    z_culet = z_bridge + hd["culet_clearance"]
    z_g = z_culet + cg["pav"] + cg["girdle"] / 2
    centre, gd = parts.gem_round_brilliant(D, z_g)
    gb, gt = gd["z_girdle_bot"], gd["z_girdle_top"]

    # --- head geometry
    n = int(hd["prongs"])
    pd, tip_d = hd["prong_d"], hd["tip_d"]
    ov = hd["seat_overlap"]
    r_seat = R + pd / 2 - ov
    z_tip = gt + hd["tip_over_crown"] * gd["crown_height"]
    crown_ang = math.atan2(gd["crown_height"], R - gd["table_radius"])
    r_tip = parts.crown_radius_at(gd, z_tip) + (tip_d / 2 - hd["tip_bite"]) / math.sin(crown_ang)
    r_l, gw = hd["gallery_radius"], hd["gallery_wire_d"]
    z_l = gb - hd["gallery_drop"]
    if parts.pavilion_radius_at(gd, z_l + gw / 2) + 0.3 > r_l - gw / 2:
        raise BuildError("GALLERY_HITS_PAVILION", "lower gallery ring is too close to the pavilion",
                         "increase head.gallery_radius or head.gallery_drop")
    rot0 = math.radians(hd["prong_rotation_deg"])
    prong_ang = [rot0 + 2 * math.pi * i / n for i in range(n)]

    # --- shank with the arch crest under the gallery ring (crest sinks crest_overlap into the ring)
    z_crest = z_l - gw / 2 + sh["cathedral"]["crest_overlap"]
    th_a = math.degrees(math.atan2(r_l, z_crest))
    shank = Shank(r_in, sh, arch_peak=(th_a, math.hypot(r_l, z_crest)))
    _T0[0] = time.time()
    shank_solid = shank.solid()
    _dbg("shank loft")

    named, stones, cutters_final = [], [centre], []
    schedule = [{"position": "centre", "part": "stone[0]", "shape": "round brilliant", "d_mm": round(D, 2),
                 "count": 1, "carat_each": None}]

    # --- prongs: foot on the gallery ring -> knee -> vertical under the seat -> bearing -> claw tip
    prong_solids = []
    z_seat_low = gb - (pd + ov)
    for i, a in enumerate(prong_ang):
        ca, sa = math.cos(a), math.sin(a)
        pts = [((r_l + 0.15) * ca, (r_l + 0.15) * sa, z_l), (r_seat * ca, r_seat * sa, z_l),
               (r_seat * ca, r_seat * sa, z_seat_low), (r_seat * ca, r_seat * sa, gb),
               (r_seat * ca, r_seat * sa, gt), (r_tip * ca, r_tip * sa, z_tip)]
        names = ["root", "knee", "seat_low", "seat_bottom", "seat_top", "tip"]
        ps = parts.wire_path(pts, pd, tip_d=tip_d)
        prong_solids.append(ps)
        named.append({"id": f"prong[{i}]", "kind": "metal", "solid": ps,
                      "spec_paths": ["head.prong_d", "head.tip_d", "head.tip_bite", "head.seat_overlap",
                                     "head.tip_over_crown", "head.prong_rotation_deg", "head.prongs"],
                      "params": {k: hd[k.split(".")[1]] for k in ["head.prong_d", "head.tip_d", "head.tip_bite",
                                                                   "head.seat_overlap", "head.tip_over_crown",
                                                                   "head.prong_rotation_deg", "head.prongs"]},
                      "derived": {"angle_deg": round(math.degrees(a) % 360, 2), "residual_after_seat": round(pd - ov, 3)},
                      "shared_with": [f"prong[{j}]" for j in range(n) if j != i],
                      "anchors": {k: [round(c, 4) for c in p] for k, p in zip(names, pts)}})
    gallery = parts.torus(r_l, gw / 2, z_l)
    named.append({"id": "gallery", "kind": "metal", "solid": gallery,
                  "spec_paths": ["head.gallery_wire_d", "head.gallery_radius", "head.gallery_drop"],
                  "params": {"head.gallery_wire_d": gw, "head.gallery_radius": r_l, "head.gallery_drop": hd["gallery_drop"]},
                  "derived": {"z": round(z_l, 3)}, "shared_with": [], "anchors": {"center": [0, 0, round(z_l, 4)]}})

    beads, bead_meta = [], []
    host_cuts = {"shank": [], "rail": []}

    # --- hidden halo
    rail = None
    halo_meta = []
    if halo_on:
        dh = ha["stone_d"]
        hg = gem_dims(dh)
        N = int(ha["count"])
        r_face = r_seat - pd / 2 + ha["rail_face_overlap"]
        z_h = gb - ha["drop"]
        tilt = math.radians(ha["tilt_deg"])
        if N % n:
            raise BuildError("HALO_COUNT", f"hidden_halo.count {N} must be a multiple of head.prongs {n}: the "
                             "stones sit in groups between the prongs", f"try {n * max(1, round(N / n))}")
        m = N // n                      # stones per prong sector
        rho = r_face - ha["girdle_depth"] - hg["girdle"] / 2
        gap = ha["gap"]
        if gap < ha["min_gap"]:
            raise BuildError("HALO_GAP", f"hidden_halo.gap {gap} < min_gap {ha['min_gap']}")
        alpha = 2 * math.asin(min(1.0, (dh + gap) / (2 * rho)))
        sector = 2 * math.pi / n
        if (m - 1) * alpha + alpha > sector + 1e-9 and m > 1:
            raise BuildError("HALO_DOES_NOT_FIT", f"{m} x {dh} mm per prong sector do not fit at rail radius {rho:.2f} mm",
                             f"fewer stones (count {n * (m - 1)}) or smaller hidden_halo.stone_d")
        # stone next to a prong: the prong is its shared claw. Top-view overlap of the prong on that girdle.
        delta = sector / 2 - (m - 1) * alpha / 2
        prong_edge = r_seat * math.sin(delta) - pd / 2
        prong_ov = hg["R"] - prong_edge
        if prong_ov < 0.15 * pd:
            raise BuildError("HALO_PRONG_OVERLAP", f"the centre prong overlaps the neighbouring halo girdle by "
                             f"{prong_ov:.3f} mm (< 15% of prong {pd} mm)", "larger hidden_halo.stone_d or smaller gap")
        if prong_edge < 0.0:
            raise BuildError("HALO_UNDER_PRONG", "a halo stone would sit behind a prong", "fewer/smaller halo stones")
        tilt = math.radians(ha["tilt_deg"])
        # stone must stay clear of the centre pavilion (>= min_gap measured perpendicular to the pavilion)
        top_pt_r = rho - (dh / 2) * math.sin(tilt)
        top_pt_z = z_h + (dh / 2) * math.cos(tilt)
        rp = parts.pavilion_radius_at(gd, top_pt_z)
        perp = (top_pt_r - rp) * math.sin(math.atan2(gd["pavilion_depth"], R))
        if perp < ha["min_gap"]:
            raise BuildError("HALO_HITS_PAVILION", f"halo stones reach {perp:.3f} mm from the centre pavilion "
                             f"(need >= {ha['min_gap']})", "increase hidden_halo.drop (sit the halo lower)")
        z_top = z_h + (dh / 2) * math.cos(tilt) + ha["rail_top_margin"]  # just above the upper girdle edge
        # rail foot tapers onto the gallery ring and ends INSIDE the ring wire (|r - r_l| < 0.75 x wire radius at
        # the ring equator), so no flat face hovers over the ring or the arch crests (no razor investment gaps)
        r_rin = r_face - ha["rail_thickness"]
        z_skirt = z_h - (dh / 2) * math.cos(tilt) - 0.12
        fr = 0.75 * gw / 2
        if z_skirt <= z_l + 0.1:
            raise BuildError("HALO_RAIL_FOOT", "the halo stones reach down to the gallery ring",
                             "increase head.gallery_drop or reduce hidden_halo.drop")
        prof = cq.Workplane("XZ").polyline([(r_l - fr, z_l), (r_l + fr, z_l), (r_face, z_skirt), (r_face, z_top),
                                            (r_rin, z_top), (r_rin, z_skirt)]).close()
        rail = prof.revolve(360, (0, 0, 0), (0, 1, 0)).val()
        bd = ha["bead_d"]
        angles = []
        for j in range(n):
            mid = rot0 + sector * (j + 0.5)
            angles += [mid + (k - (m - 1) / 2) * alpha for k in range(m)]
        for k, ph in enumerate(angles):
            ax = np.array([math.cos(ph) * math.cos(tilt), math.sin(ph) * math.cos(tilt), math.sin(tilt)])
            c = np.array([rho * math.cos(ph), rho * math.sin(ph), z_h])
            stones.append(melee(dh, c, ax))
            host_cuts["rail"].append(seat_cutter(dh, c, ax, clear_h=1.4))
            halo_meta.append({"id": f"halo[{k}]", "d": dh, "center": c.tolist(), "axis": ax.tolist(),
                              "angle_deg": round(math.degrees(ph) % 360, 2)})
        half = rho * math.sin(alpha / 2)
        vb = ha["bead_offset"]
        if vb is None:  # as close to the stone mid-height as the upper/lower pair allows
            vb = 0.2
        o = hg["R"] + bd / 2 - math.hypot(half, vb)
        if m > 1 and o < ha["bead_overlap"] * bd:
            raise BuildError("HALO_BEAD_OVERLAP", f"halo beads overlap the girdles by {o:.3f} mm < "
                             f"{ha['bead_overlap']} x bead_d", "larger hidden_halo.bead_d, smaller gap or bead_offset")
        for j in range(n):
            for k in range(m - 1):
                i0 = j * m + k
                gph = (angles[i0] + angles[i0 + 1]) / 2
                for sgn in (1, -1):
                    p = np.array([r_face * math.cos(gph), r_face * math.sin(gph), z_h + sgn * vb])
                    beads.append(bead(p, bd))
                    bead_meta.append({"center": p.tolist(), "d": bd, "host": "halo_rail",
                                      "between": [f"halo[{i0}]", f"halo[{i0 + 1}]"]})
        hc = melee_carat(dh, sg)
        schedule.append({"position": "hidden halo", "part": "halo[*]", "shape": "round brilliant", "d_mm": dh,
                         "count": N, "carat_each": round(hc, 4)})

    # --- pavé shoulders
    pave_meta = []
    if pave_on:
        a_tab, s_tab = shank.arc_table(pv["start_deg"], pv["end_deg"] + 15)
        s_of = lambda a: float(np.interp(a, a_tab, s_tab))
        a_of = lambda s: float(np.interp(s, s_tab, a_tab))
        s_end = s_of(pv["end_deg"])
        diams = pv["stones"]
        if diams is None:  # graduate d_start -> d_end until the row reaches end_deg
            k = 0
            while True:
                cnt = k + 1
                ds = [pv["d_start"] + (pv["d_end"] - pv["d_start"]) * (i / max(cnt - 1, 1)) for i in range(cnt)]
                L = sum(ds) + pv["gap"] * (cnt - 1)
                if L > s_end:
                    cnt -= 1
                    break
                k += 1
                if k > 60:
                    break
            diams = [round(pv["d_start"] + (pv["d_end"] - pv["d_start"]) * (i / max(cnt - 1, 1)), 3) for i in range(cnt)]
        if not diams:
            raise BuildError("PAVE_EMPTY", "no pavé stone fits between start_deg and end_deg",
                             "widen pave.start_deg..end_deg or use smaller d_start")
        pos, s = [], 0.0
        for i, d in enumerate(diams):
            s += d / 2 if i == 0 else (diams[i - 1] / 2 + pv["gap"] + d / 2)
            pos.append(s)
            s += 0
        bd, bo = pv["bead_d"], pv["bead_overlap"]
        sides = [1, -1] if pv["sides"] == 2 else [1]
        idx = 0
        for sgn in sides:
            for i, (d, sc) in enumerate(zip(diams, pos)):
                th = sgn * a_of(sc)
                p, nrm = shank.surface(th)
                g = gem_dims(d)
                if shank.width(th) / 2 < g["R"] + 0.4:
                    raise BuildError("PAVE_TOO_WIDE", f"{d} mm stone at {abs(th):.1f} deg leaves < 0.40 mm border "
                                     f"(shank width {shank.width(th):.2f})", "smaller pave stones or a wider shank")
                c = p - nrm * (pv["girdle_depth"] + g["girdle"] / 2)
                stones.append(melee(d, c, nrm))
                host_cuts["shank"].append(seat_cutter(d, c, nrm, clear_h=1.6, drill_frac=pv["drill_frac"],
                                                      drill_depth=pv["drill_depth"]))
                pave_meta.append({"id": f"pave_stone[{idx}]", "d": d, "center": c.tolist(), "axis": nrm.tolist(),
                                  "theta_deg": round(th, 3), "side": "right" if sgn > 0 else "left"})
                idx += 1
            # beads: before the first stone, between neighbours, after the last stone
            gaps = [(None, 0)] + [(i, i + 1) for i in range(len(diams) - 1)] + [(len(diams) - 1, None)]
            for a_i, b_i in gaps:
                da = diams[a_i] if a_i is not None else None
                db = diams[b_i] if b_i is not None else None
                if a_i is None:
                    s_mid = pos[0] - db / 2 - pv["gap"] / 2
                    halfs = [db / 2 + pv["gap"] / 2]
                    radii = [db / 2]
                elif b_i is None:
                    s_mid = pos[-1] + da / 2 + pv["gap"] / 2
                    halfs = [da / 2 + pv["gap"] / 2]
                    radii = [da / 2]
                else:
                    s_mid = pos[a_i] + da / 2 + pv["gap"] / 2
                    halfs = [da / 2 + pv["gap"] / 2, db / 2 + pv["gap"] / 2]
                    radii = [da / 2, db / 2]
                # lateral offset: as close to the centreline as the pair allows without merging (gap
                # pave.bead_pair_gap); then every neighbour's girdle must be overlapped by >= bead_overlap x bead_d
                y_b = bd / 2 + pv["bead_pair_gap"] / 2
                for r, h in zip(radii, halfs):
                    o = r + bd / 2 - math.hypot(h, y_b)
                    if o < bo * bd:
                        raise BuildError("PAVE_BEAD_OVERLAP", f"bead next to the {2 * r:.2f} mm stone overlaps its girdle "
                                         f"by {o:.3f} mm < {bo} x bead_d", "smaller pave.gap or larger pave.bead_d")
                th = sgn * a_of(s_mid)
                p, nrm = shank.surface(th)
                for lat in (1, -1):
                    q = p + np.array([0, lat * y_b, 0]) - nrm * pv["bead_sink"]
                    beads.append(bead(q, bd))
                    bead_meta.append({"center": q.tolist(), "d": bd, "host": "shank",
                                      "between": [f"pave_stone[{idx - len(diams) + j}]" for j in (a_i, b_i) if j is not None]})
        by_d = {}
        for d in diams:
            by_d[d] = by_d.get(d, 0) + len(sides)
        for d in sorted(by_d, reverse=True):
            schedule.append({"position": "pavé shoulders", "part": "pave_stone[*]", "shape": "round brilliant",
                             "d_mm": d, "count": by_d[d], "carat_each": round(melee_carat(d, sg), 4)})

    # --- boolean assembly
    _dbg("layout + primitives")
    shank_cut = shank_solid.cut(*host_cuts["shank"]).clean() if host_cuts["shank"] else shank_solid
    rail_cut = rail.cut(*host_cuts["rail"]).clean() if rail is not None and host_cuts["rail"] else rail
    _dbg("seat cuts")
    others = list(prong_solids) + [gallery] + ([rail_cut] if rail_cut is not None else []) + beads
    metal = shank_cut.fuse(*others).clean()
    cutters = [parts.gem_round_brilliant(D, z_g, scale=1.01)[0]]
    for m in halo_meta + pave_meta:
        cutters.append(melee(m["d"], m["center"], m["axis"], scale=1.01))
    _dbg("fuse")
    metal = metal.cut(*cutters).clean()
    _dbg("stone cut")
    sol = metal.Solids()
    if len(sol) != 1 or not metal.isValid():
        raise BuildError("METAL_NOT_ONE_SOLID", f"metal has {len(sol)} solids / valid={metal.isValid()}",
                         "a bead or rail is floating; check hidden_halo / pave offsets")
    metal = sol[0] if len(sol) == 1 else metal

    # --- named parts (segmentation for gate / annotations)
    cath_box = []
    z_cath = shank.r_out(sh["shoulder_deg"]) * math.cos(math.radians(sh["shoulder_deg"]))
    for sgn, nm in ((1, "cathedral[0]"), (-1, "cathedral[1]")):
        box = cq.Solid.makeBox(20, 10, 20, V(0 if sgn > 0 else -20, -5, z_cath))
        cath_box.append((nm, box))
    centre_cut = cutters[0]
    band_part = shank_cut.cut(*[b for _, b in cath_box]).clean()
    named.insert(0, {"id": "shank", "kind": "metal", "solid": band_part,
                     "spec_paths": ["shank.width_back", "shank.width_shoulder", "shank.thickness_back",
                                    "shank.thickness_shoulder", "shank.comfort_fit", "shank.section_exponent",
                                    "size.inner_circumference_mm"],
                     "params": {f"shank.{k}": sh[k] for k in ("width_back", "width_shoulder", "thickness_back",
                                                               "thickness_shoulder", "comfort_fit", "section_exponent")}
                     | {"size.inner_circumference_mm": round(circ_in, 3)},
                     "derived": {"inner_diameter": round(2 * r_in, 3), "profile_knots_deg_r": shank.knots},
                     "shared_with": [], "anchors": {"top": [0, 0, round(z_bridge, 4)], "bottom": [0, 0, round(-shank.r_out(180), 4)]}})
    for i, (nm, box) in enumerate(cath_box):
        named.insert(1 + i, {"id": nm, "kind": "metal", "solid": shank_cut.intersect(box).clean(),
                             "spec_paths": ["shank.bridge_thickness", "shank.width_top", "shank.shoulder_deg",
                                            "shank.cathedral.sweep", "shank.cathedral.crest_overlap"],
                             "params": {"shank.bridge_thickness": sh["bridge_thickness"], "shank.width_top": sh["width_top"],
                                        "shank.shoulder_deg": sh["shoulder_deg"], "shank.cathedral.sweep": sh["cathedral"]["sweep"],
                                        "shank.cathedral.crest_overlap": sh["cathedral"]["crest_overlap"]},
                             "derived": {"crest_deg": round(th_a, 3), "crest_r": round(math.hypot(r_l, z_crest), 3)},
                             "shared_with": ["cathedral[1]" if i == 0 else "cathedral[0]"],
                             "anchors": {"crest": [round((1 if i == 0 else -1) * r_l, 4), 0, round(z_crest, 4)]}})
    _dbg("cathedral parts")
    for p in named:
        if p["id"].startswith("prong"):
            p["solid"] = p["solid"].cut(*cutters).clean()
    if rail_cut is not None:
        named.append({"id": "halo_rail", "kind": "metal", "solid": rail_cut.cut(centre_cut).clean(),
                      "spec_paths": ["hidden_halo.rail_thickness", "hidden_halo.drop", "hidden_halo.rail_face_overlap"],
                      "params": {"hidden_halo.rail_thickness": ha["rail_thickness"], "hidden_halo.drop": ha["drop"],
                                 "hidden_halo.rail_face_overlap": ha["rail_face_overlap"]},
                      "derived": {"face_radius": round(r_seat - pd / 2 + ha["rail_face_overlap"], 3)},
                      "shared_with": [], "anchors": {"center": [0, 0, round(gb - ha["drop"], 4)]}})
    for k, (b, bm) in enumerate(zip(beads, bead_meta)):
        blk = "hidden_halo" if bm["host"] == "halo_rail" else "pave"
        named.append({"id": f"bead[{k}]", "kind": "metal", "solid": b,
                      "spec_paths": [f"{blk}.bead_d"] + ([f"{blk}.bead_offset"] if blk == "hidden_halo" else ["pave.bead_overlap", "pave.bead_sink"]),
                      "params": {f"{blk}.bead_d": bm["d"]}, "derived": {"between": bm["between"], "host": bm["host"]},
                      "shared_with": [], "anchors": {"center": [round(c, 4) for c in bm["center"]]}})
    named.append({"id": "stone[0]", "kind": "stone", "solid": centre,
                  "spec_paths": ["stone.carat", "stone.diameter", "head.culet_clearance"],
                  "params": {"stone.carat": st.get("carat"), "stone.diameter": st.get("diameter"),
                             "head.culet_clearance": hd["culet_clearance"]},
                  "derived": {"diameter_mm": round(D, 3), "z_girdle": round(z_g, 3)}, "shared_with": [],
                  "anchors": {"table": [0, 0, round(gd["z_table"], 4)], "girdle": [0, 0, round(z_g, 4)],
                              "culet": [0, 0, round(gd["z_culet"], 4)]}})
    for m, s in zip(halo_meta + pave_meta, stones[1:]):
        blk = "hidden_halo" if m["id"].startswith("halo") else "pave"
        named.append({"id": m["id"], "kind": "stone", "solid": s,
                      "spec_paths": [f"{blk}.stone_d" if blk == "hidden_halo" else "pave.d_start", f"{blk}.girdle_depth"],
                      "params": {"d_mm": m["d"]}, "derived": {k: v for k, v in m.items() if k not in ("id",)},
                      "shared_with": [], "anchors": {"girdle": [round(c, 4) for c in m["center"]]}})

    _dbg("part cuts")
    sg_c = sg or 3.52
    ct_centre = centre.Volume() / 1000 * sg_c * 5
    schedule[0]["carat_each"] = round(ct_centre, 3)
    total_ct = sum((r["carat_each"] or 0) * r["count"] for r in schedule)
    melee_n = sum(r["count"] for r in schedule[1:])
    meta = {
        "inner_diameter": 2 * r_in, "inner_circumference": circ_in,
        "band_width": sh["width_back"], "band_thickness": sh["thickness_back"],
        "shank": {k: sh[k] for k in ("width_top", "width_shoulder", "width_back", "thickness_back",
                                      "thickness_shoulder", "bridge_thickness", "comfort_fit")},
        "stone_diameter": D, "stone_carat": st.get("carat"), "prongs": n, "prong_d": pd, "tip_d": tip_d,
        "setting_height_above_finger": gd["z_table"] - r_in, "z_girdle": z_g, "seat_overlap": ov,
        "culet_above_bridge": hd["culet_clearance"], "metal": spec["metal"],
        "stone_schedule": schedule, "melee_count": melee_n, "total_carat_model": round(total_ct, 3),
        "halo": {"count": len(halo_meta), "d": ha["stone_d"]} if halo_on else None,
        "pave": {"count": len(pave_meta), "diameters_per_side": diams if pave_on else None} if pave_on else None,
        "beads": len(beads),
    }
    frames = [{"d": D, "center": [0.0, 0.0, z_g], "axis": [0.0, 0.0, 1.0]}] + \
        [{"d": m["d"], "center": m["center"], "axis": m["axis"]} for m in halo_meta + pave_meta]
    return {"metal": metal, "stones": stones, "meta": meta, "parts": named, "stone_frames": frames}


def _ring_engagement_ext(spec):
    """ring.engagement with prongs.profile (shaped claws, jkit/prongs.py) and/or the hidden-halo rail options
    (hidden_halo.rail_top / rail_bottom_margin). Kept apart from ring_engagement so the
    legacy round-wire path stays the exact code that built the delivered rings: OCCT booleans here depend on process
    heap state, so even an equivalent refactor of that function changed ring-02's metal.step bytes."""
    from . import sizes
    circ_in = sizes.inner_circumference(spec["size"])
    r_in = circ_in / (2 * math.pi)
    sh = _merged(SHANK_DEFAULTS, spec.get("shank"))
    hd = _merged(HEAD_DEFAULTS, spec.get("head"))
    hd.update({k: spec["head"][k] for k in HEAD_OPTIONAL if (spec.get("head") or {}).get(k) is not None})
    halo_on = spec.get("hidden_halo") is not None
    pave_on = spec.get("pave") is not None
    ha = _merged(HALO_DEFAULTS, spec.get("hidden_halo")) if halo_on else None
    pv = _merged(PAVE_DEFAULTS, spec.get("pave")) if pave_on else None
    st = spec["stone"]
    material = st.get("material", "diamond")
    sg = data.gem_sg(material)
    D = st.get("diameter") or data.round_diameter_for_carat(st["carat"])
    cg = gem_dims(D)
    R = D / 2

    # --- vertical stack: bridge -> culet -> girdle
    z_bridge = r_in + sh["bridge_thickness"]
    z_culet = z_bridge + hd["culet_clearance"]
    z_g = z_culet + cg["pav"] + cg["girdle"] / 2
    centre, gd = parts.gem_round_brilliant(D, z_g)
    gb, gt = gd["z_girdle_bot"], gd["z_girdle_top"]

    # --- head geometry
    n = int(hd["prongs"])
    pd, tip_d = hd["prong_d"], hd["tip_d"]
    ov = hd["seat_overlap"]
    r_seat = R + pd / 2 - ov
    z_tip = gt + hd["tip_over_crown"] * gd["crown_height"]
    crown_ang = math.atan2(gd["crown_height"], R - gd["table_radius"])
    r_tip = parts.crown_radius_at(gd, z_tip) + (tip_d / 2 - hd["tip_bite"]) / math.sin(crown_ang)
    r_l, gw = hd["gallery_radius"], hd["gallery_wire_d"]
    z_l = gb - hd["gallery_drop"]
    ch = (spec.get("head") or {}).get("gallery_height")
    if ch is None and parts.pavilion_radius_at(gd, z_l + gw / 2) + 0.3 > r_l - gw / 2:
        raise BuildError("GALLERY_HITS_PAVILION", "lower gallery ring is too close to the pavilion",
                         "increase head.gallery_radius or head.gallery_drop")
    # collar gallery (head.gallery_height): a short upright ring of section gallery_wire_d (radial) x gallery_height
    # with fully rounded top and bottom, bottom where the wire's bottom would be; the claws grow out of its top
    ch = (spec.get("head") or {}).get("gallery_height")
    if ch is not None:
        if ch < 0.8:
            raise BuildError("GALLERY_COLLAR_LOW", f"head.gallery_height {ch} < 0.8 mm (wall.gallery)",
                             "gallery_height >= 0.8 (< gallery_wire_d: a flat collar, wider than tall)")
        if parts.pavilion_radius_at(gd, z_l - gw / 2 + ch) + 0.3 > r_l - gw / 2:
            raise BuildError("GALLERY_HITS_PAVILION", f"the collar top (z {z_l - gw / 2 + ch:.2f}) is too close to the "
                             "pavilion", "lower head.gallery_height, raise head.gallery_radius or head.gallery_drop")
    rot0 = math.radians(hd["prong_rotation_deg"])
    prong_ang = [rot0 + 2 * math.pi * i / n for i in range(n)]

    # --- shank with the arch crest under the gallery ring (crest sinks crest_overlap into the ring)
    z_crest = z_l - gw / 2 + sh["cathedral"]["crest_overlap"]
    th_a = math.degrees(math.atan2(r_l, z_crest))
    mspec = ((spec.get("shank") or {}).get("cathedral") or {}).get("merge")
    merge = None
    if mspec is not None:
        if ch is None or (spec.get("shank") or {}).get("surface") != "fair" or halo_on:
            raise BuildError("SHANK_MERGE_UNSUPPORTED", "shank.cathedral.merge needs a collar gallery "
                             "(head.gallery_height), shank.surface fair and no hidden halo",
                             "set head.gallery_height and shank.surface: fair, or drop shank.cathedral.merge")
        mm_ = {**SHANK_MERGE_DEFAULTS, **mspec}
        merge = {"ro": r_l + gw / 2, "ri": r_l - gw / 2, "inset": mm_["inset"],
                 "z_top": z_l - gw / 2 + mm_["rise"], "flare_exp": mm_["flare_exp"], "flare_top": mm_["flare_top"], "lip": mm_["lip"], "nsec": mm_["nsec"],
                 "row_deg": mm_["row_deg"]}
    shank = Shank(r_in, sh, arch_peak=(th_a, math.hypot(r_l, z_crest)),
                  surface=(spec.get("shank") or {}).get("surface", "loft"), merge=merge)
    _T0[0] = time.time()
    shank_solid = shank.solid()
    _dbg("shank loft")

    named, stones, cutters_final = [], [centre], []
    schedule = [{"position": "centre", "part": "stone[0]", "shape": "round brilliant", "d_mm": round(D, 2),
                 "count": 1, "carat_each": None}]

    # --- prongs: foot on the gallery ring -> knee -> vertical under the seat -> bearing -> claw tip
    prong_solids = []
    z_seat_low = gb - (pd + ov)
    prof = (spec.get("prongs") or {}).get("profile")
    prong_paths = ["head.prong_d", "head.tip_d", "head.tip_bite", "head.seat_overlap", "head.tip_over_crown",
                   "head.prong_rotation_deg", "head.prongs"]
    rail_part = None
    if halo_on:
        ha.update({k: spec["hidden_halo"].get(k, v) for k, v in HALO_RAIL_OPTIONS.items()})
        if ha["rail_top"] not in ("lip", "open"):
            raise BuildError("HALO_RAIL_TOP", f"hidden_halo.rail_top {ha['rail_top']!r}", "lip or open")
    if prof is None:  # round wire prongs (as ring_engagement)
        prong_solids = []
        for i, a in enumerate(prong_ang):
            ca, sa = math.cos(a), math.sin(a)
            pts = [((r_l + 0.15) * ca, (r_l + 0.15) * sa, z_l), (r_seat * ca, r_seat * sa, z_l),
                   (r_seat * ca, r_seat * sa, z_seat_low), (r_seat * ca, r_seat * sa, gb),
                   (r_seat * ca, r_seat * sa, gt), (r_tip * ca, r_tip * sa, z_tip)]
            names = ["root", "knee", "seat_low", "seat_bottom", "seat_top", "tip"]
            ps = parts.wire_path(pts, pd, tip_d=tip_d)
            prong_solids.append(ps)
            named.append({"id": f"prong[{i}]", "kind": "metal", "solid": ps,
                          "spec_paths": list(prong_paths),
                          "params": {k: hd[k.split(".")[1]] for k in prong_paths},
                          "derived": {"angle_deg": round(math.degrees(a) % 360, 2), "residual_after_seat": round(pd - ov, 3)},
                          "shared_with": [f"prong[{j}]" for j in range(n) if j != i],
                          "anchors": {k: [round(c, 4) for c in p] for k, p in zip(names, pts)}})
    else:
        halo_top = halo_skirt = None
        if halo_on:
            z_h_ = gb - ha["drop"]
            tl_ = math.radians(ha["tilt_deg"])
            halo_skirt = z_h_ - (ha["stone_d"] / 2) * math.cos(tl_) - ha["rail_bottom_margin"]
            halo_top = (z_h_ if ha["rail_top"] == "open"
                        else z_h_ + (ha["stone_d"] / 2) * math.cos(tl_) + ha["rail_top_margin"])
        z_v = z_seat_low if halo_skirt is None else min(z_seat_low, halo_skirt)
        # without a hidden halo the claw starts at the gallery wire's centre: a steep (fanned) claw started 0.15 mm
        # outboard left its outer face leaving the torus almost tangentially -> invalid fuse
        # and 1/8 of the wire above it: at the centre the claw's start face lay in the plane of the cathedral crest
        # top (crest_overlap = wire radius) and the fuse dropped claws
        root = (r_l + 0.15, z_l) if halo_on else (r_l, z_l + gw / 8)
        if ch is not None and not halo_on:  # claws start inside the collar's top rounding (same 1/8 wire rule)
            # (upright collar: the v1 expression verbatim -- a reordered float sum moves the root by 1e-15 mm and
            # OCCT then writes a different metal.step for the delivered ring-03 v1)
            root = ((r_l, z_l - gw / 2 + ch - gw / 2 + gw / 8) if ch >= gw
                    else (r_l, _collar_top(hd, z_l, ch) - 3 * ch / 8))
        named_prongs, rail_part, prong_solids = prong_profile_parts(
            spec, gd, hd, prong_ang, root, z_v, 0.8 * gw, halo_on, halo_top, prong_paths, rot0,
            halo_zone=(halo_skirt, halo_top) if halo_on else None,
            collar_top=_collar_top(hd, z_l, ch) if ch is not None and not halo_on else None)
        named += named_prongs
    if ch is None:
        gallery = parts.torus(r_l, gw / 2, z_l)
    else:
        gallery = _collar_solid(hd, z_l, ch)
    gpart = {"id": "gallery", "kind": "metal", "solid": gallery,
             "spec_paths": ["head.gallery_wire_d", "head.gallery_radius", "head.gallery_drop"],
             "params": {"head.gallery_wire_d": gw, "head.gallery_radius": r_l, "head.gallery_drop": hd["gallery_drop"]},
             "derived": {"z": round(z_l, 3)}, "shared_with": [], "anchors": {"center": [0, 0, round(z_l, 4)]}}
    if ch is not None:  # (keys only for a collar: wire-gallery specs keep byte-identical parts.json)
        gpart["spec_paths"].append("head.gallery_height")
        gpart["params"]["head.gallery_height"] = ch
        gpart["derived"]["style"] = "collar"
    named.append(gpart)
    if rail_part is not None:
        named.append(rail_part)
        prong_solids.append(rail_part["solid"])

    beads, bead_meta = [], []
    host_cuts = {"shank": [], "rail": []}

    # --- hidden halo
    rail = None
    halo_meta = []
    if halo_on:
        dh = ha["stone_d"]
        hg = gem_dims(dh)
        N = int(ha["count"])
        r_face = r_seat - pd / 2 + ha["rail_face_overlap"]
        z_h = gb - ha["drop"]
        tilt = math.radians(ha["tilt_deg"])
        if N % n:
            raise BuildError("HALO_COUNT", f"hidden_halo.count {N} must be a multiple of head.prongs {n}: the "
                             "stones sit in groups between the prongs", f"try {n * max(1, round(N / n))}")
        m = N // n                      # stones per prong sector
        rho = r_face - ha["girdle_depth"] - hg["girdle"] / 2
        gap = ha["gap"]
        if gap < ha["min_gap"]:
            raise BuildError("HALO_GAP", f"hidden_halo.gap {gap} < min_gap {ha['min_gap']}")
        alpha = 2 * math.asin(min(1.0, (dh + gap) / (2 * rho)))
        sector = 2 * math.pi / n
        if (m - 1) * alpha + alpha > sector + 1e-9 and m > 1:
            raise BuildError("HALO_DOES_NOT_FIT", f"{m} x {dh} mm per prong sector do not fit at rail radius {rho:.2f} mm",
                             f"fewer stones (count {n * (m - 1)}) or smaller hidden_halo.stone_d")
        # stone next to a prong: the prong is its shared claw. Top-view overlap of the prong on that girdle.
        delta = sector / 2 - (m - 1) * alpha / 2
        prong_edge = r_seat * math.sin(delta) - pd / 2
        prong_ov = hg["R"] - prong_edge
        if prong_ov < 0.15 * pd:
            raise BuildError("HALO_PRONG_OVERLAP", f"the centre prong overlaps the neighbouring halo girdle by "
                             f"{prong_ov:.3f} mm (< 15% of prong {pd} mm)", "larger hidden_halo.stone_d or smaller gap")
        if prong_edge < 0.0:
            raise BuildError("HALO_UNDER_PRONG", "a halo stone would sit behind a prong", "fewer/smaller halo stones")
        tilt = math.radians(ha["tilt_deg"])
        # stone must stay clear of the centre pavilion (>= min_gap measured perpendicular to the pavilion)
        top_pt_r = rho - (dh / 2) * math.sin(tilt)
        top_pt_z = z_h + (dh / 2) * math.cos(tilt)
        rp = parts.pavilion_radius_at(gd, top_pt_z)
        perp = (top_pt_r - rp) * math.sin(math.atan2(gd["pavilion_depth"], R))
        if perp < ha["min_gap"]:
            raise BuildError("HALO_HITS_PAVILION", f"halo stones reach {perp:.3f} mm from the centre pavilion "
                             f"(need >= {ha['min_gap']})", "increase hidden_halo.drop (sit the halo lower)")
        if ha["rail_top"] == "open":
            # rail top at the halo girdle centreline: every seat opens upward (no skin over the bore); the stones
            # rest in the lower half of their seats and the upper beads hold them
            z_top = z_h
        else:
            z_top = z_h + (dh / 2) * math.cos(tilt) + ha["rail_top_margin"]  # just above the upper girdle edge
        # rail foot tapers onto the gallery ring and ends INSIDE the ring wire (|r - r_l| < 0.75 x wire radius at
        # the ring equator), so no flat face hovers over the ring or the arch crests (no razor investment gaps)
        r_rin = r_face - ha["rail_thickness"]
        z_skirt = z_h - (dh / 2) * math.cos(tilt) - ha["rail_bottom_margin"]  # metal under the lowest seat edge
        fr = 0.75 * gw / 2
        if z_skirt <= z_l + 0.1:
            raise BuildError("HALO_RAIL_FOOT", "the halo stones reach down to the gallery ring",
                             "increase head.gallery_drop or reduce hidden_halo.drop")
        prof = cq.Workplane("XZ").polyline([(r_l - fr, z_l), (r_l + fr, z_l), (r_face, z_skirt), (r_face, z_top),
                                            (r_rin, z_top), (r_rin, z_skirt)]).close()
        rail = prof.revolve(360, (0, 0, 0), (0, 1, 0)).val()
        bd = ha["bead_d"]
        angles = []
        for j in range(n):
            mid = rot0 + sector * (j + 0.5)
            angles += [mid + (k - (m - 1) / 2) * alpha for k in range(m)]
        for k, ph in enumerate(angles):
            ax = np.array([math.cos(ph) * math.cos(tilt), math.sin(ph) * math.cos(tilt), math.sin(tilt)])
            c = np.array([rho * math.cos(ph), rho * math.sin(ph), z_h])
            stones.append(melee(dh, c, ax))
            host_cuts["rail"].append(seat_cutter(dh, c, ax, clear_h=1.4))
            halo_meta.append({"id": f"halo[{k}]", "d": dh, "center": c.tolist(), "axis": ax.tolist(),
                              "angle_deg": round(math.degrees(ph) % 360, 2)})
        half = rho * math.sin(alpha / 2)
        vb = ha["bead_offset"]
        if vb is None:  # as close to the stone mid-height as the upper/lower pair allows
            vb = 0.2
        o = hg["R"] + bd / 2 - math.hypot(half, vb)
        if m > 1 and o < ha["bead_overlap"] * bd:
            raise BuildError("HALO_BEAD_OVERLAP", f"halo beads overlap the girdles by {o:.3f} mm < "
                             f"{ha['bead_overlap']} x bead_d", "larger hidden_halo.bead_d, smaller gap or bead_offset")
        for j in range(n):
            for k in range(m - 1):
                i0 = j * m + k
                gph = (angles[i0] + angles[i0 + 1]) / 2
                for sgn in (1, -1):
                    p = np.array([r_face * math.cos(gph), r_face * math.sin(gph), z_h + sgn * vb])
                    # sphere seam turned into the radial plane: left in the global XZ plane it is TANGENT to the rail
                    # face for a bead at 90/270 deg, and OCCT's fuse then dropped most of the bead (open rail top)
                    beads.append(bead(p, bd).rotate(V(*p), V(p[0], p[1], p[2] + 1), math.degrees(gph)))
                    bead_meta.append({"center": p.tolist(), "d": bd, "host": "halo_rail",
                                      "between": [f"halo[{i0}]", f"halo[{i0 + 1}]"]})
        hc = melee_carat(dh, sg)
        schedule.append({"position": "hidden halo", "part": "halo[*]", "shape": "round brilliant", "d_mm": dh,
                         "count": N, "carat_each": round(hc, 4)})

    # --- pavé shoulders
    pave_meta = []
    if pave_on:
        a_tab, s_tab = shank.arc_table(pv["start_deg"], pv["end_deg"] + 15)
        s_of = lambda a: float(np.interp(a, a_tab, s_tab))
        a_of = lambda s: float(np.interp(s, s_tab, a_tab))
        s_end = s_of(pv["end_deg"])
        diams = pv["stones"]
        if diams is None:  # graduate d_start -> d_end until the row reaches end_deg
            k = 0
            while True:
                cnt = k + 1
                ds = [pv["d_start"] + (pv["d_end"] - pv["d_start"]) * (i / max(cnt - 1, 1)) for i in range(cnt)]
                L = sum(ds) + pv["gap"] * (cnt - 1)
                if L > s_end:
                    cnt -= 1
                    break
                k += 1
                if k > 60:
                    break
            diams = [round(pv["d_start"] + (pv["d_end"] - pv["d_start"]) * (i / max(cnt - 1, 1)), 3) for i in range(cnt)]
        if not diams:
            raise BuildError("PAVE_EMPTY", "no pavé stone fits between start_deg and end_deg",
                             "widen pave.start_deg..end_deg or use smaller d_start")
        pos, s = [], 0.0
        for i, d in enumerate(diams):
            s += d / 2 if i == 0 else (diams[i - 1] / 2 + pv["gap"] + d / 2)
            pos.append(s)
            s += 0
        bd, bo = pv["bead_d"], pv["bead_overlap"]
        sides = [1, -1] if pv["sides"] == 2 else [1]
        idx = 0
        for sgn in sides:
            for i, (d, sc) in enumerate(zip(diams, pos)):
                th = sgn * a_of(sc)
                p, nrm = shank.surface(th)
                g = gem_dims(d)
                if shank.width(th) / 2 < g["R"] + 0.4:
                    raise BuildError("PAVE_TOO_WIDE", f"{d} mm stone at {abs(th):.1f} deg leaves < 0.40 mm border "
                                     f"(shank width {shank.width(th):.2f})", "smaller pave stones or a wider shank")
                c = p - nrm * (pv["girdle_depth"] + g["girdle"] / 2)
                stones.append(melee(d, c, nrm))
                host_cuts["shank"].append(seat_cutter(d, c, nrm, clear_h=1.6, drill_frac=pv["drill_frac"],
                                                      drill_depth=pv["drill_depth"]))
                pave_meta.append({"id": f"pave_stone[{idx}]", "d": d, "center": c.tolist(), "axis": nrm.tolist(),
                                  "theta_deg": round(th, 3), "side": "right" if sgn > 0 else "left"})
                idx += 1
            # beads: before the first stone, between neighbours, after the last stone
            gaps = [(None, 0)] + [(i, i + 1) for i in range(len(diams) - 1)] + [(len(diams) - 1, None)]
            for a_i, b_i in gaps:
                da = diams[a_i] if a_i is not None else None
                db = diams[b_i] if b_i is not None else None
                if a_i is None:
                    s_mid = pos[0] - db / 2 - pv["gap"] / 2
                    halfs = [db / 2 + pv["gap"] / 2]
                    radii = [db / 2]
                elif b_i is None:
                    s_mid = pos[-1] + da / 2 + pv["gap"] / 2
                    halfs = [da / 2 + pv["gap"] / 2]
                    radii = [da / 2]
                else:
                    s_mid = pos[a_i] + da / 2 + pv["gap"] / 2
                    halfs = [da / 2 + pv["gap"] / 2, db / 2 + pv["gap"] / 2]
                    radii = [da / 2, db / 2]
                # lateral offset: as close to the centreline as the pair allows without merging (gap
                # pave.bead_pair_gap); then every neighbour's girdle must be overlapped by >= bead_overlap x bead_d
                y_b = bd / 2 + pv["bead_pair_gap"] / 2
                for r, h in zip(radii, halfs):
                    o = r + bd / 2 - math.hypot(h, y_b)
                    if o < bo * bd:
                        raise BuildError("PAVE_BEAD_OVERLAP", f"bead next to the {2 * r:.2f} mm stone overlaps its girdle "
                                         f"by {o:.3f} mm < {bo} x bead_d", "smaller pave.gap or larger pave.bead_d")
                th = sgn * a_of(s_mid)
                p, nrm = shank.surface(th)
                for lat in (1, -1):
                    q = p + np.array([0, lat * y_b, 0]) - nrm * pv["bead_sink"]
                    beads.append(bead(q, bd))
                    bead_meta.append({"center": q.tolist(), "d": bd, "host": "shank",
                                      "between": [f"pave_stone[{idx - len(diams) + j}]" for j in (a_i, b_i) if j is not None]})
        by_d = {}
        for d in diams:
            by_d[d] = by_d.get(d, 0) + len(sides)
        for d in sorted(by_d, reverse=True):
            schedule.append({"position": "pavé shoulders", "part": "pave_stone[*]", "shape": "round brilliant",
                             "d_mm": d, "count": by_d[d], "carat_each": round(melee_carat(d, sg), 4)})

    # --- boolean assembly
    _dbg("layout + primitives")
    # the face-merging clean() turns the cut doubly periodic fair shank inside out (valid=False, negative volume):
    # with a fair shank it is kept only when the result stays valid (_clean); the loft path is unchanged
    shank_cut = (_clean(shank_solid.cut(*host_cuts["shank"]), shank.fair) if host_cuts["shank"] else shank_solid)
    rail_cut = rail.cut(*host_cuts["rail"]).clean() if rail is not None and host_cuts["rail"] else rail
    _dbg("seat cuts")
    def _cutters():
        cs = [parts.gem_round_brilliant(D, z_g, scale=1.01)[0]]
        for m in halo_meta + pave_meta:
            cs.append(melee(m["d"], m["center"], m["axis"], scale=1.01))
        return cs
    cutters = _cutters()
    if prof is None:  # round wire: the legacy order (fuse everything, then subtract every stone)
        metal = _clean(shank_cut.fuse(*(list(prong_solids) + [gallery] + ([rail_cut] if rail_cut is not None else []) + beads)), shank.fair)
        metal = _clean(metal.cut(*cutters), shank.fair)
    # shaped claws: each lofted claw is seated on the centre stone on its own (checked valid, see prongs.ATTEMPTS)
    # and fused to the body already cut by the centre stone; the melee are cut last. A single global cut through
    # fused B-spline claws was fragile in OCCT, and pre-cutting claws by the melee too left coincident seat faces
    # (internal faces in the STL)
    else:
        others = [gallery] + ([rail_cut] if rail_cut is not None else []) + beads
        body, v_min = None, 0.97 * (shank_cut.Volume() - cutters[0].Volume())
        for tol in (None, 1e-5, 1e-4):  # same fuzzy retry as the claw fuse below (first attempt = the exact booleans)
            try:
                body = _clean(shank_cut.fuse(*others, tol=tol), True)
                body = _clean(body.cut(cutters[0], tol=tol), True)
            except ValueError:  # OCCT returned a null shape
                body = None
                continue
            # OCCT can also return a VALID single solid that is garbage (seen: 0.05 mm3 for a 206 mm3 shank when a
            # gallery torus met a box-like shank section almost tangentially): the volume must survive
            if body.isValid() and len(body.Solids()) == 1 and body.Volume() >= v_min:
                break
            body = None
        if body is None:
            raise BuildError("BODY_BOOLEAN_FAILED", "fusing the shank, gallery and beads or cutting the centre seat "
                             "failed in OCCT", "move the gallery slightly (head.gallery_radius/gallery_drop) or "
                             "change shank.cathedral.crest_overlap")
        seated = [_seat(ps, cutters[:1]) for ps in prong_solids]
        _dbg("claws seated")
        # OCCT's fuse of many lofted claws (a split head: 12 twins + 6 stems) is occasionally invalid for no
        # geometric reason; the same booleans with a small fuzzy tolerance (1e-5, 1e-4 mm: far below the STL's
        # 0.01 mm deflection) are retried before giving up
        for tol in (None, 1e-5, 1e-4):
            metal = _clean(body.fuse(*seated, tol=tol), True)
            if len(cutters) > 1:
                metal = _clean(metal.cut(*cutters[1:], tol=tol), True)
            if metal.isValid() and len(metal.Solids()) == 1:
                break
    _dbg("stone cut")
    sol = metal.Solids()
    if len(sol) != 1 or not metal.isValid():
        loose = sorted(sol, key=lambda q: -q.Volume())[1:6]
        where = "; ".join(f"{q.Volume():.3f} mm3 at {[round(c, 2) for c in q.Center().toTuple()]}" for q in loose)
        raise BuildError("METAL_NOT_ONE_SOLID", f"metal has {len(sol)} solids / valid={metal.isValid()}"
                         + (f"; loose pieces (largest first): {where}" if where else ""),
                         "a bead, claw or rail is floating or cut off: the location says which; check pave / "
                         "hidden_halo offsets, the gallery position or prongs.profile.rail")
    metal = sol[0] if len(sol) == 1 else metal

    # --- named parts (segmentation for gate / annotations)
    cath_box = []
    z_cath = shank.r_out(sh["shoulder_deg"]) * math.cos(math.radians(sh["shoulder_deg"]))
    for sgn, nm in ((1, "cathedral[0]"), (-1, "cathedral[1]")):
        box = cq.Solid.makeBox(20, 10, 20, V(0 if sgn > 0 else -20, -5, z_cath))
        cath_box.append((nm, box))
    centre_cut = cutters[0]
    band_part = _clean(shank_cut.cut(*[b for _, b in cath_box]), shank.fair)
    named.insert(0, {"id": "shank", "kind": "metal", "solid": band_part,
                     "spec_paths": ["shank.width_back", "shank.width_shoulder", "shank.thickness_back",
                                    "shank.thickness_shoulder", "shank.comfort_fit", "shank.section_exponent",
                                    "size.inner_circumference_mm"],
                     "params": {f"shank.{k}": sh[k] for k in ("width_back", "width_shoulder", "thickness_back",
                                                               "thickness_shoulder", "comfort_fit", "section_exponent")}
                     | {"size.inner_circumference_mm": round(circ_in, 3)},
                     "derived": {"inner_diameter": round(2 * r_in, 3), "profile_knots_deg_r": shank.knots},
                     "shared_with": [], "anchors": {"top": [0, 0, round(z_bridge, 4)], "bottom": [0, 0, round(-shank.r_out(180), 4)]}})
    for i, (nm, box) in enumerate(cath_box):
        named.insert(1 + i, {"id": nm, "kind": "metal", "solid": _clean(shank_cut.intersect(box), shank.fair),
                             "spec_paths": ["shank.bridge_thickness", "shank.width_top", "shank.shoulder_deg",
                                            "shank.cathedral.sweep", "shank.cathedral.crest_overlap"],
                             "params": {"shank.bridge_thickness": sh["bridge_thickness"], "shank.width_top": sh["width_top"],
                                        "shank.shoulder_deg": sh["shoulder_deg"], "shank.cathedral.sweep": sh["cathedral"]["sweep"],
                                        "shank.cathedral.crest_overlap": sh["cathedral"]["crest_overlap"]},
                             "derived": {"crest_deg": round(th_a, 3), "crest_r": round(math.hypot(r_l, z_crest), 3)},
                             "shared_with": ["cathedral[1]" if i == 0 else "cathedral[0]"],
                             "anchors": {"crest": [round((1 if i == 0 else -1) * r_l, 4), 0, round(z_crest, 4)]}})
    _dbg("cathedral parts")
    for p in named:
        if p["id"].startswith("prong"):
            p["solid"] = p["solid"].cut(*cutters).clean()
    if rail_cut is not None:
        named.append({"id": "halo_rail", "kind": "metal", "solid": rail_cut.cut(centre_cut).clean(),
                      "spec_paths": ["hidden_halo.rail_thickness", "hidden_halo.drop", "hidden_halo.rail_face_overlap"],
                      "params": {"hidden_halo.rail_thickness": ha["rail_thickness"], "hidden_halo.drop": ha["drop"],
                                 "hidden_halo.rail_face_overlap": ha["rail_face_overlap"]},
                      "derived": {"face_radius": round(r_seat - pd / 2 + ha["rail_face_overlap"], 3)},
                      "shared_with": [], "anchors": {"center": [0, 0, round(gb - ha["drop"], 4)]}})
    for k, (b, bm) in enumerate(zip(beads, bead_meta)):
        blk = "hidden_halo" if bm["host"] == "halo_rail" else "pave"
        named.append({"id": f"bead[{k}]", "kind": "metal", "solid": b,
                      "spec_paths": [f"{blk}.bead_d"] + ([f"{blk}.bead_offset"] if blk == "hidden_halo" else ["pave.bead_overlap", "pave.bead_sink"]),
                      "params": {f"{blk}.bead_d": bm["d"]}, "derived": {"between": bm["between"], "host": bm["host"]},
                      "shared_with": [], "anchors": {"center": [round(c, 4) for c in bm["center"]]}})
    named.append({"id": "stone[0]", "kind": "stone", "solid": centre,
                  "spec_paths": ["stone.carat", "stone.diameter", "head.culet_clearance"],
                  "params": {"stone.carat": st.get("carat"), "stone.diameter": st.get("diameter"),
                             "head.culet_clearance": hd["culet_clearance"]},
                  "derived": {"diameter_mm": round(D, 3), "z_girdle": round(z_g, 3)}, "shared_with": [],
                  "anchors": {"table": [0, 0, round(gd["z_table"], 4)], "girdle": [0, 0, round(z_g, 4)],
                              "culet": [0, 0, round(gd["z_culet"], 4)]}})
    for m, s in zip(halo_meta + pave_meta, stones[1:]):
        blk = "hidden_halo" if m["id"].startswith("halo") else "pave"
        named.append({"id": m["id"], "kind": "stone", "solid": s,
                      "spec_paths": [f"{blk}.stone_d" if blk == "hidden_halo" else "pave.d_start", f"{blk}.girdle_depth"],
                      "params": {"d_mm": m["d"]}, "derived": {k: v for k, v in m.items() if k not in ("id",)},
                      "shared_with": [], "anchors": {"girdle": [round(c, 4) for c in m["center"]]}})

    _dbg("part cuts")
    sg_c = sg or 3.52
    ct_centre = centre.Volume() / 1000 * sg_c * 5
    schedule[0]["carat_each"] = round(ct_centre, 3)
    total_ct = sum((r["carat_each"] or 0) * r["count"] for r in schedule)
    melee_n = sum(r["count"] for r in schedule[1:])
    meta = {
        "inner_diameter": 2 * r_in, "inner_circumference": circ_in,
        "band_width": sh["width_back"], "band_thickness": sh["thickness_back"],
        "shank": {k: sh[k] for k in ("width_top", "width_shoulder", "width_back", "thickness_back",
                                      "thickness_shoulder", "bridge_thickness", "comfort_fit")},
        "stone_diameter": D, "stone_carat": st.get("carat"), "prongs": n, "prong_d": pd, "tip_d": tip_d,
        "setting_height_above_finger": gd["z_table"] - r_in, "z_girdle": z_g, "seat_overlap": ov,
        "culet_above_bridge": hd["culet_clearance"], "metal": spec["metal"],
        "stone_schedule": schedule, "melee_count": melee_n, "total_carat_model": round(total_ct, 3),
        "halo": {"count": len(halo_meta), "d": ha["stone_d"]} if halo_on else None,
        "pave": {"count": len(pave_meta), "diameters_per_side": diams if pave_on else None} if pave_on else None,
        "beads": len(beads),
    }
    frames = [{"d": D, "center": [0.0, 0.0, z_g], "axis": [0.0, 0.0, 1.0]}] + \
        [{"d": m["d"], "center": m["center"], "axis": m["axis"]} for m in halo_meta + pave_meta]
    return {"metal": metal, "stones": stones, "meta": meta, "parts": named, "stone_frames": frames}
