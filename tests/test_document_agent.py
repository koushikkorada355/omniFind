from google.adk.tools.mcp_tool import McpToolset

from omnifind.agents.local_coordinator import local_coordinator
from omnifind.agents.document_intelligence import document_agent


def test_root_agent_has_document_subagent():
    assert "document_agent" in [a.name for a in local_coordinator.sub_agents]
    assert document_agent.name == "document_agent"


def test_document_agent_tools_are_search_and_read_only():
    assert len(document_agent.tools) == 1
    toolset = document_agent.tools[0]
    assert isinstance(toolset, McpToolset)
    assert toolset.tool_filter == ["search_workspace", "get_document_content"]


def test_document_agent_uses_same_model_as_root():
    assert document_agent.model == local_coordinator.model
