"""Gmail OAuth 2.0 — Authorization Code + offline, encrypted per-user tokens.

Mirrors drive_auth but with Gmail scopes and gmail_effective_* credentials.
Official Gmail MCP requires OAuth client marked "Use for AI agent" and:
  gmail.readonly, gmail.compose, gmail.modify (+ gmail.settings.basic only for create_filter)
Never logs tokens.
"""

import secrets
from urllib.parse import urlencode

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings

SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/gmail.modify",
    "https://www.googleapis.com/auth/gmail.settings.basic",  # only for create_filter
]


def _fernet() -> Fernet:
    key = settings.gmail_effective_encryption_key.strip()
    if not key:
        import base64
        import hashlib

        raw = hashlib.sha256((settings.gmail_effective_client_secret or "dev-gmail-key").encode()).digest()
        key = base64.urlsafe_b64encode(raw).decode()
    return Fernet(key.encode() if isinstance(key, str) else key)


def encrypt_token(token: str) -> str:
    return _fernet().encrypt(token.encode()).decode()


def decrypt_token(enc: str) -> str:
    try:
        return _fernet().decrypt(enc.encode()).decode()
    except InvalidToken as exc:
        raise ValueError("Invalid encryption key or corrupted token") from exc


def get_auth_url(state: str | None = None) -> tuple[str, str]:
    if not settings.gmail_has_oauth:
        raise ValueError("Gmail OAuth not configured — set GMAIL_CLIENT_ID/SECRET (or GOOGLE_CLIENT_ID/SECRET)")
    state = state or secrets.token_urlsafe(16)
    params = {
        "client_id": settings.gmail_effective_client_id,
        "redirect_uri": settings.gmail_redirect_uri,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    return f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}", state


def exchange_code(code: str) -> dict:
    from google_auth_oauthlib.flow import Flow

    flow = Flow.from_client_config(
        {
            "web": {
                "client_id": settings.gmail_effective_client_id,
                "client_secret": settings.gmail_effective_client_secret,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": [settings.gmail_redirect_uri],
            }
        },
        scopes=SCOPES,
    )
    flow.redirect_uri = settings.gmail_redirect_uri
    flow.fetch_token(code=code)
    creds = flow.credentials
    return {
        "refresh_token": creds.refresh_token,
        "access_token": creds.token,
        "expiry": creds.expiry.isoformat() if creds.expiry else None,
        "scopes": " ".join(creds.scopes or SCOPES),
    }


def get_user_info(access_token: str) -> dict:
    import json
    import urllib.request

    req = urllib.request.Request(
        "https://www.googleapis.com/oauth2/v2/userinfo",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read().decode())
        return {"user_id": data.get("id", ""), "email": data.get("email", ""), "name": data.get("name", "")}


def revoke_token(refresh_token: str) -> bool:
    import urllib.parse
    import urllib.request

    data = urllib.parse.urlencode({"token": refresh_token}).encode()
    req = urllib.request.Request("https://oauth2.googleapis.com/revoke", data=data, headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=10):
            return True
    except Exception:
        return False
