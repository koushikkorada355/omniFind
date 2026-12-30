from omnifind.model import get_model
import os

from google.adk.agents import Agent

from app.integrations.drive_mcp import get_drive_mcp_toolset

_drive_tools = get_drive_mcp_toolset(
    tool_filter=["list_recent_files", "list_file_revisions", "get_file_metadata", "list_shared_drives"]
)

drive_activity_agent = Agent(
    name="drive_activity_agent",
    model=get_model(),
    description="Drive Activity (official MCP).",
    instruction="You are Drive Activity. Use list_recent_files + list_file_revisions + get_file_metadata + list_shared_drives to surface recent changes/activity. Cite drive_id/status. Combine with DriveSyncState for incremental sync cues, but don't duplicate indexing calls.",
    tools=[_drive_tools],
)
