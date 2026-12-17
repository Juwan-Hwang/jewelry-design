# Annotation loop (human notes → spec edits)

Machine-first: the human looks at `out/preview.glb` in the workbench (`jkit serve`: 点选 / 圈选 + notes, submit saves
`designs/<id>/annotations/<ts>.json` and runs `jkit agent --annotations` when an agent is configured) or any glTF viewer, clicks/circles spots and writes
notes; the viewer saves an annotations JSON; the AI runs `jkit resolve` and turns each item into an edit
of `design.json`, then rebuilds with `--no-render --no-drawing` for a fast loop.

```
design.json ──build──▶ out/preview.glb + out/parts.json ──(human annotates)──▶ annotations.json
     ▲                                                                              │
     └──────── AI edits spec paths ◀── python -m jkit resolve design.json annotations.json
```

## Frames
| frame | axes | where |
|---|---|---|
| `jkit` | mm, finger axis **+Y**, ring top **+Z**, origin = ring centre | all builders, `parts.json`, mesh-local coords in the GLB |
| `gltf` | mm, **Y-up** (glTF spec) | GLB world space = what a viewer's raycast returns |

`preview.glb` has one root node `jkit_zup_to_gltf_yup` (matrix maps jkit `(x,y,z)` → glTF `(x, z, -y)`),
whose children are the part nodes. `parts.json.jkit_to_gltf` holds the same 4×4 matrix.

## Named parts (stable ids)
`ring.solitaire`: `band`, `prong[0..n-1]`, `gallery` (if `head.gallery`), `stone[0]`.
GLB node name = part id. `parts.json.parts[]` = `{id, kind, spec_paths, params (effective current values incl.
defaults), derived, shared_with, anchors (named points, jkit frame), bbox [[min],[max]], centroid, triangles}`.
Prong anchors in order: `root, gallery, seat_bottom, seat_top, tip` (the prong's centreline polyline).
The fused single-body metal for STEP/STL is unchanged; parts are for viewing / annotation only (they overlap
where they fuse; prongs & gallery are already cut by the stone seat).

## annotations.json
```json
{
  "design_id": "ring-01-solitaire",
  "spec_sha1": "<report.json spec_sha1 of the build the human viewed>",
  "frame": "gltf",
  "items": [
    {"part_id": "prong[0]", "point_xyz": [2.254, 14.185, -2.249], "normal": [0.303, 0.891, -0.337],
     "radius_mm": 0.4, "note": "make thicker"}
  ]
}
```
- `frame`: `gltf` (default) or `jkit`.
- `part_id`, `normal`, `radius_mm` optional (`radius_mm` = circled region; 0/absent = point).
- `spec_sha1` lets resolve warn when the notes were made on an older build.

## resolve output (per item)
- `nearest_part {id, distance_mm}`, `part_id_agrees`, `parts_in_radius`
- `region`: nearest anchor; for prongs also the centreline `segment` (e.g. `seat_top->tip`) and `t`
- `spec.paths[]`: `{path, current, set_in_spec, limits?}`; `primary_path` (the usual knob for
  thicker/thinner/bigger), `secondary_paths`, `shared_with` + `scope_note` (prong params move all prongs)
- `geometry`: `distance_to_stone_mm`, `above_finger_surface_mm`, `wall_at_point_mm` (ray along −normal through
  the fused metal), `wall_in_region_mm {min,p10,median}` over the circled region (≥0.3 mm)
- top-level `warnings`: `BUILD_STALE`, `ANNOTATION_ON_OLD_BUILD`, `DESIGN_ID_MISMATCH`

AI rule of thumb: edit `primary_path` within `limits`, respect `scope_note`, rebuild fast, check `report.ok`,
re-run resolve on the same annotations to confirm the local measurement moved.
Example: `designs/ring-01-solitaire/annotations/sample.json`.

Through the registry: tool `resolve_annotations {"id", "annotations": <object or repo-relative path>}` (CLI, MCP, agent).
Workbench files add `submitted_via` / `submitted_at`; `normal` and `part_id` come from the viewer raycast (glTF frame).
