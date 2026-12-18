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
        self.checks = []

    def src(self, rid):
        return [self.R["sources"][s]["url"] for s in self.rules[rid]["source"]]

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
    G.cmp("stl_step.volume_agree", abs(vol_stl - vol_step) / vol_step)
    metal_key = spec.get("metal")
    dens = data.METALS[metal_key]["density"] if metal_key in data.METALS else None
    weight = vol_step / 1000 * dens if dens else None
    meas.update({"volume_mm3": _r(vol_step, 2), "weight_g": _r(weight, 2), "metal_density": dens})
    wr = G.rules["weight.range"]["limit"].get(spec.get("type"))
    if weight is None or wr is None:
        G.add("weight.range", None, _r(weight, 2), note="no density or no range for this type")
    else:
        G.add("weight.range", wr[0] <= weight <= wr[1], _r(weight, 2), limit=wr)

    _dbg('# --- measured ring size')
    # --- measured ring size ----------------------------------------------------------------------
    v = mesh.vertices
    r_in = float(np.sqrt(v[:, 0] ** 2 + v[:, 2] ** 2).min())  # finger axis = +Y
    circ = 2 * math.pi * r_in
    meas.update({"inner_diameter_mm": _r(2 * r_in), "inner_circumference_mm": _r(circ, 2)})
    _check_size(G, spec, circ, meas)

    _dbg('# --- stone measurements')
    # --- stone measurements ----------------------------------------------------------------------
    stone_info = []
    for s in stones:
        sv, sf = s.tessellate(0.005, 0.05)
        sm = trimesh.Trimesh(np.array([(p.x, p.y, p.z) for p in sv]), np.array(sf), process=True)
        rr = np.sqrt(sm.vertices[:, 0] ** 2 + sm.vertices[:, 1] ** 2)
        R = float(rr.max())
        zg = sm.vertices[rr >= R - 0.01, 2]
        culet = sm.vertices[np.argmin(sm.vertices[:, 2])]
        sg = data.gem_sg(spec.get("stone", {}).get("material", "diamond"))
        ct = s.Volume() / 1000 * sg * 5 if sg else None
        stone_info.append({"R": R, "z_girdle_lo": float(zg.min()), "z_girdle_hi": float(zg.max()),
                           "culet": culet, "volume": s.Volume(), "carat": ct, "solid": s})
    meas["stones"] = [{"girdle_diameter_mm": _r(2 * si["R"]), "girdle_z_mm": [_r(si["z_girdle_lo"]), _r(si["z_girdle_hi"])],
                       "culet_xyz": [_r(c) for c in si["culet"]], "volume_mm3": _r(si["volume"], 2),
                       "carat_measured": _r(si["carat"], 3)} for si in stone_info]
    for i, si in enumerate(stone_info):
        inter = metal.intersect(si["solid"])
        iv = inter.Volume() if inter is not None else 0.0
        G.cmp("stone.interference", iv, part=f"stone[{i}]")
        cu = si["culet"]
        G.cmp("culet.finger_clearance", float(np.hypot(cu[0], cu[2]) - r_in), part=f"stone[{i}]")
        dist = float(trimesh.proximity.closest_point(mesh, cu[None, :])[1][0])
        G.cmp("culet.metal_clearance", dist, part=f"stone[{i}]")
        decl = spec.get("stone", {}).get("carat")
        if decl and si["carat"]:
            G.cmp("stone.carat_vs_declared", abs(si["carat"] - decl) / decl, part=f"stone[{i}]",
                  note=f"measured {si['carat']:.3f} ct vs declared {decl} ct")

    _dbg('# --- segmentation + walls')
    # --- segmentation + walls --------------------------------------------------------------------
    scene = trimesh.load(paths["glb"])
    part_names = [k for k in scene.geometry if not k.startswith("stone")]
    pts, fi = trimesh.sample.sample_surface_even(mesh, M["surface_samples"], seed=M["seed"])
    nrm = mesh.face_normals[fi]
    D = np.stack([cKDTree(scene.geometry[k].vertices).query(pts)[0] for k in part_names])
    lab = D.argmin(0)
    rng = np.random.default_rng(M["seed"])
    st0 = stone_info[0] if stone_info else None
    big = bool(st0 and st0["carat"] and st0["carat"] >= 1.0)
    q = {"p10": 10, "p05": 5, "p01": 1}[M["region_statistic"]]
    walls, retaining = {}, []
    gaps_all = []
    for i, k in enumerate(part_names):
        idx = np.where(lab == i)[0]
        if len(idx) > M["max_samples_per_part"]:
            idx = np.sort(rng.choice(idx, M["max_samples_per_part"], replace=False))
        th = wall_rays(mesh, pts[idx], nrm[idx], M["opposed_dot"])
        gaps_all.append(gap_rays(mesh, pts[idx], nrm[idx], M["opposed_dot"]))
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
                for rn in ("tip", "shaft"):
                    G.cmp("wall.prong_tip_ge_1ct", w[rn]["stat"], part=f"{k}.{rn}")
            nominal = _pct(th[regions["shaft"]], 50)  # uncut wire width (shaft median)
            depth = 1 - w["seat"]["stat"] / nominal if (w["seat"]["stat"] and nominal == nominal) else None
            G.cmp("seat.depth_fraction", depth, part=k, note=f"nominal prong width (shaft median) {nominal:.3f} mm")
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
            vals = th
            n = int((~np.isnan(vals)).sum())
            stat = _pct(vals, q) if n >= M["region_min_samples"] else None
            walls[k] = {"all": {"n": n, "stat": _r(stat), "min": _r(np.nanmin(vals)) if n else None,
                                "median": _r(_pct(vals, 50)) if n else None}}
            rid = {"band": "wall.band", "gallery": "wall.gallery"}.get(fam)
            if rid:
                G.cmp(rid, stat, part=k)
    _dbg('if st0 is not None:')
    if st0 is not None:
        G.cmp("retention.min_prongs", len(retaining), note=f"retaining: {retaining}")
    g = np.concatenate(gaps_all) if gaps_all else np.array([])
    ng = int((~np.isnan(g)).sum())
    meas["gaps"] = {"n": ng, "min": _r(np.nanmin(g)) if ng else None, "p01": _r(_pct(g, 1)) if ng else None}
    if ng:
        G.cmp("openings.min_gap", _pct(g, 1))
    else:
        G.add("openings.min_gap", True, None, note="no metal-metal gaps under 3 mm found")
    meas["walls"] = walls
    meas["region_statistic"] = M["region_statistic"]
    return _finish(G, res, meas, t0)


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


def _finish(G, res, meas, t0):
    failed = [c["id"] + (f"@{c['part']}" if c.get("part") else "") for c in G.checks
              if c["status"] in ("fail", "not_evaluated")]
    res.update({"ok": not failed, "failed": failed,
                "warnings": [c["id"] for c in G.checks if c["status"] == "warn"],
                "n_checks": len(G.checks), "checks": G.checks, "measured": meas,
                "seconds": round(time.time() - t0, 1)})
    return res
