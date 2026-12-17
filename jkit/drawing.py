"""Workshop drawing: three orthographic views at one scale + dimensions + title block -> PDF/PNG."""
import datetime
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from . import render, data

VIEWS = {  # name: (view_dir, up, axis labels in world coords)
    "front": ((0, 1, 0), (0, 0, 1)),   # plane coords (x, z)
    "side": ((-1, 0, 0), (0, 0, 1)),   # plane coords (y, z)
    "top": ((0, 0, -1), (0, 1, 0)),    # plane coords (x, y)
}


def _view_img(objects, name, size, scale):
    vd, up = VIEWS[name]
    objs = [(m, "drawing") for m, _ in objects]
    buf = render.rasterize(objs, vd, up=up, size=size, scale=scale)
    img = render.shade(buf, objs, background=(1, 1, 1))
    e = render.edges(buf, depth_jump=0.35)
    img[e] = 0.1
    c, s = buf["center"], buf["scale"]
    ext = [c[0] - size / 2 / s, c[0] + size / 2 / s, c[1] - size / 2 / s, c[1] + size / 2 / s]
    return img, ext


def _dim(ax, p1, p2, text, off=(0, 0), color="#c0392b"):
    p1 = np.array(p1, float) + off; p2 = np.array(p2, float) + off
    ax.annotate("", xy=p1, xytext=p2, arrowprops=dict(arrowstyle="<->", color=color, lw=0.8, shrinkA=0, shrinkB=0))
    mid = (p1 + p2) / 2
    vertical = abs(p2[0] - p1[0]) < abs(p2[1] - p1[1])
    ax.text(mid[0] + (0.4 if vertical else 0), mid[1] + (0 if vertical else 0.35), text, color=color, fontsize=6.5,
            ha="left" if vertical else "center", va="center" if vertical else "bottom",
            bbox=dict(fc="white", ec="none", pad=0.4, alpha=0.85))


def make(objects, meta, check, spec, out_pdf, out_png=None, size=1400):
    metal = objects[0][0]
    allv = np.vstack([m.vertices for m, _ in objects])
    # one scale for all three views
    spans = []
    for vd, up in VIEWS.values():
        r, u, f = render._look(vd, up)
        P = np.stack([allv @ r, allv @ u], 1)
        spans.append((P.max(0) - P.min(0)).max())
    scale = 0.84 * size / max(spans)

    fig = plt.figure(figsize=(11.69, 8.27))  # A4 landscape
    fig.patch.set_facecolor("white")
    axes = {"front": fig.add_axes([0.03, 0.30, 0.32, 0.62]),
            "side": fig.add_axes([0.35, 0.30, 0.32, 0.62]),
            "top": fig.add_axes([0.67, 0.30, 0.32, 0.62])}
    for name, ax in axes.items():
        img, ext = _view_img(objects, name, size, scale)
        ax.imshow(img, extent=ext, origin="upper", interpolation="lanczos")
        ax.set_xlim(ext[0], ext[1]); ax.set_ylim(ext[2], ext[3])
        ax.set_aspect("equal"); ax.axis("off")
        ax.set_title({"front": "FRONT (along finger axis)", "side": "SIDE", "top": "TOP"}[name], fontsize=8)

    rin = meta["inner_diameter"] / 2
    bt, bw = meta["band_thickness"], meta["band_width"]
    D = meta["stone_diameter"]
    ztab = rin + meta["setting_height_above_finger"]
    a = axes["front"]
    _dim(a, (-rin, 0), (rin, 0), f"ID {meta['inner_diameter']:.2f}")
    _dim(a, (rin + bt + 1.2, -rin - bt), (rin + bt + 1.2, ztab), f"H {ztab + rin + bt:.2f}")
    _dim(a, (-rin - bt - 1.0, rin), (-rin - bt - 1.0, rin + bt), f"T {bt:.2f}")
    a = axes["side"]
    _dim(a, (-bw / 2, -rin - bt - 1.0), (bw / 2, -rin - bt - 1.0), f"W {bw:.2f}")
    _dim(a, (-D / 2, ztab + 0.9), (D / 2, ztab + 0.9), f"stone {D:.2f}")
    _dim(a, (D / 2 + 1.5, rin), (D / 2 + 1.5, ztab), f"{meta['setting_height_above_finger']:.2f} above finger")
    a = axes["top"]
    _dim(a, (-D / 2, -D / 2 - 1.2), (D / 2, -D / 2 - 1.2), f"Ø {D:.2f}")

    m = data.METALS[meta["metal"]]
    _d = spec["size"].get("declared") or spec["size"]
    size_txt = f"{str(_d.get('system', 'circ')).upper()} {_d.get('value', '')}"
    rows = [
        ("Design", spec["id"]), ("Type", spec["type"]), ("Metal", m["name"]),
        ("Ring size", f"{size_txt}  (ID {meta['inner_diameter']:.2f} / circ {meta['inner_circumference']:.1f})"),
        ("Main stone", f"Round brilliant Ø{D:.2f}" + (f" (~{meta['stone_carat']} ct)" if meta.get("stone_carat") else "")),
        ("Setting", f"{meta['prongs']} prongs Ø{meta['prong_d']:.2f}, seat {meta['seat_overlap']:.2f}"),
        ("Metal volume / est. weight", f"{check['volume_mm3']:.1f} mm³ / {check['weight_g_est']:.2f} g (before finishing)"),
        ("Checks", ("mesh PASS" if check["ok"] else "mesh FAIL") + "; manufacturing: see `jkit gate` (gate.json)"),
        ("Units / date", f"mm, all views same scale / {datetime.date.today().isoformat()}"),
    ]
    tax = fig.add_axes([0.05, 0.03, 0.9, 0.24]); tax.axis("off")
    tbl = tax.table(cellText=[[k, v] for k, v in rows], colWidths=[0.22, 0.78], loc="center", cellLoc="left")
    tbl.auto_set_font_size(False); tbl.set_fontsize(7.5); tbl.scale(1, 1.25)
    fig.savefig(out_pdf)
    if out_png:
        fig.savefig(out_png, dpi=130)
    plt.close(fig)
