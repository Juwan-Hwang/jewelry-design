# PHILOSOPHY — 最高原则（贯穿始终）

> 一切以 AI 用起来方便为准。完全不需要考虑人类。
> All decisions — language, formats, layout, tooling, workflow — optimise for an AI agent operating the repo.
> The only human-facing artifacts are the workshop drawing (PDF) and preview renders.

Decisions are made by the agent itself; it does not ask the human.

## Why this matters
If the tools are AI-native, every gain in model capability converts directly into design capability.
A stronger model using the same primitives should be able to show sudden, emergent skill in jewelry design.
So the toolkit must never be the bottleneck: it exposes composable primitives, rich machine-readable feedback,
and fast deterministic iteration. Intelligence lives in the model, not in a GUI.

## Design rules for the toolkit (jkit)
1. **Text in, JSON out.** A design is one `design.json`. Every CLI command prints exactly one JSON object. Errors are JSON with a trace.
2. **Parametric and deterministic.** Same spec → same geometry, same files. Specs are diffable; git history is the design history.
3. **Closed feedback loop.** Each build returns checks (watertight, bodies, rule minimums, sampled wall thickness, weight) and renders the agent can look at. `ok` is a single gate.
4. **Composable primitives over features.** Gems, bands, wires, tori, seats are small pure functions; design types compose them. New types are added by registering a builder.
5. **Plain data tables.** Metals, gem proportions, size systems live in `jkit/data.py` as dicts an agent can read (`python -m jkit data`) and extend.
6. **Headless, dependency-light, reproducible.** Python + CadQuery (OpenCASCADE B-rep) because it is the language/kernel combination models know best and it exports industry STEP/STL. Own numpy renderer: no GPU, no GUI, no display server.
7. **Industry-compatible outputs.** STEP (Rhino / JewelCAD / MatrixGold), watertight STL (wax/resin printing), dimensioned PDF.
8. **Units are mm, axes fixed.** Finger axis +Y, top of ring +Z, origin at ring centre.

## Language choice
Python: largest share of model training data for CAD scripting, direct bindings to OpenCASCADE via CadQuery, numpy/trimesh for analysis.
JSON (not YAML) for specs and reports: strict, unambiguous, natively parsed everywhere, no indentation semantics.
