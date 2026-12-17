"""`jkit agent` - a thin tool-calling loop so ANY model (local or API) drives jkit exactly like Hark does.

Providers (stdlib HTTP only, no SDKs):
  openai    : any OpenAI-compatible /chat/completions endpoint (OpenAI, Ollama, LM Studio, vLLM, llama.cpp,
              DeepSeek, Qwen/DashScope, OpenRouter...). base_url e.g. http://localhost:11434/v1
  anthropic : Anthropic Messages API (/v1/messages)
Config: jkit.toml [agent] (provider, base_url, model, max_steps, temperature, api_key_env) overridden by CLI flags.
API keys come ONLY from env vars (api_key_env, else JKIT_API_KEY, OPENAI_API_KEY / ANTHROPIC_API_KEY); they are never
written to files, events or output. System prompt = AGENTS.md. Tool calls are logged with actor "agent:<model>".
The agent sees the same registry as every other face, so it cannot bypass the gate either.
"""
import json, os, time, urllib.parse, urllib.request, urllib.error
from . import tools, events

DEFAULTS = {"provider": "openai", "base_url": "https://api.openai.com/v1", "model": "gpt-4o-mini",
            "max_steps": 30, "temperature": 0.0, "api_key_env": None, "max_tool_chars": 20000, "timeout_s": 300}


def load_config(path=None, **overrides):
    cfg = dict(DEFAULTS)
    p = path or os.path.join(events.repo_root(), "jkit.toml")
    if os.path.isfile(p):
        import tomllib
        with open(p, "rb") as f:
            t = tomllib.load(f)
        a = t.get("agent", {})
        for bad in ("api_key", "key", "token"):
            if bad in a:
                raise ValueError(f"jkit.toml must not contain [agent].{bad}; put the key in an env var and name it in api_key_env")
        cfg.update(a)
    if cfg["provider"] == "anthropic" and cfg["base_url"] == DEFAULTS["base_url"]:
        cfg["base_url"] = "https://api.anthropic.com"
    cfg.update({k: v for k, v in overrides.items() if v is not None})
    return cfg


def api_key(cfg):
    names = [cfg.get("api_key_env"), "JKIT_API_KEY",
             "ANTHROPIC_API_KEY" if cfg["provider"] == "anthropic" else "OPENAI_API_KEY"]
    for n in names:
        if n and os.environ.get(n):
            return os.environ[n]
    return None  # local servers (Ollama etc.) need none


def system_prompt():
    p = os.path.join(events.repo_root(), "AGENTS.md")
    if not os.path.isfile(p):
        p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "AGENTS.md")
    return open(p, encoding="utf-8").read() if os.path.isfile(p) else "You operate jkit. Use the tools."


def _post(url, body, headers, timeout):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"content-type": "application/json", **headers})
    host = urllib.parse.urlparse(url).hostname or ""
    opener = (urllib.request.build_opener(urllib.request.ProxyHandler({}))  # local model servers: bypass proxies
              if host in ("localhost", "127.0.0.1", "::1") or host.endswith(".local") else urllib.request.build_opener())
    try:
        with opener.open(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"LLM HTTP {e.code}: {e.read().decode(errors='replace')[:500]}") from None


def _clip(obj, n):
    s = json.dumps(obj, ensure_ascii=False, default=str)
    return s if len(s) <= n else s[:n] + f'... [truncated {len(s) - n} chars; use read_report/full for details]'


class OpenAIChat:
    def __init__(self, cfg, key):
        self.cfg, self.key = cfg, key

    def tools(self):
        return [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                                  "parameters": t["input_schema"]}} for t in tools.specs()]

    def run(self, system, user, on_call):
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        h = {"authorization": f"Bearer {self.key}"} if self.key else {}
        url = self.cfg["base_url"].rstrip("/") + "/chat/completions"
        for step in range(int(self.cfg["max_steps"])):
            r = _post(url, {"model": self.cfg["model"], "messages": msgs, "tools": self.tools(),
                            "temperature": self.cfg["temperature"]}, h, self.cfg["timeout_s"])
            m = r["choices"][0]["message"]
            calls = m.get("tool_calls") or []
            msgs.append({"role": "assistant", "content": m.get("content"),
                         **({"tool_calls": calls} if calls else {})})
            if not calls:
                return m.get("content") or "", step + 1
            for c in calls:
                try:
                    args = json.loads(c["function"].get("arguments") or "{}")
                except ValueError as e:
                    args, res = None, {"ok": False, "error": f"arguments were not valid JSON: {e}"}
                if args is not None:
                    res = on_call(c["function"]["name"], args)
                msgs.append({"role": "tool", "tool_call_id": c["id"], "content": _clip(res, self.cfg["max_tool_chars"])})
        return "max_steps reached", int(self.cfg["max_steps"])


class AnthropicMessages:
    def __init__(self, cfg, key):
        self.cfg, self.key = cfg, key

    def run(self, system, user, on_call):
        msgs = [{"role": "user", "content": user}]
        h = {"anthropic-version": "2023-06-01", **({"x-api-key": self.key} if self.key else {})}
        url = self.cfg["base_url"].rstrip("/") + "/v1/messages"
        tl = [{"name": t["name"], "description": t["description"], "input_schema": t["input_schema"]}
              for t in tools.specs()]
        for step in range(int(self.cfg["max_steps"])):
            r = _post(url, {"model": self.cfg["model"], "system": system, "messages": msgs, "tools": tl,
                            "max_tokens": int(self.cfg.get("max_tokens", 4096)),
                            "temperature": self.cfg["temperature"]}, h, self.cfg["timeout_s"])
            blocks = r.get("content", [])
            msgs.append({"role": "assistant", "content": blocks})
            uses = [b for b in blocks if b.get("type") == "tool_use"]
            if not uses:
                return "".join(b.get("text", "") for b in blocks if b.get("type") == "text"), step + 1
            results = []
            for b in uses:
                res = on_call(b["name"], b.get("input") or {})
                results.append({"type": "tool_result", "tool_use_id": b["id"],
                                "content": _clip(res, self.cfg["max_tool_chars"]), "is_error": not res.get("ok", False)})
            msgs.append({"role": "user", "content": results})
        return "max_steps reached", int(self.cfg["max_steps"])


def annotations_instruction(ann_path):
    ann = json.load(open(ann_path, encoding="utf-8"))
    did = ann.get("design_id") or "?"
    return (f"A human left annotations on the 3D preview of design `{did}` (file {os.path.relpath(os.path.abspath(ann_path), events.repo_root())}).\n"
            f"Annotations JSON:\n```json\n{json.dumps(ann, ensure_ascii=False, indent=1)}\n```\n"
            "Follow AGENTS.md 'Handling annotations': resolve_annotations, decide the spec edits (respect limits and "
            "shared scope), patch_design, build (fast), gate, iterate until the gate passes, then summarise what you "
            "changed per annotation and the gate verdict. Do not commit unless the instruction says so.")


def run(instruction=None, annotations=None, config=None, **overrides):
    cfg = load_config(config, **overrides)
    if annotations:
        instruction = (instruction + "\n\n" if instruction else "") + annotations_instruction(annotations)
    if not instruction:
        return {"ok": False, "error": "no instruction", "hint": 'jkit agent "<instruction>" or --annotations file.json'}
    key = api_key(cfg)
    actor = f"agent:{cfg['model']}"
    trace = []

    def on_call(name, args):
        t = time.time()
        res = tools.call(name, args, actor=actor)
        trace.append({"tool": name, "args": events._summ(args), "ok": res.get("ok"),
                      "ms": int((time.time() - t) * 1000),
                      **({"failed": res.get("failed")} if name == "gate" else {})})
        return res

    prov = AnthropicMessages(cfg, key) if cfg["provider"] == "anthropic" else OpenAIChat(cfg, key)
    t0 = time.time()
    try:
        final, steps = prov.run(system_prompt(), instruction, on_call)
        ok = True
        err = None
    except Exception as e:  # noqa
        final, steps, ok, err = None, None, False, str(e)
    gates = [c for c in trace if c["tool"] == "gate"]
    out = {"ok": ok, "provider": cfg["provider"], "model": cfg["model"], "steps": steps, "final": final,
           "tool_calls": trace, "last_gate_ok": gates[-1]["ok"] if gates else None,
           "seconds": round(time.time() - t0, 1)}
    if err:
        out["error"] = err.replace(key, "***") if key else err
    events.log("agent", {"instruction": instruction[:200], "model": cfg["model"]}, out, actor=actor)
    return out
