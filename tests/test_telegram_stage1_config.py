import pytest
from app.core.config import settings


def test_telegram_config_defaults(monkeypatch):
    monkeypatch.setattr(settings, "telegram_api_id", "")
    monkeypatch.setattr(settings, "telegram_api_hash", "")
    assert settings.telegram_has_credentials is False
    monkeypatch.setattr(settings, "telegram_api_id", "12345")
    monkeypatch.setattr(settings, "telegram_api_hash", "abc123")
    assert settings.telegram_has_credentials is True


def test_telegram_encryption_flag(monkeypatch):
    monkeypatch.setattr(settings, "telegram_session_encryption_key", "")
    assert settings.telegram_has_encryption is False
    monkeypatch.setattr(settings, "telegram_session_encryption_key", "dGVzdA==")
    assert settings.telegram_has_encryption is True


def test_telegram_root_delegation():
    import os
    os.environ["MUSE_API_KEY"] = "dummy"
    from omnifind.agent import root_agent
    names = [a.name for a in root_agent.sub_agents]
    assert "telegram_agent" in names
    # Root instruction mentions Telegram
    assert "telegram_agent" in root_agent.instruction.lower()


def test_telegram_agent_tools():
    import os
    os.environ["MUSE_API_KEY"] = "dummy"
    from omnifind.agents.telegram.agent import telegram_agent
    assert telegram_agent.name == "telegram_agent"
    assert len(telegram_agent.tools) == 1
    toolset = telegram_agent.tools[0]
    expected = [
        "telegram_list_chats",
        "telegram_search_chats",
        "telegram_get_chat",
        "telegram_get_group_members",
        "telegram_get_history",
        "telegram_search_messages",
        "telegram_get_message",
        "telegram_get_recent_messages",
        "telegram_get_context",
        "telegram_search_by_date",
        "telegram_list_contacts",
        "telegram_search_contacts",
        "telegram_get_contact",
        "telegram_search_documents",
        "telegram_search_media",
        "telegram_get_media_metadata",
        "telegram_download_media",
        "telegram_send_message",
        "telegram_reply_to_message",
        "telegram_edit_message",
        "telegram_delete_messages",
        "telegram_forward_messages",
        "telegram_get_account_info",
        "telegram_check_connection",
        "telegram_reconnect",
        "telegram_get_counts",
    ]
    assert set(toolset.tool_filter) == set(expected)
