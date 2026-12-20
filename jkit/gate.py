"""Deterministic manufacturing gate. `python -m jkit gate <design.json>` -> one JSON object; exit 0 pass, 1 fail.

The gate trusts NO spec value. Every figure is measured on the built files in out/:
  metal.step / assembly.step (exact B-rep, re-imported), <id>.stl (fused metal mesh), preview.glb (named part
  meshes, used only to SEGMENT the fused mesh into parts), the stone solid(s) from assembly.step.
Thresholds come only from rules/gate.json, whose sha256 must equal rules/gate.lock (owner-locked).

Result shape:
  {"ok": bool, "design": id, "rules_sha256": ..., "rules_locked": bool,
   "checks": [{"id", "status": pass|fail|warn|not_evaluated, "measured", "limit", "cmp", "unit", "part"?, "source": [urls], "note"?}],
   "failed": [ids], "measured": {...summary...}, "seconds": s}
`not_evaluated` counts as a failure: unmeasured is never a pass (design idea from earthtojake/text-to-cad,
https://github.com/earthtojake/text-to-cad, MIT; reimplemented, no code copied).
"""
import hashlib, json, math, os, time
import numpy as np
import trimesh
from scipy.spatial import cKDTree
from . import data

PKG_DIR = os.path.dirname(os.path.abspath(__file__))
_T0 = [time.time()]


def _dbg(msg):
    if os.environ.get("JKIT_DEBUG"):
        import resource, sys
        print(f"[gate] {msg} t={time.time() - _T0[0]:.1f}s rss={resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024}MB",
              file=sys.stderr, flush=True)


def find_rules_dir(start):
    d = os.path.abspath(start)
    while True:
        if os.path.isfile(os.path.join(d, "rules", "gate.json")):
            return os.path.join(d, "rules")
        nd = os.path.dirname(d)
        if nd == d:
            break
        d = nd
    return os.path.join(os.path.dirname(PKG_DIR), "rules")


def load_rules(rules_dir):
    raw = open(os.path.join(rules_dir, "gate.json"), "rb").read()
    sha = hashlib.sha256(raw).hexdigest()
    lock_p = os.path.join(rules_dir, "gate.lock")
    locked = open(lock_p).read().split()[0].strip() if os.path.isfile(lock_p) else None
    return json.loads(raw), sha, locked


class Gate:
    def __init__(self, rules):
        self.R = rules
        self.rules = {r["id"]: r for r in rules["rules"]}
        pend = rules.get("pending") or {}
        self.pending = {r["id"] for r in pend.get("rules", [])}
        self.rules.update({r["id"]: r for r in pend.get("rules", [])})
        self.sources = {**rules["sources"], **pend.get("sources", {})}
        self.checks = []

    def src(self, rid):
        return [self.sources[s]["url"] for s in self.rules[rid]["source"]]

    def add(self, rid, ok, measured=None, part=None, note=None, limit=None):
        r = self.rules[rid]
        if ok is None:
            status = "not_evaluated"
        elif ok:
            status = "pass"
        else:
            status = "warn" if r.get("severity") == "warn" else "fail"
        c = {"id": rid, "status": status, "measured": measured,
             "limit": r.get("limit") if limit is None else limit, "cmp": r.get("cmp"), "unit": r.get("unit"),
             "source": self.src(rid)}
        if part:
            c["part"] = part
        if note:
            c["note"] = note
        if rid in self.pending:
            c["pending_ratification"] = True
        self.checks.append(c)
        return status

    def cmp(self, rid, value, part=None, note=None, limit=None):
        r = self.rules[rid]
        lim = r["limit"] if limit is None else limit
        if value is None or (isinstance(value, float) and math.isnan(value)):
            return self.add(rid, None, None, part, note or "not measured", lim)
        op = r["cmp"]
        ok = {">=": value >= lim - 1e-9, "<=": value <= lim + 1e-9, "==": value == lim}[op]
        return self.add(rid, ok, round(float(value), 4), part, note, lim)


def _r(x, n=3):
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else round(float(x), n)


def _import_solids(path):
    import cadquery as cq
    return cq.importers.importStep(path).solids().vals()


def _caster(mesh):
    """Bounded-segment caster cached on the mesh (jkit/raycast.py; identical first hits, ~3-10x faster)."""
    c = getattr(mesh, "_jkit_caster", None)
    if c is None:
        from .raycast import SegmentCaster
        c = SegmentCaster(mesh)
        mesh._jkit_caster = c
    return c


def _first_hits(mesh, o, d, tiers):
    """First hit along each ray, searching increasing max distances (rays resolved early stop marching)."""
    C = _caster(mesh)
    T = np.full(len(o), np.nan)
    F = np.full(len(o), -1, np.int64)
    todo = np.arange(len(o))
    for L in tiers:
        if not len(todo):
            break
        t, f = C.first_hit(o[todo], d[todo], L)
        got = f >= 0
        T[todo[got]], F[todo[got]] = t[got], f[got]
        todo = todo[~got]
    return T, F


def wall_rays(mesh, pts, nrm, opposed):
    """Wall chord along -normal: distance to the first hit, kept only if the exit face is opposed.
    Hits are searched up to the model's bounding diagonal, so results equal an unbounded first-hit caster."""
    if not len(pts):
        return np.array([])
    o = pts - nrm * 1e-4
    diag = float(np.linalg.norm(mesh.extents)) + 1.0
    t, f = _first_hits(mesh, o, -nrm, (3.0, 8.0, diag))
    th = np.full(len(pts), np.nan)
    ok = f >= 0
    dot = np.ones(len(pts))
    dot[ok] = (mesh.face_normals[f[ok]] * nrm[ok]).sum(1)
    good = ok & (dot < opposed)
    th[good] = t[good]
    return th


def gap_rays(mesh, pts, nrm, opposed, max_gap=3.0):
    if not len(pts):
        return np.array([])
    o = pts + nrm * 1e-3
    t, f = _first_hits(mesh, o, nrm, (max_gap,))
    g = np.full(len(pts), np.nan)
    ok = f >= 0
    dot = np.ones(len(pts))
    dot[ok] = (mesh.face_normals[f[ok]] * nrm[ok]).sum(1)
    good = ok & (dot < opposed) & (t < max_gap)
    g[good] = t[good]
    return g


def _pct(v, q):
    v = v[~np.isnan(v)]
    return float(np.percentile(v, q)) if len(v) else float("nan")


def run_gate(spec_path, build_first=False):
    t0 = time.time()
    if build_first:
        from .build import build
        build(spec_path, renders=False, draw=False)
    spec_path = os.path.abspath(spec_path)
    base = os.path.dirname(spec_path)
    out = os.path.join(base, "out")
    spec = json.load(open(spec_path))
    profiled = (spec.get("prongs") or {}).get("profile") is not None  # shaped claws: extra prong measurements
    did = spec.get("id")
    rules, sha, locked = load_rules(find_rules_dir(base))
    G = Gate(rules)
    M = rules["measurement"]
    meas = {}
    res = {"design": did, "rules_sha256": sha, "rules_lock": locked, "rules_locked": sha == locked}
    G.add("rules.locked", sha == locked, {"sha256": sha, "lock": locked})

    # --- freshness / files ---------------------------------------------------------------------
    rep_p = os.path.join(out, "report.json")
    spec_sha1 = hashlib.sha1(open(spec_path, "rb").read()).hexdigest()
    built_sha1 = json.load(open(rep_p)).get("spec_sha1") if os.path.isfile(rep_p) else None
    G.add("build.fresh", built_sha1 == spec_sha1, {"spec_sha1": spec_sha1, "built_sha1": built_sha1})
    if built_sha1 != spec_sha1 and not os.environ.get("JKIT_GATE_MEASURE_STALE"):
        # measuring a stale (or failed) build only wastes time and confuses: stop here with a clear failure
        res["error"] = ("BUILD_STALE: out/ was built from a different design.json (or the last build failed); "
                        "run build, then gate")
        return _finish(G, res, meas, t0)
    paths = {"metal_step": "metal.step", "assembly_step": "assembly.step", "stl": f"{did}.stl",
             "glb": "preview.glb", "parts": "parts.json"}
    paths = {k: os.path.join(out, v) for k, v in paths.items()}
    missing = [os.path.basename(p) for p in paths.values() if not os.path.isfile(p)]
    G.add("files.present", not missing, {"missing": missing})
    if missing:
        return _finish(G, res, meas, t0)

    _dbg('# --- STEP re-import')
    # --- STEP re-import --------------------------------------------------------------------------
    metal_solids = _import_solids(paths["metal_step"])
    asm_solids = _import_solids(paths["assembly_step"])
    step_ok = len(metal_solids) == 1 and all(s.isValid() for s in metal_solids + asm_solids)
    G.add("step.reimport_valid", step_ok, {"metal_solids": len(metal_solids),
                                           "assembly_solids": len(asm_solids),
                                           "all_valid": all(s.isValid() for s in metal_solids + asm_solids)})
    metal = max(metal_solids, key=lambda s: s.Volume())
    vol_step = metal.Volume()
    stones = [s for s in asm_solids if abs(s.Volume() - vol_step) > 1e-3 * vol_step]

    _dbg('# --- mesh integrity')
    # --- mesh integrity --------------------------------------------------------------------------
    mesh = trimesh.load(paths["stl"], force="mesh")
    bodies = len(mesh.split(only_watertight=False))
    G.add("mesh.watertight", bool(mesh.is_watertight and mesh.is_winding_consistent),
          {"watertight": bool(mesh.is_watertight), "winding_consistent": bool(mesh.is_winding_consistent)})
    G.cmp("metal.single_body", max(bodies, len(metal_solids)), note=f"stl_bodies={bodies}, step_solids={len(metal_solids)}")
    vol_stl = float(mesh.volume)
    va_note = None
    if abs(vol_stl - vol_step) / vol_step > G.rules["stl_step.volume_agree"]["limit"]:
        # OCCT's default (fixed-order Gauss) volume integral can be off by > 1 % on long trimmed B-spline faces (a
        # fused-stem claw: seen 2026-12-21, +3 mm3 on 232 mm3 while the STEP tessellated at 0.005 mm agreed with the
        # STL); the STEP volume is then integrated adaptively (tolerance STEP_VOL_TOL) before it is compared or
        # weighed. Designs whose default integral already agrees are measured exactly as before.
        v_ad = metal.Volume(tol=STEP_VOL_TOL)
        va_note = f"STEP volume by adaptive integration (tol {STEP_VOL_TOL}): {v_ad:.2f} mm3; default quadrature gave {vol_step:.2f}"
        vol_step = v_ad
    G.cmp("stl_step.volume_agree", abs(vol_stl - vol_step) / vol_step, note=va_note)
    metal_key = spec.get("metal")
    dens = data.METALS[metal_key]["density"] if metal_key in data.METALS else None
    weight = vol_step / 1000 * dens if dens else None
    meas.update({"volume_mm3": _r(vol_step, 2), "weight_g": _r(weight, 2), "metal_density": dens})
    wr = G.rules["weight.range"]["limit"].get(spec.get("type"))
    wrid = "weight.range"
    if wr is None and "weight.range_ext" in G.rules:
        wr, wrid = G.rules["weight.range_ext"]["limit"].get(spec.get("type")), "weight.range_ext"
    if weight is None or wr is None:
        G.add(wrid, None, _r(weight, 2), note="no density or no range for this type")
    else:
        G.add(wrid, wr[0] <= weight <= wr[1], _r(weight, 2), limit=wr)

    _dbg('# --- measured ring size')
    # --- measured ring size ----------------------------------------------------------------------
    v = mesh.vertices
    r_in = float(np.sqrt(v[:, 0] ** 2 + v[:, 2] ** 2).min())  # finger axis = +Y
    circ = 2 * math.pi * r_in
    meas.update({"inner_diameter_mm": _r(2 * r_in), "inner_circumference_mm": _r(circ, 2)})
    _check_size(G, spec, circ, meas)

    _dbg('# --- stone measurements')
    # --- stone measurements ----------------------------------------------------------------------
    stones.sort(key=lambda s: -s.Volume())  # centre stone = largest (measured, not named)
    stone_info = []
    for s in stones:
        stone_info.append(_stone_geom(s, spec))
    meas["stones"] = [{"girdle_diameter_mm": _r(2 * si["R"]), "girdle_z_mm": [_r(si["z_girdle_lo"]), _r(si["z_girdle_hi"])],
                       "culet_xyz": [_r(c) for c in si["culet"]], "volume_mm3": _r(si["volume"], 2),
                       "carat_measured": _r(si["carat"], 3)} for si in stone_info[:1]]
    # interference: ONE boolean metal ∩ all stones, pieces assigned to the stone containing them
    iv_by = _interference(metal, stones)
    for i, si in enumerate(stone_info):
        G.cmp("stone.interference", iv_by[i], part=f"stone[{i}]")
        cu = si["culet"]
        G.cmp("culet.finger_clearance", float(np.hypot(cu[0], cu[2]) - r_in), part=f"stone[{i}]")
        if i == 0:  # Stuller centre-prong rule: culet of the centre stone to the ring rail
            dist = float(trimesh.proximity.closest_point(mesh, cu[None, :])[1][0])
            G.cmp("culet.metal_clearance", dist, part=f"stone[{i}]")
            decl = spec.get("stone", {}).get("carat")
            if decl and si["carat"]:
                G.cmp("stone.carat_vs_declared", abs(si["carat"] - decl) / decl, part=f"stone[{i}]",
                      note=f"measured {si['carat']:.3f} ct vs declared {decl} ct")
    if len(stone_info) > 1:
        tot = sum(si["carat"] or 0 for si in stone_info)
        meas["stones_summary"] = {"count": len(stone_info), "melee_count": len(stone_info) - 1,
                                  "total_carat_measured": _r(tot, 3), "centre_carat_measured": _r(stone_info[0]["carat"], 3),
                                  "melee_diameters_mm": sorted({_r(2 * si["R"], 2) for si in stone_info[1:]})}

    _dbg('# --- segmentation + walls')
    # --- segmentation + walls --------------------------------------------------------------------
    scene = trimesh.load(paths["glb"])
    pj = json.load(open(paths["parts"]))
    stone_names = {r["id"] for r in pj.get("parts", []) if r.get("kind") == "stone"} | \
        {k for k in scene.geometry if k.startswith("stone")}
    part_names = [k for k in scene.geometry if k not in stone_names]
    melee = stone_info[1:]
    _label_melee(melee, scene, stone_names)
    pts, fi = trimesh.sample.sample_surface_even(mesh, M["surface_samples"], seed=M["seed"])
    nrm = mesh.face_normals[fi]
    lab, meas["segmentation"] = _segment(mesh, scene, part_names, pts, M)
    rng = np.random.default_rng(M["seed"])
    st0 = stone_info[0] if stone_info else None
    # centre-stone claw rules (rules/gate.json, changed 2026-12-20): shaft and seat section >= 1.0 mm, tip >= 0.8 mm
    # p10 when the measured centre stone is >= 0.9 ct (was: tip and shaft >= 1.0 mm from 1.0 ct)
    big = bool(st0 and st0["carat"] and st0["carat"] >= 0.9)
    is_pt = str(spec.get("metal", "")).startswith("pt")
    q = {"p10": 10, "p05": 5, "p01": 1}[M["region_statistic"]]
    walls, retaining = {}, []
    gaps_all, gap_at, gap_nrm = [], [], []
    for i, k in enumerate(part_names):
        idx = np.where(lab == i)[0]
        if len(idx) > M["max_samples_per_part"]:
            idx = np.sort(rng.choice(idx, M["max_samples_per_part"], replace=False))
        th = wall_rays(mesh, pts[idx], nrm[idx], M["opposed_dot"])
        gaps_all.append(gap_rays(mesh, pts[idx], nrm[idx], M["opposed_dot"]))
        gap_at += [(k, p) for p in pts[idx]]
        gap_nrm.append(nrm[idx])
        fam = k.split("[")[0]
        _dbg(f"part {k} n={len(idx)}")
        if fam == "prong" and st0 is not None:
            z = pts[idx, 2]
            regions = {"tip": z > st0["z_girdle_hi"],
                       "seat": (z >= st0["z_girdle_lo"] - 0.3) & (z <= st0["z_girdle_hi"]),
                       "shaft": z < st0["z_girdle_lo"] - 0.3}
            w = {}
            for rn, sel in regions.items():
                vals = th[sel]
                n = int((~np.isnan(vals)).sum())
                w[rn] = {"n": n, "stat": _r(_pct(vals, q)) if n >= M["region_min_samples"] else None,
                         "min": _r(np.nanmin(vals)) if n else None, "median": _r(_pct(vals, 50)) if n else None}
            walls[k] = w
            for rn, rid in (("shaft", "wall.prong_shaft"), ("tip", "wall.prong_tip"), ("seat", "wall.prong_seat")):
                G.cmp(rid, w[rn]["stat"], part=f"{k}.{rn}")
            if big:
                G.cmp("wall.prong_shaft_centre", w["shaft"]["stat"], part=f"{k}.shaft")
                G.cmp("wall.prong_tip_centre", w["tip"]["stat"], part=f"{k}.tip")
            # shaped claws (prongs.profile): uncut prong width AT the seat: chords from the prong's flanks (normal ~tangential about the stone axis)
            # cross the prong beside the bearing notch, so their median is the local wire width there. Equals the
            # shaft median for a uniform round wire; stays right for a claw that tapers or flares along its stem.
            P_ = pts[idx]
            et = np.stack([-P_[:, 1], P_[:, 0], np.zeros(len(P_))], 1)
            et /= np.maximum(np.linalg.norm(et, axis=1), 1e-9)[:, None]
            flank = regions["seat"] & (np.abs((nrm[idx] * et).sum(1)) > 0.8)
            nb = int((~np.isnan(th[flank])).sum())
            if profiled and nb >= 10:
                nominal, nom_src = _pct(th[flank], 50), f"seat flank median, {nb} rays"
            else:
                nominal, nom_src = _pct(th[regions["shaft"]], 50), "shaft median"
            if profiled:
                w["seat"]["nominal"], w["seat"]["nominal_from"] = _r(nominal), nom_src
            depth = 1 - w["seat"]["stat"] / nominal if (w["seat"]["stat"] and nominal == nominal) else None
            G.cmp("seat.depth_fraction", depth, part=k, note=f"nominal prong width ({nom_src}) {nominal:.3f} mm")
            if big:
                nom = None if nominal != nominal else nominal
                G.cmp("wall.prong_seat_section_centre", nom, part=f"{k}.seat", note=f"uncut claw width at the seat ({nom_src})")
                if is_pt:
                    G.cmp("production.pt_claw_seat_section", nom, part=f"{k}.seat",
                          note=f"Pt950: CAD claw section at the seat ({nom_src})")
            # retention, top view
            above = pts[idx][regions["tip"]]
            if len(above):
                rmin = float(np.sqrt(above[:, 0] ** 2 + above[:, 1] ** 2).min())
                ov = st0["R"] - rmin
                G.add("retention.tip_above_girdle", True, {"z_max": _r(above[:, 2].max()),
                                                           "girdle_top": _r(st0["z_girdle_hi"])}, part=k)
                if G.cmp("retention.girdle_overlap", ov, part=k) == "pass":
                    retaining.append(k)
            else:
                G.add("retention.tip_above_girdle", False, None, part=k)
        else:
            # the part is also resampled densely (LOCAL_DENSITY) and scanned for thin regions: a thin skin is a few %
            # of a large part and vanishes from one part-wide p10 (ring-02-v1's hidden-halo rail: 0.07 mm skins over
            # the halo seats passed as p10 1.04 mm)
            Pd, Nd = _part_samples(mesh, i, M)
            th_d = wall_rays(mesh, Pd, Nd, M["opposed_dot"])
            excl, ex, ex_d = 0, np.zeros(len(idx), bool), np.zeros(len(Pd), bool)
            if fam in SEAT_HOSTS and melee:
                # the seat itself (bore/cone wall) is judged by stones.min_spacing, a wall whose ray exits under a
                # pavilion by melee.seat_floor; metal over or beside a bore (a lip, a skin) is this part's wall
                ex = _seat_surface_or_floor(pts[idx], nrm[idx], th, melee)
                ex_d = _seat_surface_or_floor(Pd, Nd, th_d, melee)
                excl = int(ex.sum())
            vals = np.where(ex, np.nan, th)
            n = int((~np.isnan(vals)).sum())
            stat = _pct(vals, q) if n >= M["region_min_samples"] else None
            loc = _local_walls(Pd, Nd, np.where(ex_d, np.nan, th_d), q, M["region_min_samples"])
            loc["samples"] = len(Pd)
            walls[k] = {"all": {"n": n, "stat": _r(stat), "min": _r(np.nanmin(vals)) if n else None,
                                "median": _r(_pct(vals, 50)) if n else None, **({"excluded_in_seats": excl} if excl else {}),
                                "local": loc}}
            rid = WALL_RULE.get(fam)
            if rid and rid in G.rules:
                worst = loc["worst"]
                if stat is not None and worst is not None and worst["stat"] < stat:
                    G.cmp(rid, worst["stat"], part=k, note=f"thinnest local region ({LOCAL_CELL} mm cell, facing "
                          f"{worst['facing']}, {worst['n']} rays, {q}th percentile) at {worst['at']}; part-wide "
                          f"p{q:02d} {stat:.3f} mm")
                else:
                    G.cmp(rid, stat, part=k)
    _dbg('if st0 is not None:')
    if st0 is not None:
        G.cmp("retention.min_prongs", len(retaining), note=f"retaining: {retaining}")
        if profiled:
            meas["prong_sections"] = _prong_sections(mesh, pj, part_names, st0)
    if melee or spec.get("type") == "ring.engagement":
        _dbg("# --- multi-stone / shank checks")
        _multi_stone_checks(G, spec, mesh, scene, part_names, pts, nrm, lab, walls, stone_info, r_in, meas, M)
    g = np.concatenate(gaps_all) if gaps_all else np.array([])
    if len(g) and "openings.crotch_radius" in G.rules:
        # fused claw junctions (rules changed 2026-12-21): a claw-claw gap that closes onto metal (a V crotch) is not
        # an opening; it is judged by openings.crotch_radius / crotch_mouth and left out of openings.min_gap
        g = _crotches(G, mesh, part_names, g, gap_at, np.concatenate(gap_nrm), M, meas)
    ng = int((~np.isnan(g)).sum())
    meas["gaps"] = {"n": ng, "min": _r(np.nanmin(g)) if ng else None, "p01": _r(_pct(g, 1)) if ng else None}
    if ng:
        # where the narrowest openings are (the statistic is unchanged; the note only tells the designer where to look)
        order = [j for j in np.argsort(np.where(np.isnan(g), np.inf, g)) if np.isfinite(g[j])][:5]
        where = [{"part": gap_at[j][0], "at": [round(float(c), 2) for c in gap_at[j][1]], "gap": _r(g[j])} for j in order]
        meas["gaps"]["narrowest"] = where
        G.cmp("openings.min_gap", _pct(g, 1), note="narrowest: " + "; ".join(f"{w['gap']} mm from {w['part']} at {w['at']}"
                                                                            for w in where[:3]))
    else:
        G.add("openings.min_gap", True, None, note="no metal-metal gaps under 3 mm found")
    meas["walls"] = walls
    meas["region_statistic"] = M["region_statistic"]
    _production_checks(G, spec, meas)
    return _finish(G, res, meas, t0)


STEP_VOL_TOL = 1e-7     # adaptive integration tolerance for the STEP volume (only when the default disagrees)
CROTCH_STEP = 0.01      # mm between width probes along a crotch's bisector
CROTCH_DIRS = 36        # directions probed (in the plane across the gap) for the floor
CROTCH_DENSITY = 200.0  # samples per mm2 on the claw surfaces to find the crotches
CROTCH_NEAR = 0.6       # mm: claw faces this close to a crotch floor are resampled ...
CROTCH_FINE = 3000.0    # ... at this many samples per mm2 for the crotch statistics


def _crotch_profiles(mesh, P, N, g, probe, lim):
    """Vectorised crotch profile of gap samples (points P, normals N, gaps g). From the gap's midpoint, CROTCH_DIRS
    rays in the plane across the gap look for the floor: the nearest ENTERING metal face within `probe`. From that
    floor point A the void is profiled along the opposite direction b: width w(s) = distance to metal along +N and -N
    from A + s b (both must enter metal), every CROTCH_STEP up to `probe`, until a side runs out (the walls end).
    -> floor (bool), radius = min_s (w^2/4 + s^2) / (2 s) (largest circle touching the floor between the walls),
    mouth = max w within probe, depth = first s with w >= lim (NaN if none), A."""
    k = len(P)
    fn = mesh.face_normals
    m = P + N * (1e-3 + g / 2)[:, None]
    a = np.where((np.abs(N[:, 0]) < 0.9)[:, None], [1.0, 0, 0], [0, 1.0, 0])
    e1 = np.cross(N, a)
    e1 /= np.linalg.norm(e1, axis=1)[:, None]
    e2 = np.cross(N, e1)
    ang = 2 * np.pi * np.arange(CROTCH_DIRS) / CROTCH_DIRS
    U = (np.cos(ang)[None, :, None] * e1[:, None] + np.sin(ang)[None, :, None] * e2[:, None]).reshape(-1, 3)
    t, f = _first_hits(mesh, np.repeat(m, CROTCH_DIRS, 0), U, (probe,))
    ent = (f >= 0) & (np.einsum("ij,ij->i", fn[np.clip(f, 0, None)], U) < 0) & (t <= probe)
    t = np.where(ent, t, np.inf).reshape(k, CROTCH_DIRS)
    j = np.argmin(t, 1)
    floor = np.isfinite(t[np.arange(k), j])
    U = U.reshape(k, CROTCH_DIRS, 3)[np.arange(k), j]
    A = m + U * np.where(floor, t[np.arange(k), j], 0.0)[:, None]
    S = np.arange(1, int(round(probe / CROTCH_STEP)) + 1) * CROTCH_STEP
    Q = (A[:, None] - S[None, :, None] * U[:, None]).reshape(-1, 3)
    w = np.zeros(len(Q))
    ok = np.ones(len(Q), bool)
    for sg in (1.0, -1.0):
        d = np.repeat(sg * N, len(S), 0)
        tt, ff = _first_hits(mesh, Q, d, (3.0,))
        e = (ff >= 0) & (np.einsum("ij,ij->i", fn[np.clip(ff, 0, None)], d) < 0)
        ok &= e
        w += np.where(e, tt, 0.0)
    w, ok = w.reshape(k, len(S)), ok.reshape(k, len(S))
    live = np.cumprod(ok, 1).astype(bool)  # up to where the walls end
    floor &= live[:, 0]
    rad = np.where(live, (w ** 2 / 4 + S ** 2) / (2 * S), np.inf).min(1)
    mouth = np.where(live, w, 0.0).max(1)
    reach = live & (w >= lim)
    depth = np.where(reach.any(1), S[np.argmax(reach, 1)], np.nan)
    return floor, rad, mouth, depth, A


def _claw_pairs(mesh, part_names, P, N, own, opposed):
    """Gap rays (as openings.min_gap) from samples on claws -> (gap, partner label): partner = the claw whose surface
    the ray hits (only gaps between two different prong parts are kept; others -> NaN)."""
    t, F = _first_hits(mesh, P + N * 1e-3, N, (3.0,))
    ok = F >= 0
    dot = np.ones(len(P))
    dot[ok] = (mesh.face_normals[F[ok]] * N[ok]).sum(1)
    hit = np.array([part_names[mesh._jkit_face_lab[f]] if f >= 0 else "" for f in F])
    good = ok & (dot < opposed) & (t < 3.0) & np.char.startswith(hit.astype(str), "prong[") & (hit != own)
    return np.where(good, t, np.nan), hit


def _crotches(G, mesh, part_names, g, gap_at, gnrm, M, meas):
    """Fused claw junctions (V crotches), rules/gate.json change 2026-12-21 (docs/gate.md). A gap counts as a crotch
    when (a) it lies between two DIFFERENT claws (prong parts: the sample's own label and the label of the face its gap
    ray hits), (b) it is under openings.min_gap, and (c) its void closes onto metal: a floor within probe_mm in the
    plane across the gap (_crotch_profiles) -- a V or U with a floor, not a slot running out into air or a hole.
    (1) Global gap samples (those of openings.min_gap) that are crotches leave openings.min_gap.
    (2) Every claw surface is resampled densely (CROTCH_DENSITY, seed from rules.measurement) and its crotch samples
    are grouped by claw pair; per crotch: openings.crotch_radius = p10 of the floor radius, openings.crotch_mouth =
    p10 of the mouth. Designs without claw-claw gaps under the limit are untouched (no samples, no checks)."""
    lim = G.rules["openings.min_gap"]["limit"]
    probe = G.rules["openings.crotch_mouth"].get("probe_mm", 0.75)
    lab = getattr(mesh, "_jkit_face_lab", None)
    if lab is None:
        return g
    pr = np.array([k.startswith("prong[") for k in part_names])
    out = g.copy()
    # (1) global samples
    cand = np.where(np.isfinite(g) & (g < lim) & np.array([a[0].startswith("prong[") for a in gap_at]))[0]
    if len(cand):
        P = np.array([gap_at[j][1] for j in cand])
        N = gnrm[cand]
        own = np.array([gap_at[j][0] for j in cand])
        gg, _ = _claw_pairs(mesh, part_names, P, N, own, M["opposed_dot"])
        sel = np.isfinite(gg)
        if sel.any():
            fl, _, _, _, _ = _crotch_profiles(mesh, P[sel], N[sel], g[cand][sel], probe, lim)
            out[cand[sel][fl]] = np.nan
    # (2) dense samples on the claws
    faces = np.where(pr[lab])[0]
    if not len(faces):
        return out
    sub = mesh.submesh([faces], append=True)
    n = int(np.clip(sub.area * CROTCH_DENSITY, 100, 60000))
    P, fi = trimesh.sample.sample_surface_even(sub, n, seed=M["seed"])
    N = sub.face_normals[fi]
    own = np.array([part_names[i] for i in lab[faces[fi]]])
    gg, hit = _claw_pairs(mesh, part_names, P, N, own, M["opposed_dot"])
    sel = np.where(np.isfinite(gg) & (gg < lim))[0]
    if not len(sel):
        return out
    fl, _, _, _, A = _crotch_profiles(mesh, P[sel], N[sel], gg[sel], probe, lim)
    if not fl.any():
        return out
    # (3) the crotch regions found are a few hundredths of a mm2: resample the claw faces within CROTCH_NEAR of their
    # floors at CROTCH_FINE per mm2, so each crotch's statistic rests on hundreds of samples, not a handful
    near = faces[cKDTree(A[fl]).query(mesh.triangles_center[faces], distance_upper_bound=CROTCH_NEAR)[0] < np.inf]
    sub = mesh.submesh([near], append=True)
    n = int(np.clip(sub.area * CROTCH_FINE, 100, 80000))
    P, fi = trimesh.sample.sample_surface_even(sub, n, seed=M["seed"])
    N = sub.face_normals[fi]
    own = np.array([part_names[i] for i in lab[near[fi]]])
    gg, hit = _claw_pairs(mesh, part_names, P, N, own, M["opposed_dot"])
    sel = np.where(np.isfinite(gg) & (gg < lim))[0]
    if not len(sel):
        return out
    fl, rad, mouth, depth, A = _crotch_profiles(mesh, P[sel], N[sel], gg[sel], probe, lim)
    rows = {}
    for q, ok in enumerate(fl):
        if ok:
            key = "|".join(sorted((own[sel[q]], hit[sel[q]]), key=lambda x: int(x[6:-1])))
            rows.setdefault(key, []).append(q)
    cr = []
    for key in sorted(rows, key=lambda x: [int(v[6:-1]) for v in x.split("|")]):
        ix = np.array(rows[key])
        R, Mo, D = rad[ix], mouth[ix], depth[ix]
        at = [round(float(c), 2) for c in A[ix[int(np.argmin(R))]]]
        r10, m10 = float(np.percentile(R, 10)), float(np.percentile(Mo, 10))
        cr.append({"crotch": key, "samples": int(len(ix)), "radius_p10": _r(r10), "radius_min": _r(R.min()),
                   "mouth_p10": _r(m10), "depth_to_open_median": _r(np.nanmedian(D)) if np.isfinite(D).any() else None,
                   "floor_at": at})
        G.cmp("openings.crotch_radius", r10, part=f"crotch[{key}]",
              note=f"{len(ix)} claw-claw gap samples close onto a floor; tightest floor at {at}")
        G.cmp("openings.crotch_mouth", m10, part=f"crotch[{key}]",
              note=f"widest within {probe} mm of the floor, p10 over {len(ix)} samples")
    meas["crotches"] = cr
    return out


def _prong_sections(mesh, pj, part_names, st0):
    """Thinnest point of every prong, measured on the fused metal: the mesh is cut by planes perpendicular to the prong
    centreline (parts.json derived.centreline, else its anchors in path order) every ~0.15 mm; the cut loop around
    the centreline point gives the section's minimum caliper width (its thinnest dimension) and its extent.
    Informational (reported, not a rule): the wall.* rules stay the owner's p10 ray statistics."""
    from scipy.spatial import ConvexHull
    rows = {r["id"]: r for r in pj.get("parts", [])}
    out = {}
    angs = np.linspace(0, np.pi, 90, endpoint=False)
    dirs = np.stack([np.cos(angs), np.sin(angs)], 1)
    for k in part_names:
        if not k.startswith("prong") or k not in rows:
            continue
        r = rows[k]
        line = (r.get("derived") or {}).get("centreline") or list((r.get("anchors") or {}).values())
        L = np.asarray(line, float)
        if len(L) < 2:
            continue
        seg = np.linalg.norm(np.diff(L, axis=0), axis=1)
        L = L[np.r_[True, seg > 1e-6]]
        s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(L, axis=0), axis=1))]
        lo, hi = L.min(0) - 1.6, L.max(0) + 1.6
        tc = mesh.triangles_center
        near = np.where(np.all((tc > lo) & (tc < hi), axis=1))[0]
        if not len(near):
            continue
        sub = mesh.submesh([near], append=True)
        st = []
        for sv in np.arange(0.1, s[-1] - 0.05, 0.15):
            p = np.array([np.interp(sv, s, L[:, j]) for j in range(3)])
            t = np.array([np.interp(sv + 0.02, s, L[:, j]) - np.interp(sv - 0.02, s, L[:, j]) for j in range(3)])
            if np.linalg.norm(t) < 1e-9:
                continue
            t /= np.linalg.norm(t)
            sec = sub.section(plane_origin=p, plane_normal=t)
            if sec is None:
                continue
            e1 = np.cross(t, [0, 0, 1.0] if abs(t[2]) < 0.9 else [1.0, 0, 0])
            e1 /= np.linalg.norm(e1)
            e2 = np.cross(t, e1)
            best = None
            for loop in sec.discrete:
                q = np.stack([(loop - p) @ e1, (loop - p) @ e2], 1)
                if len(q) < 4:
                    continue
                # point-in-polygon (even-odd) for the origin
                x0, y0, x1, y1 = q[:-1, 0], q[:-1, 1], q[1:, 0], q[1:, 1]
                cr = ((y0 > 0) != (y1 > 0)) & (0 < (x1 - x0) * (0 - y0) / np.where(y1 - y0 == 0, 1e-12, y1 - y0) + x0)
                if cr.sum() % 2 == 1:
                    area = 0.5 * abs(np.sum(x0 * y1 - x1 * y0))
                    if best is None or area < best[1]:
                        best = (q, area)
            if best is None:
                continue
            q = best[0]
            try:
                hq = q[ConvexHull(q).vertices]
            except Exception:
                continue
            proj = hq @ dirs.T
            wid = proj.max(0) - proj.min(0)
            st.append((round(float(sv), 3), round(float(p[2]), 3), round(float(wid.min()), 3), round(float(wid.max()), 3)))
        if not st:
            continue
        A = np.array(st)
        s_end = s[-1]
        above = (A[:, 1] > st0["z_girdle_hi"]) & (A[:, 0] < s_end - 0.5)  # the last 0.5 mm is the rounded point
        seat = (A[:, 1] >= st0["z_girdle_lo"]) & (A[:, 1] <= st0["z_girdle_hi"])
        sh = A[:, 1] < st0["z_girdle_lo"] - 0.3
        out[k] = {"tip_min_width": _r(A[above, 2].min()) if above.any() else None,
                  "seat_min_width": _r(A[seat, 2].min()) if seat.any() else None,
                  "shaft_min_width": _r(A[sh, 2].min()) if sh.any() else None,
                  # lowest stretch of the shaft whose cut is the prong alone (not merged with a rail/ring: < 2.2 mm)
                  "base_width": _r(np.median(A[sh & (A[:, 3] < 2.2), 2][:3])) if (sh & (A[:, 3] < 2.2)).any() else None,
                  "point_width": _r(A[A[:, 0] >= s_end - 0.5, 2][0]) if (A[:, 0] >= s_end - 0.5).any() else None,
                  "length_mm": _r(s_end), "stations": [list(x) for x in st]}
    return out


WALL_RULE = {"band": "wall.band", "shank": "wall.band", "gallery": "wall.gallery", "cathedral": "wall.cathedral",
             "halo_rail": "wall.halo_rail"}
SEAT_HOSTS = {"shank", "cathedral", "halo_rail"}
CLAWS = {"bead", "prong"}


def _label_melee(melee, scene, stone_names):
    """Names for measured melee (segmentation only): nearest glb stone node by centroid."""
    names = [k for k in scene.geometry if k in stone_names and not k.startswith("stone")]
    cents = {k: scene.geometry[k].centroid for k in names}
    for si in melee:
        si["name"] = min(names, key=lambda k: np.linalg.norm(cents[k] - si["center"])) if names else "melee"


SEG_SPACING = 0.05  # mm between reference samples on each part's surface (segmentation)
LOCAL_CELL = 1.0    # mm: local wall regions are (1 mm cell) x (facing: dominant normal axis and sign)
LOCAL_DENSITY = 150.0  # samples per mm2 for the local scan (the global 40 000 leave < 20 rays in most 1 mm cells)


def _segment(mesh, scene, part_names, pts, M):
    """Label every fused-STL sample with the part whose EXPOSED surface is nearest.
    Each part (out/preview.glb node, the un-fused solid) is sampled evenly every ~SEG_SPACING mm, and a reference
    sample is kept only if it lies on the fused surface (a short ray along its own normal leaves the metal within
    0.045 mm through a face facing the same way). Parts buried in others (a claw stem inside a rail, a rail foot
    inside the gallery ring) therefore no longer pull the surface of their host into their label, and the label no
    longer depends on how finely each part happened to be tessellated (the nearest-VERTEX rule did: a finely meshed
    claw took over samples of a coarsely meshed rail, and moved the rail's p10)."""
    refs, rl, kept = [], [], {}
    for i, k in enumerate(part_names):
        g = scene.geometry[k]
        n = int(np.clip(g.area / SEG_SPACING ** 2, 200, 30000))
        s, f = trimesh.sample.sample_surface_even(g, n, seed=M["seed"])
        sn = g.face_normals[f]
        t, fh = _first_hits(mesh, s - sn * 0.02, sn, (0.06,))
        ok = fh >= 0
        dot = np.zeros(len(s))
        dot[ok] = (mesh.face_normals[fh[ok]] * sn[ok]).sum(1)
        exp = ok & (t < 0.045) & (dot > 0.5)
        if exp.sum() < 10:  # wholly buried (or a degenerate node): keep its samples rather than drop the part
            exp = np.ones(len(s), bool)
        refs.append(s[exp])
        rl.append(np.full(int(exp.sum()), i))
        kept[k] = round(float(exp.mean()), 3)
    tree, rl = cKDTree(np.vstack(refs)), np.concatenate(rl)
    lab = rl[tree.query(pts)[1]]
    mesh._jkit_face_lab = rl[tree.query(mesh.triangles_center)[1]]  # for the dense local scan (_part_samples)
    return lab, {"method": "nearest exposed part surface", "spacing_mm": SEG_SPACING, "exposed_fraction": kept}


def _part_samples(mesh, i, M):
    """Dense samples (LOCAL_DENSITY per mm2, <= 20 000) on the fused-STL faces labelled as part i, for the local scan."""
    f = np.where(mesh._jkit_face_lab == i)[0]
    if not len(f):
        return np.zeros((0, 3)), np.zeros((0, 3))
    sub = mesh.submesh([f], append=True)
    n = int(np.clip(sub.area * LOCAL_DENSITY, 50, 20000))
    P, fi = trimesh.sample.sample_surface_even(sub, n, seed=M["seed"])
    return P, sub.face_normals[fi]


def _seat_surface_or_floor(P, N, th, melee):
    """Samples ON a melee seat (bore wall / pavilion cone, within 0.03 mm of the girdle cylinder) or whose wall ray
    runs along the stone axis towards the culet and exits through the pavilion cone (the seat floor, judged by
    melee.seat_floor). Metal over, under or beside a bore (a lip, a skin) stays in the host's wall."""
    m = np.zeros(len(P), bool)
    E = P - N * np.nan_to_num(th)[:, None]
    for si in melee:
        ax, gc, R = si["axis"], si["girdle_center"], si["R"]
        culet_t = float((si["culet"] - gc) @ ax)
        top_t = si["girdle_top_t"] + 2.0
        X = P - gc
        t = X @ ax
        lat = np.linalg.norm(X - np.outer(t, ax), axis=1)
        m |= (lat <= R * 1.02 + 0.03) & (t >= culet_t - 1.0) & (t <= top_t)
        Xe = E - gc
        te = Xe @ ax
        late = np.linalg.norm(Xe - np.outer(te, ax), axis=1)
        along = (-N) @ ax > 0.5  # the ray runs towards the culet along the stone axis: metal behind the seat
        m |= ~np.isnan(th) & along & (late <= R * 1.02 + 0.05) & (te < -0.02 * 2 * R) & (te >= culet_t - 1.0)
    return m


def _local_walls(P, N, th, q, min_n):
    """Thinnest local region: samples grouped by LOCAL_CELL cube x facing (dominant normal axis and sign); the
    region statistic (p10) of every region with >= region_min_samples rays. -> {regions, worst{stat, at, facing, n}}"""
    ok = ~np.isnan(th)
    if not ok.any():
        return {"regions": 0, "worst": None}
    ax = np.abs(N).argmax(1)
    sg = N[np.arange(len(N)), ax] > 0
    face = ax * 2 + sg
    key = np.c_[np.floor(P / LOCAL_CELL).astype(np.int64), face]
    _, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.ravel()
    worst, nreg = None, 0
    for g in np.unique(inv[ok]):
        sel = (inv == g) & ok
        n = int(sel.sum())
        if n < min_n:
            continue
        nreg += 1
        v = float(np.percentile(th[sel], q))
        if worst is None or v < worst["stat"]:
            f = int(face[sel][0])
            worst = {"stat": _r(v), "at": [_r(c, 2) for c in P[sel].mean(0)], "n": n,
                     "facing": ("-+"[f % 2]) + "xyz"[f // 2], "min": _r(th[sel].min())}
    return {"regions": nreg, "worst": worst}


def _sphere_fit(P, N, x_init=None):
    """Bead sphere from surface samples + outward normals. (1) linear fit p_i = c + r n_i (gives a start even for
    a small cap), (2) robust geometric fit |p_i - c| - r (soft-L1), (3) refit on inliers whose normals point away
    from the centre (notch faces / junction crotches / neighbouring surfaces drop out). -> (centre, r, n_inliers)"""
    from scipy.optimize import least_squares
    P, N = np.asarray(P, float), np.asarray(N, float)
    if len(P) < 8:
        return None, None, len(P)
    A = np.zeros((3 * len(P), 4))
    A[:, :3] = np.tile(np.eye(3), (len(P), 1))
    A[:, 3] = N.ravel()
    x, *_ = np.linalg.lstsq(A, P.ravel(), rcond=None)
    x0 = np.r_[x[:3], abs(x[3])] if x_init is None else np.asarray(x_init, float)
    keep = np.ones(len(P), bool)
    if x_init is not None:
        # seed on the samples that lie on the node's own sphere: the samples labelled bead[i] include host-surface
        # (shank / cathedral) samples near the bead's buried half, and a bead beside the cathedral junction pulled
        # the soft-L1 fit onto the shank (r3o: bead[12] "0 local samples" for a present 0.5 mm bead)
        d0 = np.linalg.norm(P - x0[:3], axis=1)
        seed = np.abs(d0 - x0[3]) < 0.06
        if seed.sum() >= 8:
            keep = seed
    for _ in range(3):
        Q = P[keep]
        f = lambda v: np.linalg.norm(Q - v[:3], axis=1) - v[3]
        sol = least_squares(f, x0, loss="soft_l1", f_scale=0.01)
        x0 = sol.x
        d = P - x0[:3]
        dist = np.linalg.norm(d, axis=1)
        cosn = (d * N).sum(1) / np.maximum(dist, 1e-9)
        keep = (np.abs(dist - x0[3]) < 0.02) & (cosn > 0.9)
        if keep.sum() < 8:
            return None, None, int(keep.sum())
    return x0[:3], float(abs(x0[3])), int(keep.sum())


def _multi_stone_checks(G, spec, mesh, scene, part_names, pts, nrm_all, lab, walls, stone_info, r_in, meas, M):
    import cadquery as cq
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    melee = stone_info[1:]
    fam = [k.split("[")[0] for k in part_names]
    # --- bead diameters (sphere fit on the fused STL samples labelled bead[i])
    bead_d = {}
    trees_all = None
    for i, k in enumerate(part_names):
        if fam[i] != "bead":
            continue
        # dense local samples around the bead (its glb node only locates it), labelled by nearest part
        gv = scene.geometry[k].vertices
        c0 = gv.mean(0)
        r0 = float(np.linalg.norm(gv - c0, axis=1).mean())
        near = np.where(np.linalg.norm(mesh.triangles_center - c0, axis=1) < r0 + 0.25)[0]
        if trees_all is None:
            trees_all = [cKDTree(scene.geometry[q].vertices) for q in part_names]
        if len(near):
            sub = mesh.submesh([near], append=True)
            Pl, fl = trimesh.sample.sample_surface_even(sub, 1500, seed=M["seed"])
            Nl = sub.face_normals[fl]
            ll = np.stack([tr.query(Pl)[0] for tr in trees_all]).argmin(0)
            c, r, n = _sphere_fit(Pl[ll == i], Nl[ll == i], x_init=np.r_[c0, r0])
        else:
            c, r, n = None, None, 0
        bead_d[k] = None if r is None else 2 * r
        G.cmp("bead.min_diameter", bead_d[k], part=k, note=f"sphere fit on {n} local samples")
    prong_d = {k: (walls.get(k, {}).get("shaft") or {}).get("median") for k in part_names if k.startswith("prong")}
    # --- stone spacing: exact B-rep distance between neighbouring stones
    sp = []
    for a in range(len(stone_info)):
        for b in range(a + 1, len(stone_info)):
            A, B = stone_info[a], stone_info[b]
            if np.linalg.norm(A["center"] - B["center"]) > A["R"] + B["R"] + 1.2:
                continue
            ext = BRepExtrema_DistShapeShape(A["solid"].wrapped, B["solid"].wrapped)
            ext.Perform()
            dist = float(ext.Value())
            na = "stone[0]" if a == 0 else A["name"]
            sp.append((dist, na, B["name"]))
    if sp:
        sp.sort()
        for dist, na, nb in sp:
            G.cmp("stones.min_spacing", dist, part=f"{na}|{nb}")
        meas["stone_spacing"] = {"pairs": len(sp), "min": _r(sp[0][0]), "min_pair": [sp[0][1], sp[0][2]]}
    names_all = part_names
    trees = [cKDTree(scene.geometry[k].vertices) for k in names_all]
    mdat = []
    for si in melee:
        ax, gc, R = si["axis"], si["girdle_center"], si["R"]
        gt = si["girdle_top_t"]
        e1 = np.cross(ax, [0, 0, 1.0] if abs(ax[2]) < 0.9 else [1.0, 0, 0])
        e1 /= np.linalg.norm(e1)
        e2 = np.cross(ax, e1)
        # girdle below surface: rays along -axis at girdle radius + 0.08
        phis = np.linspace(0, 2 * np.pi, 32, endpoint=False)
        ring = gc + (R + 0.08) * (np.outer(np.cos(phis), e1) + np.outer(np.sin(phis), e2))
        o = ring + ax * (gt + 1.5)
        t, f = _first_hits(mesh, o, np.tile(-ax, (len(o), 1)), (3.0,))
        h = (gt + 1.5) - t[f >= 0]
        surf = float(np.percentile(h, 25)) if len(h) >= 8 else None
        depth = None if surf is None else surf - gt
        G.cmp("melee.girdle_below_surface", depth, part=si["name"], note=f"{len(h)}/32 rays hit metal")
        # seat floor: from the culet along -axis, enter metal, then exit
        floors = []
        for off in [np.zeros(3), 0.08 * e1, -0.08 * e1, 0.08 * e2, -0.08 * e2]:
            o1 = si["culet"] + off + ax * 0.02
            t1, f1 = _first_hits(mesh, o1[None], -ax[None], (4.0,))
            if f1[0] < 0:
                continue
            o2 = o1 - ax * (t1[0] + 1e-4)
            t2, f2 = _first_hits(mesh, o2[None], -ax[None], (6.0,))
            if f2[0] >= 0 and float(mesh.face_normals[f2[0]] @ -ax) > 0.3:
                floors.append(float(t2[0]))
        G.cmp("melee.seat_floor", min(floors) if floors else None, part=si["name"])
        # claws: dense local samples around the girdle, labelled by nearest part
        near = np.where(np.linalg.norm(mesh.triangles_center - gc, axis=1) < R + 1.0)[0]
        claws = {}
        if len(near):
            sub = mesh.submesh([near], append=True)
            P, _ = trimesh.sample.sample_surface_even(sub, 4000, seed=M["seed"])
            # + the tessellation vertices: the claw's innermost point lies on the notch edge cut by the stone,
            # where the STL has exact vertices (random samples alone add ~0.02 mm noise to the overlap)
            P = np.vstack([P, sub.vertices])
            Dn = np.stack([tr.query(P)[0] for tr in trees])
            lb = Dn.argmin(0)
            X = P - gc
            tt = X @ ax
            lat = np.linalg.norm(X - np.outer(tt, ax), axis=1)
            sel = (tt > gt) & (tt < gt + 1.2)
            for j, k in enumerate(names_all):
                if k.split("[")[0] not in CLAWS:
                    continue
                m = sel & (lb == j)
                if m.sum() < 3:
                    continue
                ov = R - float(lat[m].min())
                dia = bead_d.get(k) if k.startswith("bead") else prong_d.get(k)
                if dia and ov > 0:
                    claws[k] = (ov, ov / dia)
        fr = sorted((v[1] for v in claws.values()), reverse=True)
        G.cmp("melee.girdle_overlap", fr[2] if len(fr) >= 3 else (fr[-1] if fr else None), part=si["name"],
              note=f"claws: {{{', '.join(f'{k}: {v[0]:.3f} mm' for k, v in sorted(claws.items()))}}}")
        ret = [k for k, v in claws.items() if v[1] >= G.rules["melee.girdle_overlap"]["limit"] - 1e-9]
        G.cmp("retention.min_prongs", len(ret), part=si["name"], note=f"retaining: {sorted(ret)}")
        mdat.append({"name": si["name"], "d": _r(2 * R), "carat": _r(si["carat"], 4), "girdle_depth": _r(depth),
                     "seat_floor": _r(min(floors)) if floors else None, "claws": len(ret)})
        # outside wall (pavé on the shank): half-width of the shank section at the girdle-top level - R
        if si["name"].startswith("pave"):
            n_pl = np.cross([0, 1.0, 0], [gc[0], 0, gc[2]])
            sec = mesh.section(plane_origin=gc, plane_normal=n_pl / np.linalg.norm(n_pl))
            if sec is not None:
                V = np.asarray(sec.vertices)
                lvl = (V - gc) @ ax
                ys = V[(np.abs(lvl - gt) < 0.12) & ((V - gc) @ np.array([gc[0], 0, gc[2]]) > -3.0), 1]
                if len(ys):
                    w = min(ys.max() - gc[1], gc[1] - ys.min())
                    G.cmp("melee.outside_wall", float(w - R), part=si["name"])
                else:
                    G.cmp("melee.outside_wall", None, part=si["name"], note="no section points at girdle level")
    meas["melee"] = mdat
    if spec.get("type") == "ring.engagement":
        _shank_sections(G, mesh, stone_info, r_in, meas)


def _shank_sections(G, mesh, stone_info, r_in, meas):
    ws, ts = [], []
    for sgn in (1, -1):
        for th in range(30, 181, 5):
            if sgn < 0 and th == 180:
                continue
            t = np.radians(th) * sgn
            er = np.array([np.sin(t), 0, np.cos(t)])
            sec = mesh.section(plane_origin=[0, 0, 0], plane_normal=[np.cos(t), 0, -np.sin(t)])
            if sec is None:
                ws.append((None, th * sgn)); continue
            V = np.asarray(sec.vertices)
            V = V[V @ er > 0]
            if len(V) < 4:
                ws.append((None, th * sgn)); continue
            r = V @ er
            V = V[r < r_in + 4.0]
            r = V @ er
            ws.append((float(np.ptp(V[:, 1])), th * sgn))
            ts.append((float(r.max() - r.min()), th * sgn))
    wv = [w for w in ws if w[0] is not None]
    if len(wv) < len(ws) or not wv:
        G.cmp("shank.min_width", None, note="a section did not cut the shank")
    else:
        w, a = min(wv)
        G.cmp("shank.min_width", w, part=f"shank@{a}deg")
    if ts:
        t, a = min(ts)
        G.cmp("shank.min_thickness", t, part=f"shank@{a}deg")
    # bridge: metal under the culet in the 0 deg section
    sec = mesh.section(plane_origin=[0, 0, 0], plane_normal=[1.0, 0, 0])
    cul = stone_info[0]["culet"] if stone_info else None
    if sec is None or cul is None:
        G.cmp("shank.bridge_height", None)
    else:
        V = np.asarray(sec.vertices)
        z = V[(np.abs(V[:, 1]) < 0.3) & (V[:, 2] > 0) & (V[:, 2] < cul[2]), 2]
        G.cmp("shank.bridge_height", float(z.max() - z.min()) if len(z) >= 2 else None, part="shank@0deg")
    meas["shank_sections"] = {"min_width": _r(min(wv)[0]) if wv else None, "min_thickness": _r(min(ts)[0]) if ts else None}


def _stone_geom(s, spec):
    """Measured stone frame: axis = principal axis with the distinct moment of inertia (solid of revolution),
    oriented from culet to table; girdle = vertices at max distance from the axis."""
    sv, sf = s.tessellate(0.005, 0.05)
    sm = trimesh.Trimesh(np.array([(p.x, p.y, p.z) for p in sv]), np.array(sf), process=True)
    c = np.array(s.Center().toTuple())
    X = sm.vertices - c
    w, V = np.linalg.eigh(np.cov(X.T))
    # the odd-one-out eigenvalue is the axis for a body of revolution
    k = int(np.argmax([abs(w[i] - np.mean(np.delete(w, i))) for i in range(3)]))
    ax = V[:, k] / np.linalg.norm(V[:, k])
    if abs(ax[2]) > 0.9 and ax[2] < 0:
        ax = -ax
    t = X @ ax
    lat = np.linalg.norm(X - np.outer(t, ax), axis=1)
    R = float(lat.max())
    tg = t[lat >= R - 0.01]
    tmid = 0.5 * (tg.min() + tg.max())
    if (t.max() - tmid) > (tmid - t.min()):  # pavilion is the long side: flip so +axis points to the table
        ax, t, tg, tmid = -ax, -t, -tg, -tmid
    culet = c + ax * t.min()
    gc = c + ax * tmid
    sg = data.gem_sg(spec.get("stone", {}).get("material", "diamond"))
    ct = s.Volume() / 1000 * sg * 5 if sg else None
    zg = sm.vertices[lat >= R - 0.01, 2]
    return {"R": R, "axis": ax, "girdle_center": gc, "girdle_top_t": float(tg.max() - tmid),
            "girdle_bot_t": float(tg.min() - tmid), "culet": culet, "z_girdle_lo": float(zg.min()),
            "z_girdle_hi": float(zg.max()), "volume": s.Volume(), "carat": ct, "solid": s, "center": c}


def _interference(metal, stones):
    import cadquery as cq
    out = [0.0] * len(stones)
    if not stones:
        return out
    inter = metal.intersect(cq.Compound.makeCompound(stones))
    for piece in (inter.Solids() if inter is not None else []):
        v = piece.Volume()
        if v <= 0:
            continue
        pc = piece.Center()
        j = min(range(len(stones)), key=lambda i: (stones[i].Center() - pc).Length - stones[i].BoundingBox().DiagonalLength / 2)
        out[j] += v
    return out


def _check_size(G, spec, circ, meas):
    from . import sizes
    sz = spec.get("size", {})
    try:
        decl = sizes.declared(sz)
    except Exception as e:  # unknown system etc.
        G.add("size.matches_declared", None, None, note=repr(e))
        return
    if decl is None:
        G.add("size.matches_declared", None, None, note="no declared size")
        return
    target, step = decl["circumference_mm"], decl["step_mm"]
    meas["size"] = {"declared": decl, "nearest": sizes.nearest_all(circ)}
    G.cmp("size.matches_declared", abs(circ - target) / step,
          note=f"measured {circ:.2f} mm vs {decl['system']} {decl['value']} = {target} mm (step {step} mm)")


PRODUCTION_DEFAULTS = {"shrinkage_pct": None, "cast_scaled_stl": False, "polish_allowance_mm": 0.1}


def production_intent(spec):
    """spec.production with defaults; shrinkage from the metal table when not given."""
    pr = {**PRODUCTION_DEFAULTS, **(spec.get("production") or {})}
    mt = json.load(open(os.path.join(PKG_DIR, "tables", "metals.json")))["metals"]
    table = (mt.get(spec["metal"]) or {}).get("casting_shrinkage_pct")
    pr["shrinkage_source"] = "spec" if pr["shrinkage_pct"] is not None else "metal table (jkit/tables/metals.json)"
    if pr["shrinkage_pct"] is None:
        pr["shrinkage_pct"] = table
    return pr


def _production_checks(G, spec, meas):
    """Production-grade checks (rules/gate.json -> pending, severity warn: explicit in every verdict, not blocking
    until the owner ratifies them). Uses only what the gate already measured: no extra ray casting."""
    rid = "production.post_polish_wall"
    pr = production_intent(spec)
    meas["production"] = {k: pr[k] for k in ("shrinkage_pct", "shrinkage_source", "cast_scaled_stl", "polish_allowance_mm")}
    if rid in G.rules:
        a = pr["polish_allowance_mm"]
        rows = [c for c in G.checks if c["id"].startswith("wall.") and c["status"] in ("pass", "fail", "warn")
                and isinstance(c.get("measured"), (int, float))]
        worst = min(rows, key=lambda c: c["measured"]) if rows else None
        if worst is None:
            G.add(rid, None, note="no wall measured")
        else:
            after = worst["measured"] - 2 * a
            meas["production"]["post_polish_min_wall"] = {"part": worst.get("part"), "rule": worst["id"],
                                                          "as_built": worst["measured"], "after_polish": round(after, 3)}
            G.cmp(rid, after, part=worst.get("part"), note=f"thinnest measured wall {worst['measured']:.3f} mm "
                  f"({worst['id']}) minus {a} mm polished off each face")
    rid = "production.bead_min_milgrain"
    if rid in G.rules:
        beads = [c for c in G.checks if c["id"] == "bead.min_diameter" and isinstance(c.get("measured"), (int, float))]
        if beads:
            w = min(beads, key=lambda c: c["measured"])
            G.cmp(rid, w["measured"], part=w.get("part"), note=f"smallest fitted bead of {len(beads)}")
    rid = "production.shrinkage_declared"
    if rid in G.rules:
        declared = bool((spec.get("production") or {}).get("cast_scaled_stl")) or \
            (spec.get("production") or {}).get("shrinkage_pct") is not None
        G.add(rid, declared, pr["shrinkage_pct"], note=(f"{pr['shrinkage_pct']} % ({pr['shrinkage_source']})"
              + ("; out/<id>.cast.stl written" if pr["cast_scaled_stl"] else "; the caster must scale the model")))


def _finish(G, res, meas, t0):
    failed = [c["id"] + (f"@{c['part']}" if c.get("part") else "") for c in G.checks
              if c["status"] in ("fail", "not_evaluated")]
    res.update({"ok": not failed, "failed": failed,
                "warnings": [c["id"] for c in G.checks if c["status"] == "warn"],
                "n_checks": len(G.checks), "checks": G.checks, "measured": meas,
                "seconds": round(time.time() - t0, 1)})
    return res
