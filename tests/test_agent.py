"""`jkit agent` with a mocked LLM (local HTTP server speaking the OpenAI / Anthropic wire format). No real API calls."""
import json, subprocess, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import pytest
from jkit import agent, events, tools

SECRET = "sk-test-NEVER-LOG-ME"


def mock_llm(script, fmt):
    """script: list of tool calls per turn ([] = final answer). Records requests."""
    seen = []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["content-length"])))
            seen.append({"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}, "body": body})
            turn = script[min(len(seen) - 1, len(script) - 1)]
            if fmt == "openai":
                msg = {"role": "assistant", "content": None if turn else "done: gate passed"}
                if turn:
                    msg["tool_calls"] = [{"id": f"c{len(seen)}_{i}", "type": "function",
                                          "function": {"name": n, "arguments": json.dumps(a)}} for i, (n, a) in enumerate(turn)]
                out = {"choices": [{"message": msg}]}
            else:
                blocks = [{"type": "tool_use", "id": f"t{len(seen)}_{i}", "name": n, "input": a} for i, (n, a) in enumerate(turn)]
                out = {"content": blocks or [{"type": "text", "text": "done"}], "stop_reason": "tool_use" if turn else "end_turn"}
            data = json.dumps(out).encode()
            self.send_response(200); self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(data))); self.end_headers(); self.wfile.write(data)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, seen


def test_openai_loop_patches_and_never_leaks_key(repo, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", SECRET)
    srv, seen = mock_llm([[("list_designs", {})],
                          [("patch_design", {"id": "ring-01-solitaire", "set": {"band.width": 2.1}})], []], "openai")
    r = agent.run("make the band 2.1 mm wide", provider="openai", base_url=f"http://127.0.0.1:{srv.server_address[1]}/v1",
                  model="mock-model")
    srv.shutdown()
    assert r["ok"] and r["final"] == "done: gate passed" and [c["tool"] for c in r["tool_calls"]] == ["list_designs", "patch_design"]
    assert json.load(open(repo / "designs" / "ring-01-solitaire" / "design.json"))["band"]["width"] == 2.1
    assert seen[0]["path"] == "/v1/chat/completions" and seen[0]["headers"]["authorization"] == f"Bearer {SECRET}"
    assert seen[0]["body"]["messages"][0]["content"].startswith("# AGENTS.md")       # system prompt = AGENTS.md
    assert {t["function"]["name"] for t in seen[0]["body"]["tools"]} == {t["name"] for t in tools.specs()}
    assert seen[1]["body"]["messages"][-1]["role"] == "tool"
    log = open(events.events_path()).read()
    assert SECRET not in log and SECRET not in json.dumps(r)
    assert any(e["actor"] == "agent:mock-model" and e["tool"] == "patch_design" for e in events.tail(20))


def test_anthropic_loop(repo, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", SECRET)
    srv, seen = mock_llm([[("read_design", {"id": "ring-01-solitaire"})], []], "anthropic")
    r = agent.run("what is the prong diameter?", provider="anthropic", base_url=f"http://127.0.0.1:{srv.server_address[1]}",
                  model="mock-claude")
    srv.shutdown()
    assert r["ok"] and r["final"] == "done"
    assert seen[0]["path"] == "/v1/messages" and seen[0]["headers"]["x-api-key"] == SECRET
    res = seen[1]["body"]["messages"][-1]["content"][0]
    assert res["type"] == "tool_result" and '"prong_d": 1.1' in res["content"]


def test_config_rejects_key_in_toml(repo):
    (repo / "jkit.toml").write_text('[agent]\napi_key = "x"\n')
    with pytest.raises(ValueError):
        agent.load_config()


@pytest.mark.slow
def test_agent_builds_gates_then_commit_and_tag_are_gate_guarded(repo, monkeypatch):
    """Mocked LLM edits, builds and gates a real design; then commit/tag through the registry succeed only on PASS."""
    did = "ring-01-solitaire"
    srv, seen = mock_llm([[("patch_design", {"id": did, "set": {"band.width": 2.1}})],
                          [("build", {"id": did, "mode": "fast"})], [("gate", {"id": did})], []], "openai")
    r = agent.run("widen the band to 2.1 mm and make sure it passes the gate", provider="openai",
                  base_url=f"http://127.0.0.1:{srv.server_address[1]}/v1", model="mock-model")
    srv.shutdown()
    assert r["ok"] and r["last_gate_ok"] is True, r["tool_calls"]
    gate_ev = [e for e in events.tail(30) if e["tool"] == "gate"][-1]
    assert gate_ev["actor"] == "agent:mock-model" and gate_ev["gate"]["ok"] is True
    # gate-guarded commit + tag in a scratch git repo
    for c in (["init", "-q", "-b", "main"], ["config", "user.email", "t@t"], ["config", "user.name", "t"],
              ["add", "-A"], ["commit", "-qm", "base"]):
        subprocess.run(["git", *c], cwd=repo, check=True)
    c = tools.call("commit_design", {"id": did, "message": f"{did}: band 2.0->2.1", "allow_stale_previews": True})
    assert c["ok"] and c["commit"] and c["gate"]["cached_verdict"] is True
    t = tools.call("tag_release", {"id": did})
    assert t["ok"] and t["tag"] == f"{did}-v1"
    # tag an earlier commit: allowed when its design/rules/jkit equal HEAD's (docs-only commits after it), refused else
    (repo / "NOTE.md").write_text("docs after the design commit\n")
    for cmd in (["add", "NOTE.md"], ["commit", "-qm", "docs"]):
        subprocess.run(["git", *cmd], cwd=repo, check=True)
    base = subprocess.run(["git", "rev-list", "--max-parents=0", "HEAD"], cwd=repo, capture_output=True, text=True).stdout.strip()
    bad = tools.call("tag_release", {"id": did, "commit": base})
    assert bad["ok"] is False and "differs from HEAD" in bad["error"]
    t2 = tools.call("tag_release", {"id": did, "commit": c["commit"]})
    assert t2["ok"] and t2["tag"] == f"{did}-v2" and t2["commit"] == c["commit"]
    tagged = subprocess.run(["git", "rev-parse", "--short", f"{did}-v2^{{commit}}"], cwd=repo, capture_output=True, text=True)
    assert tagged.stdout.strip() == c["commit"]
    # a change the gate rejects cannot be committed
    tools.call("patch_design", {"id": did, "set": {"head.prong_d": 0.8, "head.tip_d": 0.8}})
    tools.call("build", {"id": did})
    c2 = tools.call("commit_design", {"id": did, "message": "thin", "allow_stale_previews": True})
    assert c2["ok"] is False and "gate FAILED" in c2["error"]
    d = tools.call("diff_builds", {"id": did, "images": False})
    assert d["ok"] and {x["path"] for x in d["spec_diff"]} >= {"head.prong_d"}
