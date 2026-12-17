"""Ring size tables: HK vs mainland (Chow Sang Sang chart), canonical inner circumference."""
import math
from jkit import sizes


def test_hk_cn_differ_chow_sang_sang():
    # https://cdn.chowsangsang.com/eshop/hk/web/Ring_Size_Chi.pdf : 54.3 mm = HK 15 = CN 14
    assert sizes.to_circumference("hk", 15) == 54.3
    assert sizes.to_circumference("cn", 14) == 54.3
    assert sizes.from_circumference("hk", 54.3) == 15
    assert sizes.from_circumference("cn", 54.3) == 14


def test_hk12_is_50_9_not_old_formula():
    c = sizes.to_circumference("hk", 12)
    assert c == 50.9
    assert abs(c / math.pi - 16.2) < 0.01  # chart inner diameter 16.2 mm
    old = 40 + 12  # v1 formula (40+s) gave 52.0 mm = HK13
    assert sizes.from_circumference("hk", old) == 13


def test_declared_and_canonical():
    spec = {"inner_circumference_mm": 50.9, "declared": {"system": "hk", "value": 12}}
    d = sizes.declared(spec)
    assert d["circumference_mm"] == 50.9 and d["step_mm"] > 0
    assert sizes.inner_circumference(spec) == 50.9
    assert sizes.inner_circumference({"system": "hk", "value": 12}) == 50.9


def test_us_uk_from_kerf():
    assert abs(sizes.to_circumference("us", 6) - math.pi * (11.63 + 0.8128 * 6)) < 1e-3
    assert sizes.to_circumference("uk", "N") == 54.4
