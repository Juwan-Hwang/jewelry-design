"""Parametric primitives. Convention: finger axis = +Y, top of ring = +Z, origin = ring centre."""
import math
import cadquery as cq
from . import data


def V(x, y, z):
    return cq.Vector(float(x), float(y), float(z))


def gem_round_brilliant(diameter: float, center_z: float = 0.0, scale: float = 1.0):
    """Gem as a solid of revolution (girdle centred at center_z). Returns (solid, dims)."""
    p = data.ROUND_BRILLIANT
    D = diameter * scale
    R = D / 2
    g = p["girdle"] * D
    crown = p["crown_height"] * D
    pav = p["pavilion_depth"] * D
    rt = p["table"] * D / 2
    pts = [(0, -g / 2 - pav), (R, -g / 2), (R, g / 2), (rt, g / 2 + crown), (0, g / 2 + crown)]
    prof = cq.Workplane("XZ").polyline(pts).close()
    solid = prof.revolve(360, (0, 0, 0), (0, 1, 0)).val()  # XZ local Y == global Z
    solid = solid.translate(V(0, 0, center_z))
    dims = {"diameter": D, "girdle": g, "crown_height": crown, "pavilion_depth": pav,
            "table_radius": rt, "total_depth": g + crown + pav,
            "z_culet": center_z - g / 2 - pav, "z_girdle_top": center_z + g / 2,
            "z_girdle_bot": center_z - g / 2, "z_table": center_z + g / 2 + crown}
    return solid, dims


def crown_radius_at(dims, z):
    """Radius of gem surface at height z (crown side)."""
    zt0, zt1 = dims["z_girdle_top"], dims["z_table"]
    R, rt = dims["diameter"] / 2, dims["table_radius"]
    if z <= zt0:
        return R
    t = min(1.0, (z - zt0) / (zt1 - zt0))
    return R + (rt - R) * t


def pavilion_radius_at(dims, z):
    zb, zc = dims["z_girdle_bot"], dims["z_culet"]
    R = dims["diameter"] / 2
    if z >= zb:
        return R
    t = max(0.0, (z - zc) / (zb - zc))
    return R * t


def band(r_in: float, width: float, thickness: float, fillet: float):
    """Plain band, rounded-rectangle profile revolved about Y."""
    f = min(fillet, thickness / 2 - 1e-3, width / 2 - 1e-3)
    prof = (cq.Workplane("XY").center(r_in + thickness / 2, 0)
            .sketch().rect(thickness, width).vertices().fillet(f).finalize())
    return prof.revolve(360, (-(r_in + thickness / 2), 0, 0), (-(r_in + thickness / 2), 1, 0)).val()


def wire_path(points, d, tip_d=None):
    """Round wire through a polyline: cylinders + spherical joints (castable, no sharp joints).
    tip_d: optional bead diameter at the last point; the last segment becomes a cone d -> tip_d."""
    r = d / 2
    rt = (tip_d or d) / 2
    shapes = []
    segs = list(zip(points, points[1:]))
    for k, (a, b) in enumerate(segs):
        va, vb = V(*a), V(*b)
        L = (vb - va).Length
        if L < 1e-6:
            continue
        if k == len(segs) - 1 and abs(rt - r) > 1e-9:
            shapes.append(cq.Solid.makeCone(r, rt, L, va, (vb - va).normalized()))
        else:
            shapes.append(cq.Solid.makeCylinder(r, L, va, (vb - va).normalized()))
    for k, p in enumerate(points):
        rr = rt if k == len(points) - 1 else r
        shapes.append(cq.Solid.makeSphere(rr, V(*p), angleDegrees1=-90, angleDegrees2=90))
    out = shapes[0]
    for s in shapes[1:]:
        out = out.fuse(s)
    return out.clean()


def torus(major, minor, z):
    return cq.Solid.makeTorus(major, minor, V(0, 0, z), V(0, 0, 1))
