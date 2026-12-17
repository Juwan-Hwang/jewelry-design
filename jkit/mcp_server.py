"""`jkit mcp` - MCP server over stdio exposing every tool in jkit/tools.py (same names, schemas, results).

Implementation: the official `mcp` Python SDK (MIT, https://github.com/modelcontextprotocol/python-sdk) when it is
installed (`pip install "jkit[mcp]"`), else a minimal built-in JSON-RPC 2.0 stdio server (initialize, ping,
tools/list, tools/call) so any local model can use jkit with zero extra dependencies.
Force one with JKIT_MCP_IMPL=sdk|builtin. Tool calls are logged with actor "mcp".
Each tools/call result: content = [text: the tool's JSON], structuredContent = the same object, isError = !ok.
"""
import json, os, sys
from . import tools

SERVER_NAME = "jkit"
INSTRUCTIONS = ("jkit: AI-native jewelry CAD. Workflow: list_designs -> read_design -> write/patch_design -> "
                "build(fast) -> gate -> fix design until gate ok -> build(full) -> gate -> commit_design -> tag_release. "
                "The gate is the only definition of a good design; thresholds are owner-locked. Manual: AGENTS.md.")


def _version():
    try:
        from importlib.metadata import version
        return version("jkit")
    except Exception:  # noqa
        return "0"


def run_tool(name, args):
    return tools.call(name, args or {}, actor="mcp")


# ------------------------------------------------------------------ built-in JSON-RPC (no dependencies)
def _builtin(stdin=None, stdout=None):
    stdin, stdout = stdin or sys.stdin, stdout or sys.stdout

    def send(obj):
        stdout.write(json.dumps(obj, ensure_ascii=False, default=str) + "\n")
        stdout.flush()

    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            send({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}})
            continue
        mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
        if mid is None:  # notification (initialized, cancelled...)
            continue
        try:
            if method == "initialize":
                res = {"protocolVersion": params.get("protocolVersion", "2025-06-18"),
                       "capabilities": {"tools": {"listChanged": False}},
                       "serverInfo": {"name": SERVER_NAME, "version": _version()}, "instructions": INSTRUCTIONS}
            elif method == "ping":
                res = {}
            elif method == "tools/list":
                res = {"tools": [{"name": t["name"], "description": t["description"], "inputSchema": t["input_schema"]}
                                 for t in tools.specs()]}
            elif method == "tools/call":
                r = run_tool(params.get("name"), params.get("arguments"))
                res = {"content": [{"type": "text", "text": json.dumps(r, ensure_ascii=False, default=str)}],
                       "structuredContent": r, "isError": not r.get("ok", False)}
            else:
                send({"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}})
                continue
            send({"jsonrpc": "2.0", "id": mid, "result": res})
        except Exception as e:  # noqa
            send({"jsonrpc": "2.0", "id": mid, "error": {"code": -32603, "message": repr(e)}})


# ------------------------------------------------------------------ official SDK
def _sdk():
    import anyio
    import mcp_types as types  # mcp >= 2 ships its types as `mcp_types`
    from mcp.server.lowlevel import Server
    import mcp.server.stdio

    async def list_tools(ctx, params):
        return types.ListToolsResult(tools=[types.Tool(name=t["name"], description=t["description"],
                                                       input_schema=t["input_schema"]) for t in tools.specs()])

    async def call_tool(ctx, params):
        r = await anyio.to_thread.run_sync(run_tool, params.name, params.arguments)
        r = json.loads(json.dumps(r, default=str))
        return types.CallToolResult(content=[types.TextContent(type="text", text=json.dumps(r, ensure_ascii=False))],
                                    structured_content=r, is_error=not r.get("ok", False))

    server = Server(SERVER_NAME, version=_version(), instructions=INSTRUCTIONS,
                    on_list_tools=list_tools, on_call_tool=call_tool)

    async def main():
        async with mcp.server.stdio.stdio_server() as (rs, ws):
            await server.run(rs, ws, server.create_initialization_options())

    anyio.run(main)


def impl():
    want = os.environ.get("JKIT_MCP_IMPL", "auto")
    if want == "builtin":
        return "builtin"
    try:
        import mcp.server.lowlevel  # noqa
        import mcp_types  # noqa
        return "sdk"
    except ImportError:
        if want == "sdk":
            raise
        return "builtin"


def main():
    (_sdk if impl() == "sdk" else _builtin)()
