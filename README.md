# 自主设计珠宝 Jewelry Design

自己设计的戒指、项链吊坠、耳环等首饰，最终产出可直接交给任意定制工坊生产的通用文件。

> **最高原则：一切以 AI 用起来方便为准，见 [PHILOSOPHY.md](PHILOSOPHY.md)。**

## 用法（AI）
```bash
source /workspace/tools/env.sh
python -m jkit build designs/<id>/design.json   # 全量：STEP/STL/GLB/渲染/图纸/报告，输出一个 JSON 报告
python -m jkit build designs/<id>/design.json --no-render --no-drawing   # 快速迭代（约 7 s + 导入）：STEP/STL/GLB/报告
python -m jkit resolve designs/<id>/design.json designs/<id>/annotations/<x>.json   # 人工标注 → 部件 / spec 路径 / 局部几何
python -m jkit types | python -m jkit data
```
每条命令 stdout 只输出一个 JSON。`report.json` 含 `timings_s`（各阶段秒数）与 `skipped`（被跳过、可能过期的产物）。

### 人工标注回路
`out/preview.glb`（每个命名部件一个节点：`band`、`prong[0..3]`、`gallery`、`stone[0]`；白金 PBR / 透明主石；mm，glTF Y-up）
供任意 glTF 查看器打开；人在上面点选/圈选并写备注，存为 annotations JSON；AI 跑 `resolve` 得到对应部件、控制它的 spec 路径、
当前值与工艺下限、局部壁厚和到主石距离，再改 `design.json` 快速重建。格式与坐标系见 [docs/annotations.md](docs/annotations.md)。

## 分工
- **设计**：黄治文（款式、尺寸、材质、主石）
- **建模 / 出图 / 检查**：Hark，使用自研 AI 原生工具 `jkit`（Python + CadQuery/OpenCASCADE）

## 目录
```
designs/<作品名>/
  design.json            唯一的设计源（参数化规格）
  out/metal.step         金属精确实体（Rhino / JewelCAD / MatrixGold）
  out/assembly.step      金属 + 主石装配
  out/<作品名>.stl       交付打印蜡版/树脂版（封闭网格，mm）
  out/drawing.pdf        标注尺寸的三视图 + 标题栏
  out/preview.glb        网页预览（命名部件节点，≤3 MB）
  out/parts.json         部件表：id、spec_paths、当前值、锚点、bbox、centroid（jkit 坐标系）
  out/renders/*.png      渲染预览
  annotations/*.json     人工标注（见 docs/annotations.md）
  out/report.json        工艺检查、体积、估重
```
规则详见 [RULES.md](RULES.md)。
