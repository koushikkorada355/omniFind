"""Hierarchy: Root -> Local (7) + GitHub (5) + Drive (4)."""

from omnifind.agent import root_agent
from omnifind.agents.drive.coordinator import drive_coordinator
from omnifind.agents.github.coordinator import github_coordinator
from omnifind.agents.local_coordinator import local_coordinator

EXPECTED_LOCAL_SPECIALISTS = [
    "file_search_agent",
    "document_agent",
    "code_agent",
    "data_agent",
    "system_agent",
    "file_manager_agent",
    "automation_agent",
]

EXPECTED_GITHUB_SPECIALISTS = [
    "github_repository_agent",
    "github_code_search_agent",
    "github_issue_pr_agent",
    "github_commit_agent",
    "github_automation_agent",
]


def test_root_has_only_local_coordinator():
    names = [a.name for a in root_agent.sub_agents]
    assert "local_coordinator" in names
    assert "github_coordinator" in names
    assert "drive_coordinator" in names
    # Now also has telegram_agent + web_research_agent (+ future peers)
    assert set(["local_coordinator", "github_coordinator", "drive_coordinator"]).issubset(set(names))
    assert local_coordinator.name == "local_coordinator"
    assert github_coordinator.name == "github_coordinator"
    assert drive_coordinator.name == "drive_coordinator"


def test_local_coordinator_has_all_specialists():
    assert [a.name for a in local_coordinator.sub_agents] == EXPECTED_LOCAL_SPECIALISTS


def test_all_specialists_share_model_with_root():
    for agent in local_coordinator.sub_agents:
        assert getattr(agent, "model", None) == root_agent.model
        assert getattr(agent, "model", None)
    for agent in github_coordinator.sub_agents:
        assert getattr(agent, "model", None) == root_agent.model


def test_github_coordinator_has_all_specialists():
    assert [a.name for a in github_coordinator.sub_agents] == EXPECTED_GITHUB_SPECIALISTS


def test_github_coordinator_delegates_via_llm():
    # Coordinator must use LLM and not a deterministic router
    assert getattr(github_coordinator, "model", None) == root_agent.model
    assert "github_repository_agent" in github_coordinator.instruction
    assert "github_code_search_agent" in github_coordinator.instruction
    assert "github_issue_pr_agent" in github_coordinator.instruction
    assert "github_commit_agent" in github_coordinator.instruction
    assert "github_automation_agent" in github_coordinator.instruction
