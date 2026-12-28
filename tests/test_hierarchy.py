"""Hierarchy: Root -> Local Coordinator -> 7 specialists."""

from omnifind.agent import root_agent
from omnifind.agents.local_coordinator import local_coordinator

EXPECTED_SPECIALISTS = [
    "file_search_agent",
    "document_agent",
    "code_agent",
    "data_agent",
    "system_agent",
    "file_manager_agent",
    "automation_agent",
]


def test_root_has_only_local_coordinator():
    assert [a.name for a in root_agent.sub_agents] == ["local_coordinator"]
    assert local_coordinator.name == "local_coordinator"


def test_local_coordinator_has_all_specialists():
    assert [a.name for a in local_coordinator.sub_agents] == EXPECTED_SPECIALISTS


def test_all_specialists_share_model_with_root():
    for agent in local_coordinator.sub_agents:
        assert getattr(agent, "model", None) == root_agent.model
        assert getattr(agent, "model", None)
