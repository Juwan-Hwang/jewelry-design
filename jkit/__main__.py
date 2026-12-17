"""CLI. Every command prints exactly one JSON object to stdout (machine-first).

python -m jkit build  <design.json> [--no-render] [--no-drawing]
python -m jkit resolve <design.json> <annotations.json>   # human notes -> parts, spec paths, geometry
python -m jkit types                         # list registered design types
python -m jkit data                          # dump reference tables (metals, gem proportions)
"""
import json, sys, traceback


def main(argv):
    if not argv:
        print(json.dumps({"ok": False, "error": "usage", "doc": __doc__})); return 2
    cmd = argv[0]
    try:
        if cmd == "build":
            from .build import build
            r = build(argv[1], renders="--no-render" not in argv, draw="--no-drawing" not in argv)
            print(json.dumps(r, ensure_ascii=False)); return 0 if r["ok"] else 1
        if cmd == "resolve":
            from .annotate import resolve
            r = resolve(argv[1], argv[2])
            print(json.dumps(r, ensure_ascii=False)); return 0
        if cmd == "types":
            from .designs import BUILDERS
            print(json.dumps({"ok": True, "types": sorted(BUILDERS)})); return 0
        if cmd == "data":
            from . import data
            print(json.dumps({"ok": True, "metals": data.METALS, "round_brilliant": data.ROUND_BRILLIANT,
                              "round_carat_to_mm": data.ROUND_CARAT_TO_MM})); return 0
        print(json.dumps({"ok": False, "error": f"unknown command {cmd}"})); return 2
    except Exception as e:
        print(json.dumps({"ok": False, "error": repr(e), "trace": traceback.format_exc()[-2000:]})); return 3


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
