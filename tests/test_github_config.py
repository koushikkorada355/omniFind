import pytest
from app.integrations.github import github_status, github_headers, validate_github_config
from app.core.config import settings


def test_github_pat_loaded_via_env(monkeypatch):
    monkeypatch.setenv("GITHUB_PAT", "ghp_test_1234567890abcdef")
    monkeypatch.setenv("GITHUB_REPOS", "acme/docs,acme/api")
    # Need fresh Settings instance — Settings reads env at init
    from app.core.config import Settings
    s = Settings(_env_file=None)
    assert s.github_has_pat is True
    assert s.github_repo_list == ["acme/docs", "acme/api"]


def test_github_status_never_exposes_raw_pat(monkeypatch):
    monkeypatch.setattr(settings, "github_pat", "ghp_super_secret_1234567890")
    monkeypatch.setattr(settings, "github_repos", "acme/docs")
    status = github_status()
    raw = "ghp_super_secret_1234567890"
    assert raw not in str(status)
    assert raw not in status.get("pat_preview", "")
    assert status["has_pat"] is True
    assert status["repo_count"] == 1
    assert "pat" not in " ".join(status.keys()).lower() or "pat_preview" in status  # only preview allowed
    # Ensure pat_preview is redacted
    assert status["pat_preview"].startswith("ghp_")
    assert status["pat_preview"].endswith("7890") or "***" in status["pat_preview"]
    # No Authorization header in status
    assert "Authorization" not in str(status)


def test_github_headers_returns_bearer_but_status_does_not(monkeypatch):
    monkeypatch.setattr(settings, "github_pat", "ghp_secret_xyz")
    headers = github_headers()
    assert headers["Authorization"] == "Bearer ghp_secret_xyz"
    # Status must not contain the header value
    status = github_status()
    assert "ghp_secret_xyz" not in str(status)


def test_validate_requires_pat(monkeypatch):
    monkeypatch.setattr(settings, "github_pat", "")
    with pytest.raises(ValueError, match="GITHUB_PAT is not set"):
        validate_github_config(require_pat=True)
    # Without require, empty is allowed (stage 1)
    validate_github_config(require_pat=False)


def test_validate_repo_format(monkeypatch):
    monkeypatch.setattr(settings, "github_pat", "ghp_x")
    monkeypatch.setattr(settings, "github_repos", "badformat")
    with pytest.raises(ValueError, match="Invalid GITHUB_REPOS"):
        validate_github_config()
    monkeypatch.setattr(settings, "github_repos", "owner/repo,owner2/repo2")
    validate_github_config()  # should not raise
