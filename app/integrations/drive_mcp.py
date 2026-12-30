"""Drive MCP connectivity — official Google Drive MCP (https://drivemcp.googleapis.com/mcp/v1).

Uses per-user OAuth access token via header_provider. Official MCP requires:
- Google Cloud project with drive.googleapis.com + drivemcp.googleapis.com enabled
- OAuth client Web + "Use this client for an AI-powered agent" checked
- Scopes: drive.readonly + drive.file (+ openid + userinfo.email)

Header provider fetches current user's access token from encrypted refresh_token
and injects Authorization: Bearer <token> per tool call (multi-user safe).
"""

import asyncio
import logging
from typing import Any

from app.core.config import settings

log = logging.getLogger(__name__)


def _get_default_user_id() -> str | None:
    """Return first connected Drive user_id (single-user mode)."""
    try:
        from app.core.database import SessionLocal
        from app.models.drive import DriveConnection

        with SessionLocal() as session:
            conn = session.query(DriveConnection).first()
            return conn.user_id if conn else None
    except Exception:
        return None


def get_access_token_for_user(user_id: str | None = None) -> str | None:
    """Exchange encrypted refresh_token for live access_token (handles refresh).

    If user_id is None, uses first connected user. Returns None if not connected.
    Never logs raw tokens.
    """
    try:
        from app.core.database import SessionLocal
        from app.models.drive import DriveConnection
        from app.integrations.drive_auth import decrypt_token

        # NOTE: ADK's user_id (e.g. "user") is NOT the Google user_id.
        # Only use the supplied id if it matches a DriveConnection;
        # otherwise fall back to the first connected Google account.
        # Previously a non-matching ADK id returned None -> no Authorization
        # header -> tools/list succeeded unauthenticated but tools/call 401.
        if user_id is not None and not isinstance(user_id, str):
            user_id = None
        with SessionLocal() as session:
            conn = None
            if user_id:
                conn = session.query(DriveConnection).filter_by(user_id=user_id).one_or_none()
            if conn is None:
                conn = session.query(DriveConnection).first()
                if conn is None:
                    return None
                user_id = conn.user_id
            refresh = decrypt_token(conn.encrypted_refresh_token)
            stored_scopes_raw = conn.scopes or ""

        # Refresh to access_token via google.oauth2.credentials
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request

        # Use stored scopes if available (for backward compat with old tokens), else official scopes
        stored_scopes = None
        try:
            stored = stored_scopes_raw.strip()
            if stored:
                stored_scopes = [s for s in stored.split() if s]
        except Exception:
            stored_scopes = None
        scopes = stored_scopes if stored_scopes else [
            "https://www.googleapis.com/auth/drive.readonly",
            "https://www.googleapis.com/auth/drive.file",
        ]
        creds = Credentials(
            None,
            refresh_token=refresh,
            client_id=settings.google_client_id,
            client_secret=settings.google_client_secret,
            token_uri="https://oauth2.googleapis.com/token",
            scopes=scopes,
        )
        # google-auth will refresh on request
        creds.refresh(Request())
        return creds.token
    except Exception as exc:
        log.warning("Failed to get access token for user %s: %s", (user_id or "default")[:8], type(exc).__name__)
        return None


def drive_header_provider(ctx: Any = None) -> dict[str, str]:
    """ADK header_provider — injects per-user Bearer token for official Drive MCP.

    ctx may contain user_id via context; fallback to first connected user.
    If no user connected, returns {} (MCP will return 401, handled as NOT_CONNECTED).
    """
    user_id = None
    try:
        if isinstance(ctx, dict):
            candidate = ctx.get("user_id") or ctx.get("userId")
            user_id = candidate if isinstance(candidate, str) else None
        elif ctx is not None:
            # ADK ReadonlyContext.user_id is the ADK session user (e.g. "user"),
            # not the Google sub. Pass it through only as a hint;
            # get_access_token_for_user falls back to the connected
            # DriveConnection when it does not match.
            candidate = getattr(ctx, "user_id", None)
            user_id = candidate if isinstance(candidate, str) else None
            if not user_id:
                state = getattr(ctx, "state", None)
                if state is not None:
                    try:
                        candidate = state.get("drive_user_id")  # type: ignore[attr-defined]
                        user_id = candidate if isinstance(candidate, str) else None
                    except Exception:
                        pass
    except Exception:
        user_id = None

    token = get_access_token_for_user(user_id)
    if not token:
        return {}
    return {"Authorization": f"Bearer {token}"}


async def _drive_headers_with_auth() -> dict[str, str]:
    """Helper for check_drive_connection — uses live token if available."""
    headers = drive_header_provider()
    return headers


def get_drive_mcp_toolset(tool_filter: list[str] | None = None):
    """ADK McpToolset for official Drive MCP (https://drivemcp.googleapis.com/mcp/v1).

    Uses header_provider for per-user OAuth (user-delegated). Tool filter should
    use official names: search_files, read_file_content, get_file_metadata,
    create_file, trash_file, etc. (see developers.google.com/workspace/drive/api/reference/mcp)
    For backward compat, also supports legacy filters drive_search/drive_list/etc.
    """
    from google.adk.tools.mcp_tool.mcp_toolset import McpToolset, StreamableHTTPConnectionParams

    # Map legacy names to official for filter convenience
    legacy_to_official = {
        "drive_search": "search_files",
        "drive_list": "list_recent_files",
        "drive_get": "get_file_metadata",
        "drive_create": "create_file",
        "drive_status": "get_file_metadata",  # placeholder
        "drive_list_changes": "list_recent_files",
    }
    if tool_filter:
        # Translate any legacy names
        translated = [legacy_to_official.get(t, t) for t in tool_filter]
        tool_filter = translated

    return McpToolset(
        connection_params=StreamableHTTPConnectionParams(
            url=settings.google_drive_mcp_url,
            headers={},  # static empty — real auth via header_provider
            timeout=15,
        ),
        header_provider=drive_header_provider,
        tool_filter=tool_filter,
    )


async def check_drive_connection(timeout: float = 10.0) -> dict:
    if not settings.google_drive_mcp_url:
        return {"configured": False, "reachable": False, "tool_count": 0, "tools": [], "error": "GOOGLE_DRIVE_MCP_URL not set"}
    # Check OAuth configured
    if not settings.drive_has_oauth:
        return {"configured": False, "reachable": False, "tool_count": 0, "tools": [], "error": "Google OAuth not configured — set GOOGLE_CLIENT_ID/SECRET"}
    try:
        from mcp import ClientSession
        from mcp.client.streamable_http import streamablehttp_client

        headers = await _drive_headers_with_auth()
        # If no token, still try to list (will fail with 401, but we report)
        if not headers.get("Authorization"):
            return {"configured": True, "reachable": False, "tool_count": 0, "tools": [], "error": "Drive not connected — complete /drive/auth/url flow (no access token)"}

        async def _list():
            async with streamablehttp_client(settings.google_drive_mcp_url, headers=headers) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    tools = await session.list_tools()
                    return [t.name for t in tools.tools]

        names = await asyncio.wait_for(_list(), timeout=timeout)
        return {"configured": True, "reachable": True, "tool_count": len(names), "tools": sorted(names), "error": None}
    except asyncio.TimeoutError:
        return {"configured": True, "reachable": False, "tool_count": 0, "tools": [], "error": f"timeout after {timeout}s"}
    except Exception as exc:
        msg = str(exc)[:800]
        # Unwrap BaseExceptionGroup for clearer inner error
        if hasattr(exc, "exceptions") and exc.exceptions:
            try:
                inner = exc.exceptions[0]
                msg = f"{type(inner).__name__}: {inner} | outer: {msg[:300]}"
            except Exception:
                pass
        # Detect auth/403 for official MCP
        if "403" in msg:
            msg = (
                f"403 Forbidden from https://drivemcp.googleapis.com/mcp/v1 — "
                f"Enable APIs: gcloud services enable drive.googleapis.com drivemcp.googleapis.com --project=YOUR_PROJECT; "
                f"and in Google Auth Platform > Clients > Edit your OAuth client, check 'Use this client for an AI-powered agent' (required for official MCP). "
                f"Then re-auth via /drive/auth/url to re-grant drive.readonly + drive.file scopes. "
                f"Fallback indexed search still works via /drive/search. Original: {msg[:300]}"
            )
        elif "401" in msg or "invalid token" in msg.lower():
            msg = f"OAuth token invalid/expired or client not marked 'Use for AI agent': {msg}"
        return {"configured": True, "reachable": False, "tool_count": 0, "tools": [], "error": msg[:800]}
