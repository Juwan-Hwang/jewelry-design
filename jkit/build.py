"""spec JSON -> out/ {metal.step, assembly.step, <id>.stl, stone_<i>.stl, preview.glb, parts.json,
                     renders/*.png, drawing.pdf, report.json}"""
import glob, json, os, time, hashlib
import numpy as np
import cadquery as cq
import trimesh
import trimesh.repair
from . import designs, check, render, drawing, web

METAL_MATERIAL = {"au750_white": "white_gold", "au750_yellow": "yellow_gold", "au750_rose": "rose_gold",
                  "pt950": "platinum", "ag925": "silver"}


def _mesh(shape, path, tol=0.01, ang=0.1):
    cq.exporters.export(shape, path, exportType="STL", tolerance=tol, angularTolerance=ang)
    m = trimesh.load(path, force="mesh", process=False)
    # weld + drop slivers so the delivered STL is watertight, then overwrite it
    m.merge_vertices(digits_vertex=5)
    m.update_faces(m.nondegenerate_faces(height=1e-7))
    m.update_faces(m.unique_faces())
    m.remove_unreferenced_vertices()
    trimesh.repair.fill_holes(m)
    trimesh.repair.fix_normals(m)
    # a lofted claw point (an apex, prongs.profile) tessellates into a fan of sliver triangles that survive as separate
    # zero-area components: drop components under 1e-4 mm2 (none exist for the legacy shapes, which stay unchanged)
    comps = m.split(only_watertight=False)
    if len(comps) > 1 and any(c.area < 1e-4 for c in comps):
        m = trimesh.util.concatenate([c for c in comps if c.area >= 1e-4])
        m.merge_vertices(digits_vertex=5)
        trimesh.repair.fill_holes(m)
        trimesh.repair.fix_normals(m)
    m.export(path)
    return m


def _normalize_step(path, name):
    """Make STEP output byte-deterministic: OCCT writes the wall-clock time and a generic name into the
    FILE_NAME header, so identical geometry produced different files (noisy git diffs, gate fingerprints that
    never match across builds). Timestamp = SOURCE_DATE_EPOCH (reproducible-builds.org convention) or 2000-01-01."""
    import re, datetime
    epoch = int(os.environ.get("SOURCE_DATE_EPOCH", "946684800"))
    ts = datetime.datetime.fromtimestamp(epoch, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    raw = open(path, encoding="latin-1").read()
    head, sep, body = raw.partition("ENDSEC;")
    head = re.sub(r"FILE_NAME\('[^']*','[^']*'", f"FILE_NAME('{name}','{ts}'", head, count=1)
    body = _canonical_styles(body)
    with open(path, "w", encoding="latin-1", newline="") as f:
        f.write(head + sep + body)


_STYLE_TYPES = {"MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION", "STYLED_ITEM", "PRESENTATION_STYLE_ASSIGNMENT",
                "SURFACE_STYLE_USAGE", "SURFACE_SIDE_STYLE", "SURFACE_STYLE_FILL_AREA", "FILL_AREA_STYLE",
                "FILL_AREA_STYLE_COLOUR", "COLOUR_RGB"}


def _canonical_styles(body):
    """OCCT writes the colour (style) block of an assembly in hash-map order (TShape addresses), so two builds of the
    same assembly permuted which shape each MECHANICAL_DESIGN_..._REPRESENTATION/STYLED_ITEM pair pointed at. Rewrite
    that trailing block in a canonical order (sorted by styled shape id, colours numbered by first use). Anything
    unexpected -> leave the file as OCCT wrote it."""
    import re
    m = re.search(r"^#(\d+) = MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION", body, re.M)
    end = body.rfind("ENDSEC;")
    if not m or end < m.start():
        return body
    first, sect = int(m.group(1)), body[m.start():end]
    ents = {}
    for e in re.finditer(r"#(\d+) = ([A-Z_0-9]+)\((.*?)\);\s*$", sect, re.S | re.M):
        ents[int(e.group(1))] = (e.group(2), re.sub(r"\s+", "", e.group(3)))
    if not ents or any(t not in _STYLE_TYPES for t, _ in ents.values()) or \
            len(re.findall(r"^#\d+ =", sect, re.M)) != len(ents):
        return body
    if any(int(r) >= first for r in re.findall(r"#(\d+)", body[:m.start()])):  # something outside points in
        return body
    ref = lambda a: [int(x) for x in re.findall(r"#(\d+)", a)]
    groups = []
    for i, (t, a) in ents.items():
        if t != "MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION":
            continue
        items, ctx = ref(a)[:-1], ref(a)[-1]
        if len(items) != 1 or ents.get(items[0], ("",))[0] != "STYLED_ITEM":
            return body
        sty = ents[items[0]][1]
        rs = ref(sty)
        chain, cur = [], rs[0]           # PRESENTATION_STYLE_ASSIGNMENT -> ... -> FILL_AREA_STYLE_COLOUR -> COLOUR_RGB
        while cur in ents and ents[cur][0] != "COLOUR_RGB":
            chain.append(ents[cur][0]); nxt = [r for r in ref(ents[cur][1]) if r in ents]
            if len(nxt) != 1:
                return body
            cur = nxt[0]
        if cur not in ents or chain != ["PRESENTATION_STYLE_ASSIGNMENT", "SURFACE_STYLE_USAGE", "SURFACE_SIDE_STYLE",
                                        "SURFACE_STYLE_FILL_AREA", "FILL_AREA_STYLE", "FILL_AREA_STYLE_COLOUR"]:
            return body
        groups.append((rs[-1], ctx, ents[cur][1]))
    if not groups:
        return body
    out, n, colour_id = [], first, {}
    for shape, ctx, rgb in sorted(groups):
        g = n
        out.append(f"#{g} = MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION('',(#{g + 1}),#{ctx});")
        out.append(f"#{g + 1} = STYLED_ITEM('color',(#{g + 2}),#{shape});")
        out.append(f"#{g + 2} = PRESENTATION_STYLE_ASSIGNMENT((#{g + 3}));")
        out.append(f"#{g + 3} = SURFACE_STYLE_USAGE(.BOTH.,#{g + 4});")
        out.append(f"#{g + 4} = SURFACE_SIDE_STYLE('',(#{g + 5}));")
        out.append(f"#{g + 5} = SURFACE_STYLE_FILL_AREA(#{g + 6});")
        out.append(f"#{g + 6} = FILL_AREA_STYLE('',(#{g + 7}));")
        n = g + 8
        if rgb not in colour_id:
            colour_id[rgb] = g + 8
            out.append(f"#{g + 7} = FILL_AREA_STYLE_COLOUR('',#{g + 8});")
            out.append(f"#{g + 8} = COLOUR_RGB({rgb});")
            n = g + 9
        else:
            out.append(f"#{g + 7} = FILL_AREA_STYLE_COLOUR('',#{colour_id[rgb]});")
    return body[:m.start()] + "\n".join(out) + "\n" + body[end:]


VIEWS = {"hero": (-0.4, 0.6, -0.7), "front": (0, 1, 0), "top": (0, 0, -1), "side": (-1, 0, -0.05),
         "head": (-0.55, 0.75, -0.35)}
VIEW_SIZE = {"hero": 1200, "front": 900, "top": 900, "side": 900, "head": 1000}
# diagnostic zebra views (render.render_zebra: metal only, reflection of horizontal stripes): never part of a build;
# render_views writes them to the scratch dir .jkit/renders/<id>/zebra/
ZEBRA_VIEWS = {"zebra": ("head", 14), "zebra_side": ("side", 22), "zebra_hero": ("hero", 18), "zebra_front": ("front", 18)}
HEAD_FRAME_MM = 11.0  # head close-up: this many mm across, centred 1.6 mm under the centre stone's girdle centre


FINE_ANG = 0.03  # rad: render tessellation of the large B-spline faces of designs built with fair surfaces


def render_fine(spec):
    """Designs that ask for G2 surfaces (shank.surface or prongs.profile.surface "fair") are rendered with their large
    B-spline faces tessellated at FINE_ANG, so the renders show the surface and not the tessellation. Every other
    design keeps the original tessellation (its renders stay byte-identical)."""
    spec = spec or {}
    return ((spec.get("shank") or {}).get("surface") == "fair"
            or (((spec.get("prongs") or {}).get("profile") or {}).get("surface") == "fair"))


def render_metal_mesh(metal_step, fine=False):
    """The metal as the renderer sees it: the written metal.step (exact B-rep) tessellated finely with exact surface
    normals (render.brep_mesh). Reading the file, not the in-memory shape, keeps build and render_views identical."""
    import cadquery as cq
    return render.brep_mesh(cq.importers.importStep(metal_step), fine_ang=FINE_ANG if fine else None)


def render_set(metal_mesh, metal_material, frames, out_dir, files=None, views=None, size=None, stone_meshes=None):
    """Presentation renders: platinum/gold metal + FACETED brilliants placed at each stone's frame
    (render-only meshes; the gate measures the smooth stones in assembly.step). Builds made before stone frames
    were recorded (no `stone_frames` in report.json) pass their smooth stone meshes as `stone_meshes` instead."""
    os.makedirs(out_dir, exist_ok=True)
    objs, axes = [(metal_mesh, metal_material)], [None]
    for fr in frames:
        objs.append((render.brilliant_mesh(fr["d"], fr["center"], fr["axis"]), "diamond"))
        axes.append(fr["axis"])
    if not frames:
        for sm in stone_meshes or []:
            objs.append((sm, "diamond"))
            axes.append(None)
    files = {} if files is None else files
    for k in (views or VIEWS):
        p = os.path.join(out_dir, f"{k}.png")
        frame = None
        if k == "head":
            if not frames:
                continue
            c0 = np.asarray(frames[0]["center"], float)
            frame = (c0 - np.array([0, 0, 1.6]), HEAD_FRAME_MM)
        render.render_hero(objs, VIEWS[k], p, size=size or VIEW_SIZE[k], up=(0, 1, 0) if k == "top" else (0, 0, 1),
                           axes=axes, ss=2, shadow=k in ("hero", "side", "front"), frame=frame)
        files[f"render_{k}"] = p
    return files


def render_zebra_set(metal_mesh, frames, out_dir, views, size=900):
    os.makedirs(out_dir, exist_ok=True)
    files = {}
    for k in views:
        base, freq = ZEBRA_VIEWS[k]
        frame = None
        if base in ("head", "side") and frames:
            c0 = np.asarray(frames[0]["center"], float)
            frame = (c0 - np.array([0, 0, 1.6]), HEAD_FRAME_MM)
        p = os.path.join(out_dir, f"{k}.png")
        render.render_zebra(metal_mesh, VIEWS[base], p, size=size, frame=frame, freq=freq)
        files[f"render_{k}"] = p
    return files


def production_report(spec, mm, meta, out, files):
    """Casting / finishing facts for the bench (docs/production-standard.md): the shrinkage in force and, when the
    spec asks, the shrinkage-scaled casting STL; the polish allowance; where a main sprue goes and how far metal must
    flow from it to the farthest thin feature (claw tips). Informational: the gate measures the nominal model."""
    from .gate import production_intent
    pr = production_intent(spec)
    s = float(pr["shrinkage_pct"] or 0.0)
    k = 1.0 / (1.0 - s / 100.0)
    cast = os.path.join(out, f"{spec['id']}.cast.stl")
    if os.path.exists(cast):
        os.remove(cast)
    if pr["cast_scaled_stl"] and s > 0:
        mc = mm.copy()
        mc.apply_scale(k)  # about the ring centre (the jkit origin): bore and seats grow by the same factor
        mc.export(cast)
        files["cast_stl"] = cast
    V = mm.vertices
    r_in = float(meta.get("inner_diameter", 0.0)) / 2 or float(np.min(np.hypot(V[:, 0], V[:, 2])))
    rr = np.hypot(V[:, 0], V[:, 2])
    th = np.degrees(np.arctan2(V[:, 0], -V[:, 2]))  # 0 deg = bottom of the ring (finger axis +Y)
    bottom = np.abs(th) < 5
    t_bot = float(rr[bottom].max() - r_in) if bottom.any() else None
    r_mid = r_in + (t_bot or 1.5) / 2
    # flow path ~ along the band from the sprue at the bottom, then out to the feature (upper bound on the real path)
    path = np.radians(np.abs(th)) * r_mid + np.clip(rr - (r_in + (t_bot or 1.5)), 0, None)
    j = int(np.argmax(path))
    rep = {"shrinkage_pct": s, "shrinkage_source": pr["shrinkage_source"], "cast_scale": round(k, 5),
           "cast_stl": os.path.basename(cast) if files.get("cast_stl") else None,
           "polish_allowance_mm": pr["polish_allowance_mm"],
           "sprue": {"main": "bottom of the shank (0 deg, finger axis down): the thickest, plainest section, hidden "
                             "after clean-up" + (f" (band {t_bot:.2f} mm thick there)" if t_bot else ""),
                     "longest_flow_path_mm": round(float(path[j]), 1),
                     "farthest_point": [round(float(c), 2) for c in V[j]],
                     "notes": ["platinum freezes fast: keep sprues short and thick (Rio Grande, How to Cast Platinum)",
                               "claw heads far from the main sprue: add a feeder or a supporting sprue >= 0.8 mm to "
                               "the gallery (Morris & Watson CAD guidelines)"]}}
    return rep


def build(spec_path, out_dir=None, renders=True, draw=True):
    t0 = time.time()
    T = {}
    def lap(k, _t=[t0]):
        now = time.time(); T[k] = round(now - _t[0], 2); _t[0] = now
    spec = json.load(open(spec_path))
    sha1 = hashlib.sha1(open(spec_path, "rb").read()).hexdigest()
    base = os.path.dirname(os.path.abspath(spec_path))
    out = out_dir or os.path.join(base, "out")
    os.makedirs(os.path.join(out, "renders"), exist_ok=True)
    res = designs.BUILDERS[spec["type"]](spec)
    metal, stones, meta = res["metal"], res["stones"], res["meta"]
    lap("model")

    files = {}
    p = os.path.join(out, "metal.step"); cq.exporters.export(metal, p); _normalize_step(p, f"{spec['id']} metal")
    files["metal_step"] = p
    asm = cq.Assembly(name=spec["id"])
    asm.add(metal, name="metal", color=cq.Color(0.85, 0.85, 0.85))
    for i, s in enumerate(stones):
        asm.add(s, name=f"stone_{i}", color=cq.Color(0.8, 0.9, 1.0))
    p = os.path.join(out, "assembly.step"); (asm.export(p) if hasattr(asm, "export") else asm.save(p)); _normalize_step(p, f"{spec['id']} assembly")
    files["assembly_step"] = p
    p = os.path.join(out, f"{spec['id']}.stl"); mm = _mesh(metal, p); files["metal_stl"] = p
    stone_meshes = []
    # coarse angular tolerance -> visible facets for rendering; not production files.
    # stone_0.stl = centre stone; melee.stl = every other stone in one mesh (keeps out/ small for pavé work)
    for old in glob.glob(os.path.join(out, "stone_*.stl")) + glob.glob(os.path.join(out, "melee.stl")):
        os.remove(old)
    if stones:
        p = os.path.join(out, "stone_0.stl")
        stone_meshes.append(_mesh(stones[0], p, tol=0.05, ang=0.4)); files["stone_0_stl"] = p
    if len(stones) > 1:
        p = os.path.join(out, "melee.stl")
        stone_meshes.append(_mesh(cq.Compound.makeCompound(stones[1:]), p, tol=0.02, ang=0.4)); files["melee_stl"] = p

    prod = production_report(spec, mm, meta, out, files)
    lap("step_stl")
    files_web = {}
    if res.get("parts"):
        w = web.export(res["parts"], spec["metal"], out, sha1, spec["id"])
        files["preview_glb"], files["parts_json"] = w["glb"], w["parts_json"]
        files_web = {"glb_bytes": w["glb_bytes"], "tessellation_tol": w["tessellation_tol"],
                     "part_ids": [p["id"] for p in res["parts"]]}
    lap("glb")
    rep = check.run(mm, meta, spec["metal"])
    lap("check")
    objs = [(mm, METAL_MATERIAL[spec["metal"]])] + [(sm, "diamond") for sm in stone_meshes]
    # the frames as recorded in report.json and the metal as written to the STL: render_views re-renders from exactly
    # these, so its deliverable renders are byte-identical to the build's (no spurious diffs in a delivered design)
    frames = [{"d": round(f["d"], 4), "center": [round(c, 5) for c in f["center"]],
               "axis": [round(c, 6) for c in f["axis"]]} for f in (res.get("stone_frames") or [])]
    if renders:
        render_set(render_metal_mesh(files["metal_step"], render_fine(spec)), METAL_MATERIAL[spec["metal"]], frames,
                   os.path.join(out, "renders"), files)
        lap("render")
    if draw:
        p = os.path.join(out, "drawing.pdf"); pp = os.path.join(out, "renders", "drawing.png")
        drawing.make(objs, meta, rep, spec, p, pp); files["drawing_pdf"] = p; files["drawing_png"] = pp
        lap("drawing")

    report = {
        "id": spec["id"], "type": spec["type"],
        "spec_sha1": sha1,
        "ok": rep["ok"], "check": rep,
        "meta": {k: (round(v, 3) if isinstance(v, float) else v) for k, v in meta.items() if k != "params_checked"},
        "files": {k: os.path.relpath(v, base) for k, v in files.items()},
        "web": files_web,
        "skipped": [k for k, on in (("render", renders), ("drawing", draw)) if not on],  # old files there are stale
        "stone_frames": frames,
        "production": prod,
        "seconds": round(time.time() - t0, 1), "timings_s": T,
    }
    json.dump(report, open(os.path.join(out, "report.json"), "w"), indent=2, ensure_ascii=False)
    return report
