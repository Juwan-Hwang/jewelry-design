# jewelry-design · jkit

**English** · [简体中文](README.zh-CN.md)

**jkit is a jewelry CAD toolchain built for AI.** One `design.json` in; workshop-ready STEP / STL /
drawing PDF / renders out. Every piece must first pass a **deterministic manufacturing gate** (wall thickness, prongs,
openings, stone seats, ring size… all measured on the built geometry) before it can be delivered.

<p align="center">
  <img src="designs/ring-03-six-claw/out/renders/hero.png" width="32%" alt="ring-03 six-prong, Pt950">
  <img src="designs/ring-02-cathedral-halo/out/renders/hero.png" width="32%" alt="ring-02 cathedral hidden halo, Pt950">
  <img src="designs/ring-01-solitaire/out/renders/hero.png" width="32%" alt="ring-01 solitaire, 18K white gold">
</p>

## Examples

Three example rings built and gated end to end with jkit; they double as its regression tests.

| Example | Style | Metal | Size | Gate | Metal weight |
|---|---|---|---|---|---|
| [ring-03-six-claw](designs/ring-03-six-claw) | High six-prong setting; prongs flow into a slim fluted post; low shoulders | Pt950 | HK 12 | 207/207 pass | 4.91 g |
| [ring-02-cathedral-halo](designs/ring-02-cathedral-halo) | Cathedral shoulders + hidden halo + pavé | Pt950 | HK 12 | 296/296 pass | 6.33 g |
| [ring-01-solitaire](designs/ring-01-solitaire) | Classic solitaire | 18K white gold | HK 12 | 55/55 pass | 3.27 g |

Each example directory holds `design.json` (the single source of truth), `gate.json` (gate result and fingerprint) and
`out/` (`metal.step`, STL, `preview.glb`, `drawing.pdf` with stone schedule, `renders/`, `report.json`). The iteration
history of ring-03, with an honest version-by-version comparison against the reference piece, is in
[docs/design-log-ring-03.md](docs/design-log-ring-03.md).

> Carat weights come from the model; casting shrinkage is assumed at 2% and not measured. Have a bench jeweller
> verify stone seats and dimensions before ordering.

## Why jkit

- **Built for AI, with a workbench for people**: every tool runs headless (text in, exactly one JSON object out,
  reproducible), so any model (Claude, GPT, DeepSeek,
  Qwen, local Ollama…) works through the same tool table and none of them can bypass the gate. People use the
  `jkit serve` workbench: rotate the 3D model, click or lasso a spot and write what to change; the note goes to the agent. Principles in
  [PHILOSOPHY.md](PHILOSOPHY.md); the manual for models is [AGENTS.md](AGENTS.md).
- **A gate, not taste**: `jkit gate` measures the **built geometry** (ray casting, ~10 s). Thresholds live only in
  [`rules/gate.json`](rules/gate.json), each with a source URL, locked by `rules/gate.lock`; every change must be logged
  ([docs/gate.md](docs/gate.md)). No pass, no design commit, no tag.
- **Speaks workshop**: deterministic STEP, closed single-body STL, three-view PDF with stone schedule; ring sizes stored
  as inner circumference in mm and converted between HK / mainland China / US and more.
- **Parametric modelling**: fair B-spline prongs and shanks, S-spine prongs, fused slim post with flutes, cathedral
  shoulders, hidden halo, pavé with beads, fillets, and brilliant-cut rendering with refraction and fire.

## Quick start

```bash
pip install cadquery && pip install -e ".[test,mcp]"
jkit build designs/ring-01-solitaire/design.json      # build into out/
jkit gate  designs/ring-01-solitaire/design.json      # exit 0 = pass
jkit size hk 12                                       # ring size conversion
ln -sf ../../scripts/pre-commit .git/hooks/pre-commit # gate on every commit
python -m pytest -q
```

## Four faces, one tool table (`jkit/tools.py`)

| Face | Command | For |
|---|---|---|
| CLI | `jkit tools` · `jkit <tool> --json '{"id":"ring-03-six-claw"}'` | any agent with a shell |
| MCP | `jkit mcp` | Claude Desktop / Claude Code / Codex / Cursor; configs in [docs/mcp.md](docs/mcp.md) |
| Agent | `jkit agent "<instruction>"` | any OpenAI-compatible API or Anthropic; config [jkit.toml.example](jkit.toml.example), keys from env only |
| Workbench | `jkit serve` → http://127.0.0.1:8765 | humans: 3D preview, click-to-annotate (handed to the agent), live activity feed, gate report |

Tools: `list_designs read_design get_schema validate_design write_design patch_design build gate resolve_annotations
render_views diff_builds list_parts read_report commit_design tag_release ring_size list_types`.
Specs are validated against a strict [JSON Schema](jkit/schema/design.schema.json); fields are documented in
[docs/spec.md](docs/spec.md).

Docker: `docker compose up -d` (image `ghcr.io/juwan-hwang/jkit`, amd64 + arm64).

## Workflow

```
design.json → build → gate ─pass→ renders/drawing → commit → release → workshop
                        └fail→ read failed[] and measured values → edit design.json (never the thresholds)
human notes on preview.glb → jkit resolve → mapped to part and parameters → edit again
```

## Repository layout

```
designs/<id>/        design.json · gate.json · out/
jkit/                builders, gate, exporters, renderer, drawings, CLI / MCP / agent / serve
rules/               gate.json (thresholds + sources + change log) · gate.lock
docs/                spec · gate · mcp · annotations · design logs · friction logs
tests/  scripts/  .github/workflows/   tests, pre-commit, CI (full build + gate on every push)
```

## Credits and license

Every borrowed piece of code, data, rule and threshold is cited with its source and license in
[CREDITS.md](CREDITS.md) (MIT/Apache copied with notice; GPL/LGPL/non-commercial studied only and reimplemented).
Code and examples in this repository © 2026 Juwan-Hwang, all rights reserved; third-party content under its own license.
