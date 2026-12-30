from omnifind.model import get_model
import os

from google.adk.agents import Agent

from app.integrations.drive_mcp import get_drive_mcp_toolset

_drive_tools = get_drive_mcp_toolset(
    tool_filter=["get_file_metadata", "read_file_content", "download_file_content", "search_files", "list_file_revisions", "get_file_permissions"]
)

drive_document_agent = Agent(
    name="drive_document_agent",
    model=get_model(),
    description="Drive Document Intelligence (official MCP + indexed chunks).",
    instruction="You are Drive Docs. Use get_file_metadata + read_file_content + download_file_content + search_files + list_file_revisions. For local citations, combine with vector-indexed chunks when available. Cite drive_id/page/web_view_link. Never mix users' files.",
    tools=[_drive_tools],
)
