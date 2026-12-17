# jewelry-design · jkit

> **中文摘要**：自主设计首饰（戒指、吊坠、耳环）的仓库，以及为 AI 设计的珠宝 CAD 工具 `jkit`。
> 一个 `design.json` → 构建出 STEP / STL / GLB / 三视图 PDF → **确定性闸门 `jkit gate`** 在实测几何上验证可制造性
> （壁厚、镶爪、石位、圈号、单体、封闭网格…）→ 通过才能提交/打 tag/交付工坊。阈值只在 `rules/gate.json`，
> 每条都有出处 URL，并由 `rules/gate.lock` 锁定 —— **只有仓库主人（黄治文）可以修改阈值**。圈号以内圈周长 mm 存储，
> 港码与内地码分表（周生生对照表）。最高原则：一切以 AI 用起来方便为准（[PHILOSOPHY.md](PHILOSOPHY.md)）。

Audience: an AI agent operating this repo. Humans only consume `out/drawing.pdf`, renders and `preview.glb`.

## What it is
- `jkit/` — Python package (CadQuery/OpenCASCADE + trimesh). Parametric builders, exporters, renderer, annotation resolver, and the **gate**.
- `designs/<id>/design.json` — the single source of truth per piece. Everything in `out/` is derived.
- `rules/gate.json` + `rules/gate.lock` — owner-locked manufacturing thresholds, each with a source URL.

## Principles (summary of PHILOSOPHY.md)
1. Everything optimised for an AI user: text in, exactly one JSON object out, headless, deterministic.
2. **Deterministic gate over AI judgement**: a design is deliverable iff `jkit gate` passes on the *built* geometry. The agent fixes designs, never thresholds.
3. **Attribution**: every borrowed code/data/rule/threshold/idea is cited (URL + license) in [CREDITS.md](CREDITS.md).
4. External projects are a parts library: copy MIT/Apache with notice; GPL/LGPL/non-commercial = study and reimplement only.

## Quick start
```bash
source /workspace/tools/env.sh            # sandbox; elsewhere: pip install cadquery && pip install -e ".[test,mcp]"
jkit build designs/ring-01-solitaire/design.json --no-render --no-drawing   # ~7 s model + export
jkit gate  designs/ring-01-solitaire/design.json                            # ~30-90 s, exit 0 = PASS
ln -sf ../../scripts/pre-commit .git/hooks/pre-commit                       # gate on every commit touching designs/jkit/rules
python -m pytest -q                                                         # unit + slow geometry tests
```
`python -m jkit ...` is equivalent to `jkit ...`.

## Three faces, one registry (`jkit/tools.py`)
Every capability is one tool (name, LLM-oriented description, JSON input schema, JSON output). Each face is generated from
that table, so **any model — local or via API — uses jkit exactly as Hark does**, and none of them can bypass the gate
(`commit_design` / `tag_release` refuse unless `gate` passes on exactly the files being committed). Manual for models: [AGENTS.md](AGENTS.md).

| face | command | for |
|---|---|---|
| CLI | `jkit tools` · `jkit <tool> --json '{"id": "ring-01-solitaire"}'` (`--json @file.json`) | any agent with a shell |
| MCP | `jkit mcp` (stdio; official `mcp` SDK if installed, else built-in JSON-RPC) | Claude Desktop / Claude Code / Codex / Cursor — configs in [docs/mcp.md](docs/mcp.md) |
| agent | `jkit agent "<instruction>"` · `jkit agent --annotations designs/<id>/annotations/x.json` | any OpenAI-compatible API (Ollama, LM Studio, vLLM, DeepSeek, Qwen, OpenAI…) or Anthropic; config `jkit.toml` ([example](jkit.toml.example)); keys **only** from env (`JKIT_API_KEY` / `OPENAI_API_KEY` / `ANTHROPIC_API_KEY`) |

Tools: `list_designs read_design get_schema validate_design write_design patch_design build gate resolve_annotations
render_views diff_builds list_parts read_report commit_design tag_release ring_size`. Specs are validated against the strict
[`jkit/schema/design.schema.json`](jkit/schema/design.schema.json) (unknown keys rejected; errors name the path and the allowed keys/values).

Event log: every tool call from any face appends one line to `.jkit/events.jsonl` (gitignored): `ts, actor
(hark|cli|mcp|agent:<model>|serve|pre-commit; override JKIT_ACTOR), tool, args summary, ok, result summary, gate verdict, artifacts, ms`.
Secrets are never logged.

## Workbench — `jkit serve` (本地工作台)
```bash
jkit serve                       # http://127.0.0.1:8765/ , opens the browser; Chinese UI; works offline (three.js vendored)
jkit serve --host 0.0.0.0        # LAN: remote clients read-only;  add --allow-write to let them submit annotations
```
3D viewer of `preview.glb` · 点选 / 圈选 annotations with notes → saved as `designs/<id>/annotations/<ts>.json`
([format](docs/annotations.md)) and, if `jkit.toml` has an `[agent]`, handed to `jkit agent --annotations` · live activity
feed (SSE over the event log: tool calls, gate pass/fail details, timings) · auto-reload when a new build lands ·
当前构建 / 上一版 before-after toggle · gate report panel. The CLI and `jkit mcp` start it in the background when it is
not running (disable: `--no-serve` or `JKIT_NO_SERVE=1`), so a local agent (Claude Code, Codex…) shows its work live.
HTTP API: see the docstring of `jkit/serve.py`.

## Deploy (optional)
`docker compose up -d` (image `ghcr.io/juwan-hwang/jkit`, linux/amd64 + arm64, built by `.github/workflows/docker.yml`)
serves the workbench on port 8765 with the repo mounted at `/repo`; run tools with
`docker compose exec jkit jkit <tool> --json '{...}'`, or MCP over SSH: `ssh host docker compose exec -T jkit jkit mcp`.

## Legacy commands (stdout = one JSON object; exit 0 ok, 1 failed verdict, 2 usage, 3 exception with `trace`)
| command | does | key output fields |
|---|---|---|
| `jkit build <design.json> [--no-render] [--no-drawing]` | spec → `out/` (metal.step, assembly.step, `<id>`.stl, stone_i.stl, preview.glb, parts.json, renders/, drawing.pdf, report.json) | `ok` (mesh closed + single body only), `check`, `meta`, `files`, `timings_s`, `skipped` |
| `jkit gate <design.json> [--build]` | measures built files against `rules/gate.json` | `ok`, `failed[]` (`rule@part.region`), `checks[]`, `measured`, `rules_sha256`, `rules_locked` |
| `jkit resolve <design.json> <annotations.json>` | human viewer notes → part, spec paths, limits, local geometry | see [docs/annotations.md](docs/annotations.md) |
| `jkit size <system> <value>` | ring size → inner circumference / diameter + equivalents | `inner_circumference_mm`, `step_mm`, `source`, `equivalents` |
| `jkit types` / `jkit data` | registered builders / reference tables with sources | |

Example:
```bash
$ jkit size hk 12
{"ok": true, "system": "hk", "value": "12", "inner_circumference_mm": 50.9, "inner_diameter_mm": 16.202, "step_mm": 1.0,
 "source": "https://cdn.chowsangsang.com/eshop/hk/web/Ring_Size_Chi.pdf", "equivalents": {"hk": 12.0, "cn": 11.0, "us": 5.5, "uk": "K", "jp": 10.0, "eu": 51.0}}
$ jkit gate designs/ring-01-solitaire/design.json
{"design": "ring-01-solitaire", "ok": true, "failed": [], "rules_locked": true, "n_checks": 49,
 "checks": [{"id": "wall.prong_tip", "status": "pass", "measured": 1.198, "limit": 0.8, "cmp": ">=", "unit": "mm",
             "part": "prong[0].tip", "source": ["https://i.materialise.com/en/3d-printing-materials/gold/design-guide", "..."]}, ...],
 "measured": {"weight_g": 3.27, "inner_circumference_mm": 50.9, "walls": {...}, "stones": [...]}}
```

## Workflow (mandatory order)
```
design.json ─▶ jkit build ─▶ jkit gate ──PASS──▶ (renders/drawing) ─▶ commit ─▶ tag <id>-v<n> ─▶ workshop
     ▲              │             │FAIL: read failed[] + measured.walls → edit design.json (never rules/)
     │              ▼             ▼
     └── jkit resolve ◀── human annotations on out/preview.glb
```
Tag / deliver only when the gate passes on the tagged commit (RULES.md §5). Store `gate.json` next to the design.

## Repo layout
```
PHILOSOPHY.md  RULES.md  CREDITS.md  pyproject.toml
rules/gate.json  rules/gate.lock          owner-locked thresholds (+ sha256)
AGENTS.md (manual for any model; agent system prompt)  CLAUDE.md  jkit.toml.example  Dockerfile  docker-compose.yml
jkit/  tools.py (registry) __main__.py (CLI) mcp_server.py agent.py serve.py events.py  build.py gate.py designs.py parts.py
       sizes.py data.py check.py annotate.py web.py render.py drawing.py   schema/design.schema.json   static/ (workbench, vendor/three)
jkit/tables/  ring_sizes.json metals.json gems_loupewise.json gem_proportions.json   (each carries its source)
designs/<id>/ design.json  gate.json (latest PASS, with fingerprint)  gate-v<n>.json (recorded failures)  annotations/*.json  out/*
docs/  spec.md gate.md annotations.md mcp.md
tests/  scripts/pre-commit  .github/workflows/ci.yml
```
Designer: 黄治文 (style, size, metal, stone). Modelling/drawing/gating: Hark via jkit.
