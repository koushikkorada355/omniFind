from omnifind.model import get_model
import os

from google.adk.agents import Agent

from app.integrations.drive_mcp import get_drive_mcp_toolset

_drive_tools = get_drive_mcp_toolset(
    tool_filter=["drive_create", "drive_list"]
)

drive_management_agent = Agent(
    name="drive_management_agent",
    model=get_model(),
    description="Drive Management.",
    instruction="You are Drive Management. Use drive_create + drive_list. Confirm deletes.",
    tools=[_drive_tools],
)
