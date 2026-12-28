import os

from google.adk.agents import Agent

from app.integrations.drive_mcp import get_drive_mcp_toolset

_drive_tools = get_drive_mcp_toolset(
    tool_filter=[
        "drive_search",
        "drive_list",
        "drive_get",
        "gdrive_search",
        "search_drive",
        "list_drive_files",
    ]
)

drive_search_agent = Agent(
    name="drive_search_agent",
    model=os.getenv("OMNIFIND_MODEL", "gemini-3.5-flash-lite"),
    description="Drive Search — finds files, folders and document contents via Drive MCP.",
    instruction=(
        "You are the Drive Search Agent of OmniFind AI.\n"
        "You search the user's authorized Google Drive via MCP tools.\n"
        "Workflows:\n"
        "- Files/folders: use drive_search or drive_list with query (e.g. 'budget', mimeType, parent).\n"
        "- Indexed content: prefer indexed search when available; otherwise use Drive MCP content search.\n"
        "- Always report Drive fileId, name and mimeType for hits.\n"
        "Rules:\n"
        "- Only report files returned by tools. Never invent file names or IDs.\n"
        "- Cite drive_id + name + mimeType for each result.\n"
        "- Respect per-user isolation — only the authenticated user's Drive.\n"
        "- If no results, say so plainly.\n"
        "- Never expose OAuth tokens.\n"
    ),
    tools=[_drive_tools],
)
