from omnifind.model import get_model
import os

from google.adk.agents import Agent
from google.adk.tools.mcp_tool import McpToolset, StreamableHTTPConnectionParams

MCP_SERVER_URL = os.getenv("MCP_SERVER_URL", "http://mcp:8002/mcp")

# Deterministic data tools only; the agent interprets, pandas calculates.
_local_tools = McpToolset(
    connection_params=StreamableHTTPConnectionParams(url=MCP_SERVER_URL),
    tool_filter=["inspect_data", "group_data", "list_files", "search_workspace_by_name"],
)

data_agent = Agent(
    name="data_agent",
    model=get_model(),
    description=(
        "Analyzes local CSV/Excel files: inspects columns, missing values, "
        "and numeric statistics, and computes grouped aggregations."
    ),
        instruction="You are Data Analysis. Use inspect_data + group_data. Pandas does math.",
    tools=[_local_tools],
)
