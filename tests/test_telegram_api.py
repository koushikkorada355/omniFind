from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, patch, MagicMock
from app.main import app
from app.core.config import settings

client = TestClient(app)


def test_telegram_status_no_crash():
    # Reset singleton to avoid pollution from previous mocked tests
    import app.integrations.telegram_client as tc
    tc._client = None
    tc._connected = False
    # Ensure credentials cleared so no real connection attempt leaves coroutine un-awaited
    orig_id = settings.telegram_api_id
    orig_hash = settings.telegram_api_hash
    settings.telegram_api_id = ""
    settings.telegram_api_hash = ""
    try:
        resp = client.get("/integrations/telegram/status")
        assert resp.status_code == 200
        data = resp.json()
        assert "configured" in data
        assert "authorized" in data
        # Never leak hash
        assert "secret" not in str(data).lower() or settings.telegram_api_hash not in str(data)
    finally:
        settings.telegram_api_id = orig_id
        settings.telegram_api_hash = orig_hash
        tc._client = None
        tc._connected = False


def test_telegram_auth_start_requires_phone():
    settings.telegram_api_id = "12345"
    settings.telegram_api_hash = "fakehash"
    resp = client.post("/integrations/telegram/auth/start", json={"phone": ""})
    assert resp.status_code == 400


def test_telegram_signout_preview():
    resp = client.post("/integrations/telegram/auth/signout?confirm=false")
    assert resp.status_code == 200
    assert resp.json().get("preview") is True
    assert resp.json().get("requires_confirmation") is True
