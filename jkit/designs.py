"""Design types. Each builder: spec(dict) -> {"metal": Solid, "stones": [Solid], "meta": dict}.
Register new types in BUILDERS. Keep builders pure and deterministic."""
import math
from . import data, parts
from .parts import V


def ring_solitaire(spec):
    metal_key = spec["metal"]
    size = spec["size"]
    r_in = data.ring_inner_diameter(size["system"], size["value"]) / 2
    b = spec.get("band", {})
    bw, bt, bf = b.get("width", 2.0), b.get("thickness", 1.7), b.get("edge_fillet", 0.5)
    st = spec["stone"]
    D = st.get("diameter") or data.round_diameter_for_carat(st["carat"])
    h = spec.get("head", {})
    n = int(h.get("prongs", 4))
    pd = h.get("prong_d", 1.0)
    overlap = h.get("seat_overlap", 0.3)
    clearance = h.get("culet_clearance", 0.3)
    tip_over = h.get("tip_over_crown", 0.45)  # fraction of crown height covered by prong tip
    gallery = h.get("gallery", True)
    gw = h.get("gallery_wire_d", 0.9)
    rot0 = math.radians(h.get("prong_rotation_deg", 45.0))

    z_top = r_in + bt
    # place girdle so the culet clears the band top
    _, d0 = parts.gem_round_brilliant(D, 0)
    z_g = z_top + clearance + (d0["girdle"] / 2 + d0["pavilion_depth"])
    gem, gd = parts.gem_round_brilliant(D, z_g)
    R = D / 2

    # prong key heights
    z_gal = gd["z_girdle_bot"] - 0.55 * gd["pavilion_depth"]
    r_gal = parts.pavilion_radius_at(gd, z_gal) + gw / 2 + 0.25
    r_seat = R + pd / 2 - overlap
    z_tip = gd["z_girdle_top"] + tip_over * gd["crown_height"]
    r_tip = parts.crown_radius_at(gd, z_tip) + pd / 2 - 0.12
    # prong root inside the band (spread along band, close to centreline in Y)
    r_mid = r_in + bt * 0.5

    metal = parts.band(r_in, bw, bt, bf)
    for i in range(n):
        a = rot0 + 2 * math.pi * i / n
        ca, sa = math.cos(a), math.sin(a)
        xb = math.copysign(min(abs(ca) * 2.2, r_mid * 0.35), ca) if abs(ca) > 1e-6 else 0.0
        yb = math.copysign(min(abs(sa) * 0.6, bw / 2 - pd / 2), sa) if abs(sa) > 1e-6 else 0.0
        zb = math.sqrt(max(r_mid ** 2 - xb ** 2, 0))
        pts = [
            (xb, yb, zb),
            (r_gal * ca, r_gal * sa, z_gal),
            (r_seat * ca, r_seat * sa, gd["z_girdle_bot"]),
            (r_seat * ca, r_seat * sa, gd["z_girdle_top"]),
            (r_tip * ca, r_tip * sa, z_tip),
        ]
        metal = metal.fuse(parts.wire_path(pts, pd))
    if gallery:
        metal = metal.fuse(parts.torus(r_gal, gw / 2, z_gal))
    metal = metal.clean()
    # stone seat: subtract the stone (slightly enlarged) -> bearings in prongs
    cutter, _ = parts.gem_round_brilliant(D, z_g, scale=1.01)
    metal = metal.cut(cutter).clean()

    meta = {
        "inner_diameter": 2 * r_in, "inner_circumference": 2 * math.pi * r_in,
        "band_width": bw, "band_thickness": bt, "stone_diameter": D,
        "stone_carat": st.get("carat"), "prongs": n, "prong_d": pd,
        "setting_height_above_finger": gd["z_table"] - r_in,
        "z_girdle": z_g, "seat_overlap": overlap, "metal": metal_key,
        "params_checked": {
            "wall": {"value": bt, "kind": "min_wall"},
            "prong": {"value": pd, "kind": "min_prong"},
            "gallery_wire": {"value": gw if gallery else None, "kind": "min_prong"},
            "prong_after_seat": {"value": pd - overlap, "kind": "min_prong_residual"},
        },
    }
    return {"metal": metal, "stones": [gem], "meta": meta}


BUILDERS = {
    "ring.solitaire": ring_solitaire,
}
