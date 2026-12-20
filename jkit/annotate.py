"""Human annotation loop: resolve viewer annotations to named parts + spec paths + local geometry.

Annotation file (JSON), see docs/annotations.md:
{
  "design_id": "ring-01-solitaire",
  "spec_sha1": "<report.json spec_sha1 the human looked at>",
  "frame": "gltf",                       # "gltf" (viewer world, Y-up; default) | "jkit" (Z-up, finger axis +Y)
  "items": [
    {"part_id": "prong[0]",              # optional: what the viewer's raycast hit (node name)
     "point_xyz": [x, y, z],             # mm, in `frame`
     "normal": [nx, ny, nz],             # optional surface normal at the hit, in `frame`
     "radius_mm": 0.8,                   # optional circled region radius (0 = single point)
     "note": "make thicker"}
  ]
}

resolve(design.json, annotations.json) -> one JSON object; per item: nearest named part, the spec paths that
control it with current values and limits, sub-region (nearest anchor / prong segment), and local geometry
facts (wall thickness at/around the point, distance to stone, height above finger surface).
Requires a prior `python -m jkit build` (reads out/preview.glb, out/parts.json, out/<id>.stl, out/report.json).
"""
import hashlib, json, os
import numpy as np
import trimesh
from . import data, web

# primary knob per part kind when a note asks for "thicker/thinner/bigger/smaller"
PRIMARY = {"band": "band.thickness", "prong": "head.prong_d", "gallery": "head.gallery_wire_d", "stone": "stone.carat",
           "shank": "shank.thickness_back", "cathedral": "shank.width_top", "halo_rail": "hidden_halo.rail_thickness",
           "halo": "hidden_halo.stone_d", "pave_stone": "pave.d_start"}  # bead: its own block's bead_d (spec_paths[0])
SECONDARY = {"shank": ["shank.width_back", "shank.thickness_shoulder", "shank.width_shoulder", "shank.comfort_fit"],
             "cathedral": ["shank.cathedral.sweep", "shank.cathedral.crest_overlap", "shank.bridge_thickness"],
             "halo_rail": ["hidden_halo.drop", "hidden_halo.rail_top_margin"], "halo": ["hidden_halo.count", "hidden_halo.gap"],
             "pave_stone": ["pave.d_end", "pave.gap", "pave.girdle_depth"],
             "band": ["band.width"], "prong": ["head.tip_over_crown", "head.seat_overlap"],
             "gallery": [], "stone": ["head.culet_clearance"]}


def _family(pid):
    return pid.split("[")[0]


def _rule(rid):
    from .gate import find_rules_dir, load_rules
    r, _, _ = load_rules(find_rules_dir(os.getcwd()))
    return next(x for x in r["rules"] + (r.get("pending") or {}).get("rules", []) if x["id"] == rid)


def _limits(path, metal_key, params):
    """Spec-side hints derived from the locked gate rules (rules/gate.json). The gate itself measures geometry;
    these are only starting points for the knob."""
    if path == "band.thickness":
        return {"min": _rule("wall.band")["limit"], "why": "gate wall.band (measured band wall)"}
    if path == "head.prong_d":
        return {"min": _rule("wall.prong_seat_section_centre")["limit"], "why": "gate wall.prong_shaft_centre / wall.prong_seat_section_centre (1.0 mm) and wall.prong_tip / wall.prong_tip_centre (0.8 mm) (measured; seat & tip cuts reduce it)"}
    if path == "head.gallery_wire_d":
        return {"min": _rule("wall.gallery")["limit"], "why": "gate wall.gallery"}
    if path == "head.seat_overlap":
        pd = params.get("head.prong_d")
        if pd is not None:
            f = _rule("seat.depth_fraction")["limit"]
            return {"max": round(pd * f, 3), "why": f"gate seat.depth_fraction: seat <= {f:.0%} of prong"}
    if path in ("shank.thickness_back", "shank.thickness_shoulder"):
        return {"min": _rule("shank.min_thickness")["limit"], "why": "gate shank.min_thickness (measured sections)"}
    if path in ("shank.width_back", "shank.width_shoulder", "shank.width_top"):
        return {"min": _rule("shank.min_width")["limit"], "why": "gate shank.min_width (measured sections)"}
    if path == "shank.bridge_thickness":
        return {"min": _rule("shank.bridge_height")["limit"], "why": "gate shank.bridge_height"}
    if path == "hidden_halo.rail_thickness":
        return {"min": _rule("wall.halo_rail")["limit"], "why": "gate wall.halo_rail + melee.seat_floor (rail - seat depth)"}
    if path in ("hidden_halo.bead_d", "pave.bead_d"):
        return {"min": _rule("bead.min_diameter")["limit"], "why": "gate bead.min_diameter (sphere fit)"}
    if path in ("hidden_halo.gap", "pave.gap"):
        return {"min": _rule("stones.min_spacing")["limit"], "why": "gate stones.min_spacing (B-rep distance)"}
    if path == "band.width":
        return {"min": 1.5, "why": "comfort/strength rule of thumb for a solitaire shank (not gated)"}
    return None


def _get(spec, path):
    cur = spec
    for k in path.split("."):
        if not isinstance(cur, dict) or k not in cur:
            return None, False
        cur = cur[k]
    return cur, True


def _seg_region(anchors, p):
    """Nearest polyline segment of anchors (dict insertion order) -> (name, t in [0,1], dist)."""
    names, pts = list(anchors), np.array(list(anchors.values()), float)
    best = None
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        ab = b - a
        t = float(np.clip(np.dot(p - a, ab) / max(np.dot(ab, ab), 1e-12), 0, 1))
        d = float(np.linalg.norm(a + t * ab - p))
        if best is None or d < best[2]:
            best = (f"{names[i]}->{names[i + 1]}", round(t, 3), round(d, 3))
    return best


def _thickness_at(mesh, pts, normals):
    o = pts - normals * 1e-3
    locs, idx, _ = mesh.ray.intersects_location(o, -normals, multiple_hits=False)
    d = np.full(len(pts), np.nan)
    if len(idx):
        d[idx] = np.linalg.norm(locs - o[idx], axis=1)
    return d


def resolve(spec_path, ann_path):
    spec = json.load(open(spec_path))
    ann = json.load(open(ann_path))
    base = os.path.dirname(os.path.abspath(spec_path))
    out = os.path.join(base, "out")
    report = json.load(open(os.path.join(out, "report.json")))
    pj = json.load(open(os.path.join(out, "parts.json")))
    cur_sha = hashlib.sha1(open(spec_path, "rb").read()).hexdigest()
    warnings = []
    if report["spec_sha1"] != cur_sha:
        warnings.append({"code": "BUILD_STALE", "msg": "design.json changed since last build; run build first"})
    if ann.get("spec_sha1") and ann["spec_sha1"] != report["spec_sha1"]:
        warnings.append({"code": "ANNOTATION_ON_OLD_BUILD",
                         "msg": "annotations were made on a different build; points may not match geometry",
                         "annotation_sha1": ann["spec_sha1"], "build_sha1": report["spec_sha1"]})
    if ann.get("design_id") and ann["design_id"] != spec["id"]:
        warnings.append({"code": "DESIGN_ID_MISMATCH", "annotation": ann["design_id"], "spec": spec["id"]})

    meshes = web.load_parts(out)
    rows = {r["id"]: r for r in pj["parts"]}
    metal = trimesh.load(os.path.join(base, report["files"]["metal_stl"]), force="mesh")
    stones = [i for i, r in rows.items() if r["kind"] == "stone"]
    stone_mesh = trimesh.util.concatenate([meshes[i] for i in stones]) if stones else None
    r_in = report["meta"].get("inner_diameter", 0) / 2
    frame = ann.get("frame", "gltf")
    R = web.GLTF_TO_JKIT[:3, :3] if frame == "gltf" else np.eye(3)

    results = []
    for k, it in enumerate(ann.get("items", [])):
        p = R @ np.asarray(it["point_xyz"], float)
        rad = float(it.get("radius_mm") or 0)
        dists = {}
        for pid, m in meshes.items():
            _, d, _ = trimesh.proximity.closest_point(m, [p])
            dists[pid] = float(d[0])
        order = sorted(dists, key=dists.get)
        near = order[0]
        row = rows[near]
        fam = _family(near)
        res = {"index": k, "note": it.get("note", ""), "point_jkit": [round(float(x), 3) for x in p],
               "nearest_part": {"id": near, "distance_mm": round(dists[near], 3)},
               "part_id_given": it.get("part_id"),
               "part_id_agrees": (it.get("part_id") in (None, near)),
               "parts_in_radius": [{"id": i, "distance_mm": round(dists[i], 3)} for i in order
                                   if dists[i] <= max(rad, 0.05) + 1e-6]}
        if it.get("part_id") and it["part_id"] != near and it["part_id"] in dists:
            res["given_part_distance_mm"] = round(dists[it["part_id"]], 3)
        # sub-region
        anc = row.get("anchors", {})
        if anc:
            ad = {n: float(np.linalg.norm(np.asarray(v) - p)) for n, v in anc.items()}
            na = min(ad, key=ad.get)
            res["region"] = {"nearest_anchor": na, "anchor_distance_mm": round(ad[na], 3)}
            if fam == "prong" and len(anc) > 1:
                s, t, d = _seg_region(anc, p)
                res["region"].update({"segment": s, "t": t, "dist_to_axis_mm": d})
        # spec paths
        sp = []
        for path in row["spec_paths"]:
            v, explicit = _get(spec, path)
            e = {"path": path, "current": row["params"].get(path, v), "set_in_spec": explicit}
            lim = _limits(path, spec["metal"], row["params"])
            if lim:
                e["limits"] = lim
            sp.append(e)
        res["spec"] = {"paths": sp, "primary_path": PRIMARY.get(fam) or (row["spec_paths"] or [None])[0], "secondary_paths": SECONDARY.get(fam, []),
                       "shared_with": row.get("shared_with", []), "derived": row.get("derived", {})}
        if row.get("shared_with"):
            res["spec"]["scope_note"] = (f"{fam} params are shared: editing them changes {near} and "
                                         f"{', '.join(row['shared_with'])} together")
        # geometry facts
        g = {}
        if stone_mesh is not None:
            _, ds, _ = trimesh.proximity.closest_point(stone_mesh, [p])
            g["distance_to_stone_mm"] = round(float(ds[0]), 3)
        rho = float(np.hypot(p[0], p[2]))
        g["above_finger_surface_mm"] = round(rho - r_in, 3)
        if row["kind"] == "metal":
            q, dq, tri = trimesh.proximity.closest_point(metal, [p])
            n = metal.face_normals[tri]
            g["distance_to_metal_surface_mm"] = round(float(dq[0]), 3)
            t0 = _thickness_at(metal, q, n)[0]
            g["wall_at_point_mm"] = None if np.isnan(t0) else round(float(t0), 3)
            rr = max(rad, 0.3)
            sel = np.where(np.linalg.norm(metal.vertices - q[0], axis=1) <= rr)[0]
            if len(sel) > 400:
                sel = np.random.default_rng(0).choice(sel, 400, replace=False)
            if len(sel):
                tv = _thickness_at(metal, metal.vertices[sel], metal.vertex_normals[sel])
                tv = tv[~np.isnan(tv)]
                if len(tv):
                    g["wall_in_region_mm"] = {"radius_mm": rr, "samples": int(len(tv)),
                                              "min": round(float(tv.min()), 3),
                                              "p10": round(float(np.percentile(tv, 10)), 3),
                                              "median": round(float(np.median(tv)), 3)}
        res["geometry"] = g
        results.append(res)
    return {"ok": True, "design_id": spec["id"], "spec_sha1": cur_sha, "frame_in": frame,
            "warnings": warnings, "items": results}
