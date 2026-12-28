from google.adk.tools.mcp_tool import McpToolset

from omnifind.agents.local_coordinator import local_coordinator
from omnifind.agents.file_search import file_search_agent


def test_root_agent_has_file_search_subagent():
    assert [a.name for a in local_coordinator.sub_agents] == [
        "file_search_agent", "document_agent", "code_agent", "data_agent", "system_agent", "file_manager_agent", "automation_agent"]
    assert file_search_agent.name == "file_search_agent"


def test_file_search_agent_uses_mcp_search_tools_only():
    assert len(file_search_agent.tools) == 1
    toolset = file_search_agent.tools[0]
    assert isinstance(toolset, McpToolset)
    assert toolset.tool_filter == ["search_workspace", "search_workspace_by_name"]


def test_both_agents_use_configured_model():
    assert local_coordinator.model == file_search_agent.model
    assert local_coordinator.model  # non-empty (env-driven, default in code)
