from omnifind.model import get_model
import os

from google.adk.agents import Agent

from app.integrations.github_mcp import get_github_mcp_toolset

_github_tools = get_github_mcp_toolset(
    tool_filter=["search_repositories", "get_file_contents"]
)

repository_agent = Agent(
    name="github_repository_agent",
    model=get_model(),
    description="Repository Intelligence.",
    instruction="You are GitHub Repository. Use search_repositories + get_file_contents. Cite owner/repo. PAT auth, empty GITHUB_REPOS=broad.",
    tools=[_github_tools],
)
