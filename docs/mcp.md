# Using jkit from any MCP client

`jkit mcp` is an MCP server on stdio exposing every tool of `jkit/tools.py` (same names, JSON schemas and results as
the CLI and `jkit agent`). It uses the official `mcp` Python SDK when installed (`pip install -e ".[mcp]"`), else a
built-in zero-dependency JSON-RPC server (force with `JKIT_MCP_IMPL=builtin|sdk`). Calls are logged to
`.jkit/events.jsonl` with actor `mcp` and appear live in the workbench (`jkit serve`, auto-started; `JKIT_NO_SERVE=1` to disable).

Set `JKIT_ROOT` to the repo path when the client does not start the server inside the repo.
Replace `/path/to/jewelry-design` and, if `jkit` is not on PATH, use the venv's absolute path (e.g. `.venv/bin/jkit`).

## Claude Desktop — `claude_desktop_config.json`
(macOS `~/Library/Application Support/Claude/`, Windows `%APPDATA%\Claude\`)
```json
{
  "mcpServers": {
    "jkit": {
      "command": "jkit",
      "args": ["mcp"],
      "env": {"JKIT_ROOT": "/path/to/jewelry-design"}
    }
  }
}
```

## Claude Code
```bash
cd /path/to/jewelry-design
claude mcp add jkit --env JKIT_ROOT=$PWD -- jkit mcp        # or commit a project-scoped .mcp.json:
```
`.mcp.json`
```json
{"mcpServers": {"jkit": {"command": "jkit", "args": ["mcp"], "env": {"JKIT_ROOT": "."}}}}
```
Claude Code reads `CLAUDE.md` → `AGENTS.md` automatically.

## OpenAI Codex CLI — `~/.codex/config.toml`
```toml
[mcp_servers.jkit]
command = "jkit"
args = ["mcp"]
env = { JKIT_ROOT = "/path/to/jewelry-design" }
```
Codex reads `AGENTS.md` from the repo root.

## Cursor — `.cursor/mcp.json` (project) or `~/.cursor/mcp.json`
```json
{"mcpServers": {"jkit": {"command": "jkit", "args": ["mcp"], "env": {"JKIT_ROOT": "/path/to/jewelry-design"}}}}
```

## Without MCP
Any model with a shell: `jkit tools` (schemas) and `jkit <tool> --json '{...}'`. Any model with only an HTTP API:
`jkit agent "<instruction>"` (see README, `jkit.toml.example`).

## Smoke test
```bash
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"t","version":"0"}}}' \
  '{"jsonrpc":"2.0","method":"notifications/initialized"}' '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' | jkit mcp
```
