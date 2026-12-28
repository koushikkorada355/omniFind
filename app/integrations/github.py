"""GitHub integration helpers — token never exposed to LLM/logs/source.

All access to the raw PAT goes through this module. Status and validation
helpers deliberately redact the token. Logs and API responses must use
`github_status()` — never `settings.github_pat` directly.
"""

from app.core.config import settings


def _redact(token: str) -> str:
    if not token:
        return ""
    if len(token) <= 8:
        return "***"
    return f"{token[:4]}...{token[-4:]}"


def github_status() -> dict:
    """Redacted status — safe for logs, API, and LLM context."""
    repos = settings.github_repo_list
    return {
        "configured": settings.github_has_pat,
        "has_pat": settings.github_has_pat,
        "pat_preview": _redact(settings.github_pat) if settings.github_has_pat else "",
        "repos": repos,
        "repo_count": len(repos),
        "mcp_url": settings.github_mcp_url,
        # Token itself is never included.
    }


def github_headers() -> dict[str, str]:
    """Headers for GitHub API / MCP — caller must not log the returned value."""
    if not settings.github_has_pat:
        return {}
    return {"Authorization": f"Bearer {settings.github_pat}"}


def validate_github_config(require_pat: bool = False) -> None:
    """Validate GitHub config without revealing the token.

    Raises ValueError with a redacted message if invalid.
    """
    if require_pat and not settings.github_has_pat:
        raise ValueError("GITHUB_PAT is not set — add a fine-grained PAT to .env")
    # Repo allowlist is optional in this stage; validate format if present.
    for repo in settings.github_repo_list:
        if "/" not in repo or repo.startswith("/") or repo.endswith("/"):
            raise ValueError(f"Invalid GITHUB_REPOS entry (expected owner/repo): {repo}")
