"""Telegram MCP connectivity — mirrors github_mcp pattern for ADK agents."""

from app.core.config import settings


def get_telegram_mcp_toolset(tool_filter: list[str] | None = None):
    from google.adk.tools.mcp_tool.mcp_toolset import McpToolset, StreamableHTTPConnectionParams

    return McpToolset(
        connection_params=StreamableHTTPConnectionParams(
            url=settings.telegram_mcp_url,
            headers={},
            timeout=15,
        ),
        tool_filter=tool_filter,
    )


async def check_telegram_connection(timeout: float = 10.0) -> dict:
    if not settings.telegram_mcp_url:
        return {"configured": False, "reachable": False, "tool_count": 0, "tools": [], "error": "TELEGRAM_MCP_URL not set"}
    try:
        import asyncio
        from mcp import ClientSession
        from mcp.client.streamable_http import streamablehttp_client

        async def _list():
            async with streamablehttp_client(settings.telegram_mcp_url) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    tools = await session.list_tools()
                    return [t.name for t in tools.tools]

        names = await asyncio.wait_for(_list(), timeout=timeout)
        return {"configured": True, "reachable": True, "tool_count": len(names), "tools": sorted(names), "error": None}
    except asyncio.TimeoutError:
        return {"configured": True, "reachable": False, "tool_count": 0, "tools": [], "error": f"timeout after {timeout}s"}
    except Exception as exc:
        return {"configured": True, "reachable": False, "tool_count": 0, "tools": [], "error": str(exc)[:500]}
