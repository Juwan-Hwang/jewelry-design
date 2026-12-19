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
| wall.band / wall.gallery / wall.prong_* | STL, segmented by preview.glb parts | 40 000 even surface samples (seed 0), each labelled with the part whose EXPOSED surface is nearest (see Segmentation below); ray along −normal, kept only if the exit face is opposed (dot < −0.7); statistic = p10 per part/region (≥20 samples, else not_evaluated) |
| prong regions | measured stone | tip: z > girdle top; seat: girdle bottom − 0.3 .. girdle top; shaft: below. Girdle band = stone vertices within 0.01 mm of max radius |
| wall.prong_tip_ge_1ct | as above | applies to tip and shaft when measured carat (stone volume × SG × 5) ≥ 1.0 |
| seat.depth_fraction | prong | 1 − seat p10 / nominal. nominal = median chord of the seat-band samples on the prong's flanks (normal within ~37° of the tangential direction about the stone axis): those rays cross the wire beside the bearing notch, so they read the uncut width AT the seat (equal to the shaft median for a uniform wire — ring-01/ring-02 unchanged; correct for a claw that tapers or flares along its stem). Fallback: shaft median when < 10 flank rays |
| retention.* | prong samples above girdle | top-view overlap = girdle radius − min radial distance (about +Z); retaining prongs counted |
| stone.interference | B-rep | volume(metal ∩ stone) |
| culet.finger_clearance / culet.metal_clearance | stone + STL | culet radial distance − bore radius; culet → closest point on metal |
| openings.min_gap | STL | outward rays hitting an opposed metal face within 3 mm; p01 |
| stone.carat_vs_declared (warn) | stone | relative error (centre stone only) |
| (info) `measured.prong_sections` | STL + prong centreline | every ~0.15 mm along each prong (parts.json `derived.centreline`, else its anchors) the metal is cut by the plane ⟂ the centreline; the cut loop around the centreline point gives the minimum caliper width (the section's thinnest dimension) and its maximum. Summary per prong: `tip_min_width` (above the girdle, excluding the last 0.5 mm = the point), `point_width` (0.5 mm from the end), `seat_min_width`, `shaft_min_width`, `base_width`. Reported, not a rule: the wall.* rules stay the p10 ray statistic |

### Multi-stone and shaped-shank rules (ring.engagement) — `pending` block, awaiting owner ratification
Stones are the `stone`/`halo`/`pave_stone` nodes of `parts.json`; the **centre stone is the largest measured stone**.
Each stone's frame is measured, not read from the spec: axis = principal axis with the distinct moment of inertia (body
of revolution), oriented culet → table; girdle = vertices at max distance from that axis. `culet.metal_clearance` and the
carat check apply to the centre stone; `culet.finger_clearance`, `stone.interference` and `retention.min_prongs` to every stone.

| rule id | limit | measured on | how |
|---|---|---|---|
| stones.min_spacing | ≥ 0.15 mm | assembly B-rep | exact distance between neighbouring stone solids (centre, halo, pavé) |
| melee.girdle_below_surface | ≥ 0 mm | STL | local metal surface (p25 of first hits of rays along −axis at girdle radius + 0.08 mm, 32 azimuths) minus girdle top, along the stone axis |
| melee.girdle_overlap | ≥ 0.15 × claw Ø | STL, bead/prong parts | 3rd-largest top-view overlap (girdle radius − min lateral distance of claw metal above the girdle) ÷ that claw's measured diameter |
| bead.min_diameter | ≥ 0.35 mm | STL, each `bead[i]` | robust geometric sphere fit on dense local samples of the exposed cap (normal-based start, normal-consistent inliers) |
| melee.seat_floor | ≥ 0.40 mm | STL | metal thickness along −axis behind the deepest seat cut (cone tip or drilled divot), min of 5 parallel rays |
| melee.outside_wall | ≥ 0.40 mm | STL section | per pavé stone: shank half-width at girdle-top level in the section through the stone − girdle radius |
| shank.min_width | ≥ 1.50 mm | STL sections | min finger-axis extent of shank sections every 5° from 30° to 180°, both sides |
| shank.min_thickness | ≥ 1.50 mm | same sections | min radial thickness |
| shank.bridge_height | ≥ 1.00 mm | STL section at 0° | radial metal under the culet (\|y\| < 0.3 mm) |
| wall.cathedral / wall.halo_rail | ≥ 0.80 mm | ray wall p10 | as wall.* plus the local-region scan below; excluded: samples ON a seat (bore wall / pavilion cone, ≤ 0.03 mm off the girdle cylinder) and rays that run along the stone axis towards the culet and exit through the cone (seat floor → `melee.seat_floor`). Metal over, under or beside a bore (a lip, a skin) counts |
| weight.range_ext | 2–20 g | STEP volume × density | sanity band for types not in `weight.range` |

Every check of this block carries `pending_ratification: true`; a failing pending rule fails the gate like any other.
Thresholds and sources: `rules/gate.json` → `pending` (Stuller Production Standards, https://assets.stullercloud.com/das/118331137.pdf).

### Ray casting
Walls, gaps and seat floors use `jkit/raycast.py`: a uniform-grid broad phase over the triangles and a vectorised
Möller–Trumbore ray/triangle test on bounded segments (tiers 3 → 8 mm → bbox diagonal), bit-identical to trimesh's
results on ring-01 and ~4× faster.

## Changing thresholds
Owner only. Edit `rules/gate.json`, then `sha256sum rules/gate.json | awk '{print $1"  gate.json"}' > rules/gate.lock`, commit both.
Any agent-side mismatch yields `rules.locked: fail`.

## Known limits
- Segmentation (since the thin-skin fix): every part (preview.glb node = the un-fused solid) is sampled evenly every
  0.05 mm and only samples ON the fused surface are kept (a 0.06 mm ray along the sample's normal leaves the metal
  through a face facing the same way); each fused-STL sample takes the label of the nearest kept sample. Before, the
  label was the nearest tessellation VERTEX of any part, buried or not: a claw stem buried in the halo rail, finely
  tessellated, took over rail samples, and the label moved whenever a part's mesh density changed.
- Local regions (band, shank, gallery, cathedral, halo rail): every sample of the part (not only the 1 500-sample
  subset) is grouped by 1 mm cube × facing (dominant normal axis and sign); the rule value is the lower of the
  part-wide p10 and the worst region's p10 (regions with ≥ 20 rays). A skin that is a few % of a part can no longer
  hide in a part-wide percentile. ring-02-v1's hidden-halo rail: was p10 1.042 mm (pass), honestly p10 0.150 mm,
  min 0.067 mm, worst region 0.193 mm at the rail top (fail; rail top 0.08 mm above the halo girdle = a skin over
  every seat, and a 0.12 mm lip under it). The thresholds are unchanged; `rules/gate.json` → `measurement.segmentation`
  still describes the old labelling and awaits the owner's wording.
- Stone axes are measured per stone (tilted pavé works); only round brilliants exercised so far.
- The 12 multi-stone rules are enforced but not yet ratified by the owner (see `rules/gate.json` → `pending`).
- Ray wall measures chord along the normal, i.e. local diameter for wires, local thickness for sheets; it is not a medial-axis thickness.
  For a shaped claw (prongs.profile) the p10 sees the point of a claw/v_tip as thin chords; the true thinnest section is in
  `measured.prong_sections` (a candidate rule for the owner: minimum section width over the claw minus its last 0.5 mm).
- Runtime on 2 vCPU (no embree): ≈ 10 s for ring-01, ≈ 50 s for ring-02 (25 stones, 40 beads, 305 checks).
