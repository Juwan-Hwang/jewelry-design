# 自主设计珠宝 Jewelry Design

自己设计的戒指、项链吊坠、耳环等首饰，最终产出可直接交给任意定制工坊生产的通用文件。

## 分工
- **设计**：黄治文（款式、尺寸、材质、主石）
- **建模 / 出图 / 检查**：Hark（CadQuery，OpenCASCADE 精确实体内核）

## 目录
```
designs/<作品名>/
  brief.md        设计说明（款式、圈号、金属、主石、参考图）
  model.py        参数化建模源码
  <作品名>.step   精确实体，可在 Rhino / JewelCAD / MatrixGold 打开修改
  <作品名>.stl    交付打印蜡版/树脂版
  drawing.pdf     标注尺寸的三视图
  renders/        预览渲染图
```
规则详见 [RULES.md](RULES.md)。
