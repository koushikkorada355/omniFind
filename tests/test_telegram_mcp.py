import pytest
from unittest.mock import AsyncMock, patch
from app.integrations.telegram_mcp import get_telegram_mcp_toolset, check_telegram_connection
from app.core.config import settings


def test_get_telegram_mcp_toolset(monkeypatch):
    monkeypatch.setattr(settings, "telegram_mcp_url", "http://telegram-mcp:8084/mcp")
    toolset = get_telegram_mcp_toolset(tool_filter=["telegram_list_chats"])
    assert toolset._connection_params.url == "http://telegram-mcp:8084/mcp"
    assert toolset.tool_filter == ["telegram_list_chats"]


@pytest.mark.asyncio
async def test_check_telegram_connection_lists_tools(monkeypatch):
    monkeypatch.setattr(settings, "telegram_mcp_url", "http://telegram-mcp:8084/mcp")
    mock_tools = [type("T", (), {"name": "telegram_list_chats"})(), type("T", (), {"name": "telegram_search_messages"})()]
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
            result = await check_telegram_connection(timeout=5)
    assert result["configured"] is True
    assert result["reachable"] is True
    assert result["tool_count"] == 2
    assert "telegram_list_chats" in result["tools"]


@pytest.mark.asyncio
async def test_telegram_mcp_server_has_26_tools():
    from app.mcp.telegram_server import mcp
    tools = await mcp.list_tools()
    names = [t.name for t in tools]
    assert len(names) == 26
    assert "telegram_list_chats" in names
    assert "telegram_send_message" in names
    assert "telegram_download_media" in names
    assert "telegram_get_counts" in names


@pytest.mark.asyncio
async def test_telegram_mcp_tools_no_secrets(monkeypatch):
    # Ensure tool responses don't contain api_hash
    monkeypatch.setattr(settings, "telegram_api_hash", "super_secret_hash_12345")
    from app.mcp.telegram_server import mcp
    tools = await mcp.list_tools()
    for t in tools:
        assert "super_secret_hash_12345" not in str(t.description)
        assert "super_secret_hash_12345" not in t.name
