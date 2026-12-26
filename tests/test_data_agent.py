from google.adk.tools.mcp_tool import McpToolset

from omnifind.agent import root_agent
from omnifind.agents.data_analysis import data_agent


def test_root_agent_has_data_subagent():
    assert "data_agent" in [a.name for a in root_agent.sub_agents]
    assert data_agent.name == "data_agent"


def test_data_agent_tools():
    toolset = data_agent.tools[0]
    assert isinstance(toolset, McpToolset)
    assert toolset.tool_filter == [
        "inspect_data",
        "group_data",
        "list_files",
        "search_workspace_by_name",
    ]


def test_data_agent_same_model_as_root():
    assert data_agent.model == root_agent.model
