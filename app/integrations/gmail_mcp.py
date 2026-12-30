"""Gmail MCP connectivity — official https://gmailmcp.googleapis.com/mcp/v1.

Per-user OAuth via header_provider (same ADK user_id fallback fix as Drive:
ADK's "user" != Google sub, so fall back to first GmailConnection).
ADK McpToolset supports elicitation_callback; Gmail /mcp/v1 uses form
elicitation for sensitive calls (send/trash/share). We pass a logging
elicitation callback that does NOT auto-approve — ADK/host must present it.
If the host cannot do elicitation, set GMAIL_MCP_URL to .../mcp/v1self
(reduced: only tools/results that work without elicitation under default policy).
"""

import asyncio
import logging
from typing import Any

from app.core.config import settings

log = logging.getLogger(__name__)

OFFICIAL_TOOLS = [
    "apply_sensitive_message_label", "apply_sensitive_thread_label", "create_draft", "create_filter", "create_label",
    "forward", "get_draft", "get_message", "get_thread", "label_message", "label_thread", "list_drafts",
    "list_filters", "list_labels", "mark_message_spam", "mark_thread_spam", "reply", "search_threads",
    "send_message", "trash_message", "trash_thread", "unlabel_message", "unlabel_thread", "unmark_message_spam",
    "unmark_thread_spam", "untrash_message", "untrash_thread", "update_draft", "update_label", "update_message_labels",
]


def _get_default_user_id() -> str | None:
    try:
        from app.core.database import SessionLocal
        from app.models.gmail import GmailConnection

        with SessionLocal() as session:
            conn = session.query(GmailConnection).first()
            return conn.user_id if conn else None
    except Exception:
        return None


def get_access_token_for_user(user_id: str | None = None) -> str | None:
    try:
        from app.core.database import SessionLocal
        from app.integrations.gmail_auth import decrypt_token
        from app.models.gmail import GmailConnection

        if user_id is not None and not isinstance(user_id, str):
            user_id = None
        with SessionLocal() as session:
            conn = None
            if user_id:
                conn = session.query(GmailConnection).filter_by(user_id=user_id).one_or_none()
            if conn is None:
                conn = session.query(GmailConnection).first()
                if conn is None:
                    return None
                user_id = conn.user_id
            refresh = decrypt_token(conn.encrypted_refresh_token)
            stored_raw = conn.scopes or ""
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials

        stored = [s for s in stored_raw.split() if s] if stored_raw.strip() else None
        scopes = stored or [
            "https://www.googleapis.com/auth/gmail.readonly",
            "https://www.googleapis.com/auth/gmail.compose",
            "https://www.googleapis.com/auth/gmail.modify",
            "https://www.googleapis.com/auth/gmail.settings.basic",
        ]
        creds = Credentials(None, refresh_token=refresh, client_id=settings.gmail_effective_client_id,
                            client_secret=settings.gmail_effective_client_secret,
                            token_uri="https://oauth2.googleapis.com/token", scopes=scopes)
        creds.refresh(Request())
        return creds.token
    except Exception as exc:
        log.warning("Failed to get Gmail access token for user %s: %s", (user_id or "default")[:8], type(exc).__name__)
        return None


def gmail_header_provider(ctx: Any = None) -> dict[str, str]:
    user_id = None
    try:
        if isinstance(ctx, dict):
            c = ctx.get("user_id") or ctx.get("userId")
            user_id = c if isinstance(c, str) else None
        elif ctx is not None:
            c = getattr(ctx, "user_id", None)
            user_id = c if isinstance(c, str) else None
            if not user_id:
                state = getattr(ctx, "state", None)
                if state is not None:
                    try:
                        c = state.get("gmail_user_id")
                        user_id = c if isinstance(c, str) else None
                    except Exception:
                        pass
    except Exception:
        user_id = None
    token = get_access_token_for_user(user_id)
    return {"Authorization": f"Bearer {token}"} if token else {}


async def _elicitation_callback(context, params):
    """ADK elicitation handler for Gmail form-elicitation (sensitive actions).

    Does NOT auto-approve: returns decline so the host/user must explicitly
    approve via Google's form where supported. Logs without sensitive data.
    """
    log.warning("Gmail MCP elicitation requested (action requires user approval) — declining auto-approval")
    try:
        from mcp.shared.exceptions import McpError
        from mcp.types import ErrorData

        raise McpError(ErrorData(code=-32600, message="Gmail sensitive action requires explicit user approval (form elicitation)"))
    except ImportError:
        return None


def get_gmail_mcp_toolset(tool_filter: list[str] | None = None):
    from google.adk.tools.mcp_tool.mcp_toolset import McpToolset, StreamableHTTPConnectionParams

    return McpToolset(
        connection_params=StreamableHTTPConnectionParams(url=settings.gmail_mcp_url, headers={}, timeout=15),
        header_provider=gmail_header_provider,
        tool_filter=tool_filter,
        elicitation_callback=_elicitation_callback,
    )


async def check_gmail_connection(timeout: float = 10.0) -> dict:
    if not settings.gmail_mcp_url:
        return {"configured": False, "reachable": False, "tool_count": 0, "tools": [], "error": "GMAIL_MCP_URL not set"}
    if not settings.gmail_has_oauth:
        return {"configured": False, "reachable": False, "tool_count": 0, "tools": [], "error": "Gmail OAuth not configured"}
    headers = gmail_header_provider()
    if not headers.get("Authorization"):
        return {"configured": True, "reachable": False, "tool_count": 0, "tools": [], "error": "Gmail not connected — complete /gmail/auth/url flow (no access token)", "endpoint": settings.gmail_mcp_url}
    try:
        from mcp import ClientSession
        from mcp.client.streamable_http import streamablehttp_client

        async def _list():
            async with streamablehttp_client(settings.gmail_mcp_url, headers=headers) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    tools = await session.list_tools()
                    return [t.name for t in tools.tools]

        names = await asyncio.wait_for(_list(), timeout=timeout)
        return {"configured": True, "reachable": True, "tool_count": len(names), "tools": sorted(names), "error": None, "endpoint": settings.gmail_mcp_url}
    except asyncio.TimeoutError:
        return {"configured": True, "reachable": False, "tool_count": 0, "tools": [], "error": f"timeout after {timeout}s", "endpoint": settings.gmail_mcp_url}
    except Exception as exc:
        msg = str(exc)[:800]
        if hasattr(exc, "exceptions") and exc.exceptions:
            try:
                inner = exc.exceptions[0]
                msg = f"{type(inner).__name__}: {inner} | outer: {msg[:300]}"
            except Exception:
                pass
        if "403" in msg:
            msg = ("403 from https://gmailmcp.googleapis.com/mcp/v1 — enable gmail.googleapis.com + gmailmcp.googleapis.com, "
                   "check 'Use for AI agent' on OAuth client, re-auth for gmail.readonly/compose/modify (+settings.basic for filters). Original: " + msg[:300])
        elif "401" in msg:
            msg = "401 from Gmail MCP — token invalid/expired or client not marked 'Use for AI agent'. Re-auth via /gmail/auth/url. Original: " + msg[:300]
        return {"configured": True, "reachable": False, "tool_count": 0, "tools": [], "error": msg[:800], "endpoint": settings.gmail_mcp_url}
