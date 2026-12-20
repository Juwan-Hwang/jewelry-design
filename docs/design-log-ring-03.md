# Design log — ring-03-six-claw (Tiffany Setting six-claw), v1 → v2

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
