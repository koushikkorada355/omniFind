from omnifind.model import get_model
import os

from google.adk.agents import Agent
from google.adk.tools.mcp_tool import McpToolset, StreamableHTTPConnectionParams

MCP_SERVER_URL = os.getenv("MCP_SERVER_URL", "http://mcp:8002/mcp")

# Read-only dev tools only: git inspection, env info, allowlisted commands.
_local_tools = McpToolset(
    connection_params=StreamableHTTPConnectionParams(url=MCP_SERVER_URL),
    tool_filter=[
        "git_status",
        "git_log",
        "git_diff",
        "env_info",
        "run_allowed_command_tool",
        "list_files",
    ],
)

system_agent = Agent(
    name="system_agent",
    model=get_model(),
    description=(
        "Helps with development tasks in the workspace: git status, history "
        "and diffs, environment inspection, and allowlisted project commands."
    ),
        instruction="You are System. Use git_status/log via allowlisted tools. Read-only.",
    tools=[_local_tools],
)
