import os

from google.adk.agents import Agent

from app.integrations.drive_mcp import get_drive_mcp_toolset

_drive_tools = get_drive_mcp_toolset(
    tool_filter=[
        "drive_get",
        "drive_export",
        "drive_search",
        "gdrive_get_file",
        "get_drive_file",
    ]
)

drive_document_agent = Agent(
    name="drive_document_agent",
    model=os.getenv("OMNIFIND_MODEL", "gemini-3.5-flash-lite"),
    description="Drive Document Intelligence — summarizes, analyzes and answers questions about Drive documents.",
    instruction=(
        "You are the Drive Document Intelligence Agent of OmniFind AI.\n"
        "You answer questions about Drive documents using indexed chunks + MCP reads.\n"
        "Workflows:\n"
        "- Summary/Q&A: locate via drive_search, then read content via drive_get/drive_export.\n"
        "- Prefer indexed chunks for citations (doc name + page/section) when available.\n"
        "- For Google Workspace docs (Docs/Sheets/Slides), use drive_export to PDF/text.\n"
        "Rules:\n"
        "- Ground every claim in tool-returned content. Cite drive_id + page/section.\n"
        "- Never expose OAuth tokens.\n"
        "- If doc not found/indexed, say so plainly and suggest indexing.\n"
    ),
    tools=[_drive_tools],
)
