"""The single jkit tool registry. Every capability an AI (or human) can use is ONE entry here; the CLI
(`jkit <tool> --json '{...}'`), the MCP server (`jkit mcp`), the built-in agent (`jkit agent`) and the workbench
(`jkit serve`) are generated from this table, so all faces behave identically.

Tool = {name, description (written for an LLM), input_schema (JSON Schema), fn(args) -> JSON-able dict}.
Every result has `ok` (bool). Failures: {"ok": false, "error": "...", "hint": "..."}; never an exception.
`call(name, args, actor)` validates args against the schema, runs the tool, appends .jkit/events.jsonl.

Invariant (can never be bypassed through this registry): commit_design and tag_release run only when the
deterministic gate (`jkit gate`, thresholds in owner-locked rules/gate.json) passes on exactly the files being
committed. No tool writes rules/; write tools only touch designs/<id>/.
"""
import copy, glob, hashlib, json, os, re, shutil, subprocess, time, traceback
import jsonschema
from . import events

PKG = os.path.dirname(os.path.abspath(__file__))
SCHEMA_PATH = os.path.join(PKG, "schema", "design.schema.json")
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,63}$")
OUT_FILES = ("metal.step", "assembly.step", "preview.glb", "parts.json")  # + <id>.stl
GATE_SOURCES = ("designs.py", "engagement.py", "prongs.py", "parts.py", "drawing.py", "build.py", "gate.py", "raycast.py", "web.py", "sizes.py", "data.py", "check.py")
KEEP_SNAPSHOTS = 12


class ToolError(Exception):
    def __init__(self, error, hint=None, **extra):
        super().__init__(error)
        self.payload = {"ok": False, "error": error, **({"hint": hint} if hint else {}), **extra}


# ---------------------------------------------------------------- paths & helpers
def root():
    return events.repo_root()


def rel(p):
    return os.path.relpath(p, root()) if p else p


def design_dir(did, must_exist=True):
    if not isinstance(did, str) or not ID_RE.match(did):
        raise ToolError(f"invalid design id {did!r}", "ids are lowercase letters, digits and hyphens, e.g. ring-02-halo")
    d = os.path.join(root(), "designs", did)
    if must_exist and not os.path.isfile(os.path.join(d, "design.json")):
        raise ToolError(f"design {did!r} not found", "call list_designs to see existing ids")
    return d


def spec_path(did):
    return os.path.join(design_dir(did), "design.json")


def _load(p, default=None):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _sha1(p):
    return hashlib.sha1(open(p, "rb").read()).hexdigest() if os.path.isfile(p) else None


def schema():
    return _load(SCHEMA_PATH)


def validate_spec(spec, did=None):
    """-> list of {path, message, expected?}; empty = valid."""
    errs = []
    if isinstance(spec, dict) and spec.get("type") in TYPE_BLOCKS:
        tb = TYPE_BLOCKS[spec["type"]]
        for k in spec:
            if k in ALL_BLOCKS and k not in tb["required"] + tb["optional"]:
                errs.append({"path": k, "message": f"block {k!r} is not used by type {spec['type']}",
                             "allowed_blocks": tb["required"] + tb["optional"],
                             **({"hint": tb["instead"][k]} if k in tb.get("instead", {}) else {})})
    v = jsonschema.Draft202012Validator(schema())
    for e in sorted(v.iter_errors(spec), key=lambda e: list(e.absolute_path)):
        if e.validator is None or e.schema is False:  # forbidden block for this type: reported above
            continue
        path = ".".join(str(x) for x in e.absolute_path) or "(root)"
        item = {"path": path, "message": e.message}
        if e.validator == "additionalProperties":
            allowed = sorted((e.schema.get("properties") or {}).keys())
            item["allowed_keys"] = allowed
        elif e.validator == "anyOf":
            alts = [sorted(x.get("required", [])) for x in e.validator_value]
            item["message"] = f"needs one of these key sets: {alts}"
        elif e.validator == "enum":
            item["allowed_values"] = e.validator_value
        errs.append(item)
    if did and isinstance(spec, dict) and spec.get("id") not in (None, did):
        errs.append({"path": "id", "message": f"id {spec.get('id')!r} must equal the directory name {did!r}"})
    if isinstance(spec, dict) and not errs:
        try:  # semantic checks that JSON Schema cannot express
            from . import sizes, data
            sizes.inner_circumference(spec["size"])
            if spec.get("stone", {}).get("material", "diamond") not in data.GEMS:
                errs.append({"path": "stone.material", "message": "unknown gem material",
                             "hint": "see jkit data -> gems"})
        except Exception as e:  # noqa
            errs.append({"path": "size", "message": f"size not resolvable: {e}"})
    return errs


ALL_BLOCKS = ("band", "head", "shank", "hidden_halo", "pave", "prongs")
TYPE_BLOCKS = {
    "ring.solitaire": {"required": ["stone"], "optional": ["band", "head", "prongs"],
                       "instead": {"shank": "ring.solitaire uses `band`; for a shaped shank use type ring.engagement"},
                       "description": "plain band + n-prong basket head for one round centre stone; optional `prongs.profile` shapes the claws",
                       "parts": ["band", "prong[i]", "gallery", "stone[0]"], "example": "designs/ring-01-solitaire/design.json"},
    "ring.engagement": {"required": ["stone"], "optional": ["shank", "head", "hidden_halo", "pave", "prongs"],
                        "instead": {"band": "ring.engagement uses `shank` (width_back/thickness_back etc.)"},
                        "description": "lofted shank (taper, cathedral arches, comfort fit) + n-prong head on a lower gallery ring"
                                       " + optional hidden halo + optional pavé shoulders (shared beads, drilled seats)"
                                       " + optional `prongs.profile` (tapered/knife-edge/split claws, claw/v/tab tips, tulip rail)",
                        "parts": ["shank", "cathedral[0..1]", "prong[i]", "gallery", "gallery[1]", "halo_rail", "bead[i]", "stone[0]",
                                  "halo[i]", "pave_stone[i]"], "example": "designs/ring-02-cathedral-halo/design.json"},
}


def _dotted_get(d, path):
    cur = d
    for k in path.split("."):
        if not isinstance(cur, dict) or k not in cur:
            return None, False
        cur = cur[k]
    return cur, True


def _flatten(d, pre=""):
    out = {}
    if isinstance(d, dict):
        for k, v in d.items():
            p = f"{pre}.{k}" if pre else k
            if isinstance(v, dict) and k != "notes":
                out.update(_flatten(v, p))
            else:
                out[p] = v
    return out


def _write_spec(did, spec):
    p = os.path.join(design_dir(did, must_exist=False), "design.json")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(spec, f, indent=2, ensure_ascii=False)
        f.write("\n")
    return p


def _report(did):
    return _load(os.path.join(design_dir(did), "out", "report.json"))


def _gate_last(did):
    return _load(os.path.join(design_dir(did), "out", "gate_last.json"))


def fingerprint(did):
    """sha256 over everything the gate verdict depends on: spec, locked rules, built files, builder+gate code."""
    d = design_dir(did)
    out = os.path.join(d, "out")
    h = hashlib.sha256()
    files = [os.path.join(d, "design.json"), os.path.join(root(), "rules", "gate.json"),
             os.path.join(root(), "rules", "gate.lock")]
    files += [os.path.join(out, f) for f in OUT_FILES] + [os.path.join(out, f"{did}.stl")]
    files += [os.path.join(PKG, f) for f in GATE_SOURCES] + sorted(glob.glob(os.path.join(PKG, "tables", "*.json")))
    for p in files:
        h.update(os.path.basename(p).encode())
        h.update(open(p, "rb").read() if os.path.isfile(p) else b"<missing>")
    rep = _report(did) or {}
    h.update(str(rep.get("spec_sha1")).encode())
    return h.hexdigest()


def _gate_summary(r):
    bad = [c for c in r.get("checks", []) if c["status"] in ("fail", "not_evaluated", "warn")]
    slim = [{k: c.get(k) for k in ("id", "status", "part", "measured", "limit", "cmp", "unit", "note") if c.get(k) is not None}
            for c in bad]
    return {"ok": r.get("ok"), "design": r.get("design"), "failed": r.get("failed", []),
            "warnings": r.get("warnings", []), "n_checks": r.get("n_checks"), "problems": slim,
            "rules_locked": r.get("rules_locked"), "measured": r.get("measured", {}), "seconds": r.get("seconds"),
            "error": r.get("error")}


# ---------------------------------------------------------------- build snapshots (for diff / before-after)
def snapshots_dir(did):
    return os.path.join(events.state_dir(), "builds", did)


def list_snapshots(did):
    d = snapshots_dir(did)
    return sorted(x for x in os.listdir(d) if os.path.isdir(os.path.join(d, x))) if os.path.isdir(d) else []


def _snapshot(did):
    d = design_dir(did)
    out = os.path.join(d, "out")
    sd = snapshots_dir(did)
    os.makedirs(sd, exist_ok=True)
    n = len(list_snapshots(did))
    name = f"{int(time.time() * 1000)}"
    while os.path.exists(os.path.join(sd, name)):
        name = str(int(name) + 1)
    dst = os.path.join(sd, name)
    os.makedirs(os.path.join(dst, "renders"))
    for f in ("design.json",):
        shutil.copy2(os.path.join(d, f), dst)
    for f in ("report.json", "preview.glb", "parts.json", f"{did}.stl", "stone_0.stl", "melee.stl"):
        if os.path.isfile(os.path.join(out, f)):
            shutil.copy2(os.path.join(out, f), dst)
    rep = _load(os.path.join(out, "report.json"), {})
    if "render" not in rep.get("skipped", ["render"]):
        for png in glob.glob(os.path.join(out, "renders", "*.png")):
            shutil.copy2(png, os.path.join(dst, "renders"))
    for old in list_snapshots(did)[:-KEEP_SNAPSHOTS]:
        shutil.rmtree(os.path.join(sd, old), ignore_errors=True)
    return dst


def _snap_hero(snap_dir, did):
    """Before/after image for a snapshot: its hero render, rendered on demand (~5 s) if the build skipped renders."""
    p = os.path.join(snap_dir, "renders", "hero.png")
    if os.path.isfile(p):
        return p
    stl = os.path.join(snap_dir, f"{did}.stl")
    if not os.path.isfile(stl):
        return None
    import trimesh
    from . import render
    from .build import METAL_MATERIAL
    spec = _load(os.path.join(snap_dir, "design.json"), {})
    objs = [(trimesh.load(stl, force="mesh"), METAL_MATERIAL.get(spec.get("metal"), "white_gold"))]
    for f in ("stone_0.stl", "melee.stl"):
        st = os.path.join(snap_dir, f)
        if os.path.isfile(st):
            objs.append((trimesh.load(st, force="mesh"), "diamond"))
    render.render_png(objs, (-0.55, 0.75, -0.45), p, size=500, ss=1)
    return p


# ---------------------------------------------------------------- tool implementations
def t_list_designs(a):
    rows = []
    for p in sorted(glob.glob(os.path.join(root(), "designs", "*", "design.json"))):
        did = os.path.basename(os.path.dirname(p))
        spec = _load(p, {})
        rep = _report(did) if ID_RE.match(did) else None
        gl = _gate_last(did) if ID_RE.match(did) else None
        sha = _sha1(p)
        rows.append({"id": did, "type": spec.get("type"), "metal": spec.get("metal"), "intent": spec.get("intent"),
                     "built": bool(rep), "build_fresh": bool(rep and rep.get("spec_sha1") == sha),
                     "last_gate": None if not gl else {"ok": gl.get("ok"), "fresh": gl.get("spec_sha1") == sha,
                                                       "failed": gl.get("failed", [])[:10]},
                     "snapshots": len(list_snapshots(did))})
    return {"ok": True, "root": root(), "designs": rows}


def t_read_design(a):
    did = a["id"]
    p = spec_path(did)
    spec = _load(p)
    rep = _report(did)
    gl = _gate_last(did)
    sha = _sha1(p)
    r = {"ok": True, "id": did, "path": rel(p), "spec": spec, "spec_sha1": sha,
         "schema_errors": validate_spec(spec, did)}
    if rep:
        r["build"] = {"fresh": rep.get("spec_sha1") == sha, "spec_sha1": rep.get("spec_sha1"), "ok": rep.get("ok"), "meta": rep.get("meta"),
                      "skipped": rep.get("skipped"), "files": rep.get("files")}
    if gl:
        r["last_gate"] = {"ok": gl.get("ok"), "fresh": gl.get("spec_sha1") == sha, "failed": gl.get("failed")}
    anns = sorted(glob.glob(os.path.join(design_dir(did), "annotations", "*.json")))
    r["annotations"] = [rel(x) for x in anns]
    return r


def t_validate_design(a):
    errs = validate_spec(a["spec"], a.get("id"))
    return {"ok": not errs, "errors": errs}


def t_write_design(a):
    did, spec = a["id"], copy.deepcopy(a["spec"])
    d = design_dir(did, must_exist=False)
    exists = os.path.isfile(os.path.join(d, "design.json"))
    if exists and not a.get("overwrite", True):
        raise ToolError(f"design {did} exists", "set overwrite=true or use patch_design")
    spec.setdefault("id", did)
    errs = validate_spec(spec, did)
    if errs:
        return {"ok": False, "error": "spec failed schema validation; nothing written", "errors": errs,
                "hint": "fix the listed paths; schema: jkit/schema/design.schema.json (tool: get_schema)"}
    p = _write_spec(did, spec)
    return {"ok": True, "id": did, "path": rel(p), "created": not exists, "spec_sha1": _sha1(p),
            "next": "build (mode fast) then gate"}


def t_patch_design(a):
    did = a["id"]
    p = spec_path(did)
    spec = _load(p)
    new = copy.deepcopy(spec)
    changes = []
    for path, val in (a.get("set") or {}).items():
        keys = path.split(".")
        if keys[0] == "id":
            raise ToolError("id cannot be patched", "write a new design instead")
        cur = new
        for k in keys[:-1]:
            if not isinstance(cur.get(k), dict):
                cur[k] = {}
            cur = cur[k]
        before, _ = _dotted_get(spec, path)
        cur[keys[-1]] = val
        changes.append({"path": path, "before": before, "after": val})
    for path in a.get("unset") or []:
        keys = path.split(".")
        cur = new
        for k in keys[:-1]:
            cur = cur.get(k, {}) if isinstance(cur, dict) else {}
        if isinstance(cur, dict) and keys[-1] in cur:
            changes.append({"path": path, "before": cur.pop(keys[-1]), "after": "<unset: builder default>"})
    errs = validate_spec(new, did)
    if errs:
        return {"ok": False, "error": "patched spec failed schema validation; nothing written", "errors": errs,
                "changes": changes}
    _write_spec(did, new)
    return {"ok": True, "id": did, "changes": changes, "spec_sha1": _sha1(p), "next": "build then gate"}


def t_build(a):
    did = a["id"]
    p = spec_path(did)
    errs = validate_spec(_load(p), did)
    if errs:
        return {"ok": False, "error": "design.json fails schema; fix before building", "errors": errs}
    from .build import build
    from .engagement import BuildError
    full = a.get("mode", "fast") == "full"
    try:
        r = build(p, renders=full, draw=full)
    except BuildError as e:
        return {"ok": False, "id": did, "error": e.payload["code"], **e.payload,
                "next": "patch_design per hint (nothing was written to out/)"}
    snap = _snapshot(did)
    base = design_dir(did)
    arts = {k: rel(os.path.join(base, v)) for k, v in r["files"].items()}
    return {"ok": bool(r["ok"]), "id": did, "mode": "full" if full else "fast", "spec_sha1": r["spec_sha1"],
            "mesh_check": {k: r["check"].get(k) for k in ("watertight", "bodies", "volume_mm3", "weight_g_est",
                                                         "bbox_mm", "issues")},
            "meta": r["meta"], "skipped": r["skipped"], "timings_s": r["timings_s"], "seconds": r["seconds"],
            "artifacts": arts, "snapshot": rel(snap), "since_previous_build": _since_previous(did),
            "next": "gate (build ok only means closed single mesh; the gate decides manufacturability)"}


def _since_previous(did):
    """Compact before/after of the last two snapshots (spec paths + measured meta), so every build answers
    'did my change do what I meant' without a separate diff_builds call."""
    snaps = list_snapshots(did)
    if len(snaps) < 2:
        return None
    try:
        d = t_diff_builds({"id": did, "images": False})
    except ToolError:
        return None
    md = {k: v for k, v in d["measured_deltas"].items() if not isinstance(v.get("before"), (dict, list))}
    return {"spec": d["spec_diff"][:20], "measured": md, "previous_snapshot": d["a"]}


def t_gate(a):
    did = a["id"]
    p = spec_path(did)
    if a.get("build_first"):
        t_build({"id": did, "mode": "fast"})
    from .gate import run_gate
    r = run_gate(p)
    r["spec_sha1"] = _sha1(p)
    r["fingerprint"] = fingerprint(did)
    r["ts"] = time.time()
    out = os.path.join(design_dir(did), "out")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "gate_last.json"), "w", encoding="utf-8") as f:
        json.dump(r, f, indent=1, ensure_ascii=False, default=str)
    snaps = list_snapshots(did)  # attach verdict to the snapshot of this build (for diff_builds)
    if snaps:
        sd = os.path.join(snapshots_dir(did), snaps[-1])
        if _sha1(os.path.join(sd, "design.json")) == r["spec_sha1"]:
            shutil.copy2(os.path.join(out, "gate_last.json"), os.path.join(sd, "gate.json"))
    s = _gate_summary(r)
    s.update({"id": did, "report": rel(os.path.join(out, "gate_last.json")),
              "artifacts": {"gate_report": rel(os.path.join(out, "gate_last.json"))},
              "next": ("commit_design" if r["ok"] else
                       "edit the DESIGN (patch_design) to fix problems[]; thresholds are owner-locked, never edit rules/")})
    return s


def t_resolve(a):
    did = a["id"]
    ann = a["annotations"]
    if isinstance(ann, str):
        ap = ann if os.path.isabs(ann) else os.path.join(root(), ann)
        if not os.path.isfile(ap):
            raise ToolError(f"annotations file not found: {ann}")
    else:
        ap = os.path.join(events.state_dir(), f"ann-{did}-{int(time.time() * 1000)}.json")
        with open(ap, "w", encoding="utf-8") as f:
            json.dump(ann, f, ensure_ascii=False)
    rep = _report(did)
    if not rep:
        raise ToolError("design has no build", "run build (mode fast) first")
    from .annotate import resolve
    return resolve(spec_path(did), ap)


def t_render_views(a):
    did = a["id"]
    import trimesh
    from . import render
    from .build import METAL_MATERIAL
    rep = _report(did)
    if not rep:
        raise ToolError("design has no build", "run build first")
    base = design_dir(did)
    out = os.path.join(base, "out")
    spec = _load(spec_path(did))
    from .build import render_set, VIEWS, ZEBRA_VIEWS, render_zebra_set
    want = a.get("views") or list(VIEWS)
    for k in want:
        if k not in VIEWS and k not in ZEBRA_VIEWS:
            raise ToolError(f"unknown view {k}", f"choose from {list(VIEWS) + list(ZEBRA_VIEWS)}")
    zebra = [k for k in want if k in ZEBRA_VIEWS]
    want = [k for k in want if k in VIEWS]
    from .build import render_metal_mesh, render_fine
    step = os.path.join(out, "metal.step")
    metal = render_metal_mesh(step, render_fine(spec)) if os.path.isfile(step) else trimesh.load(os.path.join(out, f"{did}.stl"), force="mesh")
    frames = rep.get("stone_frames") or []
    legacy = [] if frames else [trimesh.load(p, force="mesh") for p in
                                sorted(glob.glob(os.path.join(out, "stone_*.stl"))) + glob.glob(os.path.join(out, "melee.stl"))]
    size = a.get("size")
    # Deliverable renders live in out/renders (tracked, committed with the design). Re-rendering them at their own
    # size is byte-identical (deterministic renderer), so it never dirties a delivered design; a custom size goes to
    # the ignored scratch dir .jkit/renders/<id>/<size>/ instead of overwriting the deliverables.
    from .build import VIEW_SIZE
    scratch = size is not None and any(size != VIEW_SIZE[k] for k in want)
    dest = os.path.join(events.state_dir(), "renders", did, str(size)) if scratch else os.path.join(out, "renders")
    files = render_set(metal, METAL_MATERIAL[spec["metal"]], frames, dest,
                       views=want, size=size, stone_meshes=legacy) if want else {}
    if zebra:  # diagnostic: always scratch, never a deliverable
        files.update(render_zebra_set(metal, frames, os.path.join(events.state_dir(), "renders", did, "zebra"),
                                      zebra, size=size or 900))
    paths = {k.replace("render_", ""): rel(v) for k, v in files.items()}
    return {"ok": True, "id": did, "build_fresh": rep.get("spec_sha1") == _sha1(spec_path(did)),
            "deliverable": bool(want) and not scratch, "images": paths, "artifacts": paths}


def t_diff_builds(a):
    did = a["id"]
    design_dir(did)
    snaps = list_snapshots(did)
    if len(snaps) < 2 and not (a.get("a") and a.get("b")):
        raise ToolError("need at least two builds of this design", "build, change the spec, build again")
    A = a.get("a") or snaps[-2]
    B = a.get("b") or snaps[-1]
    da, db = (os.path.join(snapshots_dir(did), x) for x in (A, B))
    for x, dd in ((A, da), (B, db)):
        if not os.path.isdir(dd):
            raise ToolError(f"snapshot {x} not found", f"available: {snaps}")
    sa, sb = _load(os.path.join(da, "design.json"), {}), _load(os.path.join(db, "design.json"), {})
    fa, fb = _flatten(sa), _flatten(sb)
    spec_diff = [{"path": k, "before": fa.get(k), "after": fb.get(k)}
                 for k in sorted(set(fa) | set(fb)) if fa.get(k) != fb.get(k) and k != "notes"]
    ra, rb = _load(os.path.join(da, "report.json"), {}), _load(os.path.join(db, "report.json"), {})
    meta = {}
    for k in sorted(set(ra.get("meta", {})) | set(rb.get("meta", {}))):
        x, y = ra.get("meta", {}).get(k), rb.get("meta", {}).get(k)
        if x != y:
            meta[k] = {"before": x, "after": y,
                       **({"delta": round(y - x, 4)} if isinstance(x, (int, float)) and isinstance(y, (int, float))
                          and not isinstance(x, bool) else {})}
    for k in ("weight_g_est", "volume_mm3"):
        x, y = ra.get("check", {}).get(k), rb.get("check", {}).get(k)
        if x is not None and y is not None and x != y:
            meta[k] = {"before": x, "after": y, "delta": round(y - x, 4)}
    ga, gb = _load(os.path.join(da, "gate.json")), _load(os.path.join(db, "gate.json"))
    gate = None
    if ga or gb:
        def idx(g):
            return {c["id"] + ("@" + c["part"] if c.get("part") else ""): c for c in (g or {}).get("checks", [])}
        ia, ib = idx(ga), idx(gb)
        rows = []
        for k in sorted(set(ia) | set(ib)):
            x, y = ia.get(k, {}), ib.get(k, {})
            mx, my = x.get("measured"), y.get("measured")
            if x.get("status") != y.get("status") or (isinstance(mx, (int, float)) and isinstance(my, (int, float))
                                                      and abs(mx - my) > 1e-3):
                row = {"check": k, "status": [x.get("status"), y.get("status")], "measured": [mx, my],
                       "limit": y.get("limit", x.get("limit"))}
                if isinstance(mx, (int, float)) and isinstance(my, (int, float)):
                    row["delta"] = round(my - mx, 4)
                rows.append(row)
        gate = {"before_ok": (ga or {}).get("ok"), "after_ok": (gb or {}).get("ok"), "changed_checks": rows,
                "note": None if (ga and gb) else "one side was never gated; run gate after each build"}
    imgs = {}
    if a.get("images", True):
        imgs = {"before": rel(_snap_hero(da, did)), "after": rel(_snap_hero(db, did))}
    return {"ok": True, "id": did, "a": A, "b": B, "spec_diff": spec_diff, "measured_deltas": meta,
            "gate": gate, "images": imgs, "artifacts": imgs, "snapshots": snaps}


def t_list_parts(a):
    did = a["id"]
    pj = _load(os.path.join(design_dir(did), "out", "parts.json"))
    if not pj:
        raise ToolError("no parts.json", "run build first")
    return {"ok": True, "id": did, "frame": pj.get("frame"), "frame_doc": pj.get("frame_doc"),
            "parts": [{k: r.get(k) for k in ("id", "kind", "spec_paths", "params", "derived", "shared_with", "anchors",
                                               "bbox")} for r in pj["parts"]]}


def t_read_report(a):
    did = a["id"]
    kind = a.get("kind", "build")
    if kind == "build":
        r = _report(did)
    elif kind == "gate":
        r = _gate_last(did)
    elif kind == "gate_committed":
        r = _load(os.path.join(design_dir(did), "gate.json"))
    else:
        raise ToolError(f"unknown kind {kind}")
    if r is None:
        raise ToolError(f"no {kind} report", "run build / gate first")
    if kind != "build" and not a.get("full"):
        return {"ok": True, "kind": kind, "report": _gate_summary(r), "note": "set full=true for all checks"}
    return {"ok": True, "kind": kind, "report": r}


def _git(*args, check=True):
    p = subprocess.run(["git", *args], cwd=root(), capture_output=True, text=True)
    if check and p.returncode != 0:
        raise ToolError(f"git {' '.join(args[:2])} failed", p.stderr.strip()[-800:])
    return p.stdout.strip()


def _passing_gate(did, allow_cached=True):
    """Gate verdict for exactly the files on disk now. Cached verdict accepted only if its fingerprint matches."""
    gl = _gate_last(did)
    fp = fingerprint(did)
    if allow_cached and gl and gl.get("ok") and gl.get("fingerprint") == fp:
        return gl, True
    t_gate({"id": did})
    return _gate_last(did), False


def t_commit_design(a):
    did = a["id"]
    msg = a["message"].strip()
    if not msg:
        raise ToolError("empty commit message", "say what changed, e.g. 'ring-01: prong 1.0->1.1 mm'")
    rep = _report(did)
    if not rep or rep.get("spec_sha1") != _sha1(spec_path(did)):
        raise ToolError("build is missing or stale", "build (mode full) then gate, then commit")
    if rep.get("skipped") and not a.get("allow_stale_previews"):
        raise ToolError("last build skipped " + ", ".join(rep["skipped"]) + " (deliverable previews/drawing would be stale)",
                        "build mode=full, gate, then commit (or allow_stale_previews=true for a work-in-progress commit)")
    g, cached = _passing_gate(did)
    if not g.get("ok"):
        return {"ok": False, "error": "gate FAILED - commit refused (the gate cannot be bypassed)",
                "gate": _gate_summary(g), "hint": "fix the design and rebuild; never edit rules/"}
    d = design_dir(did)
    # gate-v<n>.json: the recorded verdicts of earlier versions (RULES 5) belong to the design too; left untracked
    # they made the design dir dirty and blocked tag_release (dogfood 2026-12-20 H1)
    recorded = sorted(x for x in os.listdir(d) if re.fullmatch(r"gate-v\d+\.json", x))
    paths = [rel(os.path.join(d, x)) for x in ("design.json", "gate.json", "out", "annotations", *recorded)
             if os.path.exists(os.path.join(d, x)) or x == "gate.json"]
    other = [x for x in _git("diff", "--cached", "--name-only").splitlines() if x and not x.startswith(rel(d) + "/")]
    if other:
        raise ToolError("other changes are staged outside designs/" + did,
                        "commit or unstage them first (git restore --staged <path>); a design commit holds only its design",
                        staged=other)
    # gate.json = byte copy of the verdict file (same bytes the pre-commit hook writes), so a hook re-gate leaves the
    # tree clean. Commit the INDEX (no pathspec): with `git commit -- paths` git commits a temporary index and the
    # hook's `git add gate.json` was left behind as a staged change that then blocked tag_release.
    shutil.copy2(os.path.join(d, "out", "gate_last.json"), os.path.join(d, "gate.json"))
    _git("add", "-A", "--", *paths)
    if not _git("diff", "--cached", "--name-only", "--", *paths):
        return {"ok": True, "id": did, "commit": None, "note": "nothing to commit", "gate": {"ok": True}}
    _git("commit", "-q", "-m", msg)
    sha = _git("rev-parse", "--short", "HEAD")
    res = {"ok": True, "id": did, "commit": sha, "gate": {"ok": True, "cached_verdict": cached,
                                                           "fingerprint": g.get("fingerprint")}}
    if a.get("push"):
        p = subprocess.run(["git", "push", "-q", "origin", "HEAD"], cwd=root(), capture_output=True, text=True)
        res["pushed"] = p.returncode == 0
        if p.returncode:
            res["push_error"] = p.stderr[-500:]
    return res


def t_tag_release(a):
    did = a["id"]
    d = design_dir(did)
    dirty = _git("status", "--porcelain", "--", rel(d), "rules", "jkit")
    if dirty:
        raise ToolError("uncommitted changes in the design, rules/ or jkit/", "commit_design first; tags mark gated commits",
                        dirty=dirty.splitlines()[:20])
    # tree is clean, so the files on disk are exactly HEAD: gate them (cached verdict only if fingerprint matches)
    g, cached = _passing_gate(did, allow_cached=True)
    if not g.get("ok"):
        return {"ok": False, "error": "gate FAILED on HEAD - tag refused", "gate": _gate_summary(g)}
    fp = g.get("fingerprint")
    tags = _git("tag", "--list", f"{did}-v*").split()
    nums = [int(t.rsplit("-v", 1)[1]) for t in tags if t.rsplit("-v", 1)[1].isdigit()]
    v = int(a.get("version") or (max(nums) + 1 if nums else 1))
    tag = f"{did}-v{v}"
    if tag in tags:
        raise ToolError(f"tag {tag} exists", "omit version to take the next number")
    # commit: tag an earlier commit (the design commit, with docs-only commits after it). Allowed only when that
    # commit's design files, rules/ and jkit/ are byte-identical to HEAD's -- then the verdict just obtained for the
    # files at HEAD is the verdict for that commit too -- and the commit is an ancestor of HEAD
    target = "HEAD"
    if a.get("commit"):
        c = _git("rev-parse", "--verify", "--quiet", f"{a['commit']}^{{commit}}", check=False)
        if not c:
            raise ToolError(f"unknown commit {a['commit']!r}", "give a commit sha on the current branch")
        if subprocess.run(["git", "merge-base", "--is-ancestor", c, "HEAD"], cwd=root()).returncode != 0:
            raise ToolError(f"commit {c[:10]} is not an ancestor of HEAD", "tag a commit of the current branch")
        diff = _git("diff", "--name-only", c, "HEAD", "--", rel(d), "rules", "jkit")
        if diff:
            raise ToolError(f"commit {c[:10]} differs from HEAD in the design, rules/ or jkit/ - its gate verdict is not "
                            "HEAD's", "tag HEAD, or a commit whose design, rules and builder/gate code equal HEAD's",
                            differing=diff.splitlines()[:20])
        committed = _git("show", f"{c}:{rel(os.path.join(d, 'gate.json'))}", check=False)
        try:
            cg = json.loads(committed) if committed else {}
        except ValueError:
            cg = {}
        if not cg.get("ok"):
            raise ToolError(f"commit {c[:10]} has no passing committed gate.json", "commit_design first")
        target = c
    _git("tag", "-a", tag, target, "-m", a.get("message") or f"{did} v{v}: gate PASS (fingerprint {fp[:12]})")
    res = {"ok": True, "id": did, "tag": tag, "commit": _git("rev-parse", "--short", target),
           "gate": {"ok": True, "cached_verdict": cached, "fingerprint": fp}}
    if a.get("push"):
        p = subprocess.run(["git", "push", "-q", "origin", tag], cwd=root(), capture_output=True, text=True)
        res["pushed"] = p.returncode == 0
    return res


def t_ring_size(a):
    from . import sizes
    c = sizes.to_circumference(a["system"], a["value"])
    return {"ok": True, "system": a["system"], "value": a["value"], "inner_circumference_mm": c,
            "inner_diameter_mm": round(c / 3.141592653589793, 3), "step_mm": sizes.step_mm(a["system"], a["value"]),
            "source": sizes.source(a["system"]), "equivalents": sizes.nearest_all(c)}


def t_list_types(a):
    from .designs import BUILDERS
    from . import engagement
    from . import prongs
    prong_defaults = {"profile": {**{k: v for k, v in prongs.PROFILE_DEFAULTS.items() if v is not None},
                                  "split": {"default": None, "when_given": prongs.SPLIT_DEFAULTS},
                                  "rail": {"default": None, "when_given": prongs.RAIL_DEFAULTS}}}
    defaults = {"ring.engagement": {"shank": engagement.SHANK_DEFAULTS, "head": engagement.HEAD_DEFAULTS,
                                    "hidden_halo": engagement.HALO_DEFAULTS, "pave": engagement.PAVE_DEFAULTS,
                                    "prongs": prong_defaults}}
    S = schema()
    out = []
    for t in sorted(BUILDERS):
        info = dict(TYPE_BLOCKS.get(t, {}))
        info.pop("instead", None)
        ex = info.get("example")
        info["example_exists"] = bool(ex and os.path.isfile(os.path.join(root(), ex)))
        info["defaults"] = defaults.get(t) or {**{k: {p: v.get("default") for p, v in
                                                      (S["$defs"]["head_solitaire"]["properties"] if k == "head"
                                                       else S["properties"][k]["properties"]).items()}
                                                  for k in ("band", "head")}, "prongs": prong_defaults}
        out.append({"type": t, **info})
    return {"ok": True, "types": out,
            "hint": "start from the example spec (read_design) or the defaults; every block is optional except stone; "
                    "builder errors come back as {error: CODE, message, hint}; without a `prongs` block claws are the "
                    "legacy round wire with ball tips (docs/spec.md#prongs for shaped claws)"}


def t_get_schema(a):
    return {"ok": True, "schema": schema(), "doc": "docs/spec.md"}


# ---------------------------------------------------------------- registry
ID = {"type": "string", "description": "design id (= directory under designs/), e.g. ring-01-solitaire"}
S = lambda props, req=(): {"type": "object", "properties": props, "required": list(req), "additionalProperties": False}

TOOLS = [
    {"name": "list_designs", "fn": t_list_designs, "write": False,
     "description": "List every design in the repo with type, metal, whether its build is fresh and its last gate verdict. Start here.",
     "input_schema": S({})},
    {"name": "read_design", "fn": t_read_design, "write": False,
     "description": "Read one design.json plus build status, last gate verdict, schema errors and annotation files.",
     "input_schema": S({"id": ID}, ["id"])},
    {"name": "list_types", "fn": t_list_types, "write": False,
     "description": "Design types jkit can build: blocks (required/optional), builder defaults per block, named part families and an example spec path. Read before write_design.",
     "input_schema": S({})},
    {"name": "get_schema", "fn": t_get_schema, "write": False,
     "description": "Return the strict JSON Schema for design.json (allowed keys, enums, ranges, defaults).",
     "input_schema": S({})},
    {"name": "validate_design", "fn": t_validate_design, "write": False,
     "description": "Validate a candidate spec against the schema without writing. Returns errors[] with path, message, allowed keys/values.",
     "input_schema": S({"spec": {"type": "object"}, "id": ID}, ["spec"])},
    {"name": "write_design", "fn": t_write_design, "write": True,
     "description": "Create or replace designs/<id>/design.json with a full spec. Rejected (nothing written) if it fails schema validation.",
     "input_schema": S({"id": ID, "spec": {"type": "object", "description": "full design.json (see get_schema)"},
                        "overwrite": {"type": "boolean", "default": True}}, ["id", "spec"])},
    {"name": "patch_design", "fn": t_patch_design, "write": True,
     "description": "Edit a design by dotted paths, e.g. {\"set\": {\"head.prong_d\": 1.2}, \"unset\": [\"head.tip_d\"]}. Validated; returns before/after per path. Preferred way to apply a fix.",
     "input_schema": S({"id": ID, "set": {"type": "object", "description": "dotted.path -> new value"},
                        "unset": {"type": "array", "items": {"type": "string"}, "description": "dotted paths to remove (builder default applies)"}},
                       ["id"])},
    {"name": "build", "fn": t_build, "write": True,
     "description": "Build geometry from design.json into designs/<id>/out/. mode=fast (~10 s: STEP/STL/GLB/parts) for iteration; mode=full adds renders and the workshop drawing PDF (needed before commit). Snapshots each build for diff_builds.",
     "input_schema": S({"id": ID, "mode": {"enum": ["fast", "full"], "default": "fast"}}, ["id"])},
    {"name": "gate", "fn": t_gate, "write": True,
     "description": "Run the deterministic manufacturing gate on the BUILT files (30-90 s). ok=true is the only definition of a good design. problems[] lists each failing rule with part, measured value, limit. Fix the design, never the thresholds.",
     "input_schema": S({"id": ID, "build_first": {"type": "boolean", "default": False, "description": "run a fast build first"}}, ["id"])},
    {"name": "resolve_annotations", "fn": t_resolve, "write": False,
     "description": "Map human viewer annotations (points/circles + notes on preview.glb, docs/annotations.md) to named parts, the spec paths that control them (primary_path, limits, shared scope) and local measured wall thickness.",
     "input_schema": S({"id": ID, "annotations": {"type": ["object", "string"], "description": "annotations JSON object, or repo-relative path to one"}},
                       ["id", "annotations"])},
    {"name": "render_views", "fn": t_render_views, "write": True,
     "description": "Render presentation PNG views (hero/front/top/side + head close-up: faceted diamonds, studio light) of the current build; returns image paths (repo-relative). zebra / zebra_side / zebra_hero / zebra_front: surface-quality check (metal only, reflected horizontal stripes: continuous even stripes = smooth; kinks = curvature jumps; islands/wobble = loft ripple), always written to .jkit/renders/<id>/zebra/. Without size: the deliverable renders in out/renders (hero 1200 px, head 1000 px, others 900 px; identical to build mode=full). With a size: a scratch preview under .jkit/renders/<id>/<size>/ (never overwrites deliverables).",
     "input_schema": S({"id": ID, "views": {"type": "array", "items": {"enum": ["hero", "front", "top", "side", "head", "zebra", "zebra_side", "zebra_hero", "zebra_front"]}},
                        "size": {"type": "integer", "minimum": 200, "maximum": 1600,
                                 "description": "custom pixel size for a scratch preview; omit for the deliverable renders"}}, ["id"])},
    {"name": "diff_builds", "fn": t_diff_builds, "write": False,
     "description": "Compare two build snapshots (default: previous vs latest): spec diff, measured deltas (weight, volume, dimensions), gate check deltas, before/after hero image paths.",
     "input_schema": S({"id": ID, "a": {"type": "string", "description": "snapshot name (default second-latest)"},
                        "b": {"type": "string", "description": "snapshot name (default latest)"},
                        "images": {"type": "boolean", "default": True}}, ["id"])},
    {"name": "list_parts", "fn": t_list_parts, "write": False,
     "description": "Named parts of the current build (band, prong[i], gallery, stone[0]...) with controlling spec paths, current params, anchors and bboxes (jkit frame, mm).",
     "input_schema": S({"id": ID}, ["id"])},
    {"name": "read_report", "fn": t_read_report, "write": False,
     "description": "Read the last build report (kind=build), last gate result (kind=gate) or committed gate.json (kind=gate_committed). Gate reports are summarised unless full=true.",
     "input_schema": S({"id": ID, "kind": {"enum": ["build", "gate", "gate_committed"], "default": "build"},
                        "full": {"type": "boolean", "default": False}}, ["id"])},
    {"name": "commit_design", "fn": t_commit_design, "write": True,
     "description": "git-commit designs/<id>/ ONLY if the gate passes on exactly these files (re-runs the gate unless a passing verdict with an identical fingerprint exists). Requires a fresh full build. Writes gate.json. push=true also pushes.",
     "input_schema": S({"id": ID, "message": {"type": "string", "description": "what changed, e.g. 'ring-01: prong 1.0->1.1 mm'"},
                        "push": {"type": "boolean", "default": False},
                        "allow_stale_previews": {"type": "boolean", "default": False}}, ["id", "message"])},
    {"name": "tag_release", "fn": t_tag_release, "write": True,
     "description": "Tag <id>-v<n> on HEAD (or on `commit`, an ancestor of HEAD whose design, rules/ and jkit/ are identical to HEAD's, e.g. the design commit before docs commits) ONLY if the tree is clean and the gate passes on exactly the files at HEAD. Tags are what workshops receive; existing tags are never moved.",
     "input_schema": S({"id": ID, "version": {"type": "integer", "minimum": 1}, "message": {"type": "string"},
                        "commit": {"type": "string", "description": "commit to tag (default HEAD)"},
                        "push": {"type": "boolean", "default": False}}, ["id"])},
    {"name": "ring_size", "fn": t_ring_size, "write": False,
     "description": "Convert a ring size (hk|cn|us|uk|au|jp|eu|iso|circ|mm + value) to inner circumference/diameter mm and all equivalents. HK and mainland CN are different tables.",
     "input_schema": S({"system": {"enum": ["hk", "cn", "us", "uk", "au", "jp", "eu", "iso", "circ", "mm"]},
                        "value": {"type": ["number", "string"]}}, ["system", "value"])},
]
BY_NAME = {t["name"]: t for t in TOOLS}


def specs():
    """Public tool specs (no callables) - what every face advertises."""
    return [{"name": t["name"], "description": t["description"], "input_schema": t["input_schema"],
             "writes": t["write"]} for t in TOOLS]


def call(name, args=None, actor=None):
    """Validate, run, log. Always returns a dict with `ok`."""
    t0 = time.time()
    args = {} if args is None else args
    t = BY_NAME.get(name)
    if t is None:
        res = {"ok": False, "error": f"unknown tool {name!r}", "tools": sorted(BY_NAME)}
    else:
        errs = [f"{'.'.join(map(str, e.absolute_path)) or '(args)'}: {e.message}"
                for e in jsonschema.Draft202012Validator(t["input_schema"]).iter_errors(args)]
        if errs:
            res = {"ok": False, "error": "invalid arguments", "errors": errs, "input_schema": t["input_schema"]}
        else:
            try:
                res = t["fn"](args)
            except ToolError as e:
                res = e.payload
            except Exception as e:  # noqa
                res = {"ok": False, "error": repr(e), "trace": traceback.format_exc()[-1500:]}
    ms = int((time.time() - t0) * 1000)
    try:
        events.log(name, args, res, actor=actor, ms=ms)
    except OSError:
        pass
    return res
