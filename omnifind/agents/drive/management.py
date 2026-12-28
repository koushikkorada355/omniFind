import os

from google.adk.agents import Agent

from app.integrations.drive_mcp import get_drive_mcp_toolset

_drive_tools = get_drive_mcp_toolset(
    tool_filter=[
        "drive_create",
        "drive_update",
        "drive_move",
        "drive_delete",
        "drive_list",
        "gdrive_create_file",
        "create_drive_file",
    ]
)

drive_management_agent = Agent(
    name="drive_management_agent",
    model=os.getenv("OMNIFIND_MODEL", "gemini-3.5-flash-lite"),
    description="Drive Management — creates, updates, organizes, moves and manages Drive files.",
    instruction=(
        "You are the Drive Management Agent of OmniFind AI.\n"
        "You manage Drive files via MCP tools.\n"
        "Workflows:\n"
        "- Create: drive_create with name, mimeType, parentId.\n"
        "- Update/move: drive_update/drive_move with fileId + new parent/content.\n"
        "- Delete: require explicit user confirmation — state what will be deleted.\n"
        "Safety:\n"
        "- Validate fileId and parentId formats before writes.\n"
        "- Require confirmation before delete, permission changes, or moves out of shared drives.\n"
        "- Never expose OAuth tokens.\n"
    ),
    tools=[_drive_tools],
)
