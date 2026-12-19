"""Design types. Each builder: spec(dict) -> {"metal": Solid, "stones": [Solid], "meta": dict, "parts": [Part]}.

Part (named sub-part, for the annotation loop / web preview):
  {"id": "prong[2]", "kind": "metal"|"stone", "solid": Solid,
   "spec_paths": ["head.prong_d", ...],      # spec keys that control this part (dotted paths)
   "params": {"head.prong_d": 1.0, ...},      # effective current values (spec value or builder default)
   "shared_with": ["prong[0]", ...],          # parts that move together when these params change
   "anchors": {"tip": [x,y,z], ...}}          # named points (jkit frame) -> sub-region lookup
Part ids are stable: same spec type -> same ids. `metal` stays the single fused solid for STEP/STL.
Register new types in BUILDERS. Keep builders pure and deterministic."""
import math
from . import data, parts
from .parts import V


def ring_solitaire(spec):
    metal_key = spec["metal"]
    size = spec["size"]
    from . import sizes
    circ_in = sizes.inner_circumference(size)  # canonical: inner circumference mm (ISO 8653)
    r_in = circ_in / (2 * math.pi)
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
    # tip shaping (defaults reproduce v1 exactly):
    tip_d = h.get("tip_d", pd)              # bead diameter at the prong tip
    tip_bite = h.get("tip_bite")            # None -> v1 rule (tip 0.12 mm horizontally inside crown + pd/2);
                                            # else bead penetrates the crown by tip_bite along the crown normal
    pav_off = h.get("pavilion_offset")      # None -> v1 path; else prong centre stays this far (horizontally)
                                            # outside the pavilion at gallery height and drops vertically below seat

    z_top = r_in + bt
    # place girdle so the culet clears the band top
    _, d0 = parts.gem_round_brilliant(D, 0)
    z_g = z_top + clearance + (d0["girdle"] / 2 + d0["pavilion_depth"])
    gem, gd = parts.gem_round_brilliant(D, z_g)
    R = D / 2

    # prong key heights
    z_gal = gd["z_girdle_bot"] - 0.55 * gd["pavilion_depth"]
    r_gal = parts.pavilion_radius_at(gd, z_gal) + (gw / 2 + 0.25 if pav_off is None else pav_off)
    r_seat = R + pd / 2 - overlap
    z_tip = gd["z_girdle_top"] + tip_over * gd["crown_height"]
    if tip_bite is None:
        r_tip = parts.crown_radius_at(gd, z_tip) + pd / 2 - 0.12
    else:
        crown_ang = math.atan2(gd["crown_height"], R - gd["table_radius"])
        r_tip = parts.crown_radius_at(gd, z_tip) + (tip_d / 2 - tip_bite) / math.sin(crown_ang)
    # prong root inside the band (spread along band, close to centreline in Y)
    r_mid = r_in + bt * 0.5

    named = []
    band_s = parts.band(r_in, bw, bt, bf)
    named.append({"id": "band", "kind": "metal", "solid": band_s,
                  "spec_paths": ["band.width", "band.thickness", "band.edge_fillet", "size.inner_circumference_mm",
                                 "size.declared"],
                  "params": {"band.width": bw, "band.thickness": bt, "band.edge_fillet": bf,
                             "size.inner_circumference_mm": round(circ_in, 3),
                             "size.declared": size.get("declared") or {k: size[k] for k in ("system", "value") if k in size}},
                  "derived": {"inner_diameter": round(2 * r_in, 3), "outer_diameter": round(2 * (r_in + bt), 3)},
                  "shared_with": [], "anchors": {"top": [0, 0, z_top], "bottom": [0, 0, -z_top]}})
    prong_paths = ["head.prong_d", "head.seat_overlap", "head.tip_over_crown", "head.prong_rotation_deg", "head.prongs",
                   "head.tip_d", "head.tip_bite", "head.pavilion_offset"]
    prong_params = {"head.prong_d": pd, "head.seat_overlap": overlap, "head.tip_over_crown": tip_over,
                    "head.prong_rotation_deg": math.degrees(rot0), "head.prongs": n,
                    "head.tip_d": tip_d, "head.tip_bite": tip_bite, "head.pavilion_offset": pav_off}
    metal = band_s
    prof = (spec.get("prongs") or {}).get("profile")
    if prof is not None:
        return _solitaire_profiled(spec, h, metal, named, gem, gd, D, z_g, n, pd, overlap, tip_over, tip_d, tip_bite,
                                   rot0, r_in, bt, bw, z_gal, r_gal, gallery, gw, clearance, meta_base={
                                       "inner_diameter": 2 * r_in, "inner_circumference": 2 * math.pi * r_in,
                                       "band_width": bw, "band_thickness": bt, "stone_diameter": D,
                                       "stone_carat": st.get("carat"), "prongs": n, "prong_d": pd, "tip_d": tip_d,
                                       "setting_height_above_finger": gd["z_table"] - r_in,
                                       "z_girdle": z_g, "seat_overlap": overlap, "metal": metal_key})
    for i in range(n):
        a = rot0 + 2 * math.pi * i / n
        ca, sa = math.cos(a), math.sin(a)
        xb = math.copysign(min(abs(ca) * 2.2, r_mid * 0.35), ca) if abs(ca) > 1e-6 else 0.0
        yb = math.copysign(min(abs(sa) * 0.6, bw / 2 - pd / 2), sa) if abs(sa) > 1e-6 else 0.0
        zb = math.sqrt(max(r_mid ** 2 - xb ** 2, 0))
        r_pg = r_gal  # prong crosses the gallery rail on its centreline
        pts = [(xb, yb, zb), (r_pg * ca, r_pg * sa, z_gal)]
        names = ["root", "gallery"]
        if pav_off is not None:  # vertical drop under the seat so only the bearing notch cuts the prong
            pts.append((r_seat * ca, r_seat * sa, gd["z_girdle_bot"] - (pd + overlap)))
            names.append("seat_low")
        pts += [(r_seat * ca, r_seat * sa, gd["z_girdle_bot"]),
                (r_seat * ca, r_seat * sa, gd["z_girdle_top"]),
                (r_tip * ca, r_tip * sa, z_tip)]
        names += ["seat_bottom", "seat_top", "tip"]
        ps = parts.wire_path(pts, pd, tip_d=tip_d)
        metal = metal.fuse(ps)
        named.append({"id": f"prong[{i}]", "kind": "metal", "solid": ps, "spec_paths": list(prong_paths),
                      "params": dict(prong_params),
                      "derived": {"angle_deg": round(math.degrees(a) % 360, 2),
                                  "residual_after_seat": round(pd - overlap, 3)},
                      "shared_with": [f"prong[{j}]" for j in range(n) if j != i],
                      "anchors": {k: [round(c, 4) for c in p] for k, p in
                                  zip(names, pts)}})
    if gallery:
        gs = parts.torus(r_gal, gw / 2, z_gal)
        metal = metal.fuse(gs)
        named.append({"id": "gallery", "kind": "metal", "solid": gs,
                      "spec_paths": ["head.gallery_wire_d", "head.gallery"],
                      "params": {"head.gallery_wire_d": gw, "head.gallery": True},
                      "derived": {"ring_radius": round(r_gal, 3), "z": round(z_gal, 3)},
                      "shared_with": [], "anchors": {"center": [0, 0, round(z_gal, 4)]}})
    metal = metal.clean()
    # stone seat: subtract the stone (slightly enlarged) -> bearings in prongs
    cutter, _ = parts.gem_round_brilliant(D, z_g, scale=1.01)
    metal = metal.cut(cutter).clean()
    for p in named:
        if p["id"] != "band":
            p["solid"] = p["solid"].cut(cutter).clean()
    named.append({"id": "stone[0]", "kind": "stone", "solid": gem,
                  "spec_paths": ["stone.carat", "stone.diameter", "stone.cut", "head.culet_clearance"],
                  "params": {"stone.carat": st.get("carat"), "stone.diameter": st.get("diameter"),
                             "stone.cut": st.get("cut", "round_brilliant"), "head.culet_clearance": clearance},
                  "derived": {"diameter_mm": round(D, 3), "total_depth": round(gd["total_depth"], 3),
                              "z_girdle": round(z_g, 3)},
                  "shared_with": [],
                  "anchors": {"table": [0, 0, round(gd["z_table"], 4)], "girdle": [0, 0, round(z_g, 4)],
                              "culet": [0, 0, round(gd["z_culet"], 4)]}})

    meta = {
        "inner_diameter": 2 * r_in, "inner_circumference": 2 * math.pi * r_in,
        "band_width": bw, "band_thickness": bt, "stone_diameter": D,
        "stone_carat": st.get("carat"), "prongs": n, "prong_d": pd, "tip_d": tip_d,
        "setting_height_above_finger": gd["z_table"] - r_in,
        "z_girdle": z_g, "seat_overlap": overlap, "metal": metal_key,
    }
    return {"metal": metal, "stones": [gem], "meta": meta, "parts": named,
            "stone_frames": [{"d": D, "center": [0.0, 0.0, z_g], "axis": [0.0, 0.0, 1.0]}]}


def _solitaire_profiled(spec, h, band_s, named, gem, gd, D, z_g, n, pd, overlap, tip_over, tip_d, tip_bite, rot0, r_in,
                        bt, bw, z_gal, r_gal, gallery, gw, clearance, meta_base):
    """ring.solitaire with prongs.profile: shaped claws rising from the band through the gallery ring (jkit/prongs.py)."""
    import cadquery as cq
    from .engagement import prong_profile_parts, _seat, _clean
    hd = {"prong_d": pd, "seat_overlap": overlap, "tip_d": tip_d, "tip_bite": tip_bite, "tip_over_crown": tip_over}
    prong_paths = ["head.prong_d", "head.seat_overlap", "head.tip_over_crown", "head.prong_rotation_deg", "head.prongs",
                   "head.tip_d", "head.tip_bite"]
    angs = [rot0 + 2 * math.pi * i / n for i in range(n)]
    # root inside the band under the head (in the claw's radial plane, close to the finger-axis centreline)
    rho_root = min(0.55, (bw / 2 - 0.3) / max(abs(math.sin(rot0)), 0.5))
    root = (rho_root, r_in + bt * 0.5)
    z_v = gd["z_girdle_bot"] - (pd + overlap)
    named_prongs, rail_part, solids = prong_profile_parts(
        spec, gd, hd, angs, root, z_v, 0.8 * bt, False, None, prong_paths, rot0,
        via_fn=(lambda a: [(r_gal, z_gal)]) if gallery else None, rise_default=60.0)
    named += named_prongs
    body = band_s
    if gallery:
        gs = parts.torus(r_gal, gw / 2, z_gal)
        body = body.fuse(gs)
        named.append({"id": "gallery", "kind": "metal", "solid": gs,
                      "spec_paths": ["head.gallery_wire_d", "head.gallery"],
                      "params": {"head.gallery_wire_d": gw, "head.gallery": True},
                      "derived": {"ring_radius": round(r_gal, 3), "z": round(z_gal, 3)},
                      "shared_with": [], "anchors": {"center": [0, 0, round(z_gal, 4)]}})
    if rail_part is not None:
        named.append(rail_part)
        solids.append(rail_part["solid"])
    cutter, _ = parts.gem_round_brilliant(D, z_g, scale=1.01)
    body = _clean(body.clean().cut(cutter), True)
    metal = _clean(body.fuse(*[_seat(x, [cutter]) for x in solids]), True)
    for p in named:
        if p["id"] != "band":
            p["solid"] = p["solid"].cut(cutter).clean()
    named.append({"id": "stone[0]", "kind": "stone", "solid": gem,
                  "spec_paths": ["stone.carat", "stone.diameter", "stone.cut", "head.culet_clearance"],
                  "params": {"stone.carat": spec["stone"].get("carat"), "stone.diameter": spec["stone"].get("diameter"),
                             "stone.cut": spec["stone"].get("cut", "round_brilliant"), "head.culet_clearance": clearance},
                  "derived": {"diameter_mm": round(D, 3), "total_depth": round(gd["total_depth"], 3),
                              "z_girdle": round(z_g, 3)},
                  "shared_with": [],
                  "anchors": {"table": [0, 0, round(gd["z_table"], 4)], "girdle": [0, 0, round(z_g, 4)],
                              "culet": [0, 0, round(gd["z_culet"], 4)]}})
    sol = metal.Solids()
    if len(sol) != 1 or not metal.isValid():
        from .engagement import BuildError
        raise BuildError("METAL_NOT_ONE_SOLID", f"metal has {len(sol)} solids / valid={metal.isValid()}",
                         "a claw does not reach the band or gallery; check prongs.profile.path")
    meta = dict(meta_base, prong_profile=True, prong_parts=len([p for p in named if p["id"].startswith("prong")]))
    return {"metal": sol[0], "stones": [gem], "meta": meta, "parts": named,
            "stone_frames": [{"d": D, "center": [0.0, 0.0, z_g], "axis": [0.0, 0.0, 1.0]}]}


from .engagement import ring_engagement  # noqa: E402

BUILDERS = {
    "ring.solitaire": ring_solitaire,
    "ring.engagement": ring_engagement,
}
