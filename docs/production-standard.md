# What "commercial-grade" means in jkit

A design is **commercial-grade** in jkit when all of the following hold on the *built* geometry (not on the spec):

1. **The gate passes** (`jkit gate` → `ok: true`) under the owner-locked rules in `rules/gate.json`: one watertight
   body, exact STEP that re-imports as one valid solid, every wall / prong / seat / gallery / shank section measured by
   ray casting against its threshold (local 1 mm regions, not only part-wide percentiles), retention (≥ 3 claws over
   the girdle, ≥ 0.15 mm overlap), seat depth ≤ 25 % of the claw, culet ≥ 0.5 mm from the finger and from metal,
   openings ≥ 0.5 mm, size within half a size step of the declared HK / mainland / US size, measured carat vs declared.
   Multi-stone rules (pavé, hidden halo, shank) were ratified 2026-12-20. Centre claws (≥ 0.9 ct): shaft and seat section
   ≥ 1.00 mm, tip ≥ 0.80 mm p10 as a blunt rounded talon (Diatech Make), Pt warning at 1.05 mm on the seat section.
2. **Production allowances are explicit** (gate `pending` → `production.*`, severity *warn* until ratified):
   - `production.post_polish_wall` — the thinnest measured wall minus the polish allowance on both faces
     (`production.polish_allowance_mm`, default 0.1 mm) is still ≥ 0.5 mm of castable metal (Stuller 2022: up to
     0.2 mm comes off in polishing, minimum metal 0.5 mm; Cooksongold ≈ 0.1 mm; Materialise 0.10–0.15 mm;
     Morris & Watson 0.10–0.20 mm).
   - `production.bead_min_milgrain` — no raised bead under Stuller's 0.40 mm production minimum.
   - `production.shrinkage_declared` — the design states who compensates casting shrinkage. jkit's table value for
     Pt950 is 1.8 % (kerf; Morris & Watson advise allowing 2 % for platinum, 1 % for gold and silver). With
     `production.cast_scaled_stl: true` the build writes `out/<id>.cast.stl` scaled about the ring centre by
     1 / (1 − shrinkage); ask the caster first — many scale the model themselves.
3. **The build report carries the bench facts** (`report.json → production`): shrinkage in force, cast scale, polish
   allowance, the suggested main sprue site (bottom of the shank: thickest, plainest, hidden after clean-up) and the
   longest flow path from it (to the claw tips on an engagement head), with the two notes that matter for platinum
   claw heads: keep sprues short and thick (Rio Grande, *How to Cast Platinum*) and add a feeder / supporting sprue
   ≥ 0.8 mm to the gallery (Morris & Watson).
4. **It reads as fine jewellery in its renders**: exact-normal tessellation of the B-rep (no faceting, crisp creases),
   a product-shot studio for metal (large soft sources, black cards drawing the edges), traced faceted diamonds, and a
   head close-up beside hero / front / side / top. The renders are judged against house product shots; the gate does
   not judge looks.

## House proportions jkit defaults draw on
| element | jkit default / ring-03 value | reference |
|---|---|---|
| centre claw, ≥ 0.9 ct | shaft and uncut seat section ≥ 1.00 mm, tip ≥ 0.80 mm p10 (rule changed 2026-12-20); Pt950 seat ≥ 1.05 mm (warn) | Diatech Make: CAD 0.90–1.05, finished 0.80–0.92 mm, Pt +0.05–0.10; Jewellery CAD Studios 1.10–1.25 mm |
| claw shape | tapered, angled against the bezel facets, knife-edge section, V tip | Tiffany & Co., *Engagement ring settings & styles* (“each prong is carefully tapered and angled against the diamond's bezel facets”); The National 2016 (“six prongs … with V-shaped scoops”) |
| claw seat | 0.15 mm / 15 % into the girdle, ≤ 25 % of the claw | Stuller production standards |
| knife-edge solitaire shank | 2.6 mm at the head → 2.1 mm at the back; 3 → 1.5 mm thick | Brian Gavin, Tiffany-style knife-edge solitaire (2009) |
| shank minimum | ≥ 1.5 mm wide, ≥ 1.5 mm thick, bridge ≥ 1.0 mm | Stuller (ratified 2026-12-20) |
| pavé | girdle-to-girdle ≥ 0.15 mm, beads ≥ 0.35 mm (setting) / ≥ 0.40 mm (production), outside wall ≥ 0.40 mm | Stuller |
| gallery rails | ≥ 0.8 mm wire; ≥ 0.8 mm between rails in platinum | Stuller 2022 |

## What still needs a bench jeweller (jkit cannot certify it)
- **Edge breaks and fillets.** Morris & Watson ask for ≥ 0.125 mm radius on every edge; jkit's booleans leave sharp
  seat edges and claw/gallery junctions that a CAD finisher or the polisher rounds. Not measured yet.
- **Casting itself**: sprue design, tree layout, investment, flask temperature, porosity (platinum is prone to
  shrinkage porosity), and the real shrinkage of that caster's process (1–3 % quoted across suppliers).
- **Stone setting**: cutting the bearings to the actual stone, raising and finishing the pavé beads (bright-cut /
  fishtail facets are cut by the setter with a graver; jkit models the bead and seat, not the graver cuts), tightening
  and shaping the claw tips, checking the culet and the setting under a loupe.
- **Finishing**: polish to the declared allowance, rhodium or not (Pt950 is not plated), hallmarking, final sizing.
- **Real stones**: jkit sets ideal round brilliants of nominal diameter; a real stone is measured and the seats are
  recut to it (Stuller accepts ±0.1 mm).
- **Comfort and wear**: how the head sits against the neighbouring finger, snagging of claw tips — judged on a wax or
  resin try-on.

Sources: Stuller Production Standards (2022), https://stuller.scene7.com/is/content/Stuller/DAS/09b4e2e2-e12e-45f8-a2ed-a4f80104aa9f.pdf ·
Morris & Watson CAD Design Guidelines, https://www.morrisandwatson.com/casting/cad-design-guidelines ·
Materialise gold design guidelines, https://www.materialise.com/en/academy/industrial/design-am/gold ·
Cooksongold casting guidelines, https://www.cooksongold.com/precious-metal-casting/design-guidelines ·
Rio Grande, How to Cast Platinum, https://products.riogrande.com/content/Instruction-Sheets/How-To-Cast-Platinum-IS.pdf ·
Tiffany & Co., https://www.tiffany.com/engagement/ring-settings-styles ·
Brian Gavin Diamonds, https://www.briangavindiamonds.com/en-ca/blogs/stories/brian-gavin-diamonds-tiffany-style-knife-edge-solitaire-setting-is-a-big-hit-e2-80-a6 ·
The National (2016), https://www.thenationalnews.com/arts/the-iconic-tiffany-engagement-ring-setting-turns-130-1.138381
