"""CLI. Every command prints exactly one JSON object to stdout (machine-first). Exit 0 = ok, 1 = failed verdict,
2 = usage, 3 = exception (JSON carries the trace).

jkit build   <design.json> [--no-render] [--no-drawing]   # spec -> out/ files + report.json
jkit gate    <design.json> [--build]                      # deterministic manufacturing gate on the BUILT files
jkit resolve <design.json> <annotations.json>             # human notes -> parts, spec paths, geometry
jkit size    <system> <value> | jkit size circ <mm>       # ring size -> inner circumference (+ all systems)
jkit types                                                # registered design types
jkit data                                                 # reference tables with their sources
"""
import json, sys, traceback


def _out(obj, code):
    print(json.dumps(obj, ensure_ascii=False, default=str))
    return code


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        return _out({"ok": False, "error": "usage", "doc": __doc__}, 2)
    cmd = argv[0]
    try:
        if cmd == "build":
            from .build import build
            r = build(argv[1], renders="--no-render" not in argv, draw="--no-drawing" not in argv)
            return _out(r, 0 if r["ok"] else 1)
        if cmd == "gate":
            from .gate import run_gate
            r = run_gate(argv[1], build_first="--build" in argv)
            return _out(r, 0 if r["ok"] else 1)
        if cmd == "resolve":
            from .annotate import resolve
            return _out(resolve(argv[1], argv[2]), 0)
        if cmd == "size":
            from . import sizes
            system, value = argv[1], argv[2]
            c = sizes.to_circumference(system, value)
            return _out({"ok": True, "system": system, "value": value, "inner_circumference_mm": c,
                         "inner_diameter_mm": round(c / 3.141592653589793, 3), "step_mm": sizes.step_mm(system, value),
                         "source": sizes.source(system), "equivalents": sizes.nearest_all(c)}, 0)
        if cmd == "types":
            from .designs import BUILDERS
            return _out({"ok": True, "types": sorted(BUILDERS)}, 0)
        if cmd == "data":
            from . import data
            return _out({"ok": True, **data.dump()}, 0)
        return _out({"ok": False, "error": f"unknown command {cmd}", "doc": __doc__}, 2)
    except Exception as e:
        return _out({"ok": False, "error": repr(e), "trace": traceback.format_exc()[-2000:]}, 3)


if __name__ == "__main__":
    sys.exit(main())
