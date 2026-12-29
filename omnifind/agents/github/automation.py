from omnifind.model import get_model
import os

from google.adk.agents import Agent

from app.integrations.github_mcp import get_github_mcp_toolset

_github_tools = get_github_mcp_toolset(
    tool_filter=["create_repository", "create_branch", "create_or_update_file", "push_files", "get_file_contents"]
)

automation_agent = Agent(
    name="github_automation_agent",
    model=get_model(),
    description="GitHub Automation.",
    instruction="You are GitHub Automation. Use create_repository + create_or_update_file. Validate names, private default, confirmation for deletes.",
    tools=[_github_tools],
)
