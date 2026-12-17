"""Manufacturability checks. Output is a JSON-serialisable dict; `ok` is the single gate."""
import numpy as np
import trimesh
from . import data

ABS_FLOOR = 0.6  # mm, below this casting fill is unreliable regardless of metal


def thickness_samples(mesh: trimesh.Trimesh, n=2000, seed=0, chunk=100):
    """Ray from each surface sample inward along -normal; first hit distance = local wall."""
    pts, fidx = trimesh.sample.sample_surface_even(mesh, n, seed=seed)
    normals = mesh.face_normals[fidx]
    origins = pts - normals * 1e-3
    d = np.full(len(pts), np.nan)
    for i in range(0, len(pts), chunk):
        o, dv = origins[i:i + chunk], -normals[i:i + chunk]
        locs, idx_ray, _ = mesh.ray.intersects_location(o, dv, multiple_hits=False)
        if len(idx_ray):
            d[i + idx_ray] = np.linalg.norm(locs - o[idx_ray], axis=1)
    return pts, d


def run(metal_mesh: trimesh.Trimesh, meta: dict, metal_key: str):
    m = data.METALS[metal_key]
    issues = []
    res = {"metal": metal_key, "metal_name": m["name"]}
    res["watertight"] = bool(metal_mesh.is_watertight)
    res["winding_consistent"] = bool(metal_mesh.is_winding_consistent)
    res["bodies"] = int(len(metal_mesh.split(only_watertight=False)))
    vol = float(metal_mesh.volume)
    res["volume_mm3"] = round(vol, 2)
    res["weight_g_est"] = round(vol / 1000 * m["density"], 2)
    res["bbox_mm"] = [round(float(x), 2) for x in metal_mesh.extents]
    if not res["watertight"]:
        issues.append({"code": "MESH_NOT_WATERTIGHT", "severity": "error"})
    if res["bodies"] != 1:
        issues.append({"code": "MULTIPLE_BODIES", "severity": "error", "value": res["bodies"]})

    # parametric rule checks
    for name, p in meta.get("params_checked", {}).items():
        v = p["value"]
        if v is None:
            continue
        kind = p["kind"]
        lim = m["min_wall"] if kind == "min_wall" else m["min_prong"] if kind == "min_prong" else ABS_FLOOR
        if v < lim - 1e-9:
            issues.append({"code": "BELOW_MIN", "severity": "error", "param": name, "value": v, "min": lim})
    ct = meta.get("stone_carat") or 0
    if ct >= 1.0 and meta.get("prong_d", 99) < 1.0:
        issues.append({"code": "PRONG_THIN_FOR_CARAT", "severity": "warning", "value": meta["prong_d"], "min": 1.0})

    # sampled geometric thickness
    _, d = thickness_samples(metal_mesh)
    valid = d[~np.isnan(d)]
    res["thickness_mm"] = {
        "samples": int(len(valid)), "min": round(float(valid.min()), 3),
        "p01": round(float(np.percentile(valid, 1)), 3), "p05": round(float(np.percentile(valid, 5)), 3),
        "median": round(float(np.median(valid)), 3),
        "frac_below_floor": round(float((valid < ABS_FLOOR).mean()), 4),
    }
    # edges/fillet transitions always produce a few tiny readings; gate on the 1st percentile
    if res["thickness_mm"]["p01"] < ABS_FLOOR:
        issues.append({"code": "THIN_REGIONS", "severity": "warning", "p01": res["thickness_mm"]["p01"], "floor": ABS_FLOOR})
    res["issues"] = issues
    res["ok"] = not any(i["severity"] == "error" for i in issues)
    return res
