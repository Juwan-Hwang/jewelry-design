"""head.stem.flute (ring-03 v9): ball-ended flute cutters between the claws of a fused stem."""
import math
import numpy as np
from jkit import engagement as E


def _hd():
    st = {"flute": {"radius": 0.3, "floor": 1.05, "length": 2.0, "top": 0.12}, "_zt": 11.0,
          "_ang": [math.radians(30 + 60 * i) for i in range(6)], "_wall": (1.53, 10.6, 8.4, 0.0)}
    return {"stem": st}


def test_flutes_sit_between_claws_and_run_out_on_the_wall():
    cs = E._flute_cutters(_hd())
    assert len(cs) == 6
    for i, c in enumerate(cs):
        ph = math.radians(60 * i + 60)                     # midway between claws at 30+60i and 90+60i
        u = np.array([math.cos(ph), math.sin(ph), 0.0])
        top = (1.05 + 0.3) * u + [0, 0, 11.12]       # ball centre: floor 1.05 + radius
        assert c.isInside(E.V(*top))
        deep = (1.05 + 0.02) * u + [0, 0, 11.12]     # groove floor 1.05 from the axis ...
        assert c.isInside(E.V(*deep))
        low = 1.53 * u + [0, 0, 11.12 - 2.0 - 0.02]          # ... and fades out on the wall 2.0 mm lower
        assert not c.isInside(E.V(*(low - 0.03 * u)))
        claw = 1.40 * np.array([math.cos(ph - math.radians(30)), math.sin(ph - math.radians(30)), 0]) + [0, 0, 10.5]
        assert not c.isInside(E.V(*claw))                  # the claw's own line (the rib) is left standing
