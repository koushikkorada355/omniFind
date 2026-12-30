from omnifind.model import get_model
import os

from google.adk.agents import Agent

from app.integrations.drive_mcp import get_drive_mcp_toolset

_drive_tools = get_drive_mcp_toolset(
    tool_filter=["create_file", "copy_file", "update_file", "trash_file", "share_file", "get_file_metadata", "list_recent_files", "get_shared_drive_metadata"]
)

drive_management_agent = Agent(
    name="drive_management_agent",
    model=get_model(),
    description="Drive Management (official MCP).",
    instruction="You are Drive Management (official MCP). Use create_file (folders/mime), copy_file, update_file (rename/move), trash_file, share_file, get_file_metadata. Require explicit user confirmation before destructive ops (trash/share). Respect per-user permissions; never cross-user. For form-elicitation tools (update/trash/share), follow server prompts.",
    tools=[_drive_tools],
)
