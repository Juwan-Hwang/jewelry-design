# Design log — ring-03-six-claw (Tiffany Setting six-claw), v1 → v2 → v3

Bar set by the owner (2026-12-20): Tiffany-level fine jewellery in close-up, "持续做，不要停，直到达到要求".
Reference photos (Tiffany & Co. product shots of The Tiffany® Setting in platinum, item 40318056; Gleim the Jeweler
pre-owned 2.41 ct Tiffany platinum six-prong; New York Jewelers Chicago Tiffany 0.45 ct mounting):
https://media.tiffany.com/is/image/tco/40318056_RG_ALT3X1 (side), https://media.tiffany.com/is/image/tco/40318056_RG_MAIN1X1,
https://gleimjewelers.com/products/tiffany-co-2-41ct-i-vs2-diamond-engagement-ring-platinum-six-prong-setting,
https://nyjchicago.com/product/11411/tiffany-co-solitaire-mounting-in-platinum-11445/11445.

What the reference shows (side close-up, 2000 px): six straight claws fan out of a NARROW base under the culet in a V
basket, roughly parallel to the pavilion, turning upright only just under the girdle; flat-faced claws with crisp edge
highlights; neighbouring claws almost touch at the base and flow into a small round collar standing on a knife-edge
shank; short hooked tips low on the crown; clean continuous reflections.

Scratch builds: `.jkit/r4/<name>/` (not committed). Head-only lab (`collar + claws`, 3–5 s) with a zebra render
(reflection of horizontal stripes: ripples show as islands / wobbling stripes).

| round | change | gate | self-critique (head close-up, side, hero; vs the reference) |
|---|---|---|---|
| v1 (b561cfd) | knife-edge ThruSections loft, Hermite rise 82° from an upright collar 1.15 × 1.2 mm at r 2.05 | pass 209 | Collar reads as a heavy ring; claws thick side-on (1.17 deep); roots bulge out of the collar; zebra shows islands / wobble along every claw flank (loft approximation between 0.15–0.22 mm sections) and on the nose: the wavy reflections and the tip blemish. Silhouette is a wide U bowl, not Tiffany's V. |
| f1 | same claws, `surface: fair` (one interpolating B-spline per claw, C4 centreline, C2 laws) | – (lab) | Zebra stripes now continuous along every claw, dome nose concentric: ripple and tip blemish gone. Shape unchanged, still heavy. |
| f2–f3 | flat collar 1.2 × 0.85 at r 1.5 (narrow base), rise 50°, root flare 0.5 × 0.15 | – (lab) | V basket appears; but the Hermite rise is a bowl (curvature spread over the whole rise); flares wide enough that neighbouring roots touch. OCCT fillets on the claw/collar edges failed at 0.06–0.25 mm (48 intersection edges) → flare instead. |
| f4–f5 | `path.rise: line` 41° (straight rise + one turn under the girdle), `cushion` section, talon 0.95 thick | – (lab) | Straight diagonal claws like the reference; flat faces with edge highlights read Tiffany-like. Square talon (f4) looked blocky → round talon (f5). |
| g1 | full ring | fail: shaft 0.995 < 1.00 (cushion 1.02 base), openings 0.23 mm (flares touching; collar 0.2 mm over the bridge) | fixes: prong_d 1.09 / base 1.06, flare 0.25, collar lower |
| g2 | collar dropped onto the bridge | fail: openings 0.005 mm (collar rounding tangent to the bridge), Pt seat warn 1.049 | collar must stand IN the shank, not touch it |
| g3 | `gallery_skirt` 0.7 (pedestal), prong_d 1.10 | **pass 209** | first passing v2 candidate. Pedestal reads as a pipe stub on the band; talons knob-like. |
| g4 | goblet foot (`gallery_skirt_taper` 0.5), talon 0.86/0.90 thick | fail `PRONG_TIP_TOO_LOW` (0.86), tip p10 0.79 (0.90) | talon thickness floor ≈ 0.93 with bite 0.07 |
| g5 | smooth S goblet, r 1.58 (openings 0.484 → pass) | pass 209, no warns | Close-up: clean V basket, continuous reflections. Pedestal "ears" beside the shank still heavy (collar 1.2 wide). |
| g6 | collar wire 1.0, skirt 0.55 / taper 0.35 | pass 209, no warns | Pedestal compact. Front view: band runs flat into the head — no cathedral rise. |
| g7 → v2 | `shank.thickness_shoulder` 1.9 → 1.65 | **pass 209, no warnings**, 4.96 g | Shoulders now sweep up ~0.6 mm into the pedestal; hero reads light and clean. |

## v2 against the acceptance criteria (honest)
1. **Collar / gallery**: flat collar 1.0 wide × 0.85 tall (≤ 0.9, wider than tall) on a 0.55 mm goblet pedestal; claws
   flow into it through a G2 (1 − y/L)³ flare — no root bulges. Not a true rolling-ball fillet (OCCT could not fillet
   the B-spline/collar edges); the flare meets the collar top at a shallow angle and reads as a soft fillet in the renders (not measured).
   The pedestal is visible beside the shank in the side view (Tiffany's collar is too, but rounder and smaller).
2. **Claws**: cushion section, width 1.06 root → 1.10 seat nominal (measured 1.06 at the seat, shaft p10 1.03), depth
   ≈ 1.1 at the root/seat → 0.93 tongue → ~0.76 at the nose before the dome; straight rise along the pavilion turning
   upright under the girdle; talons lie on the crown, 0.42 mm along it + dome. Gap to Tiffany: their claws look roughly 10–15 %
   slimmer than ours (an estimate by photo proportion, not a measurement); the owner-delegated centre-claw rule (shaft and seat
   section ≥ 1.00 mm, Diatech) and Pt950 ≥ 1.05 keep ours at ≈ 1.06 measured — kept on purpose. Talons are blunt
   rounded knuckles (tip p10 ≥ 0.80 rule), not Tiffany's finer hooked points.
3. **Reflections**: zebra renders of the full build run continuous over claws, flares and nose; no islands, no tip blemish.
4. **Profile**: girdle 6.15 mm above the finger (culet clearance 0.65 and bridge 1.50 unchanged: as low as the
   culet / bridge rules allow without thinning the bridge); shoulders sweep up into the head.
5. **Pavé**: unchanged layout (2 × 6, 0.90 → 0.80 mm, beads 0.5 mm, light holes 65 %), clean channel edges; the
   shoulders are 0.25 mm thinner, pavé checks still pass.
6. **Gate** 209/209 pass, no warnings; fast tests pass; CI green on the tooling commit.

Remaining gaps a bench CAD finisher would still address: true rolling-ball fillets at the claw/collar and
pedestal/shank junctions (≥ 0.125 mm edge breaks, Morris & Watson), and the seat-notch edges.

# v2 → v3 (2026-12-20, same bar)

v2 was tagged with criterion 3 open: in `head.png` the shank's side highlight had stepped edges, and a notch at the
mirror seam under the head. CI later also failed v2 on x86 (`wall.gallery` 0.769 < 0.8; 0.813 locally): the pedestal
wall sat on the floor with ±0.05 mm platform noise.

Scratch builds: `.jkit/r5/<name>/`. Diagnosis with the new zebra views (`render_views` `zebra`, `zebra_side`,
`zebra_hero`): two causes, both fixed.
1. **Geometry**: the shank was two mirrored ThruSections lofts (sections every 2.5° / 14°, PCHIP outline = curvature
   jumps at every knot) fused on the YZ plane → steps between sections and a seam notch.
2. **Render tessellation**: at 0.1 rad the shank's triangles run ~1 mm along the ring; interpolating the exact node
   normals across them draws saw-toothed highlight edges (seen even on the fair surface until 0.03 rad).

| round | change | gate | self-critique |
|---|---|---|---|
| s1 | `shank.surface: fair` (one doubly periodic C2 B-spline; laws Gaussian 1.2° → periodic C2 splines) | build failed `BODY_BOOLEAN_FAILED`: the seat-cut shank came back inverted (−201 mm³) | `clean()` (UnifySameDomain) inverts the cut doubly closed face; even the raw cut was intermittently inverted |
| s1b | 4-patch split of the closed face (ShapeDivideClosed), `clean()` kept only if valid | **pass 209**, 4.95 g | zebra: seam notch gone, steps gone; residual saw-teeth = tessellation (0.1 rad) |
| render | large B-spline faces of fair designs meshed at 0.03 rad (0.05 still toothed) | – | zebra stripes on the shank continuous and even; head.png highlight edge smooth |
| tA | talon `point_d` 0.85, `length` 0.55 | fail `openings.min_gap` 0.008 (tongue/crown crevice) | longer tongue too long |
| tB | `point_d` 0.85 | fail `wall.gallery` 0.788 (pedestal, unrelated noise) | talons a little slimmer, still knobs |
| tC/tD | `tip.style: v_tip` (pointed ogive nose hooking onto the crown), tD + `point_d` 0.85 / `length` 0.5 | tips 0.846 / 0.856 ✔, `wall.gallery` 0.786 ✘ | reads as a talon, not a knob |
| tE | tD + `gallery_skirt_taper` 0.35 → 0.25 | **pass 209**, `wall.gallery` 0.972 | margin for the CI platform noise |
| tG → v3 | tE + `point_d` 0.80, `taper.tip_d` 0.95 | **pass 209, no warnings**, tips 0.847–0.860, 4.94 g | finest hooked talons so far, still ≥ 0.80 measured |

## v3 against the acceptance criteria (honest)
1. **Collar / gallery**: unchanged design (flat collar 1.0 × 0.85, pedestal 0.55) but the goblet foot narrows 0.25
   instead of 0.35 — a touch straighter, `wall.gallery` 0.98 (was 0.81 locally / 0.77 on CI). Still a G2 flare, not a
   true rolling-ball fillet.
2. **Claws**: unchanged shafts (measured 1.034–1.037 shaft p10, 1.058 seat). Talons now pointed v_tip hooks, 0.95 → 0.80
   wide, 0.93 deep, 0.50 along the crown, tip p10 0.847–0.860. Finer and more talon-like than v2's knuckles; Tiffany's
   are still finer (their claws ~10–15 % slimmer by photo proportion — kept by the ≥ 1.00 mm centre-claw rule) and
   their hook curls a little further over the crown.
3. **Reflections**: zebra on shank, claws and collar continuous; the stepped side highlight and the seam notch are
   gone in head.png. Remaining stripe breaks are real creases: the stone seat notch on each claw and the bead / seat
   edges of the pavé.
4. **Profile**: unchanged (girdle 6.15 mm above the finger, shoulders sweep up into the pedestal).
5. **Pavé**: unchanged layout; seats moved < 0.01 mm with the smoothed outline; all pavé checks pass.
6. **Gate** 209/209 pass, no warnings.

Tagged `ring-03-six-claw-v3` on 4c31a49 (tooling 464f96a).

**CI (GitHub Actions, x86)**: 9e1165a ✔; 79149b0 and tag v2 ✘ (`wall.gallery` 0.769 on CI vs 0.813 locally on
aarch64 — v2 sat on the 0.8 floor); 464f96a ✘ for the same reason (its tree still holds the v2 design; tests passed,
the per-design gate step failed); 4c31a49 (= tag v3) ✔ 209/209 — CI measured `wall.gallery` 0.884 (0.984 locally),
tips 0.844–0.857, shaft 1.035–1.036, seat 1.057–1.060. Lesson: local and CI geometry differ by up to ~0.1 mm on the
local-region wall p10; keep that margin on any check near its floor.

# v3 → v4 (2026-12-20, same bar)

Critique of v3 `head.png`: (a) each claw's front shows two parallel ridges / a groove — reads as two stacked tubes;
(b) claws boxy and uniformly thick; (c) collar/pedestal reads as a thick drum on the shank; (d) hooks could curl a
little further over the crown. Reference: Tiffany product close-ups (tiffany.com 40318056 ALT3 and a resale photo,
gleimjewelers.com): one broad highlight on each claw's rounded front, claws visibly slimmer towards the talon, a slim
collar that the shank shoulders meet. Scratch builds `.jkit/r6/<name>/`.

Diagnosis of (a), two causes:
1. **Geometry**: the cushion section (superellipse 3) is a flat face between two rounded corners — two highlights.
2. **Render**: `_env_platinum` had narrow black cards at |b| 0.5 and a wide dark lens spot at the camera. On any
   rounded face (tested on a plain cylinder) that draws two dark lines ~0.26 R either side of the crest and a dark
   centre: even a round wire read as two tubes. Fixed in the renderer (render-only, 4ebc0e6): white tent around the
   camera centred low, broad soft cards at |b| 0.85, rim strips at 0.92 with a smooth cut-off, lighter table.

| round | change | gate | self-critique |
|---|---|---|---|
| a1 | `cross_section.shape: crowned` (new: outer half a plain half-ellipse, inner superellipse 3) | pass 209; seat 1.10, shaft 1.07 | sections confirmed single-crest; render still striped → env diagnosis above |
| a2 | + `taper.base_d` 1.14, flare 0.15, `tip_d` 0.88, `point_d` 0.78, talon 0.90 / bite 0.05 | pass; tip 0.824 | upper half visibly slimmer |
| b1 | + `prong_d` 1.07, talon `length` 0.58 | **fail** tip p10 0.767 | 0.58 too long for the tip rule |
| b2 | + `gallery_height` 0.75 | build refused `GALLERY_COLLAR_LOW` | collar floor 0.8 |
| env ×6 | cylinder + head tests of the product-shot env | – | final env: one crest on every rounded face |
| c1 | b1 with `length` 0.54, `point_d` 0.82; crowned inner exponent 3 → 2.5 (flanks no longer flat) | pass; tip 0.820, shaft 1.09, seat 1.075, gallery 0.98 | chosen claw |
| c2 | c1 with `round` section | pass; gallery 0.886 | reads the same as crowned; crowned keeps a fuller bearing face |
| c3 | c1 + skirt 0.45, crest_overlap 0.75 | pass; gallery 0.885 | too close to the CI noise band |
| d1 → v4 | c1 + `shank.width_top` 2.3 → 2.8, `crest_overlap` 0.68 | **pass 209, no warnings** | shoulders now meet the pedestal; front view no longer a drum on a narrow band |
| d2/d3 | collar 0.8 tall, skirt 0.5, taper 0.2 (d3 = with d1) | pass; d3 openings 0.501 between claw roots | not kept (no margin) |

## v4 against the critique (honest)
- **(a) one crest**: crowned section; `zebra_side` shows nested U stripes centred on each claw (one crest), the
  head close-up shows one highlight per claw. Part of v3's "two tubes" was the render environment, now fixed for every
  future render.
- **(b) taper**: root 1.14 → seat 1.07 nominal (measured seat 1.075–1.080, shaft p10 1.091–1.093) → 0.88 at the bend →
  0.82 at the point; talon 0.90 deep; measured tip p10 0.823–0.834. The upper half is visibly slimmer, but the claws
  still look sturdier than Tiffany's at the seat (rules: seat ≥ 1.00, Pt seat ≥ 1.05, tip ≥ 0.80 — kept).
- **(c) collar**: same collar (1.0 × 0.85 on a 0.55 pedestal; 0.8 is the builder floor and lower collars cost the
  openings margin), but the shank top is 2.8 mm wide and climbs 0.1 mm higher, so the shoulders meet the pedestal.
  It is still a distinct collar, not Tiffany's fully blended knife-edge shoulders.
- **(d) hook**: 0.54 mm along the crown (was 0.50); 0.58 broke the tip rule.
- Gate 209/209, no warnings: wall.gallery 0.961, openings 0.519 (pavé-limited, as v3), tips ≥ 0.823. Pt950 5.09 g
  (+0.15 g from the wider shank top).

Tagged `ring-03-six-claw-v4` on cda414a (tooling 4ebc0e6).

**CI (GitHub Actions, x86)**: 4ebc0e6 ✔, cda414a ✔, tag `ring-03-six-claw-v4` ✔, 9ac1f83 ✔. CI measured on v4: tips
0.823–0.839, shaft 1.090–1.095, seat 1.076–1.080, wall.gallery 0.961, openings 0.519 — the same as local this time
(v3's pedestal wall differed by 0.1 mm between platforms; v4's does not).

# v4 → v5 (2026-12-20, same bar: Tiffany close-up)

Critique of v4 `head.png`: (a) the claws read as soft rubbery tubes; (b) the metal looks matte / satin, not polished
platinum; (c) the collar is still a separate drum on a pedestal. Reference: Tiffany close-up `alt3_head.jpg` (white
claws with crisp grey/dark bands and one sharp specular line each; the head base flows into the shank). Scratch builds
`.jkit/r7/<name>/`, compared with `head` / `headfront` / `headside` renders and `zebra` / `zebra_side` each round.

## Renderer (b) — 3 rounds, render-only
v4's `_env_platinum` was a soft white tent (every value 0.7–1.6, smooth gradients): polished metal shows its form only
by mirroring *structure*, so v4 read as satin. New polished studio (`_env_platinum`, deterministic): white sweep below
(brighter straight down), overhead soft box with a crisp edge, a **dark horizon band** (world z), a tall strip box
camera-left and a **black card** camera-right (asymmetric: a rounded claw is white on one flank with ONE crisp dark line
on the other — modelled, not two tubes), darker surroundings behind (crisp dark silhouette lines).

| round | studio | verdict |
|---|---|---|
| p1 | camera-relative, grey base, dark card + horizon | chrome / black: claw fronts reflect the floor, which was dark |
| p2 | world-z white sweep + horizon band, strip + card | polished, a touch flat-white on broad faces |
| p3 → v5 | p2 + floor gradient (brighter straight down) | polished platinum: crisp highlights, grey gradients, dark lines |

ring-01 / ring-02 rendered with it in scratch: more polished, no regression (their committed renders are untouched).

## Shoulders into the head (c) — 3 rounds, builder option `shank.cathedral.merge` (default off)
Fair shank sections under the head are deformed: the flanks flare like a trumpet (finger side unchanged, collar
outline |y| = √(ro² − x²) − inset at the top) and the outer corners rise as plateau lips (0.9 mm wide) into the collar
wall. The centreline is untouched (pavé and crest identical).

| round | change | gate | verdict |
|---|---|---|---|
| m1 | flare + horns q⁶ (rise 0.2) | fail `wall.band` 0.79 (the flare also hit θ = 180°: bug, fixed) → pass | front view: a box with a groove at the collar bottom |
| m2/m3 | horns outside the collar (inset −0.06, rise 0.65) | fail `wall.cathedral` 0.34 (pointy horn tips above the collar top) | horns pointy |
| m4 | plateau lips, lip top = target | build `BODY_BOOLEAN_FAILED` (inset −0.05: lip faces near-tangent to the collar wall) | – |
| m5 / m6 | inset 0.03 / −0.15 | pass / pass | m6: a scoop between lip and collar (rejected); m5: no pedestal neck |
| c3 / c4 → v5 | inset 0.01 / 0.02, rise 0.75, flare_top 0.75 | pass / pass | same look; 0.02 kept for boolean robustness |

## Claws (a) — `cross_section.shape: crowned_ridge`
Outer half an ogive b = cos t (1 − a sin t), a = 0.8 (1 − ridge): a knife-soft round crest, one crisp specular line.

| round | change | gate | verdict |
|---|---|---|---|
| c1 | ridge 0.55, point 0.84 | pass; seat 1.052 (on the Pt warn line 1.05), shaft 1.05 | crisp line, reads finer |
| c2 | ridge 0.40 | pass with 2 warns `production.pt_claw_seat_section` (seat 1.042) | too sharp for the seat rule |
| c3/c4 | ridge 0.55 + `prong_d` 1.09, `taper.base_d` 1.15 | pass; seat 1.065–1.074, tip 0.815–0.823 | tip margin thin |
| v5a | + talon `thickness` 0.92, `taper.tip_d` 0.90 | pass; tip 0.841–0.853 | kept |

## Real fillets at the claw roots — `prongs.profile.root_fillet`
`BRepFilletAPI_MakeFillet` on the FINAL body: most of the 57 junction edges fail singly and all together fail. On the
simple head (collar + 6 claws, before shank / pavé / seats) all 54 claw/collar edges fillet at 0.05–0.10 mm (valid);
≥ 0.12 fails. Builder: `_root_fillet_solids` fillets the head (retries 1.0 / 0.8 / 0.6 / 0.5 × r, falls back to no
fillet), which is fused like a claw; the body keeps a collar *core* 0.05 mm inside it (a second identical collar gave
an OCCT null fuse; the head with the collar cut back out touched the body on exact faces → invalid metal). Full build:
0.10 asked → **0.08 mm applied on all 54 edges** (parts.json claws `derived.root_fillet`). Lesson: editing
`_ring_engagement_ext` — even in branches ring-02 never executes — changed ring-02's `metal.step` bytes (OCCT maps hash
shapes by address, so the heap layout matters); the options live in helpers, and ring-01, ring-02 and ring-03 v4
rebuild byte-identically (checked by building each and comparing metal.step, STL, parts.json).

## v5 delivery (2026-12-21)
Tooling 3833cee (full suite 82/82 incl. slow; ring-01, ring-02, ring-03 v4 rebuilt byte-identically: metal.step, STL,
parts.json). Design 8980937, tagged `ring-03-six-claw-v5`. Local gate 209/209, no warnings: tip p10 0.841, shaft 1.066,
seat 1.074, wall.gallery 0.957, openings 0.519; Pt950 5.08 g.
**CI (x86)**: 3833cee ✔, 8980937 ✔, tag v5 ✔ — CI measured tip 0.846, shaft 1.066, seat 1.078, wall.gallery 0.956,
openings 0.519 (all above their floors with margin; no margin retag needed).

v5 `head.png` against `alt3_head.jpg`: claws now read polished (one crisp specular line, dark flank), but the head base
still showed (1) the collar top as a ring between six separate claw roots and (2) stacked terrace / crease lines on the
pedestal (merge-lip plateau edges + the goblet S-curve of the skirt).

# v5 → v6 (2026-12-21): pedestal without crease rings — 3 rounds (scratch `.jkit/r7/n1*`–`n3*`)

| round | change (vs v5) | gate | verdict |
|---|---|---|---|
| n1a | `root_flare` width 0.15 → 0.65, length 0.6 → 0.9 (claw bases merging along the collar top) | **fail** `openings.min_gap` 0.282 (V notches between claw roots, 0.26 mm) | not merged, just narrow slots |
| n1b | n1a + `gallery_radius` 1.58 → 1.50, `taper.base_d` 1.12 | **fail** openings 0.215, tip 0.783 | – |
| n2a | merge `rise` 0.75 → 0.95, `flare_top` 0.9 | pass (openings 0.532) | lips above the collar top drew a new crease line |
| n2b | merge `rise` 0.85, `lip` 0.9 → 1.3, `flare_top` 0.9, `gallery_skirt_taper` 0.25 → 0.15 | pass | fewer terraces, one ring left |
| **n3a → v6** | n2b + `lip` 1.6, `gallery_skirt_taper` 0.05 | pass; tip 0.847, seat 1.064, gallery 1.00 | one smooth trumpet from the shank into the claw roots, no terrace lines |
| n3b | n2b + `lip` 1.6, `flare_top` 1.05 | pass; tip 0.834 | same look as n3a, thinner tip margin |

Finding: a **narrower, merged claw base** (Tiffany: six claws fused into one slim stem) cannot pass
`openings.min_gap` ≥ 0.5 mm (Stuller) as long as the claws separate from each other above the merge — the V notch between
two diverging claws is always < 0.5 mm over enough area to set the p01. Getting there needs either a builder change (claws
fused into a solid stem whose notches open at ≥ 0.5 mm immediately, e.g. a cut V of fixed width) or an owner decision on
how openings are measured inside claw notches. Not done here; rules untouched.

## v6 delivery (2026-12-21)
Design 5e51724, tagged `ring-03-six-claw-v6` (after CI on main passed). Local gate 209/209, no warnings: tip p10 0.847,
shaft 1.067, seat 1.064, wall.gallery 1.000, openings 0.519; Pt950 5.08 g. **CI (x86)** on 5e51724 ✔: tip 0.845, shaft
1.067, seat 1.074, wall.gallery 1.000, openings 0.519.

## v6 against `alt3_head.jpg` (honest)
- Better: polished claws with one crisp specular line and a dark flank (v5); the pedestal is now one smooth surface from
  the shank into the claw roots, the v5 terrace / crease rings are gone.
- Still not Tiffany: Tiffany's six claws fuse into one slim stem with tight V notches and no collar; ours keep six
  separate roots standing on a collar/pedestal block that is visibly wider than the claw cluster (the gate's 0.5 mm
  openings rule blocks the tight notches, see above). Claws are sturdier at the seat (seat ≥ 1.05 Pt rule) and the
  talons rounder; the studio is a numpy environment map, so the image reads as a good CAD render, not a product photo.

# v6 → v7 (2026-12-21): fused stem — the claws converge into one slim post (scratch `.jkit/r9/`)

## Rule decision first (Hark under owner delegation)
v6 showed that `openings.min_gap` ≥ 0.5 mm forbids any fused claw base: the V between two claws that join always has
a narrow bottom. The gate rule was written for openings (Stuller: gallery rails ≥ 0.5 mm apart). A V crotch that closes
onto metal is not an opening; it now has its own checks (`openings.crotch_radius` ≥ 0.15 mm floor radius,
`openings.crotch_mouth` ≥ 0.5 mm within 0.75 mm of the floor; Morris & Watson casting guidelines: corners ≥ 0.125 mm
radius, a void no deeper than its opening). Classification is narrow: claw ↔ different claw, under 0.5 mm, a floor
within 0.75 mm. Full reasoning: docs/gate.md "Fused claw junctions". Measure validated on synthetic notches
(tests/test_crotch.py: flat slot 0.4 wide → 0.20, 90° V → 0, rolling ball 0.25 → 0.25).

**No delivered result changed:** ring-01 v2, ring-02 v1 / v2, ring-03 v1–v6 were re-gated from their tags' committed
builds with the gate at HEAD (old rules) and with the new gate + rules: 0 differing checks on every one (none has a
claw–claw gap < 0.5 mm closing onto metal; the adaptive-volume fallback did not trigger). Builder byte identity:
ring-01, ring-02 and ring-03 v6 rebuild with identical metal.step, STL and parts.json.

## Builder: `head.stem` (default off)
The collar becomes a SOLID post (outline = the collar's, skirt and goblet taper included) with a flat top = the floor of
the crotches and a spherical bowl of radius `dish` round the culet; the claws start `root_depth` below the floor at
radius `gallery_radius` (buried, fused to each other) and separate above it; claws reaching into the bowl are cut back
to it. Root fillets work on the claw/stem edges (0.1 mm applied on all 30).

## Rounds
| round | change | gate | close-up |
|---|---|---|---|
| a | stem, root r 0.96, post r 1.61, dish 0.6, merge rise 0.85 | (old gate) openings 0.41 → with the crotch rule: radius 0.14–0.17 (sparse samples) | claws converge into a slim stem: the collar ring is gone |
| b / d | root r 1.025 (dish 0.6 / 0.7) | radius 0.12–0.13 fail; `stl_step.volume_agree` 0.013 fail: OCCT's default volume integral off by +3 mm³ on the trimmed claw faces (adaptive integral and a 0.005 mm tessellation agree with the STL) → gate fallback to the adaptive integral when the default disagrees | – |
| f / g | root r 1.12 / 1.20, merge rise 0.5 | pass; f radius 0.27 (3 crotches barely under 0.5), g no crotch at all (floor gap ≥ 0.5) | same look as d: little visible difference between 1.03 and 1.20 |
| h / i | root r 1.08, `root_fillet` 0.15 / 0.1 | pass; i radius 0.19–0.21 (≈ 25 samples each) | a small flat plate visible at the bottom of the front notch; post a boxy block (merge lips) |
| j / k | post r 1.52, `stem.edge` 0.4, merge rise 0.3 / 0.85 | j radius 0.14 fail (the rounded rim slopes down where the claws are closer); k pass, 0.151 at two crotches | j: slim post visible (Tiffany); k: smooth trumpet, no post |
| **l → v7** / m | post r 1.52, edge 0.25, floor at culet level (`gallery_drop` 3.1925), talon point 0.86, merge rise 0.3 / 0.85 | pass both; l radius 0.185–0.204, tip 0.847, seat 1.065+ | l: claws fuse into a slim post standing in the shoulders — kept; m: claws grow straight out of the band |

## v7 delivery (2026-12-21)
Tooling 261c91c (fast suite 78/78 locally incl. tests/test_crotch.py; byte identity of ring-01, ring-02, ring-03 v6;
every delivered tag re-gated old vs new: 0 differing checks). Design defb275; tag `ring-03-six-claw-v7` on 6d59fc0
(docs + CI change; design files identical). Local gate 221/221, no warnings: crotch radius p10 0.185–0.204 (six
crotches, 48–60 samples each), crotch mouth 1.03–1.07, tip p10 0.847, shaft 1.065, seat 1.076, wall.gallery 0.90,
openings 0.528, culet clearance 0.64, Pt950 4.97 g. **CI (x86)**: 261c91c ✔, defb275 ✔ (tip 0.851, seat 1.067,
crotch radius 0.189–0.199, mouth 1.02, wall.gallery 0.897, default STEP volume integral agreed there), 6d59fc0 ✔,
tag v7 ✔ but with different numbers on that runner: tip 0.841, seat 1.074, crotch radius 0.176 (!), mouth 1.02,
wall.gallery 0.902 — CI x86 runners differ from each other, so the crotch radius has only ~0.025 of CI margin; a
future fused-stem design should aim for ≥ 0.20 locally (gallery_radius ≈ 1.10). Earlier: CI on the v6 tag run and on a70405d / f8b0185 was red — the ring-03 v6 build exited 3
on x86 with no output (intermittent; the same commit passed on main). CI now prints the failing design and its build
error and uploads build-*.json.

## v7 against `alt3_head.jpg` (honest)
- Closer: the collar ring and the pedestal wider than the claw cluster are gone; the six claws converge and fuse into
  one slim post (Ø 3.0 mm) with tight V notches between them, which is the Tiffany Setting's signature base.
- Still not Tiffany: (1) a small flat plate is visible at the bottom of the front notch (the crotch floor; the floor
  radius rule needs ~0.4 mm of floor gap, Tiffany's notch reads as a polished knife-thin V); (2) the post is short —
  only ~0.5 mm shows above the shoulders because the stone height is unchanged (culet 0.65 mm over the bridge), while
  Tiffany's tall setting shows a long post; (3) claws sturdier at the seat (≥ 1.05 mm Pt rule) and the talons rounder;
  (4) the studio is a numpy environment map. Next lever if wanted: raise the stone ~1 mm (culet_clearance) for a longer
  post, and a rounded-V floor (fillet across the crotch) instead of the flat plate.

# v7 → v8 (2026-12-22): tall setting, one-arc claws, cone crotch floor (scratch `.jkit/r10/`)

Aim: the two v7 gaps that are geometry, not rules — the post was short (only ~0.5 mm showing above the shoulders) and
a flat plate sat at the bottom of the front V crotch — plus Tiffany's long claws that curve in one sweep from the stem
to the girdle (v7: a straight 41° run and a 0.69 mm turn, which reads as a knee).

## Builder (tooling ddf437e, all default off; old designs byte-identical)
- `prongs.profile.path.rise "spine"`: one continuous arc from the root to the stem start; the tangent leaves at
  `rise_deg` and steepens as smootherstep(u^bias) (zero curvature at both ends, no knee). `PRONG_SPINE_ANGLE`,
  `PRONG_SPINE_TIGHT`.
- `head.stem.top_deg`: the crotch floor is a cone falling outward (a V trough running into the post wall) instead of
  a flat plate; the floor keeps its height at the claw root radius. `STEM_TOP_STEEP`. `head.stem.neck`: trumpet post.
- `tag_release` takes `commit` (tag the design commit when only docs follow it; refused if design/rules/jkit differ).

## Rounds (all with `culet_clearance` 1.85, `gallery_height` 2.0)
| round | change | gate | close-up |
|---|---|---|---|
| a / b | v7 path (`rise` curve) at `rise_deg` 72 / 60, `stem_drop` 0.3 | build refused `PRONG_HITS_PAVILION` (0.20 mm at the girdle) | – |
| s1 | `rise` spine, `rise_deg` 40 | **fail** tip 0.755–0.794 (longer arc thins the talon); crotch r 0.225 | long curved claws, the look wanted |
| s4 | spine, `rise_deg` 45 | **fail** crotch radius 0.111 (claws closer at the floor) | – |
| t1 / t2 | spine 40 / 42 + `stem.top_deg` 35, `neck` 0.35, `gallery_wire_d` 1.5, merge inset 0.37 (trumpet post) | **fail** crotch radius 0.11–0.12 (t1 also tips 0.77) | trumpet post |
| u1 / u2 | spine 42, `top_deg` 25, `gallery_radius` 1.14 / 1.20, `wire_d` 0.76 / 0.64 | pass; u1 crotch r 0.234, tip 0.827; u2 no crotch at all (floor gap ≥ 0.5) | u1: V crotches kept |
| v1 | u1 + `gallery_radius` 1.16 / wire 0.72, `stem.edge` 0.45, `tip_d` 0.93, talon `point_d` 0.88 | pass; tip 0.829, crotch r 0.245 | – |
| **v2 → v8** | v1 + `top_deg` 35, `taper.base_d` 1.12 | pass; tip 0.837, shaft 1.058, seat 1.072, crotch r 0.257 | kept |

The `rise_deg` window on the tall head is narrow: 40 thins the talons below 0.80, 45 closes the crotches below 0.15;
42 passes both with margin.

## v8 delivery (2026-12-22)
Full build + gate of `designs/ring-03-six-claw`: 219/219 pass, no warnings. tip p10 0.837, shaft 1.058, seat 1.072,
crotch radius 0.257 (v7 0.185–0.204: now ≥ 0.20 locally as planned for CI margin), crotch mouth 0.909,
wall.gallery 1.438, openings 0.519, culet metal clearance 0.699, culet–finger 1.119. Pt950 5.03 g (v7 4.97).
Height: table 15.455 mm above the ring centre = **7.35 mm above the finger** (inner radius 8.10; v7 6.15 mm); talon
tops 15.46. ~1.4 mm of the Ø 3.0 mm post shows above the shoulders (v7 ~0.5).
Commits: tooling ddf437e, design faf72af, tag `ring-03-six-claw-v8` on faf72af (tag_release `commit`; this docs
commit follows it). **CI (x86)**: ddf437e ✔ (ci + docker), faf72af ✔: 219/219, tip 0.832, shaft 1.059, seat 1.064,
crotch radius 0.2565, mouth 0.909, wall.gallery 1.439, openings 0.519 — above the 0.80 / 0.15 floors, so talon
`point_d` stays 0.88 (no 0.90 bump needed).

## v8 against `alt3_head.jpg` (honest)
Side-by-side: `work/ring03_v7_v8_tiffany.png` (v7 head | v8 head | Tiffany).
- Closer: the head is tall like Tiffany's; each claw is one smooth arc from the stem up to the girdle (no knee), and
  the flat floor plate in the front crotch is gone (cone floor). The pavilion now shows through the claws.
- Still not Tiffany: (1) the post reads as a plain straight cylinder with a hard rim, standing on the shoulders like
  a peg — Tiffany's claws carry on DOWN the stem as knife-edge ribs, so the stem itself is fluted and tapers into the
  band; (2) our claws are still ~10–15 % thicker at the seat (≥ 1.00 / 1.05 Pt rules) and the talons rounder;
  (3) the V crotches sit at the top of the post instead of running low; (4) numpy studio. Next lever: let the claws
  continue down the post as ribs (fluted stem) and blend the post into the shoulders.

# v8 → v9 (2026-12-22): fluted stem — the claws run on down the stem as ribs (scratch `.jkit/r12/`)

Aim (v8 gap): our post was a plain straight cylinder with a hard rim, standing on the shoulders like a peg, the claws
standing on its rim. In Tiffany's the claws carry on down the stem as ribs, the stem is fluted and tapers, blends into
the band, and the V crotches run low.

## Builder (tooling ceeed35, all default off; ring-01, ring-02, ring-03 v8 rebuild byte-identical)
- `prongs.profile.path.rise "s_spine"`: ONE S from a deep root — leaves the root steeply at `rise_deg` (above the
  root→stem chord), flattens through the middle, steepens again into the stem; elevation = rise + (stem − rise)·
  smootherstep(u) − D·sin²(πu), dip D solved so the S ends at the stem start (zero curvature at both ends).
- Fair claws on an s_spine fit their centreline through the tongue continued 0.5 mm straight on (`END_ANCHOR`). Found
  in round h: the smoothing spline's END tangent sets the talon nose direction and swung from 115° to 169° with claw
  length and smoothing budget; on long S claws the nose rose and folded over itself (tip p10 0.75, 0.01 mm openings
  at the talon). With the anchor the end tangent is 153–155° for the v8, i- and k-claws alike.
- `head.stem.flute`: one ball-ended cylinder per gap between two claws, cut from the fused stem after the root fillets
  (the fillet is made on the plain core + claws, then the flutes; the body's inset core gets the cutter grown by the
  inset): floor `floor` mm from the axis at the ball, fading out (or to `floor_bottom`) `length` lower.
- No gate or rules change: in v9 every claw–claw gap is ≥ 0.5 mm (the flute ball opens the V), so the crotch rules
  have nothing to judge; the classifier was not extended.

## Rounds
| round | change | gate | close-up |
|---|---|---|---|
| f1 / f2 | flutes cut 0.45–0.5 deep into the v8 post | **fail** wall.gallery 0.69 / 0.73 (rib waist between flutes) | a groove down the post, still a peg |
| g1–g3 | shallow flutes r 0.28–0.30, neck 0.3, merge rise 0.45–0.6 | pass (crotch r 0.27) | barely visible: still a plain post with claws standing on its rim |
| h1 / h3 | `s_spine` 80°, root r 0.92 buried 1.2 mm | **fail** tip 0.75 (talon fold, see END_ANCHOR), crotch r 0.04 | claws flare out of a narrow stem, V low — the Tiffany silhouette |
| i1 / i2 | + smoothing fix, deeper flutes | **fail** wall.gallery 0.63–0.66 (slivers at the flute mouths), crotch 0.04–0.07 | claws "drip" out of the post wall (claw faces meeting a cylinder at a shallow angle) |
| k1 / k2 | slim hidden core (r 1.0), root 8.97 in the shank | **fail** tip 0.745 (nose rose again: budget fix not enough → END_ANCHOR), crotch 0.02–0.05 (a slit where two ribs separate, floor = core wall) | ribs all the way down |
| m1 / m2 | core r 1.45 fills the slit, floor 10.60, flute in the core between ribs | **fail** crotch r 0.11–0.14 (floor cone between claws ~0.3 apart) | ribs + groove, crotch reads as a flat shelf |
| n1 / n2 | floor raised to 10.75 (claws ~0.4 apart), flute ball at the floor (`top` −0.1) | pass, no claw–claw gap < 0.5 | rounded V running into the groove — kept n1 |
| p1 / **p2 → v9** | n1 + `shank.width_top` 3.2 (the rib feet no longer overhang the band), merge `rise` 0.9 / 1.2 | pass both | p2: the shoulders sweep up round the stem foot — no drum, no rim |

Wall arithmetic behind the flute numbers: the rib left between two flutes is `floor` − `radius` thick at its waist,
so ribs ≥ 0.9 need floor ≥ radius + 0.9; the slit where two ribs separate lies at ≈ r_claw·cos 30° ≈ 1.0–1.1, too deep
for a flute with that waist, so the core post fills it instead and the flute only rounds the crotch floor and grooves
the core between the ribs.

## v9 delivery (2026-12-22)
Full build + gate of `designs/ring-03-six-claw`: 207/207 pass, no warnings (v8 219: its 12 crotch checks are gone —
no claw–claw gap under 0.5 mm). tip p10 0.848, shaft 1.057, seat 1.069 (Pt ≥ 1.05 warn clear), wall.gallery 0.936,
openings 0.532, culet metal clearance 0.699, culet–finger 1.007, wall.band 1.056. Crotch floors = the 0.3 mm flute
ball by construction. Pt950 5.09 g (v8 5.03). Stone height unchanged (table 7.35 mm above the finger).

### v9 delivery (2026-12-22)
- Tag `ring-03-six-claw-v9` on design commit `0045132` (tooling `ceeed35`). Gate 207/207, no warnings (crotch checks drop out: every claw gap ≥0.5 mm because flute balls open the V).
- CI x86 = local: tip 0.848, shaft 1.056, seat 1.067, wall.gallery 0.933, openings 0.532. Pt950 5.09 g.
- Honest vs Tiffany: peg gone, claws flow as ribs into a tapered fluted stem, low rounded V crotch, no hard rim. Still short: little stem visible above the high shoulder lips; flute reads as a narrow slot (ribs ≥0.9 mm); claws ~10–15 % thicker at seat (rules); numpy renderer.

## v9 → v10 (2026-12-22): the stem on show
Benchmark `web/downloads/tiffany-ref/alt3_head.jpg`; v9 gaps: (1) high shoulder lips hid most of the stem, (2) flute
reads as a narrow slot, (3) claws ~10–15 % thicker at the seat (rules, kept), (4) CAD-looking renders.

### Renderer (tooling 63ec427, render-only)
`_env_platinum`: crisper source edges, brighter camera-left strip (stops under the overhead box), deeper horizon and
black card, a thin kicker strip camera-right (the bright rim line along each claw), darker base fill; metal tone map
1.1/1.25 (highlights reach white); `render_hero` backdrop = soft radial near-white sweep. No geometry code touched:
every design's metal is byte-identical, only PNGs change on the next build.

### Rounds (scratch `.jkit/r13/`, every variant = v9 + the listed changes)
| variant | change | result |
|---|---|---|
| a1 | width_top 2.8, merge.rise 0.3, lip 0.9 | pass (gallery 0.929); lips gone, little more post |
| a2 | a1 + flute r 0.5 | wall.gallery 0.723 fail (rib waist) |
| b1 | a1 + crest_overlap 0.35, root_depth 1.3, flute length 1.3 | round post shows; crotch r 0.09 fail |
| b2 | a1 + crest 0.35 + stem.neck 0.2 | crotch mouth 0.36 fail |
| c1/c2 | b1 + flute r 0.4 / root 1.4 + r 0.35 floor 1.15 | crotch r 0.09 / 0.12 fail (floor inside the flute floor) |
| d1/d2 | c2 + floor 1.0 / floor 1.05 top 0.1 | gallery 0.686 / 0.762 fail; top 0.1 removes the crotches |
| e1/f1 | top 0.1, floor 1.05, r 0.3 (± dish 0.6) | pass but gallery 0.829 / 0.816 (margin < 0.1); dish is not the thin spot |
| f2 | f1 + r 0.4 | gallery 0.703 fail |
| g2 | root 1.55, floor 1.12, r 0.3 | pass, gallery 0.869, crotch r 0.197 (thin margins) |
| h2 | root 1.6, floor 1.12, r 0.28 | pass, gallery 0.884 |
| **h3** | **root 1.6, floor 1.12, r 0.26** | **pass, gallery 0.932, no crotch checks → v10** |

Limit found: the thin spot beside the flutes is the rib waist between two flute balls (≈ 2·(floor + r)·sin 30° − 2r);
a broad flute (r ≥ 0.35) on a post r 1.45 always takes it below 0.9. A truly broad knife-edged flute needs a
fatter post (more metal, wider stem) or a flute that is shallow and wide (a non-circular cutter) — builder work.

## v10 delivery (2026-12-22)
Design = h3: `shank.width_top` 2.8, `cathedral.merge` rise 0.3 / lip 0.9, `crest_overlap` 0.35,
`head.stem.root_depth` 1.6, `head.stem.flute` {radius 0.26, floor 1.12, length 1.6, top 0.1}. Full build + gate:
207/207 pass, no warnings. tip p10 0.840, shaft 1.056, seat 1.064, wall.gallery 0.932, wall.band 1.050, openings
0.519, culet metal clearance 0.699, culet–finger 0.851 (melee next to the head; crest 0.33 lower). Pt950 4.90 g.
Side-by-side v9 | v10 | Tiffany: `work/ring03_v9_v10_tiffany.png` (project workspace).

Honest vs Tiffany: the shoulders now sit low and a round fluted post shows between the claw-rib ends and the band
(v9: lips climbed round the stem foot); highlights crisper with a rim line on every claw. Still short: the plain post
shows only ~0.4 mm (Tiffany: a long post); the rib ends read as rounded drips, not a tight knot; flutes are still
narrow (rib-waist limit above); claws ~10–15 % thicker at the seat (rules); wall.band margin 0.05.
- Commits: tooling `63ec427` (render), design `2d131c8`. CI green on both. CI x86 on `2d131c8`: 209 checks, all pass —
  tip 0.849, shaft 1.057, seat 1.073, wall.gallery 0.936, wall.band 1.059, openings 0.519; one claw pair
  (prong 0|1) dips just under the 0.5 mm gap on x86, so its crotch checks appear: radius 0.163 (≥ 0.15, thin margin),
  mouth 1.113. Locally that gap stays ≥ 0.5 (207 checks). Next time: flute.top 0.15 or floor 1.10 for crotch margin.
- Tag `ring-03-six-claw-v10` on design commit `2d131c8` (tag_release `commit`).
