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
    # Resolve user lazily — cached after first PAT-based call
    user = ""
    try:
        user = get_authenticated_user() or settings.github_user.strip()
    except Exception:
        user = settings.github_user.strip()
    return {
        "configured": settings.github_has_pat,
        "has_pat": settings.github_has_pat,
        "pat_preview": _redact(settings.github_pat) if settings.github_has_pat else "",
        "repos": repos,
        "repo_count": len(repos),
        "mcp_url": settings.github_mcp_url,
        "user": user,
        # Token itself is never included.
    }


import functools


@functools.lru_cache(maxsize=1)
def get_authenticated_user() -> str:
    """Return login for PAT (e.g. koushikkorada355) or '' if PAT missing/invalid.
    Uses GitHub API with PAT, cached for process lifetime. Never logs PAT.
    """
    if settings.github_user.strip():
        return settings.github_user.strip()
    if not settings.github_has_pat:
        return ""
    try:
        import urllib.request
        import json

        req = urllib.request.Request(
            "https://api.github.com/user",
            headers={
                "Authorization": f"Bearer {settings.github_pat}",
                "Accept": "application/vnd.github+json",
                "User-Agent": "OmniFind-AI",
            },
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode())
            login = (data.get("login") or "").strip()
            return login
    except Exception:
        return ""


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


# --- Safety validators — used by automation agent instructions and API layers ---

import re

_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_BRANCH_RE = re.compile(r"^[A-Za-z0-9/_\-.]+$")
# GitHub repo name: owner/repo with chars [alnum _ . -], no spaces, exactly one slash


def validate_repo_name(repo: str) -> None:
    if not _REPO_RE.match(repo):
        raise ValueError(f"Invalid repository name (expected owner/repo): {repo}")
    if ".." in repo or repo.startswith(".") or "//" in repo:
        raise ValueError(f"Invalid repository name: {repo}")


def validate_branch_name(branch: str) -> None:
    if not branch or not _BRANCH_RE.match(branch):
        raise ValueError(f"Invalid branch name: {branch}")
    if branch.startswith("/") or branch.endswith("/") or ".." in branch or " " in branch:
        raise ValueError(f"Invalid branch name: {branch}")
    if branch.endswith(".lock"):
        raise ValueError(f"Invalid branch name: {branch}")


def is_destructive_operation(op: str) -> bool:
    destructive = {"delete_repo", "delete_branch", "delete_file", "make_public", "change_visibility", "remove_collaborator"}
    return op in destructive
