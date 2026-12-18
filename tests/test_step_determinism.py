"""assembly.step colour block is written in a canonical order (OCCT emits it in hash-map order)."""
import re
import cadquery as cq
from jkit.build import _canonical_styles, _normalize_step


def _asm(path, order):
    shapes = {"metal": (cq.Workplane().box(4, 4, 1).val(), cq.Color(0.85, 0.85, 0.85)),
              "stone_0": (cq.Workplane().sphere(1).translate((0, 0, 2)).val(), cq.Color(0.8, 0.9, 1.0)),
              "stone_1": (cq.Workplane().sphere(0.5).translate((1.5, 0, 2)).val(), cq.Color(0.8, 0.9, 1.0))}
    a = cq.Assembly(name="t")
    for k in order:
        a.add(shapes[k][0], name=k, color=shapes[k][1])
    (a.export(path) if hasattr(a, "export") else a.save(path))
    _normalize_step(path, "t assembly")
    return open(path, encoding="latin-1").read()


def test_style_block_canonical_and_idempotent(tmp_path):
    txt = _asm(str(tmp_path / "a.step"), ["metal", "stone_0", "stone_1"])
    assert _canonical_styles(txt) == txt                                   # already canonical, idempotent
    styled = [int(x) for x in re.findall(r"STYLED_ITEM\('color',\(#\d+\),#(\d+)\)", txt)]
    assert styled == sorted(styled) and len(styled) == 3
    assert len(re.findall(r"COLOUR_RGB\(", txt)) == 2                      # metal + one shared stone colour


def test_permuted_style_block_is_restored(tmp_path):
    txt = _asm(str(tmp_path / "a.step"), ["metal", "stone_0", "stone_1"])
    pairs = re.findall(r"(MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION\('',\(#\d+\),#)(\d+)(\);\n#\d+ = STYLED_ITEM\('color',\(#\d+\),#)(\d+)", txt)
    assert len(pairs) == 3
    swapped = txt
    (a1, c1, b1, s1), (a2, c2, b2, s2) = pairs[1], pairs[2]
    swapped = swapped.replace(a1 + c1 + b1 + s1, "@@1").replace(a2 + c2 + b2 + s2, a2 + c1 + b2 + s1)
    swapped = swapped.replace("@@1", a1 + c2 + b1 + s2)                      # same file, two stones' pairs swapped
    assert swapped != txt and _canonical_styles(swapped) == txt
