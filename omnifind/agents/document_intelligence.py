from omnifind.model import get_model
import os

from google.adk.agents import Agent
from google.adk.tools.mcp_tool import McpToolset, StreamableHTTPConnectionParams

MCP_SERVER_URL = os.getenv("MCP_SERVER_URL", "http://mcp:8002/mcp")

_local_tools = McpToolset(
    connection_params=StreamableHTTPConnectionParams(url=MCP_SERVER_URL),
    tool_filter=["search_workspace", "get_document_content"],
)

document_agent = Agent(
    name="document_agent",
    model=get_model(),
    description="Understands local documents.",
    instruction="You are Document Intelligence. Search via search_workspace then get_document_content. Cite path/page.",
    tools=[_local_tools],
)
