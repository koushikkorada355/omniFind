"""GitHub integration status — redacted, no PAT exposure."""

from fastapi import APIRouter

from app.integrations.github import github_status
from app.integrations.github_mcp import check_github_connection

router = APIRouter(prefix="/integrations/github", tags=["integrations"])


@router.get("/status")
async def github_status_endpoint() -> dict:
    status = github_status()
    # Live reachability only if PAT is configured — otherwise skip network call
    if status["configured"]:
        check = await check_github_connection(timeout=5)
        status["reachable"] = check["reachable"]
        status["tool_count"] = check["tool_count"]
        # Preview only, never full tool dump
        status["tools_preview"] = check["tools"][:5]
        if check["error"]:
            status["error"] = check["error"][:300]
    else:
        status["reachable"] = False
        status["tool_count"] = 0
        status["tools_preview"] = []
    return status
