from omnifind.model import get_model
import os

from google.adk.agents import Agent

from app.integrations.drive_mcp import get_drive_mcp_toolset

_drive_tools = get_drive_mcp_toolset(
    tool_filter=["drive_search", "drive_list"]
)

drive_search_agent = Agent(
    name="drive_search_agent",
    model=get_model(),
    description="Drive Search.",
    instruction="You are Drive Search. Use drive_search + drive_list. Cite drive_id/name.",
    tools=[_drive_tools],
)
