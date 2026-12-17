# 自主设计珠宝 Jewelry Design

自己设计的戒指、项链吊坠、耳环等首饰，最终产出可直接交给任意定制工坊生产的通用文件。

> **最高原则：一切以 AI 用起来方便为准，见 [PHILOSOPHY.md](PHILOSOPHY.md)。**

## 用法（AI）
```bash
source /workspace/tools/env.sh
python -m jkit build designs/<id>/design.json   # 输出一个 JSON 报告，文件写入 designs/<id>/out/
python -m jkit types | python -m jkit data
```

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
  out/renders/*.png      渲染预览
  out/report.json        工艺检查、体积、估重
```
规则详见 [RULES.md](RULES.md)。
