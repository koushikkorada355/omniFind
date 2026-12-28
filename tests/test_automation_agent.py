from google.adk.tools.mcp_tool import McpToolset

from omnifind.agents.local_coordinator import local_coordinator
from omnifind.agents.workspace_automation import automation_agent


def test_root_agent_has_automation_subagent():
    assert "automation_agent" in [a.name for a in local_coordinator.sub_agents]
    assert automation_agent.name == "automation_agent"


def test_automation_agent_tools():
    toolset = automation_agent.tools[0]
    assert isinstance(toolset, McpToolset)
    assert toolset.tool_filter == [
        "workspace_stats",
        "find_duplicates",
        "find_large_files_tool",
        "find_empty_folders_tool",
        "suggest_organization_tool",
        "list_files",
        "create_workspace_file",
        "move_workspace_file",
        "copy_workspace_file",
        "delete_workspace_file",
    ]


def test_automation_agent_same_model_as_root():
    assert automation_agent.model == local_coordinator.model
