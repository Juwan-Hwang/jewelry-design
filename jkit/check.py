"""Fast build-time mesh facts (no thresholds). `ok` here only means the mesh is a closed single body.
Manufacturing verdicts are the gate's job: jkit/gate.py + rules/gate.json (owner-locked)."""
import numpy as np
import trimesh
from . import data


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
    res = {"metal": metal_key, "metal_name": m["name"], "density": m["density"]}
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
    _, d = thickness_samples(metal_mesh)
    valid = d[~np.isnan(d)]
    res["thickness_mm_unsegmented"] = {
        "samples": int(len(valid)), "min": round(float(valid.min()), 3),
        "p01": round(float(np.percentile(valid, 1)), 3), "p05": round(float(np.percentile(valid, 5)), 3),
        "median": round(float(np.median(valid)), 3)}
    res["issues"] = issues
    res["ok"] = not any(i["severity"] == "error" for i in issues)
    res["note"] = "mesh facts only; run `python -m jkit gate <design.json>` for the manufacturing verdict"
    return res
