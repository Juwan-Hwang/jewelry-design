"""jkit CLI. Every command prints exactly one JSON object to stdout (machine-first).
Exit 0 = ok, 1 = failed verdict / tool returned ok=false, 2 = usage / invalid args, 3 = exception (JSON has trace).

Registry tools (same as MCP and `jkit agent`; see `jkit tools`):
  jkit <tool> --json '{"id": "ring-01-solitaire", ...}'      # args inline
  jkit <tool> --json @args.json                               # args from file ('-' = stdin)
  jkit tools                                                  # every tool: name, description, input_schema
Faces:
  jkit mcp                                                    # MCP server on stdio
  jkit agent "<instruction>" [--annotations f.json] [--provider openai|anthropic] [--base-url U] [--model M]
  jkit serve [--host 127.0.0.1] [--port 8765] [--allow-write] [--no-browser]   # local workbench
Legacy path-based commands (kept):
  jkit build   <design.json> [--no-render] [--no-drawing]
  jkit gate    <design.json> [--build]
  jkit resolve <design.json> <annotations.json>
  jkit size    <system> <value>
  jkit types | jkit data
CLI and MCP start `jkit serve` in the background if it is not running (disable: --no-serve or JKIT_NO_SERVE=1).
"""
import json, os, sys, time, traceback


def _out(obj, code):
    print(json.dumps(obj, ensure_ascii=False, default=str))
    return code


def _flag(argv, name):
    if name in argv:
        argv.remove(name)
        return True
    return False


def _opt(argv, name, default=None):
    if name in argv:
        i = argv.index(name)
        v = argv[i + 1] if i + 1 < len(argv) else None
        del argv[i:i + 2]
        return v
    return default


def _autoserve(no_serve):
    if no_serve or os.environ.get("JKIT_NO_SERVE"):
        return
    try:
        from .serve import ensure_running
        ensure_running()
    except Exception:  # noqa - the workbench is a convenience, never a blocker
        pass


def _legacy(cmd, argv):
    from . import events
    t0 = time.time()
    if cmd == "build":
        from .build import build
        r = build(argv[0], renders="--no-render" not in argv, draw="--no-drawing" not in argv)
        events.log("build", {"path": argv[0]}, {**r, "artifacts": r.get("files")}, ms=int((time.time() - t0) * 1000))
        return _out(r, 0 if r["ok"] else 1)
    if cmd == "gate":
        from .gate import run_gate
        r = run_gate(argv[0], build_first="--build" in argv)
        events.log("gate", {"path": argv[0]}, r, ms=int((time.time() - t0) * 1000))
        return _out(r, 0 if r["ok"] else 1)
    if cmd == "resolve":
        from .annotate import resolve
        r = resolve(argv[0], argv[1])
        events.log("resolve_annotations", {"path": argv[0], "annotations": argv[1]}, r)
        return _out(r, 0)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help", "help"):
        return _out({"ok": True, "doc": __doc__}, 0 if argv else 2)
    cmd = argv.pop(0)
    no_serve = _flag(argv, "--no-serve")
    try:
        from . import tools
        if cmd == "tools":
            return _out({"ok": True, "tools": tools.specs()}, 0)
        if cmd == "mcp":
            _autoserve(no_serve)
            from .mcp_server import main as mcp_main
            mcp_main()
            return 0
        if cmd == "serve":
            from .serve import main as serve_main
            return serve_main(argv)
        if cmd == "agent":
            from . import agent
            ann = _opt(argv, "--annotations")
            kw = {"provider": _opt(argv, "--provider"), "base_url": _opt(argv, "--base-url"),
                  "model": _opt(argv, "--model"), "config": _opt(argv, "--config")}
            ms = _opt(argv, "--max-steps")
            if ms:
                kw["max_steps"] = int(ms)
            _autoserve(no_serve)
            r = agent.run(" ".join(argv).strip() or None, annotations=ann, **kw)
            return _out(r, 0 if r["ok"] else 1)
        if "--json" in argv or (cmd in tools.BY_NAME and cmd not in ("build", "gate")):
            raw = _opt(argv, "--json", "{}")
            if raw.startswith("@"):
                raw = sys.stdin.read() if raw == "@-" else open(raw[1:], encoding="utf-8").read()
            try:
                args = json.loads(raw)
            except ValueError as e:
                return _out({"ok": False, "error": f"--json is not valid JSON: {e}"}, 2)
            if cmd not in tools.BY_NAME:
                return _out({"ok": False, "error": f"unknown tool {cmd}", "tools": sorted(tools.BY_NAME)}, 2)
            _autoserve(no_serve)
            r = tools.call(cmd, args)
            code = 0 if r.get("ok") else (2 if r.get("error") == "invalid arguments" else
                                          3 if r.get("trace") else 1)
            return _out(r, code)
        if cmd in ("build", "gate", "resolve"):
            if not argv:
                return _out({"ok": False, "error": "usage", "doc": __doc__}, 2)
            _autoserve(no_serve)
            return _legacy(cmd, argv)
        if cmd == "size":
            r = tools.t_ring_size({"system": argv[0], "value": argv[1]})
            return _out(r, 0)
        if cmd == "types":
            from .designs import BUILDERS
            return _out({"ok": True, "types": sorted(BUILDERS)}, 0)
        if cmd == "data":
            from . import data
            return _out({"ok": True, **data.dump()}, 0)
        return _out({"ok": False, "error": f"unknown command {cmd}", "doc": __doc__}, 2)
    except Exception as e:  # noqa
        return _out({"ok": False, "error": repr(e), "trace": traceback.format_exc()[-2000:]}, 3)


if __name__ == "__main__":
    sys.exit(main())
