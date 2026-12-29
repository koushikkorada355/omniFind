from omnifind.model import get_model
import os

from google.adk.agents import Agent
from google.adk.tools.mcp_tool import McpToolset, StreamableHTTPConnectionParams

MCP_SERVER_URL = os.getenv("MCP_SERVER_URL", "http://mcp:8002/mcp")

_local_tools = McpToolset(
    connection_params=StreamableHTTPConnectionParams(url=MCP_SERVER_URL),
    tool_filter=[
        "create_workspace_file",
        "edit_workspace_file",
        "move_workspace_file",
        "copy_workspace_file",
        "delete_workspace_file",
        "list_files",
        "check_path",
        "read_workspace_file",
    ],
)

file_manager_agent = Agent(
    name="file_manager_agent",
    model=get_model(),
    description="Manages files in the workspace.",
    instruction="You are File Manager. Preview via confirm=false then confirm. Single files only.",
    tools=[_local_tools],
)
