"""prongs.profile — shaped claw prongs for ring.engagement and ring.solitaire.

Without a `prongs.profile` block the builders keep their legacy round wire (cylinders + spheres, parts.wire_path) and
every existing spec builds byte-identically. With it, each claw is ONE smooth loft (OCCT BRepOffsetAPI_ThruSections)
through cross-sections placed perpendicular to a C1 centreline:

  root (inside the gallery ring / band) --rise curve--> stem start --straight stem (optional splay)--> seat
  (girdle band) --bend (radius path.bend_radius)--> tip: ball | claw | v_tip | flat_tab lying on the crown.

  width w(s)  : taper.base_d at the root -> head.prong_d through the seat -> taper.tip_d at the bend
                -> tip.point_d at the claw end (pointed styles end in a vertex: a sculpted point, not a cap)
  depth h(s)  : w(s) x cross_section.aspect on the stem, blended over the bend into tip.thickness on the claw
  shape       : round | oval | knife_edge (ridge on the outer face, continued over the claw top) | tapered_square
  split       : double claw — the stem widens above split.below_girdle and two parallel twins (each split.twin_d
                wide, split.gap apart: a sawn slot) rise from it, each with its own claw (2n tips)
  rail        : optional upper gallery wire through every prong: ring (level) or tulip (sags between prongs)

Section frame at a station: T = path tangent, b = the head's tangential direction made perpendicular to T, n = b x T
(outward on the stem, up/out on the claw), so 'width' is always the tangential dimension a viewer sees from the front
of a prong and 'depth' the radial one. Every value here is a builder input; the gate measures the built claw.
"""
import math
import numpy as np
import cadquery as cq
from .parts import V

PROFILE_DEFAULTS = {
    "taper": {"base_d": None, "tip_d": None, "ease": 1.6},
    "path": {"rise_deg": 45.0, "splay_deg": 0.0, "bend_radius": 0.45, "pavilion_clearance": 0.2, "stem_drop": None},
    # path.rise ("curve" | "line") and path.turn_radius are read with .get(): only present when the spec gives them
    "cross_section": {"shape": "round", "aspect": 1.0, "ridge": 0.5},
    "tip": {"style": "ball", "length": 1.0, "thickness": 1.1, "point_d": 0.7, "bite": 0.05, "section": "auto"},
    "split": None,
    "rail": None,
}
SPLIT_DEFAULTS = {"gap": 0.6, "twin_d": None, "below_girdle": 0.3, "widen": 0.42}
RAIL_DEFAULTS = {"style": "ring", "drop": 0.9, "wire_d": 0.8, "sag": 0.45}
DIP_DEG = 5.0  # tongue dip relative to the crown (see centreline)
SPLIT_INSET, SPLIT_PROUD = 0.04, 0.06  # split stem vs twins: no coincident surfaces at the fork (mm)
FOOT_BLEND = 0.8  # mm over which a non-round stem grows out of its round knee
POINT_CAP = 0.07  # the nose's last section, as a fraction of the claw end (~0.08 mm across: below casting resolution)
END_IN_CLAW = 0.03  # rad: tulip rail spans end this far short of each claw centre (buried in the claw)
NSEC = 32  # points per section (one periodic spline each: every section has the same topology)


class ProfileError(Exception):
    """Raised as BuildError by the builders (code, message, hint)."""

    def __init__(self, code, message, hint=None):
        super().__init__(f"{code}: {message}")
        self.code, self.message, self.hint = code, message, hint


def merged(profile):
    """Spec block -> full parameter dict (defaults filled; split/rail stay None unless given)."""
    p = profile or {}
    out = {}
    for k, dv in PROFILE_DEFAULTS.items():
        if dv is None:
            given = p.get(k)
            if given is None:
                out[k] = None
            else:
                base = SPLIT_DEFAULTS if k == "split" else RAIL_DEFAULTS
                out[k] = {kk: given.get(kk, vv) for kk, vv in base.items()}
        else:
            out[k] = {kk: (p.get(k) or {}).get(kk, vv) for kk, vv in dv.items()}
            out[k].update({kk: vv for kk, vv in (p.get(k) or {}).items() if kk not in dv})  # optional keys
    for k in ("surface", "root_flare"):  # only when given: specs without them keep byte-identical parts.json
        if p.get(k) is not None:
            out[k] = dict(p[k]) if isinstance(p[k], dict) else p[k]
    return out


# ------------------------------------------------------------------ cross-sections (unit, in (b, n))
def _theta(nsec=None):
    k = nsec or NSEC
    return 2 * math.pi * np.arange(k) / k


def unit_section(shape, ridge=0.5, nsec=None):
    """N x 2 points (b, n) in [-1, 1]^2, starting at +b, counter-clockwise (b -> n). Same parametrisation for every
    shape so sections can be blended point by point."""
    t = _theta(nsec)
    c, s = np.cos(t), np.sin(t)
    if shape in ("round", "oval"):
        return np.stack([c, s], 1)
    if shape == "knife_edge":
        # inner half elliptical; outer half: flanks b = +-(1 - n^m) meet in a ridge on +n (m -> 1: sharper)
        m = 1.15 + 1.1 * (1 - ridge)
        b = np.where(s < 0, c, np.sign(c) * (1 - np.clip(s, 0, 1) ** m))
        return np.stack([b, s], 1)
    if shape == "cushion":
        # softly squared claw (Tiffany): superellipse exponent 3, outer face 8 % narrower than the inner one
        b = np.sign(c) * np.abs(c) ** (2 / 3)
        n = np.sign(s) * np.abs(s) ** (2 / 3)
        return np.stack([b * (1 - 0.04 * (1 + n)), n], 1)
    if shape == "crowned":
        # soft oval claw (Tiffany close-up): the outer (visible) half is a plain half-ellipse -> ONE crest and one
        # highlight running up the claw (cushion's flat face between two rounded corners reads as two ridges); the
        # inner half facing the stone is a soft superellipse (exponent 2.5: fuller bearing face, flanks still curved so
        # no second highlight runs beside the crest)
        e_in = 0.8
        b = np.where(s > 0, c, np.sign(c) * np.abs(c) ** e_in)
        n = np.where(s > 0, s, -np.abs(s) ** e_in)
        return np.stack([b, n], 1)
    if shape == "crowned_ridge":
        # crowned with a knife-soft outer ridge (Tiffany close-up: a sharp specular line up each claw): the outer half
        # is an ogive b = cos t (1 - a sin t) whose crest stays ROUND (radius (1 - a)^2 of the half width; ridge 1 ->
        # plain crowned, 0 -> sharpest a = 0.8), the inner half the crowned bearing face
        a = 0.8 * (1 - float(np.clip(ridge, 0, 1)))
        e_in = 0.8
        b = np.where(s > 0, c * (1 - a * s), np.sign(c) * np.abs(c) ** e_in)
        n = np.where(s > 0, s, -np.abs(s) ** e_in)
        return np.stack([b, n], 1)
    if shape in ("tapered_square", "flat_tab"):
        e = 2 / (4.0 if shape == "tapered_square" else 5.0)
        b = np.sign(c) * np.abs(c) ** e
        n = np.sign(s) * np.abs(s) ** e
        if shape == "tapered_square":
            b = b * (1 - 0.06 * (1 + n))  # outer face 12 % narrower than the inner one (width = the inner face)
        return np.stack([b, n], 1)
    raise ProfileError("PRONG_SECTION_UNKNOWN", f"cross-section {shape!r}")


def _stretch(U, w, h, half_sep):
    """Scale a unit section to w x h and pull its two halves apart by half_sep (stadium for a split stem)."""
    b = U[:, 0] * w / 2 + np.clip(U[:, 0] / 0.35, -1, 1) * half_sep  # continuous: top/bottom become flat, no fins
    return np.stack([b, U[:, 1] * h / 2], 1)


# ------------------------------------------------------------------ centreline (2D: rho = distance from stone axis, z)
def _hermite(P0, P1, T0, T1, n=24):
    t = np.linspace(0, 1, n)[:, None]
    h00, h10, h01, h11 = 2 * t ** 3 - 3 * t ** 2 + 1, t ** 3 - 2 * t ** 2 + t, -2 * t ** 3 + 3 * t ** 2, t ** 3 - t ** 2
    return h00 * P0 + h10 * T0 + h01 * P1 + h11 * T1


def _arc(X, d1, d2, rb, n=14):
    """Fillet of radius rb at corner X between incoming unit d1 and outgoing unit d2 -> (points, start, end)."""
    cosang = float(np.clip(d1 @ d2, -1, 1))
    turn = math.acos(cosang)
    if turn < 1e-6 or rb <= 0:
        return np.array([X]), X, X
    L = rb * math.tan(turn / 2)
    A, B = X - d1 * L, X + d2 * L
    nrm = np.array([-d1[1], d1[0]])
    if nrm @ d2 < 0:
        nrm = -nrm
    C = A + nrm * rb
    a0, a1 = math.atan2(*(A - C)[::-1]), math.atan2(*(B - C)[::-1])
    da = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
    ang = a0 + da * np.linspace(0, 1, n)
    return C + rb * np.stack([np.cos(ang), np.sin(ang)], 1), A, B


def _smoother(x):
    x = np.clip(x, 0, 1)
    return x ** 3 * (x * (6 * x - 15) + 10)


SPINE_SAMPLES = 2001


def spine(r0, Vp, th0, d_end, n=64):
    """Curved claw spine from r0 (leaving at elevation th0, rad) to Vp (arriving along unit d_end): the tangent's
    elevation runs th0 -> th_end along the arc as smootherstep(u ** bias) (zero curvature at both ends: G2 to the
    stem); bias is solved by bisection so that the arc's chord points at Vp, then the arc is scaled to end there.
    -> (n x 2 points, bias). bias > 1: the curvature gathers towards the top (straighter lower claw)."""
    th1 = math.atan2(d_end[1], d_end[0])
    ch = Vp - r0
    a_ch = math.atan2(ch[1], ch[0])
    if not (min(th0, th1) + 1e-3 < a_ch < max(th0, th1) - 1e-3):
        raise ProfileError("PRONG_SPINE_ANGLE", f"the root->stem chord ({math.degrees(a_ch):.1f} deg) must lie between "
                           f"rise_deg ({math.degrees(th0):.1f}) and the stem direction ({math.degrees(th1):.1f})",
                           "lower prongs.profile.path.rise_deg (or move the gallery / head.gallery_drop)")
    u = np.linspace(0.0, 1.0, SPINE_SAMPLES)

    def tangents(b):
        th = th0 + (th1 - th0) * _smoother(u ** b)
        return np.stack([np.cos(th), np.sin(th)], 1)

    def chord_angle(b):
        t = tangents(b)
        v = (0.5 * (t[1:] + t[:-1]) * np.diff(u)[:, None]).sum(0)
        return math.atan2(v[1], v[0])

    sgn = 1.0 if th1 > th0 else -1.0  # larger bias keeps the tangent near th0 longer
    lo, hi = math.log(0.05), math.log(20.0)
    if not (sgn * (chord_angle(math.exp(hi)) - a_ch) < 0 < sgn * (chord_angle(math.exp(lo)) - a_ch)):
        raise ProfileError("PRONG_SPINE_ANGLE", "no spine from rise_deg reaches the stem start",
                           "move prongs.profile.path.rise_deg towards the root->stem chord")
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        if sgn * (chord_angle(math.exp(mid)) - a_ch) > 0:
            lo = mid
        else:
            hi = mid
    b = math.exp(0.5 * (lo + hi))
    t = tangents(b)
    cum = np.vstack([[0.0, 0.0], np.cumsum(0.5 * (t[1:] + t[:-1]) * np.diff(u)[:, None], axis=0)])
    L = float(np.linalg.norm(ch) / np.linalg.norm(cum[-1]))
    pts = r0 + L * cum
    pts += np.outer(u, Vp - pts[-1])  # absorb the bisection residue (< 1e-9 mm)
    idx = np.unique(np.round(np.linspace(0, SPINE_SAMPLES - 1, n)).astype(int))
    return pts[idx], b


def s_spine(r0, Vp, th0, d_end, n=64):
    """S-spine (v9, fluted stem): the claw leaves its (deep) root STEEPLY at elevation th0 (above the root->stem
    chord), flares outward through a gentler middle and steepens again to the stem direction: tangent elevation
    th(u) = th0 + (th1 - th0) smootherstep(u) - D sin^2(pi u), with the dip D >= 0 solved by bisection so that the
    chord points at Vp, then scaled to end there. Curvature is zero at both ends (G2 into the stem; the root end runs
    on straight down the stem as a rib). -> (n x 2 points, D in rad)."""
    th1 = math.atan2(d_end[1], d_end[0])
    ch = Vp - r0
    a_ch = math.atan2(ch[1], ch[0])
    if not (a_ch < min(th0, th1) - 1e-3):
        raise ProfileError("PRONG_SPINE_ANGLE", f"s_spine: the root->stem chord ({math.degrees(a_ch):.1f} deg) must lie "
                           f"below rise_deg ({math.degrees(th0):.1f}) and the stem direction ({math.degrees(th1):.1f})",
                           "raise prongs.profile.path.rise_deg (the root elevation) or use rise spine")
    u = np.linspace(0.0, 1.0, SPINE_SAMPLES)
    base = th0 + (th1 - th0) * _smoother(u)
    bump = np.sin(np.pi * u) ** 2

    def tangents(D):
        th = base - D * bump
        return np.stack([np.cos(th), np.sin(th)], 1)

    def chord_angle(D):
        t = tangents(D)
        v = (0.5 * (t[1:] + t[:-1]) * np.diff(u)[:, None]).sum(0)
        return math.atan2(v[1], v[0])

    lo, hi = 0.0, math.radians(170)
    if not (chord_angle(hi) < a_ch < chord_angle(lo)):
        raise ProfileError("PRONG_SPINE_ANGLE", "no s_spine from rise_deg reaches the stem start",
                           "lower prongs.profile.path.rise_deg")
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        if chord_angle(mid) > a_ch:
            lo = mid
        else:
            hi = mid
    D = 0.5 * (lo + hi)
    t = tangents(D)
    cum = np.vstack([[0.0, 0.0], np.cumsum(0.5 * (t[1:] + t[:-1]) * np.diff(u)[:, None], axis=0)])
    L = float(np.linalg.norm(ch) / np.linalg.norm(cum[-1]))
    pts = r0 + L * cum
    pts += np.outer(u, Vp - pts[-1])
    idx = np.unique(np.round(np.linspace(0, SPINE_SAMPLES - 1, n)).astype(int))
    return pts[idx], D


class Centreline:
    """Dense 2D polyline (rho, z) with arc length and named marks; widths/depths are functions of arc length."""

    def __init__(self):
        self.P = np.zeros((0, 2))
        self.marks = {}
        self.rise_deg_effective = None
        self.foot = None

    def add(self, pts, mark=None):
        pts = np.atleast_2d(np.asarray(pts, float))
        if len(self.P) and np.linalg.norm(pts[0] - self.P[-1]) < 1e-9:
            pts = pts[1:]
        if mark:
            self.marks[mark] = len(self.P) + len(pts) - 1 if len(pts) else len(self.P) - 1
        self.P = np.vstack([self.P, pts]) if len(pts) else self.P

    def mark_here(self, name):
        self.marks[name] = len(self.P) - 1

    def finish(self):
        d = np.linalg.norm(np.diff(self.P, axis=0), axis=1)
        keep = np.r_[True, d > 1e-7]
        idx = np.cumsum(keep) - 1
        self.marks = {k: int(idx[v]) for k, v in self.marks.items()}
        self.P = self.P[keep]
        self.s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(self.P, axis=0), axis=1))]
        T = np.gradient(self.P, self.s, axis=0)
        self.T = T / np.linalg.norm(T, axis=1)[:, None]
        self.S = {k: float(self.s[v]) for k, v in self.marks.items()}
        return self

    def at(self, s):
        p = np.stack([np.interp(s, self.s, self.P[:, k]) for k in range(2)], -1)
        t = np.stack([np.interp(s, self.s, self.T[:, k]) for k in range(2)], -1)
        return p, t / np.linalg.norm(t, axis=-1, keepdims=True)


def _min_radius(P):
    d1 = np.gradient(P, axis=0)
    d2 = np.gradient(d1, axis=0)
    num = np.abs(d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0])
    den = np.linalg.norm(d1, axis=1) ** 3
    k = num[1:-1] / np.maximum(den[1:-1], 1e-12)
    return float(1 / k.max()) if len(k) and k.max() > 0 else float("inf")


def _lift(t, bite):
    return (bite + 0.15) * (max(t - 0.6, 0.0) / 0.4) ** 2


def _smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


# ------------------------------------------------------------------ head context
class Head:
    """Stone + seat geometry the claws are built around (jkit frame, stone axis +Z through the origin)."""

    def __init__(self, gd, prong_d, seat_overlap, tip_d, tip_bite, tip_over_crown, pavilion_radius_at, crown_radius_at):
        self.gd = gd
        self.R = gd["diameter"] / 2
        self.gb, self.gt = gd["z_girdle_bot"], gd["z_girdle_top"]
        self.crown_ang = math.atan2(gd["crown_height"], self.R - gd["table_radius"])
        self.pd, self.ov = prong_d, seat_overlap
        self.ball_d, self.ball_bite, self.tip_over = tip_d, tip_bite, tip_over_crown
        self.pav_r, self.crown_r = pavilion_radius_at, crown_radius_at


def _ball_tip_point(H, w_seat_axis_r):
    z_tip = H.gt + H.tip_over * H.gd["crown_height"]
    r_tip = H.crown_r(H.gd, z_tip) + ((H.ball_d or H.pd) / 2 - (H.ball_bite if H.ball_bite is not None else 0.1)) / math.sin(H.crown_ang)
    return np.array([r_tip, z_tip])


def centreline(H, P, root, rise_dir, stem_r, z_v, w_claw, via=(), stem_only_to=None):
    """Build the 2D centreline (rho_eff = distance from the stone axis, z).
    root: (rho, z) start inside the gallery/band; rise_dir: unit 2D direction leaving the root; via: points the rise
    must pass through (e.g. the solitaire's gallery ring); stem_r: rho of the stem at the girdle bottom; z_v: where the
    straight stem starts; w_claw: claw width at the seat."""
    pa, tp = P["path"], P["tip"]
    sp = math.radians(pa["splay_deg"])
    d1 = np.array([math.sin(sp), math.cos(sp)])  # stem direction (up, leaning out by splay)
    Vp = np.array([stem_r - math.tan(sp) * (H.gb - z_v), z_v])
    C = Centreline()
    knots = [np.asarray(root, float)] + [np.asarray(v, float) for v in via] + [Vp]
    if pa.get("rise") in ("spine", "s_spine") and not via and np.linalg.norm(Vp - knots[0]) >= 0.05:
        # curved spine (Tiffany Setting, v8): ONE continuous arc from the root to the stem start, no straight run and
        # no knee: the claw leaves the root at rise_deg and steepens gradually to the stem direction; its curvature is
        # zero at both ends (G2 into the straight stem) and its distribution along the claw is solved so that the arc
        # ends exactly at the stem start
        need = 0.6 * max(P["taper"]["base_d"] or w_claw, w_claw) * (1.0 if P["cross_section"]["shape"] == "round"
                                                                    else P["cross_section"]["aspect"])
        seg, bias = (s_spine if pa["rise"] == "s_spine" else spine)(np.asarray(root, float), Vp,
                                                                   math.radians(pa["rise_deg"]), d1)
        if _min_radius(seg) < need:
            raise ProfileError("PRONG_SPINE_TIGHT", f"the spine bends tighter than {need:.2f} mm (the claw would fold)",
                               "raise prongs.profile.path.rise_deg towards the root->stem chord, or move the gallery")
        C.add(seg)
        C.mark_here("stem_start")
        C.rise_deg_effective = pa["rise_deg"]
        C.spine_bias = bias
    elif pa.get("rise") == "line" and not via and np.linalg.norm(Vp - knots[0]) >= 0.05:
        # straight rise (Tiffany): a straight line from the root along rise_deg, turning into the stem on one arc
        # (radius >= 0.6 x the section depth); fair claws smooth the joins to G2
        r0 = np.asarray(root, float)
        ra = math.radians(pa["rise_deg"])
        dr = np.array([math.cos(ra), math.sin(ra)])
        A2 = np.array([dr, -d1]).T
        try:
            t1, t2 = np.linalg.solve(A2, Vp - r0)
        except np.linalg.LinAlgError:
            t1 = t2 = -1
        need = 0.6 * max(P["taper"]["base_d"] or w_claw, w_claw) * (1.0 if P["cross_section"]["shape"] == "round"
                                                                    else P["cross_section"]["aspect"])
        rt = max(need, pa.get("turn_radius") or 0.0)
        if t1 <= 0 or t2 >= 0:
            raise ProfileError("PRONG_RISE_LINE", "the straight rise does not meet the stem below the girdle",
                               "change prongs.profile.path.rise_deg (or head.gallery_radius / gallery_drop)")
        X = r0 + t1 * dr
        arc, A0, B0 = _arc(X, dr, d1, rt, n=18)
        if (A0 - r0) @ dr < 0.05 or (Vp - B0) @ d1 < -1e-6:
            raise ProfileError("PRONG_RISE_LINE", f"the turn into the stem (radius {rt:.2f} mm) does not fit between the "
                               "root and the stem start", "lower prongs.profile.path.stem_drop less / move the gallery")
        C.add(r0)
        C.add(np.linspace(r0, A0, 8)[1:])
        C.add(arc)
        if np.linalg.norm(Vp - C.P[-1]) > 1e-6:
            C.add(Vp)
        C.mark_here("stem_start")
        C.rise_deg_effective = pa["rise_deg"]
    elif np.linalg.norm(Vp - knots[0]) < 0.05 and not via:
        C.add(Vp, mark="stem_start")
    else:
        tans = [np.asarray(rise_dir, float)]
        for i in range(1, len(knots) - 1):
            t = knots[i + 1] - knots[i - 1]
            tans.append(t / np.linalg.norm(t))
        tans.append(d1)
        # the requested rise angle is lowered towards the chord until the rise curve is gentle enough to sweep the
        # claw section without folding (radius of curvature >= 0.6 x section depth)
        need = 0.6 * max(P["taper"]["base_d"] or w_claw, w_claw) * (1.0 if P["cross_section"]["shape"] == "round"
                                                                    else P["cross_section"]["aspect"])
        a0 = math.atan2(tans[0][1], tans[0][0])
        chord = knots[1] - knots[0]
        a_ch = math.atan2(chord[1], chord[0])
        seg = None
        for f in np.linspace(0, 1, 11):
            a = a0 + (a_ch - a0) * f
            t0 = np.array([math.cos(a), math.sin(a)])
            tt = [t0] + tans[1:]
            pts = []
            for i in range(len(knots) - 1):
                k = max(np.linalg.norm(knots[i + 1] - knots[i]), 0.2)
                pts.append(_hermite(knots[i], knots[i + 1], tt[i] * k, tt[i + 1] * k)[(1 if i else 0):])
            pts = np.vstack(pts)
            if _min_radius(pts) >= need:
                seg = pts
                C.rise_deg_effective = math.degrees(a)
                break
        if seg is None:
            if via:
                raise ProfileError("PRONG_PATH_TOO_TIGHT", "the claw cannot rise from its root to the seat without folding",
                                   "lower prongs.profile.taper.base_d, move the gallery (head.gallery_radius/gallery_drop)")
            # no room for a sweep (e.g. a hidden halo keeps the stem vertical almost down to the gallery ring): a
            # straight foot from the root to a knee under the stem (fused as round wire) and the stem rises from the knee
            knee = np.array([Vp[0] - math.tan(sp) * (Vp[1] - knots[0][1]), knots[0][1]])
            C.foot = (knots[0], knee)
            C.add(knee)
            C.add(Vp, mark="stem_start")
            C.rise_deg_effective = 0.0
        else:
            C.add(seg)
            C.mark_here("stem_start")
    C.marks["root"] = 0
    if stem_only_to is not None:  # split stem: straight to its top, done
        C.add(Vp + d1 * ((stem_only_to - z_v) / d1[1]), mark="stem_top")
        return C.finish()
    gb_pt = Vp + d1 * ((H.gb - z_v) / d1[1])
    C.add(gb_pt, mark="seat_bottom")
    style = tp["style"]
    if style == "ball":
        gt_pt = gb_pt + d1 * ((H.gt - H.gb) / d1[1])
        C.add(gt_pt, mark="seat_top")
        E = _ball_tip_point(H, stem_r)
        d2 = (E - gt_pt) / np.linalg.norm(E - gt_pt)
        C.add(E, mark="end")
        C.marks["bend_end"] = C.marks["seat_top"]
        return C.finish()
    # claw lying on the crown: tongue centreline parallel to the crown line at offset o from it
    a = H.crown_ang
    uc = np.array([-math.cos(a), math.sin(a)])      # along the crown, inwards/up
    m = np.array([math.sin(a), math.cos(a)])        # crown normal, up/out
    o = tp["thickness"] / 2 - tp["bite"]
    # the claw presses down towards its point: the tongue dips DIP_DEG relative to the crown, so it bites `bite` at
    # its end and clears the crown slightly at the bend (a tongue exactly parallel to the crown cone makes the seat
    # boolean near-tangent and OCCT returns invalid solids)
    dip = math.radians(DIP_DEG + P.get("_dip_jitter", 0.0))
    u = math.cos(dip) * uc - math.sin(dip) * m
    E_end = np.array([H.R, H.gt]) + uc * tp["length"] + o * m
    O = E_end                                       # a point of the tongue line
    # corner X = stem line (gb_pt + t d1) meets the tongue line (O + q u)
    A = np.array([d1, -u]).T
    t_, q_ = np.linalg.solve(A, O - gb_pt)
    X = gb_pt + t_ * d1
    # bend radius >= 0.55 x the thickest section through the bend, else the inner side of the loft folds over itself
    # (a self-intersecting surface: every later boolean fails)
    h_bend = max(w_claw * (1.0 if P["cross_section"]["shape"] == "round" else P["cross_section"]["aspect"]),
                 tp["thickness"], P["taper"]["tip_d"] or w_claw)
    rb = max(P["path"]["bend_radius"], 0.55 * h_bend)
    arc, A0, B0 = _arc(X, d1, u, rb)
    z_min = H.gb + 0.5 * (H.gt - H.gb)  # the bend may start in the upper half of the girdle band, not lower
    if A0[1] < z_min:
        raise ProfileError("PRONG_TIP_TOO_LOW", f"the claw must bend over the crown from z={A0[1]:.2f}, below the girdle "
                           f"middle {z_min:.2f} (bend radius {rb:.2f} mm for a {h_bend:.2f} mm claw)",
                           "thinner claw (prongs.profile.tip.thickness / taper.tip_d) or a larger tip.bite")
    C.bend_radius_effective = rb
    if A0[1] >= H.gt:
        C.add(gb_pt + d1 * ((H.gt - H.gb) / d1[1]), mark="seat_top")
    else:
        C.add(A0)
        C.marks["seat_top"] = len(C.P) - 1
    C.add(arc, mark="bend_end")
    C.marks["bend_start"] = C.marks["bend_end"] - len(arc) + 1
    # tongue: ends where its underside reaches `length` along the crown from the girdle edge
    E = E_end  # `length` along the crown from the girdle edge
    if (E - B0) @ u <= 0.05:
        raise ProfileError("PRONG_TIP_TOO_SHORT", f"tip.length {tp['length']} mm ends before the bend over the crown",
                           "increase prongs.profile.tip.length or reduce path.bend_radius")
    C.add(E, mark="end")
    return C.finish()


# ------------------------------------------------------------------ width / depth laws along the centreline
def laws(H, P, C, seat_w, split_half=0.0):
    """-> functions w(s), h(s), blend(s) (0 = stem shape, 1 = tip shape), half_sep(s)."""
    tp, ta, cs = P["tip"], P["taper"], P["cross_section"]
    base_d = ta["base_d"] or seat_w
    tip_w = ta["tip_d"] or seat_w
    asp = 1.0 if cs["shape"] == "round" else cs["aspect"]
    S = C.S
    s_v, s_gb = S["stem_start"], S.get("seat_bottom", S.get("stem_top"))
    s_end = C.s[-1]
    s_bs, s_be = S.get("bend_start", S.get("seat_top", s_end)), S.get("bend_end", s_end)
    foot = min(0.45, 0.5 * s_v) if s_v > 0 else 0.0
    _hz = P.get("_halo_zone") is not None

    def w(s):
        s = np.asarray(s, float)
        r = np.full_like(s, seat_w)
        if s_gb > 1e-9 and not _hz:  # base_d at the root -> seat_w at the girdle (the claw thins / flares along its stem)
            k = np.clip(s / s_gb, 0, 1) ** max(ta["ease"], 0.1)
            r = np.where(s < s_gb, base_d + (seat_w - base_d) * _smooth(k), r)
        if tp["style"] == "ball":
            s_t = S.get("seat_top", s_end)
            r = np.where(s > s_t, seat_w + (tip_w - seat_w) * _smooth((s - s_t) / max(s_end - s_t, 1e-9)), r)
        else:
            r = np.where((s > S.get("seat_top", s_end)) & (s <= s_be),
                         seat_w + (tip_w - seat_w) * _smooth((s - S.get("seat_top", s_end)) / max(s_be - S.get("seat_top", s_end), 1e-9)), r)
            r = np.where(s > s_be, tip_w + (tp["point_d"] - tip_w) * np.clip((s - s_be) / max(s_end - s_be, 1e-9), 0, 1) ** 1.3, r)
        return r

    def h(s):
        s = np.asarray(s, float)
        hs = w(s) * asp
        if tp["style"] == "ball":
            return hs
        lam = _smooth((s - s_bs) / max(s_be - s_bs, 1e-9))
        th = tp["thickness"] * (1 - 0.18 * _smooth((s - s_be) / max(s_end - s_be, 1e-9)) ** 2)
        return hs * (1 - lam) + th * lam

    def blend(s):
        s = np.asarray(s, float)
        if tp["style"] == "ball":
            return np.zeros_like(s)
        return _smooth((s - s_bs) / max(s_be - s_bs, 1e-9))

    # beside a hidden halo the stem keeps head.prong_d all the way (the halo layout, its rail and the seat are built
    # on it, and the stem is hidden behind the rail): taper.base_d only shapes claws without a hidden halo
    rm = P.get("_root_max")

    def root_cap(s, v):
        if not rm or foot <= 0:
            return v
        k = _smooth(np.asarray(s, float) / foot)
        return np.minimum(v, rm + (v - rm) * k) if np.ndim(v) else min(float(v), rm + (float(v) - rm) * float(k))

    return (lambda s: root_cap(s, w(s))), (lambda s: root_cap(s, h(s))), blend, foot


NOSE = {"claw": (0.6, lambda t: np.sqrt(np.clip(1 - t ** 2, 0, 1))),        # (length / end width, scale law)
        "v_tip": (0.75, lambda t: np.clip(1 - t, 0, 1) ** 0.7),
        "flat_tab": (0.35, lambda t: np.clip(1 - t ** 4, 0, 1) ** 0.25)}


TIP_SHAPE = {"claw": None, "v_tip": "knife_edge", "flat_tab": "flat_tab", "ball": None}


def stations(C, H, extra=()):
    """Arc positions for sections: evenly spaced (~0.22 mm on the stem, ~0.15 mm from the seat top over the bend and
    the tongue). Uneven spacing makes the approximated loft ripple; sparse sections let it overshoot at a bend."""
    s_end = C.s[-1]
    s_top = C.S.get("seat_top", C.S.get("stem_top", s_end))
    s_start = C.S.get("stem_start", 0.0)
    pts = [0.0]
    if s_start > 0.05:
        pts += list(np.linspace(0, s_start, max(2, int(round(s_start / 0.3)) + 1))[1:])
    pts += list(np.linspace(s_start, s_top, max(2, int(round((s_top - s_start) / 0.22)) + 1))[1:])
    if s_end - s_top > 0.05:
        pts += list(np.linspace(s_top, s_end, max(3, int(round((s_end - s_top) / 0.15)) + 1))[1:])
    ss = np.array(sorted(set(np.round(list(pts) + list(extra), 6))))
    keep = np.r_[True, np.diff(ss) > 0.06]
    ss = ss[keep]
    if s_end - ss[-1] > 1e-6:
        ss = np.r_[ss, s_end] if s_end - ss[-1] > 0.08 else np.r_[ss[:-1], s_end]
    return ss


def _to3d(p2, phi, lateral):
    """(rho_eff, z) at lateral offset -> 3D, keeping the distance from the stone axis = rho_eff."""
    rho = math.sqrt(max(p2[0] ** 2 - lateral ** 2, 1e-12))
    er = np.array([math.cos(phi), math.sin(phi), 0.0])
    et = np.array([-math.sin(phi), math.cos(phi), 0.0])
    return rho * er + lateral * et + np.array([0, 0, p2[1]])


def _frame(p3_a, p3_b, phi):
    T = p3_b - p3_a
    T /= np.linalg.norm(T)
    et = np.array([-math.sin(phi), math.cos(phi), 0.0])
    b = et - (et @ T) * T
    b /= np.linalg.norm(b)
    n = np.cross(b, T)
    return T, b, n


def loft_claw(H, P, C, phi, seat_w, lateral=0.0, point=True, half_sep_fn=None, start_s=0.0, extra=()):
    """Loft the claw along centreline C at azimuth phi -> (Solid, centreline_3d list, end point)."""
    w, h, blend, foot = laws(H, P, C, seat_w)
    cs = P["cross_section"]
    ns = P.get("_nsec")
    U_stem = unit_section(cs["shape"], cs["ridge"], ns)
    tshape = TIP_SHAPE[P["tip"]["style"]]
    U_tip = unit_section(tshape or cs["shape"], cs["ridge"] if tshape is None else 0.75, ns)
    if P["tip"]["style"] == "claw" and cs["shape"] in ("round", "oval"):
        U_tip = unit_section("round", nsec=ns)
    if P["tip"].get("section", "auto") in ("round", "oval"):
        # tip.section round: the stem keeps its (e.g. knife-edge) section and the claw over the crown turns round /
        # elliptical across the bend -- full chords everywhere on the tongue and a domed nose (a ridged tongue reads
        # as thin chords near its ridge: ring-03 r3k tip p10 0.81 mm with a 1.2 mm thick knife-edge V tip)
        U_tip = unit_section("round", nsec=ns)
    ss = stations(C, H, extra)
    ss = ss[ss >= start_s - 1e-9]
    pts2, tan2 = C.at(ss)
    eps = 1e-3
    lat_fn = lateral if callable(lateral) else (lambda s_, _l=lateral: _l)
    P3 = [_to3d(p, phi, lat_fn(sv)) for p, sv in zip(pts2, ss)]
    wires, line = [], []
    for i, s in enumerate(ss):
        sa_, sb_ = max(s - eps, 0.0), min(s + eps, C.s[-1])
        T, b, n = _frame(_to3d(C.at(sa_)[0], phi, lat_fn(sa_)), _to3d(C.at(sb_)[0], phi, lat_fn(sb_)), phi)
        ww, hh, lam = float(w(s)), float(h(s)), float(blend(s))
        if P.get("_depth_add") is not None:
            hh += float(P["_depth_add"](s))
        U = (1 - lam) * U_stem + lam * U_tip
        if C.foot is not None and cs["shape"] != "round":
            # out of a round knee the stem emerges round and takes its section over FOOT_BLEND mm (a non-round stem
            # needed a knee sphere as large as its deepest dimension: a visible bulb at every prong base)
            k = float(_smooth((s - C.S["stem_start"]) / FOOT_BLEND))
            U = (1 - k) * unit_section("round", nsec=ns) + k * U
            hh = (1 - k) * ww + k * hh
        sep = half_sep_fn(s) if half_sep_fn else 0.0
        Q = _stretch(U, ww, hh, sep)
        pts = [V(*(P3[i] + q[0] * b + q[1] * n)) for q in Q]
        wires.append(cq.Wire.assembleEdges([cq.Edge.makeSpline(pts, periodic=True)]))
        line.append(P3[i])
    end, tip_pts = None, []
    if point and P["tip"]["style"] in NOSE:
        # rounded / pointed nose: sections keep shrinking past the claw end down to a tiny capped section
        pa, _ = C.at(C.s[-1] - eps)
        T, b, n = _frame(_to3d(pa, phi, lat_fn(C.s[-1] - eps)), P3[-1], phi)
        we, he = float(w(C.s[-1])), float(h(C.s[-1]))
        k_len, law = NOSE[P["tip"]["style"]]
        Ln = k_len * we
        U = U_tip
        # tip.section round + claw: a blunt rounded talon -- the dome closes on the tongue's axis (a half-ellipsoid
        # end, its underside rising off the crown at ~30 deg where the stone cutter meets it), instead of shrinking
        # onto the underside line with a lift: that lifted nose folded into 0.01-0.02 mm crevices (r3m/r3n)
        dome = P["tip"].get("section", "auto") == "round" and P["tip"]["style"] == "claw"

        def _nose_c(t, f):
            if dome:
                return P3[-1] + T * (t * Ln)
            return P3[-1] + T * (t * Ln) - n * (he / 2) + n * _lift(t, P["tip"]["bite"]) + n * (he * f / 2)
        for t in (0.3, 0.55, 0.75, 0.9):
            f = float(law(t))
            # underside keeps biting, then lifts steeply to an apex 0.15 mm clear of the crown: the stone cutter meets
            # the nose at ~30 deg (a nose lifting slowly leaves a feather edge; an apex inside the cutter breaks OCCT)
            c = _nose_c(t, f)
            Q = _stretch(U, we * f, he * f, 0.0)
            wires.append(cq.Wire.assembleEdges([cq.Edge.makeSpline([V(*(c + q[0] * b + q[1] * n)) for q in Q], periodic=True)]))
            tip_pts.append(c)
        # the nose ends in a tiny capped section (POINT_CAP x the claw end) rather than an apex vertex: an apex
        # tessellates into a fan of zero-area slivers whose removal left open, non-manifold STL edges
        lo_, hi_ = 0.9, 1.0
        for _ in range(40):
            mid = (lo_ + hi_) / 2
            lo_, hi_ = (mid, hi_) if float(law(mid)) > POINT_CAP else (lo_, mid)
        t = lo_
        f = float(law(t))
        c = _nose_c(t, f)
        Q = _stretch(U, we * f, he * f, 0.0)
        wires.append(cq.Wire.assembleEdges([cq.Edge.makeSpline([V(*(c + q[0] * b + q[1] * n)) for q in Q], periodic=True)]))
        end = c - n * (he * f / 2)
        tip_pts.append(end)
    # one loft through every section (OCCT ThruSections, approximated surface). The rise is either gentle (radius of
    # curvature >= 0.6 x section depth, see centreline) or replaced by a straight round foot, so the loft cannot fold.
    from OCP.BRepOffsetAPI import BRepOffsetAPI_ThruSections
    mk = BRepOffsetAPI_ThruSections(True, False, 1e-6)
    mk.CheckCompatibility(False)
    for wi in wires:
        mk.AddWire(wi.wrapped)
    mk.Build()
    if not mk.IsDone():
        raise ProfileError("PRONG_LOFT_FAILED", "the claw loft did not build",
                           "soften prongs.profile (bend_radius up, taper less abrupt)")
    s = cq.Shape.cast(mk.Shape())
    sol = s.Solids()
    if len(sol) != 1 or not sol[0].isValid():
        raise ProfileError("PRONG_LOFT_INVALID", "the claw loft is not one valid solid",
                           "soften prongs.profile (bend_radius up, tip.point_d up, cross_section.ridge down)")
    return sol[0], line + tip_pts, end


def _with_foot(solid, C, P, phi, seat_w):
    """Fuse the straight round foot (root -> knee) when the centreline has one; the knee sphere caps the stem start."""
    if C.foot is None:
        return solid
    from .parts import wire_path
    d = seat_w if P.get("_halo_zone") is not None else (P["taper"]["base_d"] or seat_w)
    a, k = (_to3d(q, phi, 0.0) for q in C.foot)
    knee_d = d  # the stem starts round (FOOT_BLEND), so the knee sphere matches the wire
    foot = wire_path([tuple(a), tuple(k)], d)
    foot = foot.fuse(cq.Solid.makeSphere(knee_d / 2, V(*k), angleDegrees1=-90, angleDegrees2=90))
    return solid.fuse(foot).clean()


def check_pavilion(H, P, C, seat_w):
    """The claw must stay clear of the pavilion along its rise (else the stone cutter thins the shaft)."""
    w, h, _, _ = laws(H, P, C, seat_w)
    s_stop = C.S.get("seat_bottom", C.S.get("stem_top"))
    sel = C.s < s_stop - 0.05
    if not sel.any():
        return
    p = C.P[sel]
    inner = p[:, 0] - h(C.s[sel]) / 2 * np.abs(C.T[sel, 1])  # radial half-extent of the section
    pav = np.array([H.pav_r(H.gd, z) for z in p[:, 1]])
    gap = inner - pav
    j = int(np.argmin(gap))
    if gap[j] < P["path"]["pavilion_clearance"]:
        raise ProfileError("PRONG_HITS_PAVILION", f"the claw passes {gap[j]:.2f} mm from the pavilion at z={p[j, 1]:.2f} "
                           f"(need >= path.pavilion_clearance {P['path']['pavilion_clearance']})",
                           "raise prongs.profile.path.rise_deg, reduce taper.base_d or move the gallery out")


# OCCT booleans between an approximated loft and the stone's cone are occasionally invalid for no geometric reason
# (near-tangent surfaces). The same claw lofted through a different number of section points (or a tongue dip a
# fraction of a degree different) is the same design to 0.01 mm, so a failed seat is retried that way.
ATTEMPTS = [(32, 0.0), (30, 0.0), (36, 0.0), (28, 0.0), (32, 0.6), (32, -0.6), (40, 0.3)]


def build_prong(H, P, phi, root, rise_dir, z_v, root_max, halo=False, via=(), seat_ok=None):
    """One prong (or a split pair) at azimuth phi -> list of (solid, info); `seat_ok(solid) -> bool` checks that the
    claw seats validly on its stone (retried through ATTEMPTS, else PRONG_SEAT_FAILED)."""
    last = None
    for ns, jit in ATTEMPTS:
        Pa = dict(P, _nsec=ns, _dip_jitter=jit)
        res = _build_prong(H, Pa, phi, root, rise_dir, z_v, root_max, halo, via)
        if seat_ok is None or all(seat_ok(r[0]) for r in res):
            for r in res:
                r[1]["attempt"] = {"nsec": ns, "dip_jitter_deg": jit}
            return res
        last = (ns, jit)
    raise ProfileError("PRONG_SEAT_FAILED", f"seating the claw at {math.degrees(phi) % 360:.0f} deg on the stone gave an "
                       f"invalid solid in {len(ATTEMPTS)} attempts (last {last})",
                       "change prongs.profile slightly (tip.length, tip.bite, tip.thickness or path.bend_radius)")


def _build_prong(H, P, phi, root, rise_dir, z_v, root_max, halo=False, via=()):
    P = dict(P)
    P["_root_max"] = root_max
    seat_w = H.pd
    if halo and abs(P["path"]["splay_deg"]) > 1e-9:
        raise ProfileError("PRONG_SPLAY_WITH_HALO", "path.splay_deg must be 0 with a hidden halo (the prongs carry the "
                           "halo rail on their vertical stems)", "set prongs.profile.path.splay_deg to 0")
    if P["path"].get("stem_drop") is not None:
        if halo:
            raise ProfileError("PRONG_STEM_DROP_WITH_HALO", "path.stem_drop needs the space under the girdle that the "
                               "hidden halo occupies", "remove prongs.profile.path.stem_drop or the hidden_halo block")
        z_v = H.gb - P["path"]["stem_drop"]
    asp = 1.0 if P["cross_section"]["shape"] == "round" else P["cross_section"]["aspect"]
    stem_r = H.R + seat_w * asp / 2 - H.ov  # inner face bites head.seat_overlap into the girdle whatever the depth
    sp = P["split"]
    if sp is None:
        C = centreline(H, P, root, rise_dir, stem_r, z_v, seat_w, via=via)
        check_pavilion(H, P, C, seat_w)
        if P.get("surface") == "fair":
            from .fairclaw import fair_claw
            try:
                s, line, end = fair_claw(H, P, C, phi, seat_w)
            except Exception as e:  # noqa: BLE001 - OCCT/scipy failure -> a builder error with a code
                raise ProfileError("PRONG_FAIR_FAILED", f"the fair claw surface did not build ({e})",
                                   "soften prongs.profile or use surface: loft")
            if not s.isValid():
                raise ProfileError("PRONG_FAIR_INVALID", "the fair claw is not a valid solid",
                                   "soften prongs.profile (bend_radius up) or use surface: loft")
        else:
            s, line, end = loft_claw(H, P, C, phi, seat_w)
        s = _with_foot(s, C, P, phi, seat_w)
        if P["tip"]["style"] == "ball":
            E = _to3d(C.P[-1], phi, 0.0)
            s = s.fuse(cq.Solid.makeSphere((H.ball_d or seat_w) / 2, V(*E), angleDegrees1=-90, angleDegrees2=90)).clean()
        return [(s, {"centreline": line, "tip": (end if end is not None else _to3d(C.P[-1], phi, 0.0)), "C": C,
                     "lateral": 0.0})]
    # ---- split: wide stem + two twins
    if P["tip"]["style"] == "ball":
        raise ProfileError("PRONG_SPLIT_BALL", "a split (double) claw needs a claw-type tip",
                           "set prongs.profile.tip.style to claw, v_tip or flat_tab")
    tw = sp["twin_d"] or seat_w
    half = (tw + sp["gap"]) / 2
    z_split = H.gb - sp["below_girdle"]
    z_w0 = z_split - sp["widen"]
    if z_w0 <= z_v + 0.05:
        raise ProfileError("PRONG_SPLIT_TOO_LOW", f"the split starts {sp['below_girdle']} mm below the girdle, under the "
                           "straight stem", "reduce prongs.profile.split.below_girdle or split.widen")
    if halo and z_w0 < P.get("_halo_top", -1e9) - 1e-9:
        raise ProfileError("PRONG_SPLIT_IN_HALO", f"the split stem widens {P['_halo_top'] - z_w0:.2f} mm below the top of "
                           "the hidden-halo rail (it would cut the halo stones)",
                           f"split.below_girdle + split.widen <= {H.gb - P['_halo_top']:.2f}")
    r_tw = H.R + tw * asp / 2 - H.ov                 # distance of each twin axis from the stone axis
    stem_r2 = math.sqrt(max(r_tw ** 2 - half ** 2, 0.0))  # radial position of the pair (twins sit at +-half)
    Cs = centreline(H, P, root, rise_dir, stem_r2, z_v, seat_w, via=via, stem_only_to=z_split)
    check_pavilion(H, P, Cs, seat_w)
    s_w0 = float(np.interp(z_w0, Cs.P[:, 1], Cs.s))
    s_top = Cs.s[-1]
    Pst = dict(P)
    Pst["tip"] = dict(P["tip"], style="ball")  # stem laws: no tongue
    Pst["taper"] = dict(P["taper"], tip_d=None)

    # fishtail: over `widen` mm the stem's two halves move apart until its flanks are the twins' outer flanks (a
    # stadium whose flat top between the twins is the bottom of the sawn slot)
    # the stem's flanks stop SPLIT_INSET inside the twins' flanks and its depth grows by SPLIT_PROUD towards its top:
    # with the stem's surfaces exactly on the twins' (same circle, same depth) the fuse left sliver bodies and an
    # open STL at the junction
    def sep(s):
        return float(_smooth((s - s_w0) / max(s_top - s_w0, 1e-9))) * (half - (tw - seat_w) / 2 - SPLIT_INSET) if s > s_w0 else 0.0

    Pst["_depth_add"] = lambda s: SPLIT_PROUD * float(_smooth((s - s_w0) / max(s_top - s_w0, 1e-9))) if s > s_w0 else 0.0
    extra = list(np.linspace(s_w0, s_top, 6))
    stem, sline, _ = loft_claw(H, Pst, Cs, phi, seat_w, point=False, half_sep_fn=sep, extra=extra)
    stem = _with_foot(stem, Cs, P, phi, seat_w)
    out = []
    for sgn in (1, -1):
        lat = sgn * half
        Ct = centreline(H, P, (r_tw, z_split - 0.25), np.array([0.0, 1.0]), r_tw, z_split - 0.25, tw)
        tw_s, tline, end = loft_claw(H, dict(P, taper=dict(P["taper"], base_d=tw)), Ct, phi, tw, lateral=lat)
        out.append((tw_s, {"centreline": sline + tline, "tip": end, "C": Ct, "lateral": lat}))
    return [(stem, {"stem": True})] + out


def rail_solid(H, P, n, rot0, rho_at_z):
    """Upper gallery wire through every prong: ring (level) or tulip (sags between prongs)."""
    rl = P["rail"]
    z0 = H.gb - rl["drop"]
    rho = rho_at_z(z0)
    sag = rl["sag"] if rl["style"] == "tulip" else 0.0
    z_low = z0 - sag
    for z in (z0, z_low):
        gap = rho - rl["wire_d"] / 2 - H.pav_r(H.gd, z + rl["wire_d"] / 2)
        if gap < P["path"]["pavilion_clearance"]:
            raise ProfileError("PRONG_RAIL_HITS_PAVILION", f"the upper gallery rail passes {gap:.2f} mm from the pavilion",
                               "raise prongs.profile.rail.drop less (higher rail sits further out) or reduce rail.sag")
    if sag <= 1e-9:
        return cq.Solid.makeTorus(rho, rl["wire_d"] / 2, V(0, 0, z0), V(0, 0, 1)), {"z": z0, "rho": rho}
    # one sweep per span between neighbouring claws (a closed periodic sweep with a Frenet frame is invalid in OCCT,
    # a fixed-binormal one degenerates). Each span's ends stop END_IN_CLAW rad short of the claw centre: the end discs
    # stay buried inside the claw and neighbouring spans never touch each other (no coincident end faces to fuse)
    spans = []
    ext = min(END_IN_CLAW, 0.25 * math.pi / n)
    for i in range(n):
        a0 = rot0 + 2 * math.pi * i / n
        ph = np.linspace(a0 + ext, a0 + 2 * math.pi / n - ext, 32)
        z = z0 - sag * np.sin(n * (ph - rot0) / 2) ** 2
        pts = [V(rho * math.cos(a), rho * math.sin(a), zz) for a, zz in zip(ph, z)]
        path = cq.Wire.assembleEdges([cq.Edge.makeSpline(pts)])
        circ = cq.Wire.makeCircle(rl["wire_d"] / 2, pts[0], path.tangentAt(0))
        sw = cq.Solid.sweep(circ, [], path, makeSolid=True, isFrenet=True)
        sol = sw.Solids() if hasattr(sw, "Solids") else [sw]
        if len(sol) != 1 or not sol[0].isValid():
            raise ProfileError("PRONG_RAIL_INVALID", "a tulip rail span is not one valid solid", "reduce rail.sag")
        spans.append(sol[0])
    return cq.Compound.makeCompound(spans), {"z": z0, "rho": rho, "sag": sag}
