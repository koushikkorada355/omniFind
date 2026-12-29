from omnifind.model import get_model
import os

from google.adk.agents import Agent

from app.integrations.github_mcp import get_github_mcp_toolset

_github_tools = get_github_mcp_toolset(
    tool_filter=["search_code", "get_file_contents"]
)

code_search_agent = Agent(
    name="github_code_search_agent",
    model=get_model(),
    description="GitHub Code Search.",
    instruction="You are GitHub Code Search. Use search_code + get_file_contents. Cite file/symbol.",
    tools=[_github_tools],
)
