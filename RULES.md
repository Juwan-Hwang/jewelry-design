# 设计与交付规则 / Design & delivery rules

Machine-checkable rules are enforced by `jkit gate` (thresholds: `rules/gate.json`, owner-locked). This file states
process rules; it never restates a threshold number as authoritative — the rules file is the only source.

## 1. Deliverables per piece (all derived by `jkit build`)
| file | requirement |
|---|---|
| `out/<id>.stl` | watertight, winding-consistent, single body, mm — wax/resin printing |
| `out/metal.step`, `out/assembly.step` | exact B-rep (Rhino / JewelCAD / MatrixGold); re-import must be valid |
| `out/drawing.pdf` | front/side/top views; ring size (declared + inner circumference/diameter), metal, stone, weight |
| `out/renders/*.png`, `out/preview.glb` | previews; glb has named part nodes for annotation |
| `gate.json` | the PASS result of `jkit gate` for the delivered commit |

## 2. Professional flow
sketch/reference → main stone → ring size → setting structure → `design.json` → build → **gate** → render check → wax/resin → casting → finishing → setting → polish/plating.

## 3. Manufacturing limits
Defined only in `rules/gate.json` (each with source URL; see `docs/gate.md` for the measured quantity behind each rule).
Covered: single connected body, watertight mesh, STEP re-import, band / gallery / prong shaft / prong tip / seat-residual wall
(measured per named part and region), seat depth ≤ fraction of prong, prong retention (tip above girdle, girdle overlap in top
view, ≥3 retaining prongs), stone–metal interference, culet clearance to finger bore and to metal, inner circumference vs
declared size, minimum metal–metal opening, weight sanity, measured carat vs declared (warning).
- **Only the owner (黄治文 / Juwan-Hwang) may change `rules/gate.json`** and must re-record `rules/gate.lock`
  (`sha256sum rules/gate.json | awk '{print $1"  gate.json"}' > rules/gate.lock`). An agent that meets a failing rule fixes the design or builder.
- Workshop feedback that contradicts a threshold goes to the owner as a proposed rules change, with its source.

## 4. Ring size
- Stored as **inner circumference in mm** (ISO 8653:2016 / GB/T 11888-2021): `size.inner_circumference_mm`, plus `size.declared {system, value}`.
- HK 港码 and mainland 内地码 are different tables (Chow Sang Sang chart). Never merge "China/HK" into one column.
- `jkit size <system> <value>` gives the circumference; the gate checks the measured bore against the declared size.
- Wide bands: consider +½ size (designer decision, not gated).

## 5. Version control & delivery
- One directory per piece: `designs/<id>/`. One commit per meaningful change, message states what changed (`ring-01: prong 1.0→1.1 mm`).
- Install the hook: `ln -sf ../../scripts/pre-commit .git/hooks/pre-commit` (gates every design touched; any change to `jkit/` or `rules/` re-gates all designs).
- CI (`.github/workflows/ci.yml`) runs tests, the rules lock check and build+gate on every design.
- Through any face, `commit_design` / `tag_release` refuse unless the gate passes on exactly the committed files (fingerprint over spec, rules, built files and builder/gate code).
- **Tag `<id>-v<n>` and deliver to a workshop only if `jkit gate` passes on that exact commit.** A failing earlier version
  keeps its tag; record its gate failure (`designs/<id>/gate-v<n>.json` + `notes` in design.json).

## 6. Licensing of borrowed material
MIT/Apache: may copy with notice (header comment + CREDITS.md). GPL/LGPL/non-commercial/unlicensed: study only, reimplement in
our own code, still cite as inspiration. Every borrowed code/data/rule/threshold/idea → CREDITS.md with URL + license.
