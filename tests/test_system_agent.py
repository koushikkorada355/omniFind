from google.adk.tools.mcp_tool import McpToolset

from omnifind.agents.local_coordinator import local_coordinator
from omnifind.agents.system_development import system_agent


def test_root_agent_has_system_subagent():
    assert "system_agent" in [a.name for a in local_coordinator.sub_agents]
    assert system_agent.name == "system_agent"


def test_system_agent_tools_are_read_only():
    toolset = system_agent.tools[0]
    assert isinstance(toolset, McpToolset)
    assert toolset.tool_filter == [
        "git_status",
        "git_log",
        "git_diff",
        "env_info",
        "run_allowed_command_tool",
        "list_files",
    ]


def test_system_agent_same_model_as_root():
    assert system_agent.model == local_coordinator.model
