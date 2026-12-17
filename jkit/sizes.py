"""Ring sizes. Canonical unit: INNER CIRCUMFERENCE in mm (ISO 8653:2016; China GB/T 11888-2021).

Tables (jkit/tables/ring_sizes.json, each with its source):
  hk, cn : Chow Sang Sang chart https://cdn.chowsangsang.com/eshop/hk/web/Ring_Size_Chi.pdf (HK and mainland
           columns are DIFFERENT: 54.3 mm = HK 15 = CN 14). Values between table rows are interpolated linearly.
  jp     : Chow Sang Sang 日本 column (kerf's JIS table was REJECTED: it maps JP 13 -> 48.8 mm, ~4 sizes off
           CSSS's 53.1-54.3 mm; kept in the json only for the record).
  us     : ID = 11.63 + 0.8128*size; uk/au table. From vul-os/kerf ring.py (MIT, (c) 2026 Imran Paruk),
           https://github.com/vul-os/kerf, data copied with notice.
  eu, iso: size = circumference mm.  circ: circumference mm.  mm: inner diameter mm.

API (all pure, deterministic):
  to_circumference(system, value) -> mm
  declared(size_spec) -> {system, value, circumference_mm, step_mm, source} | None
  inner_circumference(size_spec) -> mm  (spec value "inner_circumference_mm" wins; else table lookup)
  from_circumference(system, circ) -> nearest size in that system;  nearest_all(circ) -> {system: size}
"""
import json, math, os

_T = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "tables", "ring_sizes.json")))
_CS = _T["csss_hk_cn"]
_K = _T["kerf_western"]
SYSTEMS = ("hk", "cn", "us", "uk", "au", "jp", "eu", "iso", "circ", "mm")


def _col(name):
    pts = [(r[name], r["circumference_mm"]) for r in _CS["rows"] if r[name] is not None]
    return sorted(pts)


def _interp(pts, x):
    xs = [p[0] for p in pts]
    if x < xs[0] or x > xs[-1]:
        raise ValueError(f"size {x} outside table range {xs[0]}..{xs[-1]}")
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x0 <= x <= x1:
            return y0 if x1 == x0 else y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return pts[-1][1]


def _step(pts, x):
    """circumference distance to the neighbouring table entry (smallest side)."""
    ys = [p[1] for p in pts]
    y = _interp(pts, x)
    d = [abs(y - v) for v in ys if abs(y - v) > 1e-9]
    return min(d)


def _uk_key(v):
    return str(v).strip().upper().replace(".5", "½").replace(" 1/2", "½")


def to_circumference(system, value):
    s = system.lower()
    if s in ("hk", "cn", "jp"):
        return round(_interp(_col(s), float(value)), 3)
    if s == "us":
        f = _K["us_id_formula"]
        return round(math.pi * (f["intercept_mm"] + f["slope_mm_per_size"] * float(value)), 3)
    if s in ("uk", "au"):
        return _K["uk_au_circumference_mm"][_uk_key(value)]
    if s in ("eu", "iso", "circ"):
        return float(value)
    if s == "mm":
        return round(math.pi * float(value), 3)
    raise ValueError(f"unknown size system {system}; known {SYSTEMS}")


def step_mm(system, value):
    s = system.lower()
    if s in ("hk", "cn", "jp"):
        return round(_step(_col(s), float(value)), 3)
    if s == "us":
        return round(math.pi * _K["us_id_formula"]["slope_mm_per_size"] * 0.5, 3)  # half sizes
    if s in ("uk", "au"):
        return 0.6
    if s == "mm":
        return round(math.pi * 0.1, 3)
    return 1.0  # eu / iso / circ: 1 mm circumference steps (ISO 8653)


def source(system):
    return _CS["source"]["url"] if system in ("hk", "cn", "jp") else (
        _K["source"]["url"] if system in ("us", "uk", "au") else "ISO 8653:2016 (size = inner circumference mm)")


def declared(size):
    if not size:
        return None
    d = size.get("declared") or ({"system": size["system"], "value": size["value"]} if "system" in size else None)
    if d is None:
        if "inner_circumference_mm" in size:
            return {"system": "circ", "value": size["inner_circumference_mm"],
                    "circumference_mm": float(size["inner_circumference_mm"]), "step_mm": 1.0,
                    "source": source("circ")}
        return None
    return {"system": d["system"], "value": d["value"],
            "circumference_mm": to_circumference(d["system"], d["value"]),
            "step_mm": step_mm(d["system"], d["value"]), "source": source(d["system"])}


def inner_circumference(size):
    if "inner_circumference_mm" in size:
        return float(size["inner_circumference_mm"])
    return declared(size)["circumference_mm"]


def from_circumference(system, circ):
    s = system.lower()
    if s in ("hk", "cn", "jp"):
        pts = _col(s)
        return min(pts, key=lambda p: abs(p[1] - circ))[0]
    if s == "us":
        f = _K["us_id_formula"]
        return round(((circ / math.pi - f["intercept_mm"]) / f["slope_mm_per_size"]) * 2) / 2
    if s in ("uk", "au"):
        t = _K["uk_au_circumference_mm"]
        return min(t, key=lambda k: abs(t[k] - circ))
    if s in ("eu", "iso", "circ"):
        return round(circ * 2) / 2
    if s == "mm":
        return round(circ / math.pi, 2)
    raise ValueError(system)


def nearest_all(circ):
    out = {}
    for s in ("hk", "cn", "us", "uk", "jp", "eu"):
        try:
            out[s] = from_circumference(s, circ)
        except Exception:
            out[s] = None
    return out


def table():
    return _T
