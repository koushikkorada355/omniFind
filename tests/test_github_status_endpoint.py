from fastapi.testclient import TestClient
from app.main import app
from app.core.config import settings

client = TestClient(app)


def test_github_status_redacted(monkeypatch):
    monkeypatch.setattr(settings, "github_pat", "ghp_super_secret_1234567890")
    monkeypatch.setattr(settings, "github_repos", "acme/docs")
    # Avoid live network call — patch check to return not reachable
    from app.api.routes import github as github_route
    import unittest.mock as mock

    async def fake_check(timeout=5):
        return {"configured": True, "reachable": False, "tool_count": 0, "tools": [], "error": "fake timeout"}

    with mock.patch("app.api.routes.github.check_github_connection", side_effect=fake_check):
        resp = client.get("/integrations/github/status")
        assert resp.status_code == 200
        body = resp.json()
        assert body["configured"] is True
        assert body["has_pat"] is True
        # Raw PAT must never appear
        assert "ghp_super_secret_1234567890" not in str(body)
        assert "ghp_super_secret_1234567890" not in body.get("pat_preview", "")
        # Only preview
        assert body["pat_preview"].startswith("ghp_")


def test_github_status_not_configured(monkeypatch):
    monkeypatch.setattr(settings, "github_pat", "")
    monkeypatch.setattr(settings, "github_repos", "")
    resp = client.get("/integrations/github/status")
    assert resp.status_code == 200
    body = resp.json()
    assert body["configured"] is False
    assert body["reachable"] is False
    assert body["tool_count"] == 0
