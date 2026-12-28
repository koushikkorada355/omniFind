"""GitHub Agent hierarchy — specialists use LLM + MCP, toolsets are least-privilege."""

from omnifind.agent import root_agent
from omnifind.agents.github.coordinator import github_coordinator
from omnifind.agents.github.automation import automation_agent
from omnifind.agents.github.code_search import code_search_agent
from omnifind.agents.github.commit import commit_agent
from omnifind.agents.github.issue_pr import issue_pr_agent
from omnifind.agents.github.repository import repository_agent

EXPECTED = [
    "github_repository_agent",
    "github_code_search_agent",
    "github_issue_pr_agent",
    "github_commit_agent",
    "github_automation_agent",
]


def test_github_agents_have_tools_and_model():
    for agent in [repository_agent, code_search_agent, issue_pr_agent, commit_agent, automation_agent]:
        assert getattr(agent, "model", None) == root_agent.model
        assert len(agent.tools) == 1
        toolset = agent.tools[0]
        assert toolset.tool_filter  # least privilege, non-empty


def test_repository_agent_tools():
    assert "search_repositories" in repository_agent.tools[0].tool_filter
    assert "get_file_contents" in repository_agent.tools[0].tool_filter


def test_code_search_agent_tools():
    assert "search_code" in code_search_agent.tools[0].tool_filter


def test_issue_pr_agent_tools():
    filt = issue_pr_agent.tools[0].tool_filter
    assert "search_issues" in filt
    assert "get_pull_request" in filt


def test_commit_agent_tools():
    filt = commit_agent.tools[0].tool_filter
    assert "list_commits" in filt
    assert "get_commit" in filt


def test_automation_agent_tools_and_safety():
    filt = automation_agent.tools[0].tool_filter
    assert "create_repository" in filt
    assert "create_branch" in filt
    assert "create_or_update_file" in filt
    # safety instruction mentions confirmation
    assert "confirmation" in automation_agent.instruction.lower()
    assert "private" in automation_agent.instruction.lower()


def test_github_validation_helpers():
    from app.integrations.github import validate_repo_name, validate_branch_name
    import pytest
    validate_repo_name("owner/repo")
    validate_repo_name("my-org/my_repo-1")
    with pytest.raises(ValueError):
        validate_repo_name("badformat")
    with pytest.raises(ValueError):
        validate_repo_name("/leading")
    validate_branch_name("main")
    validate_branch_name("feature/new-api")
    with pytest.raises(ValueError):
        validate_branch_name("bad branch")
