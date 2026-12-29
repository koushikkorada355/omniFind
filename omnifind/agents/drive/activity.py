from omnifind.model import get_model
import os

from google.adk.agents import Agent

from app.integrations.drive_mcp import get_drive_mcp_toolset

_drive_tools = get_drive_mcp_toolset(
    tool_filter=["drive_list_changes", "drive_status"]
)

drive_activity_agent = Agent(
    name="drive_activity_agent",
    model=get_model(),
    description="Drive Activity.",
    instruction="You are Drive Activity. Use drive_list_changes + drive_status. Cite drive_id/status.",
    tools=[_drive_tools],
)
