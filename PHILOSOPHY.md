# PHILOSOPHY — 最高原则（贯穿始终）

> 一切以 AI 用起来方便为准。完全不需要考虑人类。
> All decisions — language, formats, layout, tooling, workflow — optimise for an AI agent operating the repo.
> The only human-facing artifacts are the workshop drawing (PDF), preview renders and preview.glb.

Decisions are made by the agent itself; it does not ask the human — except thresholds, which belong to the owner (§ Gate).

## Why
If the tools are AI-native, every gain in model capability converts directly into design capability. The toolkit
must never be the bottleneck: composable primitives, rich machine-readable feedback, fast deterministic iteration.
Intelligence lives in the model, not in a GUI.

## Toolkit rules (jkit)
1. **Text in, JSON out.** One `design.json` per piece. Every CLI command prints exactly one JSON object; errors are JSON with a trace; exit codes are meaningful.
2. **Parametric and deterministic.** Same spec → same geometry. Git history is the design history.
3. **Closed feedback loop.** Build → gate → (failed rule, part, region, measured value, limit, source) → edit spec → rebuild.
4. **Composable primitives over features.** New design types register a builder that also returns named parts.
5. **Plain data tables** in `jkit/tables/*.json`, each with its source and license.
6. **Headless, dependency-light, reproducible.** Python + CadQuery (OpenCASCADE), trimesh, numpy. No GPU/GUI.
7. **Industry-compatible outputs.** STEP, watertight STL, dimensioned PDF, glTF.
8. **Units mm, axes fixed.** Finger axis +Y, ring top +Z, origin ring centre.

## Deterministic gate over AI judgement
- A design is good iff `jkit gate` passes. Not "looks right", not "spec says 1.0 mm".
- The gate **measures the built geometry** and trusts no spec value (a spec can say prong_d 1.0 while the cut tip is 0.6).
- Unmeasured is never a pass (`not_evaluated` fails).
- Thresholds live only in `rules/gate.json`, each with a source URL, sha256-locked in `rules/gate.lock`.
  **Only the owner may change thresholds.** Agents change designs or builders, never rules.

## Attribution
Every borrowed piece of code, data, rule, threshold or design idea is cited with URL + license in `CREDITS.md`;
copied files carry a header notice. Licensing: MIT/Apache may be copied with notice; GPL/LGPL/non-commercial/no-license
may only be studied and reimplemented in our own code.

## External projects are a parts library
We do not adopt foreign engines/frameworks wholesale (see kerf eval: data/rules borrowed, engine rejected).
We take the best part (a table, a rule design, an algorithm), cite it, and fit it to jkit's JSON-in/JSON-out contract.

## Language choice
Python (largest CAD-scripting share in model training data; CadQuery → OpenCASCADE). JSON (not YAML): strict, unambiguous.
