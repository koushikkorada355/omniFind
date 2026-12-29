from omnifind.model import get_model
import os

from google.adk.agents import Agent
from google.adk.tools.mcp_tool import McpToolset, StreamableHTTPConnectionParams

MCP_SERVER_URL = os.getenv("MCP_SERVER_URL", "http://mcp:8002/mcp")

_local_tools = McpToolset(
    connection_params=StreamableHTTPConnectionParams(url=MCP_SERVER_URL),
    tool_filter=["search_workspace", "search_workspace_by_name"],
)

file_search_agent = Agent(
    name="file_search_agent",
    model=get_model(),
    description="Searches workspace by filename and content.",
    instruction="You are File Search. Use search_workspace (content) or search_workspace_by_name (filename). Cite path/page.",
    tools=[_local_tools],
)
