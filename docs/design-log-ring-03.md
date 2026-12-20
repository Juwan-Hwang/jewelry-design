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
