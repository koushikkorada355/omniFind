from google.adk.tools.mcp_tool import McpToolset

from omnifind.agents.local_coordinator import local_coordinator
from omnifind.agents.code_intelligence import code_agent


def test_root_agent_has_code_subagent():
    assert "code_agent" in [a.name for a in local_coordinator.sub_agents]
    assert code_agent.name == "code_agent"


def test_code_agent_tools_are_read_and_search_only():
    toolset = code_agent.tools[0]
    assert isinstance(toolset, McpToolset)
    assert toolset.tool_filter == [
        "search_code",
        "search_workspace",
        "get_outline",
        "get_document_content",
        "list_files",
    ]


def test_code_agent_same_model_as_root():
    assert code_agent.model == local_coordinator.model
