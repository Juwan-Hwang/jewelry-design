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
| wall.prong_shaft_centre (≥ 1.00 mm) | as above | shaft region p10, when the measured centre stone (stone volume × SG × 5) is ≥ 0.9 ct |
| wall.prong_seat_section_centre (≥ 1.00 mm) | prong | uncut claw width at the seat = seat.depth_fraction's nominal (seat-band flank median for shaped claws, shaft median for round wire), centre ≥ 0.9 ct |
| wall.prong_tip_centre (≥ 0.80 mm) | as above | tip region p10 (above the girdle top), centre ≥ 0.9 ct |
| production.pt_claw_seat_section (warn, ≥ 1.05 mm) | prong | same seat section, Pt metals only (platinum is soft: CAD +0.05 mm) |
| seat.depth_fraction | prong | 1 − seat p10 / nominal. nominal = median chord of the seat-band samples on the prong's flanks (normal within ~37° of the tangential direction about the stone axis): those rays cross the wire beside the bearing notch, so they read the uncut width AT the seat (equal to the shaft median for a uniform wire — ring-01/ring-02 unchanged; correct for a claw that tapers or flares along its stem). Fallback: shaft median when < 10 flank rays |
| retention.* | prong samples above girdle | top-view overlap = girdle radius − min radial distance (about +Z); retaining prongs counted |
| stone.interference | B-rep | volume(metal ∩ stone) |
| culet.finger_clearance / culet.metal_clearance | stone + STL | culet radial distance − bore radius; culet → closest point on metal |
| openings.min_gap | STL | outward rays hitting an opposed metal face within 3 mm; p01 — **except fused claw junctions** (below), which leave this statistic |
| openings.crotch_radius (≥ 0.15 mm) | STL, claw parts | per V crotch between two fused claws: radius of the largest circle touching the crotch floor that fits between its walls, p10 of dense samples (below) |
| openings.crotch_mouth (≥ 0.5 mm) | STL, claw parts | per crotch: the widest the void gets within 0.75 mm (`probe_mm`) of its floor before its walls end, p10 |
| (measurement) STEP volume | metal.step | OCCT default integral; if it disagrees with the STL by more than `stl_step.volume_agree`, the volume is integrated adaptively (tolerance 1e-7) and that value is compared and weighed (note on the check). Designs whose default integral agrees are measured exactly as before |
| stone.carat_vs_declared (warn) | stone | relative error (centre stone only) |
| (info) `measured.prong_sections` | STL + prong centreline | every ~0.15 mm along each prong (parts.json `derived.centreline`, else its anchors) the metal is cut by the plane ⟂ the centreline; the cut loop around the centreline point gives the minimum caliper width (the section's thinnest dimension) and its maximum. Summary per prong: `tip_min_width` (above the girdle, excluding the last 0.5 mm = the point), `point_width` (0.5 mm from the end), `seat_min_width`, `shaft_min_width`, `base_width`. Reported, not a rule: the wall.* rules stay the p10 ray statistic |

### Centre-claw rule change (2026-12-20, Hark under owner delegation)
The owner (黄治文 / Juwan-Hwang) delegated design and rule decisions to Hark on 2026-12-20. `wall.prong_tip_ge_1ct`
(tip **and** shaft p10 ≥ 1.0 mm from 1.0 ct) was replaced by: shaft ≥ 1.00 mm, uncut seat section ≥ 1.00 mm, tip
≥ 0.80 mm p10, from a measured 0.9 ct, plus a platinum warning at 1.05 mm on the seat section. Reasoning: the old rule
put the strength requirement on the wrong part of the claw. The claw breaks at the root and at the seat notch (bending
moment, notch stress); the tip above the girdle is folded and shaped by the setter and is finished at 0.80–0.92 mm on a
0.5–1.00 ct stone (Diatech Make, *Prong and Claw Setting Geometry for CAD*,
https://cad.diatech.ai/blog/prong-and-claw-setting-geometry-for-cad: CAD wire 0.90–1.05 mm, finished 0.80–0.92 mm;
soft alloys incl. Pt950 +0.05–0.10 mm; claw tips modelled as oval wire ~1.15× deeper radially with a blunt rounded top,
never a needle). Requiring 1.0 mm p10 over the whole tip forced a ball or a stub on every fine claw. Root and seat keep
the stricter 1.0 mm (Jewellery CAD Studios 1.10–1.25 mm), so the head is not weaker where it fails. The tip floor is
the same 0.80 mm as `wall.prong_tip` for smaller stones, and the p10 ray statistic still rejects a needle: a pointed nose
reads as short chords. From 0.9 ct (not 1.0) because a 0.95 ct stone carries the same claw.

### Fused claw junctions — openings.crotch_* (2026-12-21, Hark under owner delegation)
**Decision.** `openings.min_gap` (Stuller: ≥ 0.50 mm between gallery rails) exists for *openings*: through-gaps, slots
between rails, light holes, gaps a polisher or the investment has to get through. The V where two claws fuse into one
stem (Tiffany Setting) is not an opening: the gap tapers to a floor of metal, nothing passes through it, and it opens
onto air / the stone at its mouth. Measured as an opening it can never pass — every V has a narrow bottom — so the
0.5 mm rule forbade the fused stem outright (ring-03 v6: V notches 0.22–0.28 mm). It gets its own check instead:
- **Classification (narrow):** a gap sample is a crotch only if (a) both walls are claws — the sample's part and the
  part of the face its gap ray hits are two different `prong[i]`, (b) the gap is under 0.5 mm, (c) the void closes onto
  metal: from the gap's midpoint, one of 36 rays in the plane across the gap enters metal within 0.75 mm (1.5 × the
  0.5 mm opening). Everything else — slots running out into air, pavé light holes, bead gaps, gallery rails, claw to
  collar — stays in `openings.min_gap` unchanged.
- **Floor radius ≥ 0.15 mm** (`openings.crotch_radius`): castability and polishing access at the bottom. From the floor
  point A the void's width w(s) is measured across the gap every 0.01 mm along the opposite direction; radius = min over
  s of (w²/4 + s²)/(2s), the largest circle that touches the floor and fits between the walls — a sharp V gives 0, a
  rolling-ball fillet r gives r, a flat-floored slot of width w gives w/2 (unit tests on synthetic notches:
  tests/test_crotch.py). Morris & Watson round every edge, point and corner to ≥ 0.125 mm for casting (investment wash);
  0.15 keeps a margin for tessellation and CI noise.
- **Mouth ≥ 0.5 mm within 0.75 mm of the floor** (`openings.crotch_mouth`): the V must open to the Stuller 0.5 mm opening
  where it meets air / the stone, no deeper than 1.5 × that width. Morris & Watson: "the depth of the void should not
  exceed the width of the opening" (for holes and recesses); 1.5 × is allowed for a V with a rounded floor, whose walls
  diverge (a parallel slot never reaches 0.5 and fails). Morris & Watson also allow 0.20 mm between claws, posts and
  walls; we keep 0.5 for every real opening.
- **Statistic:** the claw surfaces are resampled (200 per mm²), the crotch regions found are resampled again at
  3000 per mm² within 0.6 mm of their floors, and each crotch (claw pair) gets one radius and one mouth check: p10 of its
  samples (as the walls). The original 40 000 gap samples that are crotches leave `openings.min_gap`.
- Source: Morris & Watson, *CAD Design Guidelines*, https://www.morrisandwatson.com/casting/cad-design-guidelines (sharp
  edges ≥ 0.125 mm radius; void depth ≤ opening width; ≥ 0.20 mm between claws); Stuller Production Standards
  (openings 0.5 mm), https://assets.stullercloud.com/das/118331137.pdf.
- **Effect on delivered designs:** none of ring-01 v2, ring-02 v1/v2, ring-03 v1–v6 has a claw–claw gap under 0.5 mm
  that closes onto metal, so their gate results are unchanged check for check (re-gated from their tags' committed
  builds with the old and the new gate: see docs/design-log-ring-03.md, v7). Only fused-stem heads (`head.stem`) get
  crotch checks.

### Multi-stone and shaped-shank rules (ring.engagement) — ratified 2026-12-20
**Ratification (2026-12-20, Hark under owner delegation):** the twelve rules below, enforced since 2026-12-18 as
`pending`, are moved into `rules` unchanged. Each is a published production minimum (Stuller Production Standards; the
wall floors are the same 0.8 mm as `wall.gallery`), each has caught a real defect or bounded a real layout (ring-02 v1's
halo-rail skin, the pavé spacing and seat floors), and none has produced a false failure on a sound design. The three
judgment calls inside them are kept: ≥ 3 retaining claws per melee (as `retention.min_prongs` for the centre stone),
`culet.metal_clearance` on the centre stone only (melee culets sit in drilled seats by design), and girdle overlap as
15 % of the measured claw diameter (Stuller states 15 % for centre prongs). **Kept pending (warn only):**
`production.post_polish_wall`, `production.bead_min_milgrain`, `production.shrinkage_declared` — they depend on the
caster's and polisher's own process (allowance, shrinkage) and should be confirmed by a real workshop before blocking.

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

Checks of rules still in `pending` carry `pending_ratification: true` (only the warn-only `production.*` now).
Thresholds and sources: `rules/gate.json` → `rules` (Stuller Production Standards, https://assets.stullercloud.com/das/118331137.pdf).

### Ray casting
Walls, gaps and seat floors use `jkit/raycast.py`: a uniform-grid broad phase over the triangles and a vectorised
Möller–Trumbore ray/triangle test on bounded segments (tiers 3 → 8 mm → bbox diagonal), bit-identical to trimesh's
results on ring-01 and ~4× faster.

## Change log addendum

- 2026-12-22 (Hark under owner delegation): repository renamed `jewelry-design` → `jkit`; source URLs in `rules/gate.json` updated, `gate.lock` re-recorded. No threshold or rule logic changed.

## Changing thresholds
Owner only (or Hark under the owner's explicit delegation, recorded in `rules/gate.json` → `changes`). Edit `rules/gate.json`, then `sha256sum rules/gate.json | awk '{print $1"  gate.json"}' > rules/gate.lock`, commit both.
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
