from omnifind.model import get_model
import os

from google.adk.agents import Agent

from app.integrations.drive_mcp import get_drive_mcp_toolset

_drive_official = get_drive_mcp_toolset(
    tool_filter=["search_files", "list_recent_files", "list_shared_drives"]
)

# Indexed hybrid search via local MCP (pgvector) — preserves background indexing without duplicating official search
from google.adk.tools.mcp_tool import McpToolset, StreamableHTTPConnectionParams
from app.core.config import settings as _settings

_drive_indexed = McpToolset(
    connection_params=StreamableHTTPConnectionParams(url="http://mcp:8002/mcp", timeout=15),
    tool_filter=["drive_hybrid_search"],
)

drive_search_agent = Agent(
    name="drive_search_agent",
    model=get_model(),
    description="Drive Search (official MCP + indexed).",
    instruction="You are Drive Search (official https://drivemcp.googleapis.com/mcp/v1 + indexed). To LIST files use list_recent_files (pageSize) — do NOT call search_files for a plain listing. search_files requires Drive query syntax, e.g. \"name contains 'report'\" or \"mimeType = 'application/pdf'\" — never pass bare words like 'test' or a natural-language sentence as query (it returns 'Unsupported query field'). Use drive_hybrid_search only for semantic content Q&A over indexed chunks; if it returns 0, still report the live list_recent_files/search_files results — do not claim Drive is disconnected. Cite file id/title/mimeType. Respect per-user permissions; never mix users.",
    tools=[_drive_official, _drive_indexed],
)
