from omnifind.agent import root_agent
from omnifind.agents.drive.coordinator import drive_coordinator

EXPECTED_DRIVE = ["drive_search_agent", "drive_document_agent", "drive_management_agent", "drive_activity_agent"]


def test_root_has_drive_coordinator():
    names = [a.name for a in root_agent.sub_agents]
    assert "drive_coordinator" in names
    assert names == ["local_coordinator", "github_coordinator", "drive_coordinator"]


def test_drive_coordinator_has_specialists():
    assert [a.name for a in drive_coordinator.sub_agents] == EXPECTED_DRIVE


def test_drive_agents_share_model_and_tools():
    for ag in drive_coordinator.sub_agents:
        assert ag.model == root_agent.model
        assert len(ag.tools) == 1
        assert ag.tools[0].tool_filter


def test_drive_coordinator_llm_delegation():
    assert "drive_search_agent" in drive_coordinator.instruction
    assert "drive_document_agent" in drive_coordinator.instruction
    assert "drive_management_agent" in drive_coordinator.instruction
    assert "drive_activity_agent" in drive_coordinator.instruction
