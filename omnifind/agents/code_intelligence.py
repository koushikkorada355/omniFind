from omnifind.model import get_model
import os

from google.adk.agents import Agent
from google.adk.tools.mcp_tool import McpToolset, StreamableHTTPConnectionParams

MCP_SERVER_URL = os.getenv("MCP_SERVER_URL", "http://mcp:8002/mcp")

# Read/search only: this agent never executes code.
_local_tools = McpToolset(
    connection_params=StreamableHTTPConnectionParams(url=MCP_SERVER_URL),
    tool_filter=["search_code", "search_workspace", "get_outline", "get_document_content", "list_files"],
)

code_agent = Agent(
    name="code_agent",
    model=get_model(),
    description=(
        "Understands local codebases: explains structure and implementations, "
        "finds symbols and entry points, and traces how code fits together."
    ),
        instruction="You are Code Intelligence. Use search_code + get_outline. Cite file/symbol.",
    tools=[_local_tools],
)
