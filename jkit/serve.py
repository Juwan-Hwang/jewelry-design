"""`jkit serve` - local-first workbench (stdlib http.server only; PSF license, no extra dependencies).

  jkit serve [--host 127.0.0.1] [--port 8765] [--allow-write] [--no-browser]

Serves: 3D viewer of preview.glb (three.js vendored in jkit/static/vendor/three, MIT, works offline), annotation tool
(点选 / 圈选 + notes -> docs/annotations.md JSON), live activity feed (SSE tail of .jkit/events.jsonl), auto-reload on new
builds, before/after toggle of the last two build snapshots, gate report panel. UI in Chinese.
Writes (annotation submit, write tools) are allowed from loopback clients; remote clients are read-only unless
--allow-write. CLI and MCP call ensure_running() to start it in the background (JKIT_NO_SERVE=1 / --no-serve disables).

HTTP API (JSON unless noted):
  GET  /api/health                       {ok, app, root, pid, allow_write}
  GET  /api/tools                        tool specs (same registry as CLI/MCP/agent)
  POST /api/tool/<name>                  body = args -> tool result (actor "serve"; write tools need write permission)
  GET  /api/designs | /api/designs/<id>  list_designs / read_design
  GET  /api/designs/<id>/builds          build snapshots [{name, ts, spec_sha1, gate_ok}]
  GET  /api/designs/<id>/glb[?snap=N]    model/gltf-binary (current out/preview.glb or snapshot N)
  GET  /api/designs/<id>/gate            last gate result (full) or committed gate.json
  POST /api/designs/<id>/annotations     body = annotations JSON -> saved to designs/<id>/annotations/<ts>.json;
                                         runs `jkit agent --annotations` in the background if an agent is configured
  GET  /api/events?n=50                  text/event-stream: last n events, then live
  GET  /api/events/recent?n=200          last n events as JSON
"""
import ipaddress, json, os, subprocess, sys, threading, time, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from . import events, tools

STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
DEFAULT_PORT = 8765
MIME = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css",
        ".json": "application/json", ".glb": "model/gltf-binary", ".png": "image/png", ".svg": "image/svg+xml",
        ".pdf": "application/pdf"}


def serve_config():
    cfg = {"host": "127.0.0.1", "port": DEFAULT_PORT, "auto_start": True, "open_browser": True,
           "run_agent_on_annotations": True}
    p = os.path.join(events.repo_root(), "jkit.toml")
    agent_cfg = False
    if os.path.isfile(p):
        import tomllib
        with open(p, "rb") as f:
            t = tomllib.load(f)
        cfg.update(t.get("serve", {}))
        agent_cfg = "agent" in t
    cfg["agent_configured"] = agent_cfg or bool(os.environ.get("JKIT_SERVE_AGENT"))
    if os.environ.get("JKIT_SERVE_PORT"):
        cfg["port"] = int(os.environ["JKIT_SERVE_PORT"])
    return cfg


def _health(port, timeout=0.4):
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # loopback: never via a proxy
        with opener.open(f"http://127.0.0.1:{port}/api/health", timeout=timeout) as r:
            return json.loads(r.read().decode())
    except Exception:  # noqa
        return None


def ensure_running():
    """Start the workbench in the background if nothing answers on the configured port. Never raises, never blocks long."""
    cfg = serve_config()
    if not cfg.get("auto_start", True) or os.environ.get("JKIT_NO_SERVE"):
        return {"started": False, "reason": "disabled"}
    port = int(cfg["port"])
    h = _health(port)
    if h:
        return {"started": False, "running": True, "url": f"http://127.0.0.1:{port}/", "root": h.get("root")}
    lock = os.path.join(events.state_dir(), "serve.spawn")
    if os.path.isfile(lock) and time.time() - os.path.getmtime(lock) < 15:
        return {"started": False, "reason": "spawn in progress"}
    open(lock, "w").write(str(os.getpid()))
    log = open(os.path.join(events.state_dir(), "serve.log"), "ab")
    args = [sys.executable, "-m", "jkit", "serve", "--port", str(port)]
    if not cfg.get("open_browser", True):
        args.append("--no-browser")
    env = dict(os.environ, JKIT_ROOT=events.repo_root(), JKIT_NO_SERVE="1")
    subprocess.Popen(args, stdout=log, stderr=log, stdin=subprocess.DEVNULL, env=env, start_new_session=True,
                     cwd=events.repo_root())
    return {"started": True, "url": f"http://127.0.0.1:{port}/"}


class Handler(BaseHTTPRequestHandler):
    server_version = "jkit-serve"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *a):  # quiet; activity lives in events.jsonl
        if os.environ.get("JKIT_DEBUG"):
            sys.stderr.write("[serve] " + fmt % a + "\n")

    # ---------------------------------------------------------- helpers
    def _local(self):
        try:
            return ipaddress.ip_address(self.client_address[0].split("%")[0]).is_loopback
        except ValueError:
            return False

    def can_write(self):
        return self._local() or self.server.allow_write

    def _send(self, code, body, ctype="application/json", extra=None):
        if not isinstance(body, (bytes, bytearray)):
            body = json.dumps(body, ensure_ascii=False, default=str).encode()
        self.send_response(code)
        self.send_header("content-type", ctype)
        self.send_header("content-length", str(len(body)))
        self.send_header("cache-control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _file(self, path):
        if not os.path.isfile(path):
            return self._send(404, {"ok": False, "error": "not found"})
        with open(path, "rb") as f:
            self._send(200, f.read(), MIME.get(os.path.splitext(path)[1], "application/octet-stream"))

    def _body(self):
        n = int(self.headers.get("content-length") or 0)
        if n > 5_000_000:
            raise ValueError("body too large")
        raw = self.rfile.read(n) if n else b"{}"
        return json.loads(raw.decode() or "{}")

    # ---------------------------------------------------------- routes
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = dict(urllib.parse.parse_qsl(u.query))
        parts = [p for p in u.path.split("/") if p]
        try:
            if not parts:
                return self._file(os.path.join(STATIC, "index.html"))
            if parts[0] in ("static", "vendor"):
                sub = parts[1:] if parts[0] == "static" else ["vendor"] + parts[1:]
                p = os.path.realpath(os.path.join(STATIC, *sub))
                if not p.startswith(os.path.realpath(STATIC) + os.sep):
                    return self._send(403, {"ok": False, "error": "forbidden"})
                return self._file(p)
            if parts[0] != "api":
                return self._send(404, {"ok": False, "error": "not found"})
            r = parts[1:]
            if r == ["health"]:
                return self._send(200, {"ok": True, "app": "jkit-serve", "root": events.repo_root(),
                                        "pid": os.getpid(), "allow_write": self.server.allow_write,
                                        "client_can_write": self.can_write(),
                                        "agent_configured": serve_config()["agent_configured"]})
            if r == ["tools"]:
                return self._send(200, {"ok": True, "tools": tools.specs()})
            if r == ["designs"]:
                return self._send(200, tools.t_list_designs({}))
            if r[:1] == ["events"]:
                if r[1:] == ["recent"]:
                    return self._send(200, {"ok": True, "events": events.tail(int(q.get("n", 200)))})
                if len(r) == 1:
                    return self._sse(int(q.get("n", 50)))
            if len(r) >= 2 and r[0] == "designs":
                did = r[1]
                tools.design_dir(did)
                if len(r) == 2:
                    return self._send(200, tools.t_read_design({"id": did}))
                if r[2] == "builds":
                    return self._send(200, {"ok": True, "builds": self._builds(did)})
                if r[2] == "glb":
                    snap = q.get("snap")
                    if snap:
                        if snap not in tools.list_snapshots(did):
                            return self._send(404, {"ok": False, "error": "no such snapshot"})
                        return self._file(os.path.join(tools.snapshots_dir(did), snap, "preview.glb"))
                    return self._file(os.path.join(tools.design_dir(did), "out", "preview.glb"))
                if r[2] == "gate":
                    g = tools._gate_last(did)
                    src = "last"
                    if g is None:
                        g, src = tools._load(os.path.join(tools.design_dir(did), "gate.json")), "committed"
                    if g is None:
                        return self._send(404, {"ok": False, "error": "never gated"})
                    g = dict(g)
                    g["_source"] = src
                    g["_fresh"] = g.get("spec_sha1", None) in (None, tools._sha1(tools.spec_path(did)))
                    return self._send(200, g)
            return self._send(404, {"ok": False, "error": "not found"})
        except tools.ToolError as e:
            return self._send(404, e.payload)
        except (BrokenPipeError, ConnectionResetError):
            return None
        except Exception as e:  # noqa
            return self._send(500, {"ok": False, "error": repr(e)})

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        parts = [p for p in u.path.split("/") if p]
        try:
            body = self._body()
        except ValueError as e:
            return self._send(400, {"ok": False, "error": f"bad JSON body: {e}"})
        try:
            if parts[:2] == ["api", "tool"] and len(parts) == 3:
                t = tools.BY_NAME.get(parts[2])
                if t and t["write"] and not self.can_write():
                    return self._send(403, {"ok": False, "error": "read-only for remote clients (start with --allow-write)"})
                return self._send(200, tools.call(parts[2], body, actor="serve"))
            if parts[:2] == ["api", "designs"] and len(parts) == 4 and parts[3] == "annotations":
                if not self.can_write():
                    return self._send(403, {"ok": False, "error": "read-only for remote clients (start with --allow-write)"})
                return self._send(200, self._annotations(parts[2], body))
            return self._send(404, {"ok": False, "error": "not found"})
        except tools.ToolError as e:
            return self._send(400, e.payload)
        except Exception as e:  # noqa
            return self._send(500, {"ok": False, "error": repr(e)})

    # ---------------------------------------------------------- features
    def _builds(self, did):
        out = []
        for name in tools.list_snapshots(did):
            d = os.path.join(tools.snapshots_dir(did), name)
            g = tools._load(os.path.join(d, "gate.json"))
            out.append({"name": name, "ts": int(name) / 1000 if name.isdigit() else None,
                        "spec_sha1": tools._sha1(os.path.join(d, "design.json")),
                        "gate_ok": None if g is None else g.get("ok"),
                        "has_glb": os.path.isfile(os.path.join(d, "preview.glb"))})
        return out

    def _annotations(self, did, ann):
        d = tools.design_dir(did)
        items = ann.get("items")
        if not isinstance(items, list) or not items:
            raise tools.ToolError("annotations need a non-empty items[]", "see docs/annotations.md")
        for i, it in enumerate(items):
            p = it.get("point_xyz")
            if not (isinstance(p, list) and len(p) == 3 and all(isinstance(x, (int, float)) for x in p)):
                raise tools.ToolError(f"items[{i}].point_xyz must be [x, y, z] (mm)")
        ann = {"design_id": did, "frame": ann.get("frame", "gltf"), **ann, "submitted_via": "jkit serve",
               "submitted_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
        ad = os.path.join(d, "annotations")
        os.makedirs(ad, exist_ok=True)
        path = os.path.join(ad, time.strftime("%Y%m%d-%H%M%S") + ".json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(ann, f, indent=2, ensure_ascii=False)
        res = {"ok": True, "id": did, "saved": tools.rel(path), "items": len(items), "agent_started": False}
        cfg = serve_config()
        if cfg["agent_configured"] and cfg.get("run_agent_on_annotations", True):
            log = open(os.path.join(events.state_dir(), "agent.log"), "ab")
            subprocess.Popen([sys.executable, "-m", "jkit", "agent", "--no-serve", "--annotations", path],
                             stdout=log, stderr=log, stdin=subprocess.DEVNULL, cwd=events.repo_root(),
                             env=dict(os.environ, JKIT_ROOT=events.repo_root()), start_new_session=True)
            res["agent_started"] = True
        else:
            res["hint"] = ("no agent configured (jkit.toml [agent]); the file is waiting for any agent: "
                           f"jkit agent --annotations {tools.rel(path)}  or tool resolve_annotations")
        events.log("annotations_submitted", {"id": did, "items": len(items)},
                   {**res, "artifacts": {"annotations": res["saved"]}}, actor="serve")
        return res

    def _sse(self, n):
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.send_header("cache-control", "no-store")
        self.send_header("connection", "keep-alive")
        self.end_headers()
        path = events.events_path()
        try:
            for ev in events.tail(n):
                self.wfile.write(b"event: jkit\ndata: " + json.dumps(ev, ensure_ascii=False).encode() + b"\n\n")
            self.wfile.flush()
            pos = os.path.getsize(path) if os.path.isfile(path) else 0
            last_beat = time.time()
            buf = b""
            while not self.server.stopping:
                size = os.path.getsize(path) if os.path.isfile(path) else 0
                if size < pos:
                    pos = 0
                if size > pos:
                    with open(path, "rb") as f:
                        f.seek(pos)
                        buf += f.read()
                        pos = f.tell()
                    *lines, buf = buf.split(b"\n")
                    for l in lines:
                        if l.strip():
                            self.wfile.write(b"event: jkit\ndata: " + l + b"\n\n")
                    self.wfile.flush()
                elif time.time() - last_beat > 15:
                    self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()
                    last_beat = time.time()
                time.sleep(0.3)
        except (BrokenPipeError, ConnectionResetError, OSError):
            return


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, addr, allow_write=False):
        super().__init__(addr, Handler)
        self.allow_write = allow_write
        self.stopping = False


def make_server(host="127.0.0.1", port=DEFAULT_PORT, allow_write=False):
    return Server((host, port), allow_write=allow_write)


def main(argv):
    """Local-first workbench on http://HOST:PORT/ (loopback can write; remote clients are read-only unless
    --allow-write). API: GET /api/health, /api/tools, /api/designs, /api/designs/<id>[/gate|/glb|/builds],
    /api/events[/recent] (SSE); POST /api/tool/<tool> (JSON args), /api/designs/<id>/annotations."""
    argv = list(argv)
    cfg = serve_config()

    def opt(name, default):
        if name in argv:
            i = argv.index(name)
            v = argv[i + 1]
            del argv[i:i + 2]
            return v
        return default
    usage = "jkit serve [--host 127.0.0.1] [--port 8765] [--allow-write] [--no-browser]"
    if any(a in ("-h", "--help", "help") for a in argv):
        print(json.dumps({"ok": True, "usage": usage, "doc": (main.__doc__ or "").strip()}, ensure_ascii=False))
        return 0
    try:
        host = opt("--host", cfg["host"])
        port = int(opt("--port", cfg["port"]))
    except (IndexError, ValueError):
        print(json.dumps({"ok": False, "error": "bad --host/--port value", "usage": usage}, ensure_ascii=False))
        return 2
    allow_write = "--allow-write" in argv
    browser = "--no-browser" not in argv and cfg.get("open_browser", True)
    unknown = [a for a in argv if a not in ("--allow-write", "--no-browser")]
    if unknown:  # used to be ignored silently: `jkit serve --help` started a foreground server that never returned
        print(json.dumps({"ok": False, "error": f"unknown arguments {unknown}", "usage": usage}, ensure_ascii=False))
        return 2
    try:
        srv = make_server(host, port, allow_write)
    except OSError as e:
        h = _health(port)
        print(json.dumps({"ok": bool(h), "error": f"cannot bind {host}:{port}: {e}",
                          "already_running": h}, ensure_ascii=False))
        return 0 if h else 1
    url = f"http://{'127.0.0.1' if host in ('0.0.0.0', '::') else host}:{port}/"
    print(json.dumps({"ok": True, "url": url, "host": host, "port": port, "root": events.repo_root(),
                      "allow_write_remote": allow_write, "pid": os.getpid()}, ensure_ascii=False), flush=True)
    events.log("serve_started", {"host": host, "port": port}, {"ok": True}, actor="serve")
    if browser:
        threading.Timer(0.6, lambda: __import__("webbrowser").open(url)).start()
    try:
        srv.serve_forever(poll_interval=0.3)
    except KeyboardInterrupt:
        pass
    finally:
        srv.stopping = True
        srv.server_close()
    return 0
