# gitingest MCP server

stdio [Model Context Protocol](https://modelcontextprotocol.io/) server that loads **local paths** or **Git URLs** into a single LLM-friendly digest using [gitingest](https://pypi.org/project/gitingest/) (summary, directory tree, file contents).

## Setup

```bash
cd gitingest-mcp
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e .
```

## Run (stdio)

```bash
python -m gitingest_mcp.server
# or
gitingest-mcp
```

## Cursor / Codex MCP config

Merge something like this into your MCP settings (paths must point at **this** project’s `.venv`):

```json
"gitingest": {
  "command": "/absolute/path/to/gitingest-mcp/.venv/bin/python",
  "args": ["-m", "gitingest_mcp.server"],
  "env": {
    "GITHUB_TOKEN": "${GITHUB_TOKEN}"
  }
}
```

See `mcp.json.example` for a full fragment. For plugins, prefer `${CLAUDE_PLUGIN_ROOT}` per your tooling.

## Tool: `ingest`

- **source** — Local directory or repo URL (GitHub tree URLs supported).
- **token** — Optional; private GitHub repos also read **`GITHUB_TOKEN`**.
- **max_content_chars** — Default `400000` to avoid oversized tool results; use `null` for no cap.
- **include_patterns** / **exclude_patterns** — One glob or comma/newline-separated globs.

## Notes

- This server forces gitingest’s **`LOG_FORMAT=human`** so logs go to stderr; JSON logging uses stdout and would corrupt MCP’s JSON-RPC stream.
- **Blank lines on stdin** (e.g. pressing Enter in a terminal while the server is running) are ignored. The stock MCP stdio reader treats every line as JSON; bare newlines caused `Invalid JSON: EOF while parsing ... input_value='\n'` before this fork.
