# jewelry-design · jkit

[English](README.md) · **简体中文**

**jkit：为 AI 设计的珠宝 CAD 工具链。** 一个 `design.json` 进，工坊可用的 STEP / STL / 图纸 PDF / 渲染图出；
每件作品都要先过一道**确定性制造闸门**（壁厚、镶爪、开孔、石位、圈号……全部在实测几何上测量），过了才能交付。

*AI-first jewelry CAD: one JSON spec in, workshop-ready STEP/STL/drawing/renders out, gated by deterministic,
source-cited manufacturing checks measured on the built geometry.*

<p align="center">
  <img src="designs/ring-03-six-claw/out/renders/hero.png" width="32%" alt="ring-03 六爪 Pt950">
  <img src="designs/ring-02-cathedral-halo/out/renders/hero.png" width="32%" alt="ring-02 教堂隐形光环 Pt950">
  <img src="designs/ring-01-solitaire/out/renders/hero.png" width="32%" alt="ring-01 单钻 18K 白金">
</p>

## 示例

三枚用 jkit 从规格到闸门全流程做出的示例戒指，同时也是工具的回归测试。

| 示例 | 款式 | 金属 | 圈号 | 闸门 | 金重 |
|---|---|---|---|---|---|
| [ring-03-six-claw](designs/ring-03-six-claw) | 六爪高镶，爪延伸成带槽细柱，低肩 | Pt950 | 港码 12 | 207/207 通过 | 4.91 g |
| [ring-02-cathedral-halo](designs/ring-02-cathedral-halo) | 教堂肩 + 隐形光环 + 密钉 | Pt950 | 港码 12 | 296/296 通过 | 6.33 g |
| [ring-01-solitaire](designs/ring-01-solitaire) | 经典单钻 | 18K 白金 | 港码 12 | 55/55 通过 | 3.27 g |

每个示例目录下：`design.json`（唯一真源）、`gate.json`（闸门结果与指纹）、`out/`（`metal.step`、STL、`preview.glb`、
`drawing.pdf` 含石表、`renders/`、`report.json`）。ring-03 的迭代过程与和参考款的逐版诚实对比见
[docs/design-log-ring-03.md](docs/design-log-ring-03.md)。

> 克拉数来自模型；铸造收缩率按 2% 假设、未实测。下单前请由工坊师傅核对石位与尺寸。

## 为什么是 jkit

- **为 AI 设计，也给人留了工作台**：所有工具都能无界面运行（文本进、一个 JSON 出、可复现），任何模型（Claude、GPT、DeepSeek、Qwen、本地 Ollama……）
  都通过同一张工具表操作，且都绕不过闸门。人用 `jkit serve`
  工作台：旋转 3D 模型，点选或圈选某处写下要改什么，批注直接交给 agent 修改。原则见 [PHILOSOPHY.md](PHILOSOPHY.md)，模型手册见 [AGENTS.md](AGENTS.md)。
- **闸门而不是审美判断**：`jkit gate` 在**构建出的几何**上量（射线法，约 10 秒），阈值只在
  [`rules/gate.json`](rules/gate.json)，每条附出处 URL，由 `rules/gate.lock` 锁定，改动必须写进变更记录
  （[docs/gate.md](docs/gate.md)）。不通过就不能 commit 设计、不能打 tag。
- **工坊语言**：确定性 STEP、封闭单体 STL、带石表的三视图 PDF；圈号按内周长 mm 存储，港码 / 内地码 / 美码互换。
- **参数化造型**：公平 B 样条爪与戒圈、S 形脊线爪、融合细柱 + 槽、教堂肩、隐形光环、密钉珠爪、圆角，以及带折射与火彩的明亮式切工渲染。

## 快速开始

```bash
pip install cadquery && pip install -e ".[test,mcp]"
jkit build designs/ring-01-solitaire/design.json      # 构建到 out/
jkit gate  designs/ring-01-solitaire/design.json      # exit 0 = 通过
jkit size hk 12                                       # 圈号换算
ln -sf ../../scripts/pre-commit .git/hooks/pre-commit # 每次提交自动过闸
python -m pytest -q
```

## 四种入口，一张工具表（`jkit/tools.py`）

| 入口 | 命令 | 适用 |
|---|---|---|
| CLI | `jkit tools` · `jkit <tool> --json '{"id":"ring-03-six-claw"}'` | 任何能跑 shell 的 agent |
| MCP | `jkit mcp` | Claude Desktop / Claude Code / Codex / Cursor，配置见 [docs/mcp.md](docs/mcp.md) |
| Agent | `jkit agent "<指令>"` | 任意 OpenAI 兼容 API 或 Anthropic；配置 [jkit.toml.example](jkit.toml.example)，密钥只读环境变量 |
| 工作台 | `jkit serve` → http://127.0.0.1:8765 | 人：3D 预览、点选批注（交给 agent 修改）、实时活动流、闸门报告 |

工具：`list_designs read_design get_schema validate_design write_design patch_design build gate resolve_annotations
render_views diff_builds list_parts read_report commit_design tag_release ring_size list_types`。
规格由严格的 [JSON Schema](jkit/schema/design.schema.json) 校验，字段说明见 [docs/spec.md](docs/spec.md)。

Docker：`docker compose up -d`（镜像 `ghcr.io/juwan-hwang/jkit`，amd64 + arm64）。

## 工作流

```
design.json → build → gate ─通过→ 渲染/图纸 → commit → release → 工坊
                        └不通过→ 读 failed[] 与实测值 → 改 design.json（不改阈值）
人在 preview.glb 上的批注 → jkit resolve → 定位到零件与参数 → 再改
```

## 仓库结构

```
designs/<id>/        design.json · gate.json · out/
jkit/                构建器、闸门、导出、渲染、图纸、CLI / MCP / agent / serve
rules/               gate.json（阈值 + 出处 + 变更记录）· gate.lock
docs/                spec · gate · mcp · annotations · 设计日志 · 使用摩擦记录
tests/  scripts/  .github/workflows/   测试、pre-commit、CI（每次推送全量构建 + 过闸）
```

## 致谢与许可

借用的代码、数据、规则与阈值都在 [CREDITS.md](CREDITS.md) 注明出处和许可（MIT/Apache 带声明复制；GPL/LGPL/非商用仅参考、
自行重写）。本仓库代码与示例 © 2026 Juwan-Hwang，保留所有权利；第三方内容遵循各自许可。
