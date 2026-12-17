"""CLI and MCP are generated from the same registry: same tools, same schemas, same results."""
import json, os, subprocess, sys
import pytest
from jkit import events


def cli(*args, env=None):
    p = subprocess.run([sys.executable, "-m", "jkit", *args], capture_output=True, text=True, env=env, timeout=120)
    return p.returncode, json.loads(p.stdout)


def mcp(msgs, impl, env):
    env = dict(env, JKIT_MCP_IMPL=impl)
    p = subprocess.Popen([sys.executable, "-m", "jkit", "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True, env=env)
    out = {}
    init = {"jsonrpc": "2.0", "id": 0, "method": "initialize",
            "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}}
    p.stdin.write(json.dumps(init) + "\n"); p.stdin.flush()
    out[0] = json.loads(p.stdout.readline())
    p.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
    for i, (method, params) in enumerate(msgs, 1):
        p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": i, "method": method, "params": params}) + "\n"); p.stdin.flush()
        m = json.loads(p.stdout.readline())
        out[m["id"]] = m
    p.stdin.close(); p.wait(timeout=20)
    return out


IMPLS = ["builtin"]
try:
    import mcp as _m  # noqa
    import mcp_types  # noqa
    IMPLS.append("sdk")
except ImportError:
    pass


@pytest.mark.parametrize("impl", IMPLS)
def test_cli_mcp_parity(repo, impl):
    env = dict(os.environ)
    code, t = cli("tools", env=env)
    assert code == 0
    cli_tools = {x["name"]: x["input_schema"] for x in t["tools"]}
    calls = [("ring_size", {"system": "hk", "value": 12}), ("read_design", {"id": "ring-01-solitaire"}),
             ("patch_design", {"id": "ring-01-solitaire", "set": {"head.bogus": 1}})]
    r = mcp([("tools/list", {})] + [("tools/call", {"name": n, "arguments": a}) for n, a in calls], impl, env)
    assert r[0]["result"]["capabilities"]["tools"] is not None
    mcp_tools = {x["name"]: x["inputSchema"] for x in r[1]["result"]["tools"]}
    assert mcp_tools == cli_tools
    for i, (name, args) in enumerate(calls, 2):
        res = r[i]["result"]
        mres = res.get("structuredContent") or json.loads(res["content"][0]["text"])
        code, cres = cli(name, "--json", json.dumps(args), env=env)
        assert mres == cres, name
        assert res["isError"] == (not cres["ok"])
        assert code == (0 if cres["ok"] else 1)
    actors = {e["actor"] for e in events.tail(50)}
    assert {"cli", "mcp"} <= actors
