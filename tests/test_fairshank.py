"""shank.surface fair: one doubly periodic interpolating B-spline shank (jkit/engagement.py Shank.fair_solid), the zebra
diagnostic views, and a full fair-claw + fair-shank ring through build and gate (slow)."""
import json, math, os, shutil
import numpy as np
import pytest
import cadquery as cq
from scipy.interpolate import PchipInterpolator

from jkit import engagement as E, sizes, tools, render

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# frozen copy of the ring-03-six-claw v3 spec (fair claws, v_tip talons, fair shank)
SPEC03 = os.path.join(ROOT, "tests", "fixtures", "ring-03-six-claw-v3.json")


def _shanks():
    spec = json.load(open(SPEC03))
    r_in = sizes.inner_circumference(spec["size"]) / (2 * math.pi)
    sh = E._merged(E.SHANK_DEFAULTS, spec["shank"])
    peak = (8.82, 10.3043)  # the arch crest ring-03 builds with
    return E.Shank(r_in, sh, arch_peak=peak), E.Shank(r_in, sh, arch_peak=peak, surface="fair")


def test_loft_is_the_default_and_unchanged():
    loft, fair = _shanks()
    assert not loft.fair and isinstance(loft.f, PchipInterpolator) and isinstance(loft.g, PchipInterpolator)
    assert fair.fair and fair.knots == loft.knots


def test_fair_laws_are_c2_and_follow_the_outline():
    loft, fair = _shanks()
    th = np.arange(0.0, 180.0, 0.1)
    dr = np.abs(np.array([fair.r_out(t) - loft.r_out(t) for t in th]))
    dw = np.abs(np.array([fair.width(t) - loft.width(t) for t in th]))
    assert dr[th > 15].max() < 0.01 and dr.max() < 0.08   # only the arch crest (buried in the pedestal) rounds off
    assert dw.max() < 0.02
    knots = [k[0] for k in loft.knots[1:-1]]
    jump = lambda S: max(abs(float(S.f.derivative(2)(x + 1e-6)) - float(S.f.derivative(2)(x - 1e-6))) for x in knots)
    assert jump(loft) > 0.05      # PCHIP: curvature jumps at its knots (the stepped highlights)
    assert jump(fair) < 1e-5      # fair: C2
    assert fair.r_out(-20) == pytest.approx(fair.r_out(20), abs=1e-12)   # mirror-symmetric


def test_fair_rows_interpolated_by_one_valid_solid():
    loft, fair = _shanks()
    rows = fair.fair_rows()
    assert rows.shape == (180, fair.FAIR_NSEC, 3)
    # every row starts on the finger side (inner centreline) and is symmetric across y = 0
    assert np.allclose(rows[:, 0, 1], 0, atol=1e-6)
    r0 = np.linalg.norm(rows[:, 0, [0, 2]], axis=1)
    assert np.all(r0 < fair.r_in + 0.01)
    s = fair.solid()
    assert s.isValid() and len(s.Solids()) == 1
    assert len(s.Faces()) == 4                     # the doubly closed face split into 4 patches (robust booleans)
    v_loft = loft.solid().Volume()
    assert abs(s.Volume() - v_loft) / v_loft < 0.01


def test_fair_shank_survives_seat_cuts_and_clean():
    _, fair = _shanks()
    s = fair.solid()
    cuts = []
    for a in (15, 25, 35, 45, -15, -25, -35, -45):
        p, n = fair.surface(a)
        cuts.append(cq.Solid.makeCylinder(0.45, 1.2, cq.Vector(*(p - 0.6 * n)), cq.Vector(*n)))
    c = E._clean(s.cut(*cuts), True)
    assert c.isValid() and len(c.Solids()) == 1
    assert 0 < c.Volume() < s.Volume()


def test_schema_accepts_fair_and_rejects_unknown(repo):
    spec = json.load(open(SPEC03))
    assert tools.call("validate_design", {"spec": spec})["ok"]
    spec["shank"]["surface"] = "smooth"
    assert not tools.call("validate_design", {"spec": spec})["ok"]


def test_zebra_render_has_stripes(tmp_path):
    m = render.brep_mesh(cq.Solid.makeTorus(8.5, 1.0), fine_ang=0.05)
    p = render.render_zebra(m, (-0.4, 0.6, -0.7), str(tmp_path / "z.png"), size=200)
    from PIL import Image
    a = np.asarray(Image.open(p).convert("L"), float)
    assert (a < 40).mean() > 0.02 and (a > 215).mean() > 0.02


def test_render_views_zebra_goes_to_scratch(repo):
    out = repo / "designs" / "ring-01-solitaire" / "out" / "renders"
    before = {f: open(out / f, "rb").read() for f in os.listdir(out)}
    r = tools.call("render_views", {"id": "ring-01-solitaire", "views": ["zebra_hero"], "size": 200})
    assert r["ok"] and set(r["images"]) == {"zebra_hero"}
    assert "/zebra/" in r["images"]["zebra_hero"].replace(os.sep, "/")
    assert {f: open(out / f, "rb").read() for f in os.listdir(out)} == before   # deliverables untouched
    bad = tools.call("render_views", {"id": "ring-01-solitaire", "views": ["zebra_top"]})
    assert not bad["ok"]


@pytest.mark.slow
def test_fair_claw_fair_shank_ring_builds_and_passes_gate(repo):
    """ring-03 v3 recipe: fair claws (line rise, cushion section, root flare, v_tip talons) on a collar pedestal, fair
    shank, pave. Builds as one solid and passes the full gate; talons stay >= 0.80 mm measured."""
    d = repo / "designs" / "ring-03-six-claw"
    d.mkdir(parents=True, exist_ok=True)
    shutil.copy(SPEC03, d / "design.json")
    b = tools.call("build", {"id": "ring-03-six-claw"})
    assert b["ok"], b
    assert b["mesh_check"]["bodies"] == 1
    g = tools.call("gate", {"id": "ring-03-six-claw"})
    assert g["ok"], g["failed"]
    rep = json.load(open(d / "out" / "gate_last.json"))
    tips = [c["measured"] for c in rep["checks"] if c["id"] == "wall.prong_tip_centre"]
    assert len(tips) == 6 and min(tips) >= 0.80
