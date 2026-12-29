from omnifind.model import get_model
import os

from google.adk.agents import Agent

from app.integrations.github_mcp import get_github_mcp_toolset

_github_tools = get_github_mcp_toolset(
    tool_filter=["search_issues", "get_pull_request"]
)

issue_pr_agent = Agent(
    name="github_issue_pr_agent",
    model=get_model(),
    description="GitHub Issue & PR.",
    instruction="You are GitHub Issue/PR. Use search_issues + get_pull_request. Cite owner/repo#num.",
    tools=[_github_tools],
)
