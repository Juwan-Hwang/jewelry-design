# CREDITS — borrowed code, data, rules, thresholds and ideas

Every entry: what we took, where it lives here, source URL, license/terms, how it was used (copied / data with notice / facts cited / idea reimplemented).

## Data copied with notice
| what | where in jkit | source | license / terms | use |
|---|---|---|---|---|
| Alloy densities (18K white/yellow/rose, Pt950, Ag925) | `jkit/tables/metals.json` | vul-os/kerf `jewelry/metal_cost.py` @ 82161603 — https://github.com/vul-os/kerf/blob/82161603e5732568815d2f4a21eec862bcd146b9/packages/kerf-cad-core/src/kerf_cad_core/jewelry/metal_cost.py (kerf cites WGC, Legor, PGI, Handy & Harman) | MIT, © 2026 Imran Paruk | values copied with notice |
| Casting shrinkage % | `jkit/tables/metals.json` | kerf `jewelry/casting_export.py` @ 82161603 (kerf cites Legor, PGI, Stuller) | MIT, © 2026 Imran Paruk | values copied with notice (not yet applied to geometry) |
| US ring size formula, UK/AU letter table, JP JIS table | `jkit/tables/ring_sizes.json` (`kerf_western`) | kerf `jewelry/ring.py` @ 82161603 | MIT, © 2026 Imran Paruk | US & UK/AU used; **JP table rejected** (disagrees with CSSS by ~4 sizes), kept for the record |
| Gem properties (RI, SG, dispersion, hardness; 132 gems) | `jkit/tables/gems_loupewise.json` | Loupewise Gem Property Dataset, version c99bda66976c (2026-10-19), https://gemid-labs.com/data/ | CC BY 4.0 — "Loupewise. Loupewise Gem Property Dataset (version c99bda66976c). 2026-10-19. Licensed CC BY 4.0. https://gemid-labs.com/data/" | field subset; diamond SG 3.52 → gate's measured carat |

## Facts cited (numbers only, no text copied)
| what | where | source |
|---|---|---|
| HK 港码 / 內地 / JP / US / TW ring size table (circumference, inner diameter) | `jkit/tables/ring_sizes.json` (`csss_hk_cn`), `jkit/sizes.py` | Chow Sang Sang 戒指圈度指南, https://cdn.chowsangsang.com/eshop/hk/web/Ring_Size_Chi.pdf (© 2017 周生生) |
| Size = inner circumference mm | `jkit/sizes.py` | ISO 8653:2016; GB/T 11888-2021 https://std.samr.gov.cn/gb/search/gbDetailed?id=CE1E6A1DD4E058F6E05397BE0A0A68DF |
| GIA Excellent cut ranges | `jkit/tables/gem_proportions.json` | GIA, Estimating a Cut Grade, https://www.gia.edu/dam/jcr:eb4f573d-f7a2-4750-a352-94fee1c12275/Estimating-a-cut-grade-booklet.pdf (transcribed from scout notes; re-verify) |
| Tolkowsky ideal (53 % / 34.5° / 40.75°) | `jkit/tables/gem_proportions.json` | Hemphill et al. 1998, G&G, https://www.gia.edu/gems-gemology/fall-1998-an-analysis-of-brilliance-hemphill (transcribed from scout notes; re-verify) |
| Gate thresholds | `rules/gate.json` (`sources`) | i.materialise gold/silver guides; Shapeways gold; Stuller production standards (https://assets.stullercloud.com/das/118331137.pdf, https://assets.stullercloud.com/web/apps/images/kbpdfs/stu7283-cadcamproductionstandards.pdf); Cooksongold casting guidelines; 3D Werk design-for-casting guide; Jewellery CAD Studios prong guide; eCadCam casting prep — full URLs per rule in `rules/gate.json` |

## Design ideas (reimplemented, no code copied)
| idea | where | source | license |
|---|---|---|---|
| Rule table where every limit cites a source; own floors labelled as own; unmeasured ≠ pass (`not_evaluated`) | `rules/gate.json`, `jkit/gate.py` | earthtojake/text-to-cad `packages/cad/src/cad/_internal/dfm/rules.py`, https://github.com/earthtojake/text-to-cad | MIT |
| Ray wall thickness per body; split bodies before measuring | `jkit/gate.py` (`wall_rays`, per-part segmentation) | text-to-cad `trimesh/_printing.py`, `skills/dfam-check`; trimesh `proximity.thickness` https://github.com/mikedh/trimesh | MIT |
| Exact B-rep interference check with JSON findings | `jkit/gate.py` (`stone.interference`) | text-to-cad `_internal/interference.py` | MIT |
| spec → verify → measure self-check loop for agents | `jkit gate` CLI contract | pzfreo/build123d-mcp, https://github.com/pzfreo/build123d-mcp | Apache-2.0 |
| Numbers-in-checklist QC (`cad_qc`) — shown insufficient because it trusts inputs | motivation for measuring geometry | kerf `jewelry/cad_qc.py` | MIT |

## Code copied with notice
| what | where | source | license | use |
|---|---|---|---|---|
| three.js r170: `three.module.min.js`, `GLTFLoader.js`, `OrbitControls.js`, `BufferGeometryUtils.js`, `RoomEnvironment.js` | `jkit/static/vendor/three/` (+ `LICENSE`, `NOTICE`) | npm `three@0.170.0`, https://github.com/mrdoob/three.js | MIT, © 2010-2024 three.js authors | copied unmodified, served locally by `jkit serve` (offline) |

## Dependencies (runtime)
CadQuery / OCP (Apache-2.0; OCCT LGPL-2.1 with exception, linked not copied), trimesh (MIT), numpy/scipy (BSD), rtree (MIT), matplotlib (PSF-style), networkx (BSD), jsonschema (MIT, https://github.com/python-jsonschema/jsonschema).
Optional: `mcp` Python SDK (MIT, https://github.com/modelcontextprotocol/python-sdk) for `jkit mcp` (built-in JSON-RPC fallback is our own code).
`jkit serve` uses only the Python standard library (`http.server`, PSF). LLM providers are called with stdlib `urllib` (no SDKs).
Wire formats followed (facts, no code): OpenAI Chat Completions tool calling, Anthropic Messages tool use, MCP spec (https://modelcontextprotocol.io).

## Studied, not used (license)
GPL/LGPL/non-commercial projects listed in the borrow scout (e.g. freecad-gemstone LGPL-2.1, OpenGemCutting non-commercial ≥ v2.1.1, MeshLib non-commercial, pymeshfix GPL-3.0): nothing copied.
