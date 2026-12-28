from google.adk.tools.mcp_tool import McpToolset

from omnifind.agents.local_coordinator import local_coordinator
from omnifind.agents.file_management import file_manager_agent


def test_root_agent_has_file_manager_subagent():
    assert "file_manager_agent" in [a.name for a in local_coordinator.sub_agents]
    assert file_manager_agent.name == "file_manager_agent"


def test_file_manager_tools_are_mutations_plus_reads():
    toolset = file_manager_agent.tools[0]
    assert isinstance(toolset, McpToolset)
    assert toolset.tool_filter == [
        "create_workspace_file",
        "edit_workspace_file",
        "move_workspace_file",
        "copy_workspace_file",
        "delete_workspace_file",
        "list_files",
        "check_path",
        "read_workspace_file",
    ]


def test_file_manager_same_model_as_root():
    assert file_manager_agent.model == local_coordinator.model
