"""stdio MCP server: ingest local paths or Git URLs into prompt-friendly text via gitingest."""

from __future__ import annotations

import os  # noqa: I001 — must precede gitingest imports

# Force human-readable logging BEFORE gitingest is imported.
# gitingest configures loguru at import time; JSON format writes to stdout
# and corrupts MCP's JSON-RPC stdio stream.
os.environ["LOG_FORMAT"] = "human"
os.environ.setdefault("LOG_LEVEL", "WARNING")

# Raise the 60-second clone timeout before clone.py is decorated.
# gitingest.config is imported first; clone.py reads DEFAULT_TIMEOUT at
# decoration time, so we must patch before the entrypoint module loads.
import gitingest.config  # noqa: E402

_CLONE_TIMEOUT = int(os.environ.get("GITINGEST_CLONE_TIMEOUT", "300"))
gitingest.config.DEFAULT_TIMEOUT = _CLONE_TIMEOUT

from gitingest.entrypoint import ingest_async  # noqa: E402
from mcp.server.fastmcp import FastMCP  # noqa: E402

# clone.py was already imported (gitingest.__init__ → entrypoint → clone) with
# the old 60s timeout baked into the decorator.  Re-wrap the original function
# and patch every module that holds a reference to clone_repo.
import gitingest.clone  # noqa: E402
import gitingest.entrypoint  # noqa: E402
from gitingest.utils.timeout_wrapper import async_timeout  # noqa: E402

if hasattr(gitingest.clone.clone_repo, "__wrapped__"):
    _patched_clone = async_timeout(_CLONE_TIMEOUT)(
        gitingest.clone.clone_repo.__wrapped__
    )
    gitingest.clone.clone_repo = _patched_clone
    gitingest.entrypoint.clone_repo = _patched_clone


class GitingestFastMCP(FastMCP):
    """Use stdio transport that ignores blank stdin lines (safe for interactive terminals)."""

    async def run_stdio_async(self) -> None:
        from gitingest_mcp.stdio_server import stdio_server

        async with stdio_server() as (read_stream, write_stream):
            await self._mcp_server.run(
                read_stream,
                write_stream,
                self._mcp_server.create_initialization_options(),
            )


mcp = GitingestFastMCP(
    "gitingest",
    instructions=(
        "Turn a Git repository URL or local directory into a structured text digest for LLM context. "
        "Returns a summary (stats, token estimate), a directory tree, and concatenated file contents. "
        "Use for documentation, code review context, and repo onboarding. "
        "For private GitHub repos, set token or the GITHUB_TOKEN environment variable."
    ),
)


def _normalize_patterns(value: str | None) -> str | set[str] | None:
    """gitingest accepts a single glob string or a set of patterns."""
    if value is None or not value.strip():
        return None
    s = value.strip()
    if "\n" in value:
        parts = {p.strip() for p in value.splitlines() if p.strip()}
        return parts if len(parts) > 1 else (next(iter(parts)) if parts else None)
    if "," in s:
        parts = [p.strip() for p in s.split(",") if p.strip()]
        if len(parts) <= 1:
            return parts[0] if parts else None
        return set(parts)
    return s


def _truncate(text: str, max_chars: int | None) -> str:
    if max_chars is None or len(text) <= max_chars:
        return text
    return (
        text[:max_chars]
        + "\n\n[... output truncated; increase max_content_chars ...]\n\n"
        "(note: CONTENT may be truncated; narrow include_patterns or raise max_content_chars.)"
    )


@mcp.tool()
async def ingest(
    source: str,
    max_file_size: int = 10_485_760,
    include_patterns: str | None = None,
    exclude_patterns: str | None = None,
    branch: str | None = None,
    tag: str | None = None,
    include_gitignored: bool = False,
    include_submodules: bool = False,
    token: str | None = None,
    max_content_chars: int | None = 400_000,
) -> str:
    """
    Analyze a local path or Git URL and return summary, file tree, and file contents as one text block.

    Args:
        source: Directory path, or a Git repository URL. GitHub subpaths are supported, e.g.
            https://github.com/org/repo/tree/main/docs
        max_file_size: Skip files larger than this many bytes (default 10 MiB).
        include_patterns: Optional glob(s): one pattern, or comma/newline-separated list.
        exclude_patterns: Optional glob(s) to exclude; same format as include_patterns.
        branch: Branch name when cloning from Git (optional).
        tag: Tag to checkout when cloning (optional).
        include_gitignored: If true, include files matched by .gitignore / .gitingestignore.
        include_submodules: If true, include git submodules.
        token: GitHub PAT for private repos; falls back to GITHUB_TOKEN env var.
        max_content_chars: Max length of the returned string (truncates if exceeded). None = no limit.

    Returns:
        A single string with sections: SUMMARY, TREE, CONTENT (for LLM context).
    """
    inc = _normalize_patterns(include_patterns)
    exc = _normalize_patterns(exclude_patterns)
    tok = token or os.environ.get("GITHUB_TOKEN")

    summary, tree, content = await ingest_async(
        source,
        max_file_size=max_file_size,
        include_patterns=inc,
        exclude_patterns=exc,
        branch=branch,
        tag=tag,
        include_gitignored=include_gitignored,
        include_submodules=include_submodules,
        token=tok,
        output=None,
    )

    body = (
        "=== SUMMARY ===\n"
        + summary
        + "\n\n=== TREE ===\n"
        + tree
        + "\n\n=== CONTENT ===\n"
        + content
    )
    return _truncate(body, max_content_chars)


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
