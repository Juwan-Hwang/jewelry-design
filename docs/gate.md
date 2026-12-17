# jkit gate

`jkit gate <design.json> [--build]` → one JSON object; exit 0 = PASS, 1 = FAIL. `--build` runs a fast build first.

## Contract
- Inputs: `out/metal.step`, `out/assembly.step`, `out/<id>.stl`, `out/preview.glb`, `out/parts.json`, `out/report.json`, `rules/gate.json`, `rules/gate.lock`.
- Rules dir: nearest `rules/gate.json` walking up from the design dir, else `<package>/../rules`.
- Spec values are never evidence. Claims taken from the spec: `type`, `metal` (density), `size.declared`, `stone.carat`, `stone.material`.
- Statuses: `pass`, `fail`, `warn` (severity warn; does not fail), `not_evaluated` (**counts as fail**).
- `failed[]` items: `rule_id@part.region`. Every check carries `measured`, `limit`, `cmp`, `unit`, `source` (URLs).

## Measurements (all deterministic: fixed seed, fixed sample counts from `rules.measurement`)
| rule id | measured on | how |
|---|---|---|
| rules.locked | rules/gate.json | sha256 == gate.lock |
| build.fresh | report.json | spec_sha1 == sha1(design.json) |
| files.present, step.reimport_valid | out/*.step | re-import with OCCT; metal = exactly 1 valid solid; assembly solids valid |
| stl_step.volume_agree | STL vs STEP | relative volume difference |
| metal.single_body, mesh.watertight | STL + STEP | connected components, solids; watertight & winding |
| weight.range | STEP volume × density (metals.json) | per type band |
| size.matches_declared | STL | inner radius = min distance of vertices from finger axis (+Y); circumference vs declared table value, in units of the local size step |
| wall.band / wall.gallery / wall.prong_* | STL, segmented by preview.glb parts | 40 000 even surface samples (seed 0), each labelled with the nearest part; ray along −normal, kept only if the exit face is opposed (dot < −0.7); statistic = p10 per part/region (≥20 samples, else not_evaluated) |
| prong regions | measured stone | tip: z > girdle top; seat: girdle bottom − 0.3 .. girdle top; shaft: below. Girdle band = stone vertices within 0.01 mm of max radius |
| wall.prong_tip_ge_1ct | as above | applies to tip and shaft when measured carat (stone volume × SG × 5) ≥ 1.0 |
| seat.depth_fraction | prong | 1 − seat p10 / shaft median |
| retention.* | prong samples above girdle | top-view overlap = girdle radius − min radial distance (about +Z); retaining prongs counted |
| stone.interference | B-rep | volume(metal ∩ stone) |
| culet.finger_clearance / culet.metal_clearance | stone + STL | culet radial distance − bore radius; culet → closest point on metal |
| openings.min_gap | STL | outward rays hitting an opposed metal face within 3 mm; p01 |
| stone.carat_vs_declared (warn) | stone | relative error |

## Changing thresholds
Owner only. Edit `rules/gate.json`, then `sha256sum rules/gate.json | awk '{print $1"  gate.json"}' > rules/gate.lock`, commit both.
Any agent-side mismatch yields `rules.locked: fail`.

## Known limits
- Segmentation is nearest-part on tessellations; junction zones can be labelled either way (p10 statistic absorbs it).
- Stone axis assumed +Z (ring types). Only round stones exercised so far.
- Ray wall measures chord along the normal, i.e. local diameter for wires, local thickness for sheets; it is not a medial-axis thickness.
- Runtime ≈ 25–90 s per design on 2 vCPU (no embree).
