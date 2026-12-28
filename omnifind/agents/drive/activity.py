import os

from google.adk.agents import Agent

from app.integrations.drive_mcp import get_drive_mcp_toolset

_drive_tools = get_drive_mcp_toolset(
    tool_filter=[
        "drive_list_changes",
        "drive_get_changes",
        "drive_status",
        "drive_list",
        "gdrive_list_changes",
    ]
)

drive_activity_agent = Agent(
    name="drive_activity_agent",
    model=os.getenv("OMNIFIND_MODEL", "gemini-3.5-flash-lite"),
    description="Drive Activity — tracks changes, indexing status and sync activity per user.",
    instruction=(
        "You are the Drive Activity Agent of OmniFind AI.\n"
        "You track Drive changes, indexing status and sync activity.\n"
        "Workflows:\n"
        "- Changes: drive_list_changes / drive_get_changes with pageToken.\n"
        "- Indexing status: report from DriveDocument indexing_status (pending/indexed/failed) per user.\n"
        "- Sync: summarize last_sync_at, channel expiration, pending files.\n"
        "Rules:\n"
        "- Cite drive_id, modifiedTime and indexing_status.\n"
        "- Respect per-user isolation.\n"
        "- Never expose OAuth tokens.\n"
    ),
    tools=[_drive_tools],
)
