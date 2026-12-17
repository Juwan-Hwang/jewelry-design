"""Reference data. All lengths in mm, densities in g/cm^3.

Every table is plain data so an agent can read/extend it without touching logic.
"""
import math

# Metal densities (approximate; alloy recipes vary by refinery).
METALS = {
    "au750_white":  {"name": "18K white gold", "density": 15.0, "min_wall": 1.0, "min_prong": 0.8},
    "au750_yellow": {"name": "18K yellow gold", "density": 15.5, "min_wall": 1.0, "min_prong": 0.8},
    "au750_rose":   {"name": "18K rose gold", "density": 15.0, "min_wall": 1.0, "min_prong": 0.8},
    "pt950":        {"name": "Platinum 950", "density": 20.1, "min_wall": 1.0, "min_prong": 0.8},
    "ag925":        {"name": "Sterling silver 925", "density": 10.36, "min_wall": 1.2, "min_prong": 1.0},
}

# Round brilliant proportions (Tolkowsky-ish ideal, fractions of girdle diameter).
ROUND_BRILLIANT = {
    "table": 0.56,
    "crown_height": 0.155,
    "girdle": 0.03,
    "pavilion_depth": 0.431,
}

# Approx diameter (mm) for round brilliant by carat (industry chart).
ROUND_CARAT_TO_MM = [
    (0.25, 4.1), (0.33, 4.4), (0.50, 5.1), (0.75, 5.8), (1.00, 6.5),
    (1.25, 6.9), (1.50, 7.4), (2.00, 8.2), (3.00, 9.4),
]

def round_diameter_for_carat(ct: float) -> float:
    pts = ROUND_CARAT_TO_MM
    if ct <= pts[0][0]:
        return pts[0][1] * (ct / pts[0][0]) ** (1 / 3)
    for (c0, d0), (c1, d1) in zip(pts, pts[1:]):
        if c0 <= ct <= c1:
            return d0 + (d1 - d0) * (ct - c0) / (c1 - c0)
    c, d = pts[-1]
    return d * (ct / c) ** (1 / 3)

def ring_inner_diameter(size_system: str, size) -> float:
    """Inner diameter in mm.

    hk  : Hong Kong / mainland China '港码'. Approx inner circumference = 40 + size (mm).
    us  : US sizes. d = 11.63 + 0.8128 * size.
    mm  : inner diameter given directly.
    circ: inner circumference given directly.
    """
    s = float(size)
    if size_system == "hk":
        return (40.0 + s) / math.pi
    if size_system == "us":
        return 11.63 + 0.8128 * s
    if size_system == "mm":
        return s
    if size_system == "circ":
        return s / math.pi
    raise ValueError(f"unknown size_system {size_system}")
