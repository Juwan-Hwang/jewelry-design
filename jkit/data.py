"""Reference data. All lengths mm, densities g/cm^3. Plain JSON tables in jkit/tables/, each carrying its source.

  tables/metals.json          alloy density + casting shrinkage  <- vul-os/kerf metal_cost.py / casting_export.py (MIT, with notice)
  tables/gems_loupewise.json  RI / SG / hardness for 132 gems     <- Loupewise Gem Property Dataset c99bda66976c (CC BY 4.0)
  tables/gem_proportions.json round brilliant defaults + GIA Excellent ranges + Tolkowsky (Hemphill 1998) (facts, cited)
  tables/ring_sizes.json      HK/CN (Chow Sang Sang) + US/UK/JP (kerf ring.py, MIT)  -> see jkit/sizes.py

Manufacturing THRESHOLDS are not here: they live only in rules/gate.json (owner-locked).
"""
import json, math, os

_D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tables")


def _load(name):
    return json.load(open(os.path.join(_D, name)))


_METALS_T = _load("metals.json")
METALS = _METALS_T["metals"]
_GEMS_T = _load("gems_loupewise.json")
GEMS = _GEMS_T["gems"]
GEM_PROPORTIONS = _load("gem_proportions.json")
ROUND_BRILLIANT = {k: v for k, v in GEM_PROPORTIONS["round_brilliant"]["model_default"].items() if k != "note"}

# Approx diameter (mm) for round brilliant by carat (common industry chart; only a starting point —
# the gate measures the real carat from stone volume x SG).
ROUND_CARAT_TO_MM = [
    (0.25, 4.1), (0.33, 4.4), (0.50, 5.1), (0.75, 5.8), (1.00, 6.5),
    (1.25, 6.9), (1.50, 7.4), (2.00, 8.2), (3.00, 9.4),
]


def gem_sg(material="diamond"):
    g = GEMS.get(material)
    return g["sg_typical"] if g else None


def round_diameter_for_carat(ct: float) -> float:
    pts = ROUND_CARAT_TO_MM
    if ct <= pts[0][0]:
        return pts[0][1] * (ct / pts[0][0]) ** (1 / 3)
    for (c0, d0), (c1, d1) in zip(pts, pts[1:]):
        if c0 <= ct <= c1:
            return d0 + (d1 - d0) * (ct - c0) / (c1 - c0)
    c, d = pts[-1]
    return d * (ct / c) ** (1 / 3)


def ring_inner_diameter(size) -> float:
    """size spec (dict) -> inner diameter mm, via jkit.sizes (canonical = inner circumference)."""
    from . import sizes
    return sizes.inner_circumference(size) / math.pi


def dump():
    return {"metals": _METALS_T, "gems": {"source": _GEMS_T["source"], "count": len(GEMS),
                                          "diamond": GEMS.get("diamond")},
            "gem_proportions": GEM_PROPORTIONS, "round_carat_to_mm": ROUND_CARAT_TO_MM}
