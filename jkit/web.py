"""Web preview export: named parts -> out/preview.glb + out/parts.json.

Frames
  jkit frame : mm, finger axis = +Y, ring top = +Z, origin = ring centre (all jkit geometry, parts.json,
               annotations with frame="jkit").
  glTF frame : Y-up per glTF spec. preview.glb has ONE root node "jkit_zup_to_gltf_yup" whose matrix maps
               jkit (x, y, z) -> glTF (x, z, -y). Its children are the part nodes, named by part id
               ("band", "prong[0]", ..., "gallery", "stone[0]"), with vertices in the jkit frame.
               So a viewer's world-space hit point is glTF frame; the same point in the mesh's local
               space is jkit frame. Annotations may use either (field "frame", default "gltf").
"""
import json, os
import numpy as np
import trimesh
from trimesh.visual.material import PBRMaterial

ROOT = "jkit_zup_to_gltf_yup"
# jkit (x,y,z) -> glTF (x, z, -y)
JKIT_TO_GLTF = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1]], float)
GLTF_TO_JKIT = np.linalg.inv(JKIT_TO_GLTF)

METAL_PBR = {  # baseColor (linear), metallic, roughness
    "au750_white": ([0.91, 0.91, 0.89, 1.0], 1.0, 0.18),
    "pt950": ([0.89, 0.89, 0.90, 1.0], 1.0, 0.18),
    "ag925": ([0.97, 0.96, 0.94, 1.0], 1.0, 0.15),
    "au750_yellow": ([1.0, 0.78, 0.36, 1.0], 1.0, 0.18),
    "au750_rose": ([0.97, 0.66, 0.55, 1.0], 1.0, 0.18),
}
STONE_PBR = ([0.95, 0.98, 1.0, 0.35], 0.0, 0.02)
MAX_BYTES = 3_000_000


def tess(solid, tol=0.02, ang=0.2):
    v, f = solid.tessellate(tol, ang)
    m = trimesh.Trimesh(np.array([(p.x, p.y, p.z) for p in v]), np.array(f), process=True)
    m.merge_vertices()
    return m


def part_meshes(parts, tol=0.02, ang=0.2):
    out = []
    for p in parts:
        if p["kind"] == "stone":  # keep facets crisp but light
            out.append(tess(p["solid"], max(tol, 0.05), max(ang, 0.4)))
        else:
            out.append(tess(p["solid"], tol, ang))
    return out


def _mat(kind, metal_key):
    c, m, r = STONE_PBR if kind == "stone" else METAL_PBR.get(metal_key, METAL_PBR["au750_white"])
    return PBRMaterial(name=f"{kind}_{metal_key}" if kind == "metal" else "diamond_clear",
                       baseColorFactor=c, metallicFactor=m, roughnessFactor=r,
                       alphaMode="BLEND" if kind == "stone" else "OPAQUE", doubleSided=kind == "stone")


def scene_from(parts, meshes, metal_key):
    sc = trimesh.Scene()
    sc.graph.update(frame_from=sc.graph.base_frame, frame_to=ROOT, matrix=JKIT_TO_GLTF)
    for p, m in zip(parts, meshes):
        g = m.copy()
        g.visual = trimesh.visual.TextureVisuals(material=_mat(p["kind"], metal_key))
        sc.add_geometry(g, node_name=p["id"], geom_name=p["id"], parent_node_name=ROOT)
    return sc


def export(parts, metal_key, out_dir, spec_sha1, design_id):
    """Write preview.glb (<= ~3 MB; retessellates coarser if larger) and parts.json. Returns info dict."""
    tol, ang = 0.02, 0.2
    for _ in range(6):
        meshes = part_meshes(parts, tol, ang)
        data = scene_from(parts, meshes, metal_key).export(file_type="glb")
        if len(data) <= MAX_BYTES:
            break
        tol, ang = tol * 2, min(ang * 1.5, 0.6)
    glb = os.path.join(out_dir, "preview.glb")
    open(glb, "wb").write(data)
    rows = []
    for p, m in zip(parts, meshes):
        rows.append({
            "id": p["id"], "kind": p["kind"], "spec_paths": p["spec_paths"], "params": p["params"],
            "derived": p.get("derived", {}), "shared_with": p.get("shared_with", []),
            "anchors": p.get("anchors", {}),
            "bbox": [[round(float(x), 3) for x in m.bounds[0]], [round(float(x), 3) for x in m.bounds[1]]],
            "centroid": [round(float(x), 3) for x in m.centroid],
            "triangles": int(len(m.faces)),
        })
    pj = {"design_id": design_id, "spec_sha1": spec_sha1, "frame": "jkit",
          "frame_doc": "mm; finger axis +Y, ring top +Z, origin ring centre. glTF world = jkit_to_gltf @ jkit.",
          "jkit_to_gltf": JKIT_TO_GLTF.tolist(), "glb": "preview.glb", "glb_root_node": ROOT,
          "tessellation": {"tolerance_mm": tol, "angular_rad": ang}, "parts": rows}
    p = os.path.join(out_dir, "parts.json")
    json.dump(pj, open(p, "w"), indent=2, ensure_ascii=False)
    return {"glb": glb, "parts_json": p, "glb_bytes": len(data), "tessellation_tol": tol}


def load_parts(out_dir):
    """Load preview.glb -> {part_id: trimesh in jkit frame} (node local coords)."""
    sc = trimesh.load(os.path.join(out_dir, "preview.glb"), force="scene")
    res = {}
    for node in sc.graph.nodes_geometry:
        T, gname = sc.graph[node]
        m = sc.geometry[gname].copy()
        m.apply_transform(GLTF_TO_JKIT @ T)  # world (glTF) -> jkit
        res[node] = m
    return res
