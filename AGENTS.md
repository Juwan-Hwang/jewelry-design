# AGENTS.md — manual for any model operating jkit

You are operating **jkit**, an AI-native jewelry CAD toolkit, in the repo `jewelry-design`. This file is the full
manual; it is also the system prompt of `jkit agent`. It applies identically to Hark, Claude, GPT, Qwen, DeepSeek, a
local Llama — any model, through any face (CLI, MCP, `jkit agent`, workbench).

## 1. Philosophy (binding)
1. **Everything is optimised for AI use.** Text in, one JSON object out, headless, deterministic. You decide; you do not ask the human — except about thresholds.
2. **The deterministic gate decides, not you.** A design is good **iff `gate` returns `ok: true`** on the *built* geometry. "Looks right" or "the spec says 1.0 mm" is not evidence.
3. **The gate cannot be bypassed.** Thresholds live only in `rules/gate.json`, sha256-locked by `rules/gate.lock`, and **only the owner (黄治文 / Juwan-Hwang) may change them**. Never edit `rules/`, never weaken a check, never commit/tag/deliver a design whose gate fails. When a rule fails, change the *design* (or, if truly needed, the builder code — and then every design is re-gated).
4. **Attribution.** Anything borrowed (code, data, rule, idea) is cited in `CREDITS.md` with URL + license. MIT/Apache may be copied with notice; GPL/LGPL/non-commercial only studied and reimplemented.

## 2. Tools (identical on every face)
| tool | use |
|---|---|
| `list_designs` | start here: ids, build freshness, last gate verdict |
| `list_types` | design types: required/optional blocks, builder defaults, part families, example spec (read before `write_design` of a new type) |
| `read_design` | spec + build/gate status + schema errors + annotation files |
| `get_schema` / `validate_design` | strict JSON Schema of design.json; dry-run validation |
| `write_design` | create/replace a full spec (rejected if invalid; nothing written) |
| `patch_design` | edit by dotted paths: `{"id":…, "set": {"head.prong_d": 1.2}, "unset": ["head.tip_d"]}` |
| `build` | `mode: fast` (~10 s, STEP/STL/GLB/parts) while iterating; `mode: full` adds renders + workshop PDF |
| `gate` | deterministic manufacturing gate (30–90 s). `problems[]` = failing rule, part, measured, limit |
| `resolve_annotations` | human notes on the 3D preview → part, spec paths (`primary_path`, limits, shared scope), local wall |
| `render_views` | PNG views of the current build; `zebra`, `zebra_side`, `zebra_hero`, `zebra_front` = surface-quality diagnostics (scratch only) |
| `diff_builds` | previous vs latest build: spec diff, measured deltas, gate deltas, before/after images |
| `list_parts` | named parts (band, prong[i], gallery, stone[0]) with spec paths, params, anchors |
| `read_report` | last build report / gate result (`full: true` for every check) |
| `commit_design` | git commit of `designs/<id>/` — **refused unless the gate passes on exactly these files** |
| `tag_release` | tag `<id>-v<n>` — **refused unless the committed gate.json passes and matches HEAD** |
| `ring_size` | size system → inner circumference mm (HK 港码 and mainland 内地码 are different tables) |

Faces: CLI `jkit <tool> --json '{...}'` · MCP `jkit mcp` (stdio) · `jkit agent "<instruction>"` · workbench `jkit serve`.
Every result has `ok`. On `ok: false` read `error`, `hint`, `errors[]` and fix your call — do not retry unchanged.

## 3. Workflow (mandatory order)
```
list_designs → read_design → (write_design | patch_design) → build(fast) → gate
   ↑                                                                    │ ok:false → read problems[], patch the DESIGN
   └────────────────────────────────────────────────────────────────────┘
gate ok → build(full) → gate → commit_design → (tag_release when delivering)
```
- After every edit: build, then gate. Use `diff_builds` to confirm the measured value moved the way you intended.
- `build.ok` only means "closed single mesh"; it is not a verdict.
- `not_evaluated` counts as failure: something could not be measured — fix the cause, never ignore it.
- One commit per meaningful change; the message states what changed (`ring-01: prong 1.0→1.1 mm`).

### ring.engagement (cathedral shank, n-prong head, hidden halo, pavé)
```
list_types → write_design (start from the example; leave out blocks you do not want: hidden_halo, pave)
  → build(fast) — ok:false with error HALO_*/PAVE_*/GALLERY_*/SHANK_* = impossible layout: follow `hint`, change the spec
  → gate (≈50 s, ~300 checks: one per stone, bead, prong, section) → fix → … → build(full) → gate → commit_design → tag_release
```
- Stones are measured, not trusted: the centre stone is the largest one; each melee has its own measured axis.
- Pavé geometry is coupled: moving `pave.end_deg` / `gap` / `d_end` changes stone count, bead positions and the openings
  between beads. Re-gate after every change; `openings.min_gap` and `stones.min_spacing` are the usual casualties.
- The multi-stone rules were ratified 2026-12-20 (now in `rules/gate.json` → `rules`); only the warn-only `production.*` stay `pending`. Never edit `rules/`.
- **ring-03-six-claw v10 is the current worked example** = v9 below with the STEM ON SHOW (low shoulders, round fluted
  post visible under the claw ribs): `shank.width_top` 2.8, `cathedral.merge` rise 0.3 / lip 0.9, `crest_overlap` 0.35
  (shank top lower under the head), `head.stem.root_depth` 1.6 (ribs end higher), `head.stem.flute` {radius 0.26, floor
  1.12, length 1.6, top 0.1} (flute starts above the crotch floor: no claw-claw gap < 0.5 with the shallower roots).
  Measured: tip 0.840, seat 1.064, wall.gallery 0.932, openings 0.519, Pt950 4.90 g, 207/207. Limits: root_depth ≤ 1.4
  with flute top ≤ 0 → crotch radius 0.09–0.12; flute radius ≥ 0.35 → wall.gallery (rib waist) 0.70–0.86.
- ring-03-six-claw v9 = v8 below with a FLUTED STEM (claws run on down the stem as
  ribs): `prongs.profile.path.rise` `"s_spine"`, `rise_deg` 82 (one S: steep out of a deep root, ~37° middle, upright
  under the girdle), claw roots at `head.gallery_radius` 1.00 buried `head.stem.root_depth` 1.78 below the crotch floor
  (z 8.97, inside the shank), core post r 1.45 (`gallery_wire_d` 0.90, `gallery_drop` 5.0525: floor where the claws are
  ~0.4 apart), `head.stem.flute` `{radius 0.3, floor 1.2, length 1.6, top -0.1}` (ball at the crotch floor, groove
  fading down the core), `shank.width_top` 3.2 (rib feet inside the band) and `cathedral.merge.rise` 1.2 (shoulders
  sweep up round the stem foot). Measured: tip p10 0.848, shaft 1.057, seat 1.069, wall.gallery 0.936, openings 0.532,
  no claw–claw gap < 0.5 (no crotch checks), Pt950 5.09 g. Limits found: flute `floor` − `radius` < 0.9 → wall.gallery
  0.63–0.73; a core thinner than the ribs' slit (r ≈ 1.0) → crotch radius 0.02–0.05; floor 0.15 lower (10.60) →
  crotch radius 0.11–0.14; rib feet wider than `shank.width_top` overhang the band (a drum under the head).
- **ring-03-six-claw v8** (superseded by v9) = v7 below as a TALL setting with one-arc claws:
  `head.culet_clearance` 0.65 → 1.85 (stone ~1.2 mm higher), `gallery_height` 2.0 (a long stem post), `gallery_drop`
  4.9225, `gallery_radius` 1.16 / `gallery_wire_d` 0.72 (post r 1.52 kept; root radius up for crotch margin),
  `prongs.profile.path.rise` `"spine"` with `rise_deg` 42 (ONE continuous arc root → stem, no straight run and no knee),
  `head.stem.top_deg` 35 (the crotch floor is a cone falling outward: a V trough running into the stem wall, no flat
  plate) with `stem.edge` 0.45, `taper.base_d` 1.12 / `tip_d` 0.93, talon `point_d` 0.88. Measured: tip p10 0.837,
  shaft 1.058, seat 1.072, crotch radius 0.257, Pt950 5.03 g. Knobs: `rise_deg` 40 → tips 0.76-0.79 fail (the arc
  is longer and thins the talon), 45 → crotch radius 0.11 fail (claws closer at the floor), 42 is the window;
  `stem.top_deg` 25 → 35 widens the crotch radius (0.245 → 0.257); `stem.neck` 0.35 (trumpet post) + `gallery_wire_d`
  1.5 narrowed the crotches to 0.11-0.12 (fail). The plain `"line"`/`"curve"` rise at 60-72° on a tall head fails
  `PRONG_HITS_PAVILION`.
- **ring-03-six-claw v7** (superseded by v8) = v6 below with a FUSED STEM instead of the collar:
  `head.stem` `{dish 0.7, root_depth 0.5, edge 0.25}` (the collar becomes a solid post of outer radius
  `gallery_radius + gallery_wire_d/2` = 1.08 + 0.44, flat top = the floor of the six V crotches, bowl of radius `dish`
  round the culet), `gallery_radius` 1.08 is now the claw ROOT radius (claws start `root_depth` below the floor, fused
  inside the post), `gallery_drop` 3.1925 (floor ≈ culet level), no `root_flare` (it narrows the crotches),
  `root_fillet` 0.1, `shank.cathedral.merge.rise` 0.3 (low lips: the slim post shows), talon `point_d` 0.86 /
  `taper.tip_d` 0.91. The crotches are gated by `openings.crotch_radius` ≥ 0.15 (floor radius) and
  `openings.crotch_mouth` ≥ 0.5 (rule change 2026-12-21), not `openings.min_gap`. Knob: `gallery_radius` moves the claws
  apart at the floor (0.96 → radius 0.14 fail, 1.08 → 0.19, 1.12 → 0.27, 1.20 → no crotch at all); a higher floor
  (`gallery_drop` down, or `gallery_wire_d` down with the drop unchanged) widens it too; `stem.edge` 0.4 narrows it
  (the rounded rim slopes down where the claws are closer). Keep `gallery_radius − gallery_wire_d/2` ≥ 0.3
  (`GALLERY_HITS_PAVILION`). Volume: OCCT's default integral is off by ~1 % on these trimmed claws; the gate then
  integrates adaptively (note on `stl_step.volume_agree`).
- **ring-03-six-claw v6** (superseded by v7) = v5 below with `shank.cathedral.merge` `{inset 0.02, rise 0.85, flare_top 0.9, lip 1.6}` and `head.gallery_skirt_taper` 0.05: the pedestal is one smooth trumpet, no terrace/crease rings (rise 0.95 drew a new crease at the collar top). A merged, narrower claw base by `root_flare` (`width` 0.65, `gallery_radius` 1.50) fails `openings.min_gap` (V notches 0.22-0.28 mm closing onto the collar ring between separate roots): use `head.stem` (v7) instead.
- **ring-03-six-claw v5** = v4 below with: `shank.cathedral.merge`
  `{inset 0.02, rise 0.75, flare_top 0.75}` (fair shank + collar only: under the head the shank flanks flare like a
  trumpet to the collar outline and their corners rise as plateau lips into the collar wall, so the band sweeps up into
  the head; `inset` < 0 left a scoop and −0.05 failed the body boolean), claws `cross_section.shape: crowned_ridge`
  `ridge` 0.55 (knife-soft ogive crest: one crisp specular line; it thins the measured seat by ~0.02, so `prong_d`
  1.09 / `taper.base_d` 1.15), talon `thickness` 0.92, `taper.tip_d` 0.90, `point_d` 0.84 (tip p10 ≈ 0.84 — margin
  for CI noise of ~±0.01), and `prongs.profile.root_fillet` 0.1 (REAL rolling-ball fillets on the claw/collar edges;
  OCCT applies 0.08 here, ≥ 0.12 fails; `parts.json` claws `derived.root_fillet` says what was applied). Renders use the
  polished-platinum studio (crisp soft boxes + dark horizon). Builder code note: do not edit `_ring_engagement_ext`
  lightly — OCCT maps hash shapes by address, and even edits in branches ring-02 never runs changed its metal.step bytes;
  put new options in helpers (`_root_fillet_solids`, `Shank`) and re-check the delivered rings byte-for-byte.
- **ring-03-six-claw v4** (superseded by v5) = v3 below with: `cross_section.shape: crowned` (soft oval:
  one crest / one highlight up the claw; measured seat ≈ nominal, so `head.prong_d` 1.07 gives seat 1.075), a claw
  tapering continuously root → tip (`taper.base_d` 1.14 → `prong_d` 1.07 → `taper.tip_d` 0.88 → `tip.point_d` 0.82,
  `tip.thickness` 0.90 with `bite` 0.05; tip p10 0.82), `root_flare.width` 0.15 (a wider base needs a narrower flare,
  else `openings.min_gap` at the collar top), talon `length` 0.54 (0.58 → tip p10 0.77 fails), and the shank top
  widened (`shank.width_top` 2.8, `crest_overlap` 0.68) so the shoulders meet the pedestal instead of a drum standing
  on a narrow band. `head.gallery_height` < 0.8 is refused (`GALLERY_COLLAR_LOW`); 0.8 with skirt 0.5 left
  `openings.min_gap` 0.501 between claw roots.
- **Fine six-claw head (Tiffany Setting, no hidden halo) — ring-03-six-claw v3** (v3 = the v2
  recipe below plus `shank.surface: fair` — one doubly periodic C2 B-spline shank, no stepped side highlights — talons
  `tip.style: v_tip` (pointed nose hooking onto the crown; tip p10 ≥ 0.85 measured) with `point_d` 0.80, `length` 0.50,
  `taper.tip_d` 0.95, and the pedestal `gallery_skirt_taper` 0.25 (0.35 left `wall.gallery` at 0.79–0.85, noisy around
  the 0.8 floor). Check surfaces with `render_views` views `zebra` / `zebra_side` / `zebra_hero`):
  `prongs.profile.surface: fair` (one interpolating B-spline per claw: no loft ripple in close-ups), a **V basket**:
  `path.rise: line` with `rise_deg` ≈ 41 (straight claws fanning out of a narrow base along the pavilion, turning upright
  `stem_drop` ≈ 0.45 under the girdle; `rise_deg` must stay below the root→stem chord, else `PRONG_RISE_LINE`),
  `cross_section.shape: cushion` (flat faces; aspect 1.0), `taper.base_d` 1.06, `head.prong_d` 1.10 in Pt950 (measured
  seat 1.06 ≥ 1.05, shaft p10 1.03 ≥ 1.00), a small **flat collar** `gallery_radius` ≈ 1.58 for 6.5 mm,
  `gallery_wire_d` 1.0 × `gallery_height` 0.85, `gallery_drop` 2.95 (collar bottom ≈ the bridge top), standing on a
  **pedestal** `gallery_skirt` 0.55 / `gallery_skirt_taper` 0.35 (a collar hovering < 0.5 mm over the bridge is an
  `openings.min_gap` crevice), `shank.cathedral.crest_overlap` ≈ ch/2 + 0.15, claws flowing into it through
  `root_flare` {width 0.25, depth 0.15, length 0.6} (wider flares make neighbouring roots touch: `openings.min_gap`
  0.23 mm at the collar top). Talon: `tip.style: claw`, `section: round`, `thickness` 0.93, `point_d` 0.95,
  `taper.tip_d` 1.0, `length` 0.42, `bite` 0.07 — `o = thickness/2 − bite` must stay ≥ ≈ 0.395 or the bend starts below
  the girdle middle (`PRONG_TIP_TOO_LOW`); tip p10 0.81 at 0.93 thick (0.90 fails at 0.79). Cathedral rise: thin the
  shoulders (`shank.thickness_shoulder` 1.65) so the band sweeps up into the pedestal.
  The v1 recipe (upright collar 1.15 × 1.2 at r 2.05, knife-edge loft, Hermite rise 82°) still builds unchanged.
  Pavé with 0.8-0.9 mm melee: `drill_frac` 0.65 (light holes ≥ 0.5 mm, else `openings.min_gap` reads the holes).
  Optional `prongs.profile.rail` (`ring` | `tulip`) adds an under-gallery rail.
- **Production intent:** optional `production` block (`shrinkage_pct`, `cast_scaled_stl`, `polish_allowance_mm`);
  build reports `report.json → production` (shrinkage, cast scale, sprue site, longest flow path) and writes
  `out/<id>.cast.stl` when asked; the gate adds `production.*` checks (pending, severity warn). See
  `docs/production-standard.md` for what "commercial-grade" means and what still needs a bench jeweller.
- Renders: hero / front / side / top + `head` close-up, tessellated from `metal.step` with exact normals.

## 4. design.json essentials
Units mm/degrees; frame: finger axis +Y, ring top +Z, origin ring centre. Unknown keys are rejected (strict schema).
Size is stored as **inner circumference mm** (`size.inner_circumference_mm`) plus the claimed `size.declared {system, value}`
— get the number from `ring_size`. Full reference: `docs/spec.md`, `get_schema`, `list_types` (types, blocks, defaults).

## 5. Reading gate failures → typical fixes
| failing rule | usual knob |
|---|---|
| `wall.prong_tip`, `wall.prong_tip_centre`, `wall.prong_shaft_centre`, `wall.prong_seat_section_centre` | `head.prong_d`, `head.tip_d` up; `head.tip_bite` down |
| `wall.prong_shaft` | `head.pavilion_offset` (keep prong outside the pavilion), `head.prong_d` |
| `seat.depth_fraction` | `head.seat_overlap` down (≤ limit × prong_d) |
| `culet.*` | `head.culet_clearance` up |
| `wall.band` | `band.thickness` up |
| `size.matches_declared` | `size.inner_circumference_mm` = `ring_size(...)` value |
| `retention.*` | `head.tip_over_crown`, `head.prongs` |
| `stones.min_spacing` | `hidden_halo.gap`, `pave.gap`, `hidden_halo.drop` (centre↔halo), fewer/smaller melee |
| `melee.girdle_overlap`, `bead.min_diameter` | `pave.bead_d`, `pave.bead_pair_gap`, `hidden_halo.bead_d` / `bead_overlap` |
| `melee.girdle_below_surface` | `pave.girdle_depth`, `hidden_halo.girdle_depth` up |
| `melee.seat_floor` | `pave.drill_depth` / `drill_frac` down, `shank.thickness_*` up, `hidden_halo.rail_thickness` up |
| `melee.outside_wall` | `pave.d_start`/`d_end` down or `shank.width_*` up |
| `wall.halo_rail` | `hidden_halo.rail_top: "open"` (no skin over the seats), `hidden_halo.rail_bottom_margin` ≥ 0.85 with `head.gallery_drop` up (then `pave.start_deg` up if `openings.min_gap` fails at the first pavé beads) |
| `shank.*`, `wall.cathedral` | `shank.width_*`, `shank.thickness_*`, `shank.bridge_thickness`, `shank.cathedral.*` |
| `openings.crotch_radius` (V crotch between fused claws, `head.stem`) | `head.gallery_radius` up (claws further apart at the floor), floor higher (`head.gallery_drop` down), `head.stem.edge` down; `measured.crotches` lists each crotch with its tightest floor point |
| `openings.crotch_mouth` | the V opens too slowly: `head.gallery_radius` up or `prongs.profile.taper.base_d` down |
| `openings.min_gap` | read the note (`narrowest: … from <part> at [x,y,z]`): pavé → `pave.end_deg` / `start_deg`, `pave.gap`, `pave.bead_sink`; claw/gallery crevice → `prongs.profile.path.rise_deg` up, `head.prong_rotation_deg` 30; claw nose → `tip.style: v_tip` |
| `wall.band` at a pavé shoulder (note: facing ±y) | `shank.width_shoulder` up or `pave.d_start`/`d_end` down: keep (width − stone) / 2 ≳ 0.75 mm |
| `wall.prong_tip_centre` with a shaped claw | `prongs.profile.tip.section: round` (no ridge on the tongue), `tip.style: claw` (domed nose, not a needle), `tip.point_d`, `tip.thickness` up; `production.pt_claw_seat_section` (warn) → `head.prong_d` ≥ 1.05 in Pt |
| build `METAL_NOT_ONE_SOLID` with loose pieces | the message lists each loose piece's volume and centre: a claw-sized piece at the head = claw not fused to the gallery (move `head.gallery_radius`/`gallery_drop` or `shank.cathedral.crest_overlap` a little); bead-sized = floating bead |
| build `PRONG_RISE_LINE` | `prongs.profile.path.rise_deg` down (below the root→stem chord angle) or `head.gallery_drop` up |
| zebra / close-up shows wavy reflections on claws | `prongs.profile.surface: fair` |
| close-up: a claw's front reads as two ridges / two stacked tubes | `prongs.profile.cross_section.shape: crowned` (check `zebra_side`: nested U stripes = one crest) |
| close-up: the collar reads as a drum standing on the band | `shank.cathedral.merge` (fair shank + collar) |
| close-up: claws read as soft rubbery tubes | `cross_section.shape: crowned_ridge` (`ridge` 0.5-0.6), then `head.prong_d` up for the seat margin |
| crease line where the claws leave the collar | `prongs.profile.root_fillet` 0.08-0.1 (with `root_flare`) |
| close-up: the claws stand on a collar ring / pedestal wider than the claw cluster (Tiffany: one slim fused stem) | `head.stem` (v7 recipe) |
| build `PRONG_SPINE_ANGLE` | `prongs.profile.path.rise_deg` must lie below the root→stem chord (and the spine must reach the stem start): `rise_deg` down, or `head.gallery_drop` up / `culet_clearance` up for a steeper chord |
| build `PRONG_SPINE_TIGHT` | the one-arc spine bends tighter than 0.6 × the section depth: `rise_deg` closer to the chord, or a taller setting (`culet_clearance`, `gallery_height`) for a longer arc |
| build `STEM_TOP_STEEP` | the `head.stem.top_deg` floor cone reaches the post bottom: `top_deg` down or `head.gallery_height` up |
| close-up: a flat plate at the bottom of the V crotch between fused claws | `head.stem.top_deg` 25-35 (cone floor, v8) |
| close-up: the stem is a plain cylinder / peg with a hard rim, claws standing on it (Tiffany: claws run down the stem as ribs, fluted stem) | `prongs.profile.path.rise: s_spine` (`rise_deg` 80-85, deep root: `head.stem.root_depth` 1.5-2, `head.gallery_radius` ≈ 1.0) + `head.stem.flute` (v9 recipe) |
| build `STEM_FLUTE_NEEDS_TOP` / `STEM_FLUTE_LONG` | `head.stem.flute` needs `head.stem.top_deg`; shorten `flute.length` or raise `head.gallery_height` |
| close-up: the stem is hidden by the shoulders (Tiffany: a slim round post rises out of low shoulders) | v10 recipe: `merge.rise` 0.3, `crest_overlap` 0.35, `width_top` 2.8, `stem.root_depth` ≈ 1.6, `flute.top` 0.1 |
| `wall.gallery` / claw walls thin beside `head.stem.flute` grooves | the rib waist between two flutes is `flute.floor` − `flute.radius`: keep it ≥ 0.9 (floor up or radius down) |
| `openings.crotch_radius` on s_spine claws (slit where two ribs meet) | the core post must fill the slit: `gallery_wire_d` up (core r ≈ 1.45), crotch floor higher (`gallery_drop` down) where the claws are ≥ 0.4 apart, flute ball at the floor (`flute.top` ≈ −0.1) |
| build `STEM_NEEDS_COLLAR` / `STEM_ROOT_HIGH` | `head.stem` needs `head.gallery_height`, `prongs.profile`, no hidden halo; `stem.root_depth` > 0.05 |
| build `SHANK_MERGE_UNSUPPORTED` / `PRONG_FILLET_NEEDS_COLLAR` | set `head.gallery_height` (+ `shank.surface: fair` for merge), no hidden halo |
| close-up shows stepped / saw-toothed highlights on the shank sides, or a seam under the head | `shank.surface: fair` (check with `render_views` `zebra_hero`) |
| build `SHANK_FAIR_INVALID` | make `shank.thickness_*` / `width_*` changes more gradual, or `shank.surface: loft` |
| build `BODY_BOOLEAN_FAILED` | OCCT failed shank + gallery: change `shank.cathedral.crest_overlap` or `shank.section_exponent` slightly |
| `production.*` (warn) | `production.polish_allowance_mm`, thicker walls; `production.shrinkage_pct` / `cast_scaled_stl` to declare compensation |
Rule details and measurement method: `docs/gate.md`.

## 6. Handling annotations (human notes from the workbench / any glTF viewer)
Annotation files: `designs/<id>/annotations/*.json` (format `docs/annotations.md`): points or circles on `preview.glb` with a note.
1. `resolve_annotations` with the file. Check `warnings` (`BUILD_STALE`, `ANNOTATION_ON_OLD_BUILD`) — rebuild first if stale.
2. Per item: interpret the note ("thicker", "lower", "太细了"…) as a change of `spec.primary_path` (or a secondary path), staying
   within `limits`. Respect `scope_note`: prong params move all prongs.
3. `patch_design` → `build(fast)` → `gate`; iterate until `ok`. Re-run `resolve_annotations` on the same file to confirm the local
   measurement moved; `diff_builds` for the before/after.
4. Report per annotation: what you changed (path before→after), measured effect, final gate verdict. If a note asks for
   something the gate forbids, keep the design gated and explain the conflict; never weaken rules.
5. Commit only if your instruction says so (`commit_design` enforces the gate anyway).

## 7. Don'ts
- Don't edit `rules/`, `jkit/tables/` thresholds, or `out/` files by hand. `out/` is derived.
- Don't claim success without a gate result from this session's build.
- Don't put secrets in files; API keys live only in environment variables.
