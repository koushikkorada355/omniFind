import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.core.config import settings

@pytest.fixture(autouse=True)
def _reset_telegram_client():
    import app.integrations.telegram_client as tc
    tc._client = None
    tc._connected = False
    yield
    tc._client = None
    tc._connected = False


@pytest.mark.asyncio
async def test_start_auth_already_authorized():
    mock_client = AsyncMock()
    mock_client.is_user_authorized = AsyncMock(return_value=True)
    with patch("app.integrations.telegram_auth.get_client", return_value=mock_client):
        from app.integrations.telegram_auth import start_auth
        res = await start_auth("+1234567890")
        assert res["already_authorized"] is True


@pytest.mark.asyncio
async def test_start_auth_sends_code():
    mock_client = AsyncMock()
    mock_client.is_user_authorized = AsyncMock(return_value=False)
    mock_sent = MagicMock()
    mock_sent.phone_code_hash = "hash123"
    mock_sent.next_type = "sms"
    mock_client.send_code_request = AsyncMock(return_value=mock_sent)
    with patch("app.integrations.telegram_auth.get_client", return_value=mock_client):
        from app.integrations.telegram_auth import start_auth
        res = await start_auth("+1234567890")
        assert res["sent"] is True
        assert res["phone_code_hash"] == "hash123"
        # Ensure phone not leaked as raw
        assert "+1234567890" not in str(res.get("phone_preview", "")) or "***" in res["phone_preview"]


@pytest.mark.asyncio
async def test_complete_auth_password_required():
    from telethon.errors import SessionPasswordNeededError
    mock_client = AsyncMock()
    mock_client.sign_in = AsyncMock(side_effect=SessionPasswordNeededError(MagicMock()))
    mock_client.is_user_authorized = AsyncMock(return_value=False)
    with patch("app.integrations.telegram_auth.get_client", return_value=mock_client):
        from app.integrations.telegram_auth import complete_auth
        res = await complete_auth("+123", "12345", "hash", password=None)
        assert "error" in res
        assert res["error"]["code"] == "PASSWORD_REQUIRED"


@pytest.mark.asyncio
async def test_complete_auth_success():
    mock_client = AsyncMock()
    mock_client.sign_in = AsyncMock(return_value=None)
    mock_client.is_user_authorized = AsyncMock(return_value=True)
    mock_me = MagicMock()
    mock_me.id = 123
    mock_me.username = "testuser"
    mock_me.first_name = "Test"
    mock_client.get_me = AsyncMock(return_value=mock_me)
    with patch("app.integrations.telegram_auth.get_client", return_value=mock_client):
        with patch("app.integrations.telegram_session.encrypt_session_file", return_value=True):
            from app.integrations.telegram_auth import complete_auth
            res = await complete_auth("+123", "12345", "hash")
            assert res["authorized"] is True
            assert res["user"]["id"] == 123
            # Phone never returned raw
            assert res["user"]["phone"] == "***"


@pytest.mark.asyncio
async def test_check_auth_status_unconfigured(monkeypatch):
    monkeypatch.setattr(settings, "telegram_api_id", "")
    monkeypatch.setattr(settings, "telegram_api_hash", "")
    from app.integrations.telegram_auth import check_auth_status
    # Mock get_client to raise — patch both source and imported reference
    with patch("app.integrations.telegram_auth.get_client", side_effect=RuntimeError("not configured")):
        with patch("app.integrations.telegram_client.get_client", side_effect=RuntimeError("not configured")):
            res = await check_auth_status()
            assert res["authorized"] is False


def test_api_no_secret_leak(monkeypatch):
    monkeypatch.setattr(settings, "telegram_api_hash", "secret_hash_999")
    from app.integrations.telegram_client import sanitize_for_log
    redacted = sanitize_for_log("error with secret_hash_999 inside")
    assert "secret_hash_999" not in redacted
    assert "***" in redacted
