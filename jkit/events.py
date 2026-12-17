"""Repo root discovery + append-only event log (.jkit/events.jsonl, gitignored).

Every tool call from any face (Hark, CLI, MCP, agent) appends one JSON line:
  {"ts", "actor", "tool", "args", "ok", "result", "gate", "artifacts", "ms"}
`actor`: hark | cli | mcp | agent:<model> | serve. Override with env JKIT_ACTOR (Hark sets JKIT_ACTOR=hark).
Secrets never reach this file: args are summarised and any key that looks like a credential is dropped.
"""
import datetime, json, os, re, threading, time

_LOCK = threading.Lock()
SECRET_KEY = re.compile(r"(api[_-]?key|token|secret|password|authorization)", re.I)


def repo_root(start=None):
    """JKIT_ROOT env, else nearest ancestor of `start`/cwd holding rules/gate.json, else the package's repo."""
    env = os.environ.get("JKIT_ROOT")
    if env:
        return os.path.abspath(env)
    d = os.path.abspath(start or os.getcwd())
    while True:
        if os.path.isfile(os.path.join(d, "rules", "gate.json")):
            return d
        nd = os.path.dirname(d)
        if nd == d:
            break
        d = nd
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def state_dir(root=None):
    p = os.path.join(root or repo_root(), ".jkit")
    os.makedirs(p, exist_ok=True)
    return p


def events_path(root=None):
    return os.path.join(state_dir(root), "events.jsonl")


def default_actor():
    return os.environ.get("JKIT_ACTOR", "cli")


def _summ(v, depth=0):
    """Compact, secret-free summary of a JSON value (strings cut, long lists counted)."""
    if isinstance(v, dict):
        if depth > 2:
            return f"{{{len(v)} keys}}"
        return {k: ("***" if SECRET_KEY.search(str(k)) else _summ(x, depth + 1)) for k, x in list(v.items())[:20]}
    if isinstance(v, list):
        if len(v) > 8 or depth > 2:
            return f"[{len(v)} items]"
        return [_summ(x, depth + 1) for x in v]
    if isinstance(v, str) and len(v) > 160:
        return v[:157] + "..."
    return v


def log(tool, args, result, actor=None, ms=None, root=None):
    r = result if isinstance(result, dict) else {}
    ev = {"ts": round(time.time(), 3), "iso": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
          "actor": actor or default_actor(), "tool": tool, "args": _summ(args or {}),
          "ok": r.get("ok"), "ms": ms}
    keep = {k: r[k] for k in ("error", "design", "id", "summary", "verdict", "failed", "commit", "tag", "seconds")
            if k in r}
    ev["result"] = _summ(keep)
    if "gate" in r or tool in ("gate", "commit_design", "tag_release"):
        g = r.get("gate") if isinstance(r.get("gate"), dict) else r
        ev["gate"] = {"ok": g.get("ok"), "failed": g.get("failed", [])[:20], "n_checks": g.get("n_checks")}
    arts = r.get("artifacts")
    if arts:
        ev["artifacts"] = arts
    line = json.dumps(ev, ensure_ascii=False, default=str)
    with _LOCK:
        with open(events_path(root), "a", encoding="utf-8") as f:
            f.write(line + "\n")
    return ev


def tail(n=200, root=None):
    p = events_path(root)
    if not os.path.isfile(p):
        return []
    with open(p, encoding="utf-8") as f:
        lines = f.readlines()[-n:]
    out = []
    for l in lines:
        try:
            out.append(json.loads(l))
        except ValueError:
            pass
    return out
