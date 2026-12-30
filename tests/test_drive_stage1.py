from fastapi.testclient import TestClient
from app.main import app
from app.core.config import settings
from app.integrations.drive_auth import encrypt_token, decrypt_token, SCOPES

client = TestClient(app)


def test_drive_status_unconfigured(monkeypatch):
    monkeypatch.setattr(settings, "google_client_id", "")
    monkeypatch.setattr(settings, "google_client_secret", "")
    resp = client.get("/drive/status")
    assert resp.status_code == 200
    body = resp.json()
    assert body["configured"] is False
    assert "users" in body
    assert "mcp" in body


def test_drive_auth_url_requires_config(monkeypatch):
    monkeypatch.setattr(settings, "google_client_id", "")
    monkeypatch.setattr(settings, "google_client_secret", "")
    resp = client.get("/drive/auth/url")
    assert resp.status_code == 400


def test_drive_auth_url_generates(monkeypatch):
    monkeypatch.setattr(settings, "google_client_id", "test-id.apps.googleusercontent.com")
    monkeypatch.setattr(settings, "google_client_secret", "test-secret")
    monkeypatch.setattr(settings, "google_redirect_uri", "http://localhost:8001/drive/auth/callback")
    resp = client.get("/drive/auth/url")
    assert resp.status_code == 200
    body = resp.json()
    assert "auth_url" in body
    assert "state" in body
    assert "accounts.google.com" in body["auth_url"]
    assert "drive.readonly" in body["auth_url"]


def test_encrypt_decrypt():
    enc = encrypt_token("refresh-xyz")
    assert enc != "refresh-xyz"
    dec = decrypt_token(enc)
    assert dec == "refresh-xyz"


def test_drive_webhook_ack():
    resp = client.post("/drive/webhook", headers={"X-Goog-Channel-ID": "abc", "X-Goog-Resource-State": "exists"})
    assert resp.status_code == 200
    assert resp.json()["received"] is True


def test_drive_scopes_least_privilege():
    # Official Drive MCP requires drive.readonly + drive.file (least privilege for search + file ops)
    assert "https://www.googleapis.com/auth/drive.readonly" in SCOPES
    assert "https://www.googleapis.com/auth/drive.file" in SCOPES
    # No broad drive scope (full)
    assert "https://www.googleapis.com/auth/drive" not in [s for s in SCOPES if s != "https://www.googleapis.com/auth/drive.readonly" and s != "https://www.googleapis.com/auth/drive.file"]
    assert all("drive" in s or s == "openid" or "userinfo.email" in s for s in SCOPES if "googleapis" in s)
