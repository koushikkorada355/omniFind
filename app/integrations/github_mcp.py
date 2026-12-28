"""GitHub MCP connectivity — ADK-compatible, token never exposed.

This module is the only place that knows how to talk to the official
GitHub MCP Server (ghcr.io/github/github-mcp-server). It does NOT create
sub-agents; it just provides a configured McpToolset and a lightweight
connectivity check.
"""

import asyncio
from typing import Any

from app.core.config import settings

# ADK imports are lazy to keep this module importable without ADK in tests
# that mock the MCP server.


def _github_headers() -> dict[str, str]:
    if not settings.github_has_pat:
        return {}
    return {"Authorization": f"Bearer {settings.github_pat}"}


def github_header_provider(_ctx: Any = None) -> dict[str, str]:
    """Header provider for McpToolset — token never logged, only sent as HTTP header."""
    return _github_headers()


def get_github_mcp_toolset(tool_filter: list[str] | None = None):
    """ADK-compatible McpToolset for the GitHub MCP Server.

    Callers (future sub-agents) should pass a tool_filter to restrict to
    the minimum required tools (principle of least privilege). No repo-
    creation tools are exposed in this stage.
    """
    from google.adk.tools.mcp_tool.mcp_toolset import StreamableHTTPConnectionParams
    from google.adk.tools.mcp_tool.mcp_toolset import McpToolset

    return McpToolset(
        connection_params=StreamableHTTPConnectionParams(
            url=settings.github_mcp_url,
            headers=_github_headers(),
            timeout=10,
        ),
        tool_filter=tool_filter,
    )


async def check_github_connection(timeout: float = 10.0) -> dict:
    """List tools from the GitHub MCP Server — proves HTTP + auth are working.

    Returns a redacted result: tool names and counts, but never the PAT.
    If GITHUB_PAT is not set, returns configured=False without attempting
    a network call (so the test can skip gracefully).
    """
    if not settings.github_has_pat:
        return {
            "configured": False,
            "reachable": False,
            "tool_count": 0,
            "tools": [],
            "error": "GITHUB_PAT not set",
        }

    try:
        from mcp import ClientSession
        from mcp.client.streamable_http import streamablehttp_client

        async def _list():
            async with streamablehttp_client(
                settings.github_mcp_url, headers=_github_headers()
            ) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    tools = await session.list_tools()
                    return [t.name for t in tools.tools]

        names = await asyncio.wait_for(_list(), timeout=timeout)
        return {
            "configured": True,
            "reachable": True,
            "tool_count": len(names),
            "tools": sorted(names),
            "error": None,
        }
    except asyncio.TimeoutError:
        return {
            "configured": True,
            "reachable": False,
            "tool_count": 0,
            "tools": [],
            "error": f"timeout after {timeout}s",
        }
    except Exception as exc:
        # Never include the PAT in the error — string is redacted via _redact
        msg = str(exc)
        # Extra safety: if the PAT somehow leaked into the exception, redact it
        if settings.github_pat and settings.github_pat in msg:
            msg = msg.replace(settings.github_pat, "***")
        return {
            "configured": True,
            "reachable": False,
            "tool_count": 0,
            "tools": [],
            "error": msg[:500],
        }
