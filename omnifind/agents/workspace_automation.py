from omnifind.model import get_model
import os

from google.adk.agents import Agent
from google.adk.tools.mcp_tool import McpToolset, StreamableHTTPConnectionParams

MCP_SERVER_URL = os.getenv("MCP_SERVER_URL", "http://mcp:8002/mcp")

# Analysis tools (read-only) + preview-bound file ops for execution.
_local_tools = McpToolset(
    connection_params=StreamableHTTPConnectionParams(url=MCP_SERVER_URL),
    tool_filter=[
        "workspace_stats",
        "find_duplicates",
        "find_large_files_tool",
        "find_empty_folders_tool",
        "suggest_organization_tool",
        "list_files",
        "create_workspace_file",
        "move_workspace_file",
        "copy_workspace_file",
        "delete_workspace_file",
    ],
)

automation_agent = Agent(
    name="automation_agent",
    model=get_model(),
    description=(
        "Plans and executes multi-step workspace tasks: finds duplicates, large "
        "files, and empty folders, suggests organization, and carries out "
        "approved changes step by step."
    ),
        instruction="You are Workspace Automation. Use workspace_stats + find_duplicates.",
    tools=[_local_tools],
)
