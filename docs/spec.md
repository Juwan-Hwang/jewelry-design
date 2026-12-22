# design.json schema (ring.solitaire, ring.engagement)

Units mm, degrees. jkit frame: finger axis +Y, ring top +Z, origin ring centre. Machine-readable, strict schema:
`jkit/schema/design.schema.json` (tool `get_schema`; `write_design` / `patch_design` / `build` reject specs that fail it,
including unknown keys — free text goes in `intent` / `notes`). Defaults shown are builder defaults.

```jsonc
{
  "id": "ring-01-solitaire",            // == directory name; output STL is out/<id>.stl
  "type": "ring.solitaire",             // jkit types
  "intent": "free text",
  "metal": "au750_white",               // key of jkit/tables/metals.json: au750_white|au750_yellow|au750_rose|pt950|ag925
  "size": {
    "inner_circumference_mm": 50.9,     // CANONICAL (ISO 8653). If absent, derived from "declared" / legacy {system,value}
    "declared": {"system": "hk", "value": 12}   // hk|cn|jp (Chow Sang Sang), us|uk|au (kerf), eu|iso|circ (mm circ), mm (ID)
  },
  "band":  {"width": 2.0, "thickness": 1.7, "edge_fillet": 0.5},
  "stone": {"cut": "round_brilliant", "material": "diamond",   // material = key in jkit/tables/gems_loupewise.json
            "carat": 1.0,                // -> diameter via chart, or give "diameter" (mm) directly
            "diameter": null},
  "head": {
    "prongs": 4, "prong_d": 1.0, "prong_rotation_deg": 45,
    "seat_overlap": 0.3,        // radial bite of the girdle bearing into the prong
    "culet_clearance": 0.3,     // culet height above band top (ring rail)
    "tip_over_crown": 0.45,     // tip height as fraction of crown height
    "tip_d": null,              // bead diameter at tip (default prong_d); last segment is a cone prong_d -> tip_d
    "tip_bite": null,           // null = v1 placement (0.12 mm horizontal rule); else bead penetrates crown by this along crown normal
    "pavilion_offset": null,    // null = v1 path; else prong centre & gallery rail this far (horizontal) outside the pavilion,
                                //   then the prong drops vertically under the seat so only the bearing notch cuts it
    "gallery": true, "gallery_wire_d": 0.9
  },
  "notes": {"v1_gate": "...", "v2_fixes": "..."}   // free-form history; gate results live in gate*.json
}
```
Named parts (glb nodes / parts.json): `band`, `prong[i]` (anchors root, gallery, [seat_low], seat_bottom, seat_top, tip), `gallery`, `stone[0]`.
Spec values are inputs only; **the gate never reads them as evidence** (except `size.declared`, `stone.carat`,
`stone.material`, `metal`, `type`, which define what is being claimed).

## ring.engagement
Discover blocks, builder defaults, part families and an example with the tool **`list_types`** (`jkit list_types --json '{}'`).
Blocks: `stone` (required, as above), `shank`, `head`, `hidden_halo`, `pave` (all optional; omitted keys take the builder
default; omit `hidden_halo` / `pave` to leave them off). A block of another type (e.g. `band`) is rejected with
`allowed_blocks` and a hint. Shank angles θ are measured from +Z (top, under the head) towards +X; 180° = back.

```jsonc
{
  "id": "ring-02-cathedral-halo", "type": "ring.engagement", "metal": "pt950",
  "size": {"inner_circumference_mm": 50.9, "declared": {"system": "hk", "value": 12}},
  "stone": {"cut": "round_brilliant", "material": "diamond", "carat": 1.0},
  "shank": {
    "profile": "cathedral",
    "width_top": 2.3, "width_shoulder": 2.5, "width_back": 1.9,   // finger-axis width at θ=0 / shoulder / 180° (taper)
    "thickness_shoulder": 2.0, "thickness_back": 1.7,            // radial thickness
    "bridge_thickness": 1.5,       // radial metal under the culet (θ = 0)
    "shoulder_deg": 48,            // where the shoulder section sits
    "comfort_fit": 0.22,           // dome depth of the inner surface (mm)
    "section_exponent": 4.0,       // superellipse exponent of the sections (higher = squarer)
    "cathedral": {"crest_overlap": 0.25, "sweep": 2.2,           // arch crest under the gallery ring; sweep of the rise
                  "merge": null},  // v5: shoulders sweeping up into the collar (fair shank + collar only), see below
    "surface": "loft"              // "loft" (default) | "fair": see below
  },
  "head": {                        // as ring.solitaire plus:
    "prongs": 6, "prong_d": 1.05, "tip_d": 1.2, "tip_bite": 0.1, "prong_rotation_deg": 30,
    "seat_overlap": 0.15, "culet_clearance": 0.65, "tip_over_crown": 0.45, "pavilion_offset": null,
    "gallery_wire_d": 0.9,
    "gallery_radius": 2.6,         // lower gallery ring radius (sits on the arch crests)
    "gallery_drop": 2.25,          // gallery ring depth below the girdle
    "gallery_height": null,        // collar gallery: ring gallery_wire_d (radial) x gallery_height, fully rounded,
                                   // bottom where the wire's bottom would be; upright when >= gallery_wire_d, flat
                                   // (wider than tall) when lower (GALLERY_COLLAR_LOW if < 0.8, wall.gallery); shaped
                                   // claws grow out of its top. null = round wire (torus)
    "gallery_skirt": null,         // collar only: the collar continues straight down this many mm as a tube of the
                                   // same wall (a pedestal standing in the shank) instead of hovering over the bridge
    "gallery_skirt_taper": null,   // skirt only: its outer wall narrows by this many mm on one smooth S (goblet foot)
    "stem": null                   // fused stem (v7, Tiffany): {"dish": 0.6, "root_depth": 0.5, "edge": 0.25}. The
                                   // collar becomes a SOLID post (outline gallery_radius + gallery_wire_d/2, skirt and
                                   // taper as above) whose flat top (outer edge rounded `edge`) is the floor of the V
                                   // crotches between the claws, with a spherical bowl of radius `dish` cut round the
                                   // culet (culet clearance = dish); the claws start `root_depth` below that floor at
                                   // radius gallery_radius, fused to each other inside the post and separating above it.
                                   // gallery_radius is then the claw ROOT radius (keep gallery_radius - wire/2 >= 0.3:
                                   // GALLERY_HITS_PAVILION). Needs gallery_height + prongs.profile, no hidden halo
                                   // (STEM_NEEDS_COLLAR). The crotches are gated by openings.crotch_radius / _mouth.
                                   // Optional (v8): "top_deg" — the floor is a CONE falling outward at this angle
                                   // instead of flat (between two claws it reads as a V trough running down into the
                                   // stem; height kept at the root radius gallery_radius; rim rounded tangent to cone
                                   // and wall; STEM_TOP_STEEP if the cone reaches the post bottom); "neck" (with
                                   // top_deg) — the wall narrows by `neck` mm towards the post bottom on one S (trumpet
                                   // stem; pair with shank.cathedral.merge.inset >= neck). Absent = v7 flat top.
                                   // Optional (v9, with top_deg): "flute" {"radius": 0.3, "floor": 1.2, "length": 1.6,
                                   // "top": -0.1, "floor_bottom": null} — one ball-ended cylindrical flute per gap
                                   // between two claws, cut from the fused stem (core + claws, after the root fillets):
                                   // groove floor `floor` mm from the axis at the ball centre (crotch floor height +
                                   // `top`), running down `length` mm to `floor_bottom` (null: the core wall, so the
                                   // groove fades out tangentially). With s_spine claws the V crotch runs on down the
                                   // stem as a concave groove of floor radius `radius`. Keep `floor` - `radius` (the
                                   // rib waist between two flutes) >= 0.9 (wall.gallery / claw walls).
                                   // STEM_FLUTE_NEEDS_TOP (no top_deg), STEM_FLUTE_LONG (runs past the post bottom).
  },
  // shank.cathedral.merge (v5, needs shank.surface "fair" + head.gallery_height, no hidden halo; else
  // SHANK_MERGE_UNSUPPORTED): {"inset": 0.04, "rise": 0.7, "flare_exp": 2.0, "flare_top": 0.6, "lip": 0.9,
  // "row_deg": 1.0, "nsec": 72}. Under the head the shank's flanks flare out like a trumpet (from the finger side up to
  // flare_top of the section height, curvature flare_exp) to the collar's outline in plan view, |y| = sqrt(ro² − x²) −
  // inset, and their outer corners rise as plateau lips `lip` mm wide whose tops stand `rise` mm above the collar
  // bottom (below the collar top), their inner slopes buried in the collar wall: the band sweeps up into the head and
  // no drum stands on a narrow band. inset > 0 (flank inside the collar wall; 0.01-0.04 fuse in OCCT); inset < 0 put the
  // lips outside the collar and left a scoop between lip top and collar wall (and -0.05 failed the body boolean).
  // The centreline (pavé, crest) is untouched; specs without merge build byte-identically.
  "hidden_halo": {                 // melee ring on a short rail just under the centre girdle
    "stone_d": 1.35, "count": 12,  // count must be a multiple of head.prongs (HALO_COUNT)
    "gap": 0.2, "min_gap": 0.15,   // girdle-to-girdle
    "drop": 1.15,                  // halo girdle below the centre girdle
    "girdle_depth": 0.05,          // halo girdle below the rail top
    "rail_thickness": 0.9, "rail_face_overlap": 0.15, "rail_top_margin": 0.08,
    "bead_d": 0.5, "bead_offset": null, "bead_overlap": 0.17, "tilt_deg": 0,
    "rail_top": "lip",             // lip (legacy: rail_top_margin above the upper girdle edge = a 0.07-0.12 mm skin
                                   // over every seat, fails wall.halo_rail) | open (rail top at the halo girdle
                                   // centreline: seats open upward, upper beads hold the stones, no skin)
    "rail_bottom_margin": 0.12     // metal under the lowest seat edge before the skirt tapers onto the gallery ring;
                                   // >= 0.85 for wall.halo_rail. Needs head.gallery_drop - drop >= stone_d/2 + margin
                                   // + 0.1 (else HALO_RAIL_FOOT). Either key routes the build to the extended builder;
                                   // without them a spec builds byte-identically to before.
  },
  "pave": {                        // bead-set stones along the shoulders, graduated d_start -> d_end
    "start_deg": 20, "end_deg": 62, "d_start": 1.3, "d_end": 1.1, "stones": null,   // null = as many as fit
    "gap": 0.2, "girdle_depth": 0.1,
    "bead_d": 0.55, "bead_overlap": 0.17, "bead_pair_gap": -0.1, "bead_sink": 0.08, // beads shared between neighbours
    "drill_frac": 0.45, "drill_depth": 0.3,   // drilled divot under each seat (light, cleaning)
    "sides": 2
  }
}
```
Impossible layouts fail the build with a code instead of an exception: `HALO_COUNT`, `HALO_GAP`, `HALO_DOES_NOT_FIT`,
`HALO_PRONG_OVERLAP`, `HALO_UNDER_PRONG`, `HALO_HITS_PAVILION`, `HALO_RAIL_FOOT`, `HALO_RAIL_TOP`, `HALO_BEAD_OVERLAP`, `PAVE_EMPTY`,
`PAVE_TOO_WIDE`, `PAVE_BEAD_OVERLAP`, `GALLERY_HITS_PAVILION`, `ARCH_OUT_OF_RANGE`, `SHANK_LOFT_INVALID`,
`METAL_NOT_ONE_SOLID` (each with `message` and `hint`).

A rail that passes wall.halo_rail on the ring-02 layout (stone_d 1.3, drop 1.45): `rail_top: "open"`,
`rail_bottom_margin: 0.85`, `head.gallery_drop: 3.1` (the lower gallery moves the arch crests down, so `pave.start_deg`
23 keeps the first pavé beads 0.5 mm clear of the gallery ring) — gate 281/281, rail worst 1 mm region p10 1.199 mm.

Named parts: `shank`, `cathedral[0..1]`, `prong[i]`, `gallery`, `halo_rail`, `bead[i]`, `stone[0]` (centre), `halo[i]`,
`pave_stone[i]`. Outputs: `stone_0.stl` (centre) + `melee.stl` (all melee); `report.json.stone_frames` (d, centre,
axis per stone) and `meta.stone_schedule` (the drawing's stone table).

## prongs (shaped claws; ring.solitaire and ring.engagement)
Leave the block out and claws are the legacy round wire (cylinders + sphere joints, ball tips): every existing spec
builds byte-identically. With `prongs.profile` each claw is ONE smooth loft (`jkit/prongs.py`, OCCT ThruSections) through
cross-sections set perpendicular to a C1 centreline: root (in the gallery ring / band) → rise curve → straight stem
through the seat → bend over the crown → tip. `head.prong_d` stays the width through the seat, `head.seat_overlap` the
bearing bite (measured on the inner face whatever the section depth), `head.prongs` / `prong_rotation_deg` the layout.

```jsonc
"prongs": {"profile": {
  "taper":         {"base_d": null, "tip_d": null, "ease": 1.6},   // width at the root / where the claw lies on the crown
  "path":          {"rise_deg": 45, "splay_deg": 0, "bend_radius": 0.45, "pavilion_clearance": 0.2, "stem_drop": null},
  "cross_section": {"shape": "round", "aspect": 1.0, "ridge": 0.5},  // round | oval | knife_edge | tapered_square
  "tip":           {"style": "claw", "length": 0.8, "thickness": 1.12, "point_d": 1.0, "bite": 0.05, "section": "auto"},
                   //  ball (sphere head.tip_d) | claw (eagle, rounded point) | v_tip (ridged, pointed) | flat_tab
  "split":         {"gap": 0.6, "twin_d": null, "below_girdle": 0.35, "widen": 0.35},   // optional double claw
  "rail":          {"style": "tulip", "drop": 0.9, "wire_d": 0.8, "sag": 0.45}            // optional upper gallery
}}
```
- **taper**: `base_d` > `prong_d` flares the claw at its root, < thins it; `ease` shapes the transition. Beside a hidden
  halo the stem keeps `prong_d` (the halo layout and rail are built on it), so `base_d` has no effect there.
- **path**: the claw leaves its root at `rise_deg`, lowered automatically towards the chord when the rise would be too
  tight to sweep (radius of curvature < 0.6 × section depth); with no room at all (a hidden halo keeps the stem vertical
  almost down to the gallery ring) a straight round foot + knee joins root and stem. `bend_radius` is raised to ≥ 0.55 ×
  the claw thickness so the loft cannot fold; the bend may start in the upper half of the girdle band.
  `stem_drop` (mm below the girdle bottom, default `head.prong_d + head.seat_overlap`) is where the straight stem
  starts: a small value (≈ 0.45) with a small, low gallery and `rise_deg` ≈ 80 gives the fanned Tiffany-style head —
  each claw leaves the gallery almost vertically and sweeps outward along the pavilion to the seat (not with a hidden
  halo: `PRONG_STEM_DROP_WITH_HALO`). Without a hidden halo the claw starts at the gallery wire's centre (+ 1/8 wire).
- **cross_section**: width = tangential (seen from the front of a prong), depth = width × `aspect` radial. `knife_edge`
  = elliptical inside, flanks meeting in a ridge on the outer face, continued over a `v_tip`.
- **tip**: claw-type tips lie on the crown: the tongue runs `length` mm along the crown from the girdle edge, dipping
  5° towards its point (it bites `bite` mm at its end; the stone cutter seats it), then a nose (round for `claw`, pointed
  ogive for `v_tip`, blunt for `flat_tab`) lifts 0.15 mm off the crown to an apex. `thickness` is normal to the crown
  before the notch; for a centre stone ≥ 0.9 ct the gate wants ≥ 1.0 mm measured in the shaft and the uncut seat section and ≥ 0.8 mm in the tip (`wall.prong_shaft_centre`, `wall.prong_seat_section_centre`, `wall.prong_tip_centre`), so keep
  `thickness` ≈ 1.15 × `point_d` and `point_d` ≥ 0.85 there. `section: round` makes the tongue round/elliptical
  (`point_d` × `thickness`) whatever the stem section — a knife-edge stem ending in a talon — and with `style: claw` the
  nose is a dome closing on the tongue's axis (no lift: the lifted nose folded into 0.02 mm crevices). A ridged tongue
  reads as thin chords near its ridge.
- **surface** (`"loft"` default | `"fair"`): `fair` builds each claw as ONE tensor-product B-spline
  (`jkit/fairclaw.py`) that interpolates a smooth section grid — centreline smoothed to C4 (quintic smoothing spline,
  ≤ ~0.01 mm from the piecewise path), width / depth / section-shape laws smoothed to C2 (Gaussian, σ 0.16 mm), rows
  every 0.07 mm, periodic cubic around and natural cubic along, two planar caps. The loft's approximation oscillates
  between its ~0.2 mm sections and reads as wavy reflections on polished flanks; the fair surface does not (zebra
  renders run continuous). With `fair` the `knife_edge` crest is round (an ogive, radius (1 − 0.8 (1 − ridge))² of the
  half width) instead of a corner. Split claws keep the loft. Errors `PRONG_FAIR_FAILED`, `PRONG_FAIR_INVALID`.
- **cross_section.shape `cushion`**: softly squared (superellipse exponent 3), outer face 8 % narrower than the inner —
  a flat-faced Tiffany claw. Its flat flanks keep the ray-wall chords near the full width, so the shaft rule passes at
  a smaller nominal than an elliptical section.
- **cross_section.shape `crowned`** (soft oval, ring-03 v4): the outer, visible half is a plain half-ellipse — one crest
  and one highlight running up the claw (a cushion's flat face between two rounded corners reads as two ridges in a
  close-up) — and the inner half facing the stone a soft superellipse (exponent 2.5), so the bearing face stays full.
  Its flank chords measure close to the full width: seat section ≈ the nominal `head.prong_d`.
- **path.rise `"line"`** (+ optional `path.turn_radius`): the claw rises from its root in a STRAIGHT line at `rise_deg`
  and turns upright into the stem on one arc (radius ≥ 0.6 × section depth) just under the girdle — the Tiffany V
  basket: straight claws fanning out of a narrow base along the pavilion. `rise_deg` must be below the root→stem chord
  angle (`PRONG_RISE_LINE` otherwise). Default `"curve"` = the Hermite rise above.
- **path.rise `"spine"`** (ring-03 v8, tall Tiffany head): ONE continuous arc from the root to the stem start — no
  straight run, no knee. The tangent leaves the root at `rise_deg` and its elevation grows to the stem direction as
  smootherstep(u^bias) along the arc (zero curvature at both ends: G2 into the root and the straight stem); `bias` is
  solved so the arc ends exactly at the stem start (bias > 1 gathers the curvature towards the top). `rise_deg` must lie
  below the root→stem chord (`PRONG_SPINE_ANGLE`); a spine tighter than 0.6 × the section depth is refused
  (`PRONG_SPINE_TIGHT`). The claw's length comes from the setting height: raise the stone (`head.culet_clearance`)
  and lower the stem floor below the culet for long, gently curved claws.
- **path.rise `"s_spine"`** (ring-03 v9, fluted stem): ONE S from a DEEP root to the stem start. The tangent leaves the
  root steeply at `rise_deg` (ABOVE the root→stem chord, e.g. 80-85°), flattens through the middle and steepens again
  to the stem direction: elevation = rise_deg + (stem − rise_deg)·smootherstep(u) − D·sin²(πu), the dip D solved so the
  S ends at the stem start (zero curvature at both ends). With `head.stem` and a root inside the shank
  (`head.stem.root_depth` 1.5-2, `head.gallery_radius` ≈ 1.0) the lower claw runs up the stem as a rib: the stem is the
  six claws, narrowest at the bottom. `PRONG_SPINE_ANGLE` when the chord is not below both end directions. Fair claws
  on an s_spine fit their centreline through the tongue continued 0.5 mm straight on (a long S made the smoothing
  spline's end tangent, and with it the talon nose, swing by up to 50°; other rises are unchanged).
- **root_flare** `{width, depth, length}` (needs `surface: fair` and a collar gallery): width and depth grow by
  (1 − y/length)³ × the amounts as the claw comes down to the collar top (y = height above it): a G2 fillet-like flare
  into the collar (true OCCT fillets on the FINAL body failed at every radius tried; v5 `root_fillet` fillets collar + claws before the body boolean). Keep the
  flared roots ≥ 0.5 mm apart (`openings.min_gap` reads the V between neighbours).
- **cross_section.shape `crowned_ridge`** (ring-03 v5): `crowned` whose outer half is an ogive
  b = cos t (1 − a sin t), a = 0.8 (1 − `ridge`): a knife-soft crest (round, radius (1 − a)² half widths) that draws ONE
  crisp specular line up each claw in a polished close-up. `ridge` 1 = plain `crowned`. It thins the measured seat
  section (ring-03: ridge 0.55 → seat −0.024 mm at the same `prong_d`; raise `head.prong_d` to keep the Pt 1.05 margin).
- **root_fillet** (mm, needs a collar gallery, no hidden halo): REAL rolling-ball fillets where the claws leave the
  collar. The collar and the seated claws are fused first (simple solids), every claw-face/collar-face edge near the
  collar top is filleted (`BRepFilletAPI_MakeFillet`), retried at 0.8 / 0.6 / 0.5 × the radius; if every attempt fails
  the head is used unfilleted. `report.json → meta.claw_root_fillet` = `{asked, applied, edges}`. ring-03: 0.10 mm
  succeeds on all 54 edges; ≥ 0.12 fails in OCCT (the B-spline claw meets the collar's plane + torus top in ~9 edges
  per claw). Combine with `root_flare` (the flare carries the large-scale blend, the fillet removes the crease).
- **split** (double claw): the stem widens over `widen` mm into a stadium and two parallel twins (`twin_d` wide, `gap`
  apart — a sawn slot) rise from `below_girdle` under the girdle, each with its own claw: parts `prong[2i]`, `prong[2i+1]`
  (each carries half of the shared stem). With a hidden halo the widening must stay above the halo rail
  (`PRONG_SPLIT_IN_HALO`).
- **rail**: an upper gallery wire through every claw, part `gallery[1]` (gate `wall.gallery`); `tulip` sags between the
  claws (one sweep per span, each ending just inside the claws). Not with a hidden halo (`PRONG_RAIL_WITH_HALO`: the halo rail is the basket).

Build errors (with `hint`): `PRONG_HITS_PAVILION`, `PRONG_PATH_TOO_TIGHT`, `PRONG_TIP_TOO_LOW`, `PRONG_TIP_TOO_SHORT`,
`PRONG_SPLAY_WITH_HALO`, `PRONG_SPLIT_BALL`, `PRONG_SPLIT_TOO_LOW`, `PRONG_SPLIT_IN_HALO`, `PRONG_RAIL_WITH_HALO`,
`PRONG_RAIL_HITS_PAVILION`, `PRONG_RAIL_INVALID`, `PRONG_LOFT_FAILED`, `PRONG_LOFT_INVALID`, `PRONG_SEAT_FAILED`,
`PRONG_SECTION_UNKNOWN`. Each claw is seated (cut by the stones it touches) on its own before it is fused; an OCCT
boolean that comes back invalid is retried with the same claw lofted through a different number of section points
(identical to ~0.01 mm) before `PRONG_SEAT_FAILED`. `parts.json` → `prong[i].derived.centreline` records each claw's
centreline (the gate's section profile uses it).

## production (optional, both types)
```jsonc
"production": {"shrinkage_pct": null, "cast_scaled_stl": false, "polish_allowance_mm": 0.1}
```
No geometry the gate measures changes. `shrinkage_pct` null = the metal's table value (`jkit/tables/metals.json`, Pt950
1.8 %); `cast_scaled_stl` writes `out/<id>.cast.stl` scaled about the ring centre by 1 / (1 − shrinkage);
`polish_allowance_mm` feeds the gate's `production.post_polish_wall`. `report.json → production` lists the shrinkage in
force, the cast scale, the suggested main sprue site and the longest flow path from it. See `docs/production-standard.md`.

### shank.surface
- `"loft"` (default, unchanged since v1): two mirrored ThruSections lofts through superellipse sections every 2.5° near
  the head and 14° beyond, fused on the YZ plane; outline r_out(θ) and width w(θ) are PCHIP (C1). The loft's
  approximation between sections and the curvature jumps at the PCHIP knots read as stepped side highlights in a
  close-up, and the mirror fuse leaves a seam under the head.
- `"fair"`: ONE doubly periodic bicubic B-spline that interpolates the analytic superellipse + comfort-dome section
  every 2° around the whole ring (48 points of equal arc length per section, from the finger side). r_out and w are
  smoothed (Gaussian σ 1.2°, ≈ 0.2 mm) into periodic C2 cubic splines, so the surface is C2 everywhere (no mirror seam,
  no section steps; zebra stripes run continuous). The smoothing rounds the arch crest by ≤ 0.05 mm (it is buried in
  the gallery/pedestal) and moves the outline elsewhere by < 0.01 mm; pavé, bridge and every gate measurement use the
  smoothed laws. The closed face is split into 4 patches (OCCT booleans on one face closed in both directions returned
  inverted solids), and the face-merging `clean()` is kept only when the result stays valid. Error
  `SHANK_FAIR_INVALID`. Any design without the key builds byte-identically to before.

## Outputs and reproducibility
Two builds of the same spec give byte-identical STEP, STL, GLB, parts.json, drawing and renders (`report.json` keeps
timings). STEP headers carry the design name and `SOURCE_DATE_EPOCH` (default 2000-01-01); the assembly colour block is
written in canonical order. Renders (`out/renders/hero|front|side|top|head.png`, hero 1200 px, head close-up 1000 px,
others 900 px) are presentation images: the metal is `metal.step` tessellated finely with exact surface normals
(`render.brep_mesh`) and lit by a camera-relative product-shot studio; faceted render-only brilliants are traced for
refraction/fire; the gate never reads them. Designs with a fair surface (`shank.surface` or `prongs.profile.surface`
`fair`) have their large B-spline faces (≥ 4 mm²) tessellated at 0.03 rad instead of 0.1 rad for the renders (at 0.1 rad
the shank's triangles run ~1 mm along the ring and interpolating the exact normals between them draws saw-toothed
highlight edges); other designs render exactly as before.
`render_views` without `size` reproduces them; with `size` it writes a scratch preview to `.jkit/renders/<id>/<size>/`.
Diagnostic **zebra** views (`render_views` views `zebra` = head close-up, `zebra_side`, `zebra_hero`, `zebra_front`;
`render.render_zebra`): the metal only, shaded by the reflection of horizontal stripes — continuous, evenly spaced
stripes = a smooth (G2) surface; kinked stripes = curvature jumps; broken stripes = tangent breaks; islands / wobble =
loft ripple. Never a deliverable: always written to `.jkit/renders/<id>/zebra/`.

