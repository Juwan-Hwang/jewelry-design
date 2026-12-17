# design.json schema (ring.solitaire)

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
