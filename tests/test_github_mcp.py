import pytest
from unittest.mock import AsyncMock, patch
from app.integrations.github_mcp import github_header_provider, check_github_connection, get_github_mcp_toolset
from app.core.config import settings


def test_header_provider_redacted_in_status(monkeypatch):
    monkeypatch.setattr(settings, "github_pat", "ghp_test_1234567890")
    headers = github_header_provider()
    assert headers["Authorization"] == "Bearer ghp_test_1234567890"
    # Status must not contain raw token
    from app.integrations.github import github_status
    status = github_status()
    assert "ghp_test_1234567890" not in str(status)


def test_get_github_mcp_toolset_uses_configured_url(monkeypatch):
    monkeypatch.setattr(settings, "github_pat", "ghp_x")
    monkeypatch.setattr(settings, "github_mcp_url", "http://github-mcp:8082/mcp")
    toolset = get_github_mcp_toolset(tool_filter=["get_commit"])
    # McpToolset stores connection_params
    assert toolset._connection_params.url == "http://github-mcp:8082/mcp"
    assert toolset.tool_filter == ["get_commit"]


@pytest.mark.asyncio
async def test_check_github_connection_not_configured(monkeypatch):
    monkeypatch.setattr(settings, "github_pat", "")
    result = await check_github_connection()
    assert result["configured"] is False
    assert result["reachable"] is False
    assert "GITHUB_PAT not set" in result["error"]


@pytest.mark.asyncio
async def test_check_github_connection_lists_tools(monkeypatch):
    monkeypatch.setattr(settings, "github_pat", "ghp_fake_1234")
    monkeypatch.setattr(settings, "github_mcp_url", "http://github-mcp:8082/mcp")

    mock_tools = [type("T", (), {"name": "get_commit"})(), type("T", (), {"name": "list_branches"})()]

    mock_session = AsyncMock()
    mock_session.initialize = AsyncMock()
    mock_session.list_tools = AsyncMock(return_value=type("R", (), {"tools": mock_tools})())

    mock_client_session = AsyncMock()
    mock_client_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_client_session.__aexit__ = AsyncMock(return_value=None)

    mock_stream = AsyncMock()
    mock_stream.__aenter__ = AsyncMock(return_value=(AsyncMock(), AsyncMock(), None))
    mock_stream.__aexit__ = AsyncMock(return_value=None)

    with patch("mcp.client.streamable_http.streamablehttp_client", return_value=mock_stream):
        with patch("mcp.ClientSession", return_value=mock_client_session):
            result = await check_github_connection(timeout=5)

    assert result["configured"] is True
    assert result["reachable"] is True
    assert result["tool_count"] == 2
    assert "get_commit" in result["tools"]
    assert "ghp_fake_1234" not in str(result)
