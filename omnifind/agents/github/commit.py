from omnifind.model import get_model
import os

from google.adk.agents import Agent

from app.integrations.github_mcp import get_github_mcp_toolset

_github_tools = get_github_mcp_toolset(
    tool_filter=["list_commits", "get_commit"]
)

commit_agent = Agent(
    name="github_commit_agent",
    model=get_model(),
    description="GitHub Commit Intelligence.",
    instruction="You are GitHub Commit. Use list_commits + get_commit. Cite SHA.",
    tools=[_github_tools],
)
