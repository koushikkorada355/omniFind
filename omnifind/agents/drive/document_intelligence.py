from omnifind.model import get_model
import os

from google.adk.agents import Agent

from app.integrations.drive_mcp import get_drive_mcp_toolset

_drive_tools = get_drive_mcp_toolset(
    tool_filter=["drive_get", "drive_search"]
)

drive_document_agent = Agent(
    name="drive_document_agent",
    model=get_model(),
    description="Drive Document Intelligence.",
    instruction="You are Drive Docs. Use drive_get + drive_search. Cite drive_id/page.",
    tools=[_drive_tools],
)
