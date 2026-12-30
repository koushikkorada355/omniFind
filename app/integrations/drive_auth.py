"""Drive OAuth 2.0 — secure credential management, multi-user.

Never logs raw tokens. Encrypts refresh_token with Fernet.
Reuses drive_encryption_key from env; if missing, uses dev fallback (not for prod).
"""

import json
import secrets
from urllib.parse import urlencode

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings

SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    # Official Drive MCP requires drive.readonly + drive.file (for create/update/share/trash)
    # Previous custom used drive.metadata.readonly — retained drive.readonly for search/read
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/drive.file",
]


def _fernet() -> Fernet:
    key = settings.drive_encryption_key.strip()
    if not key:
        # Dev fallback — derive deterministic key from google_client_secret (not prod)
        import hashlib
        import base64

        raw = hashlib.sha256((settings.google_client_secret or "dev-drive-key").encode()).digest()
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
    if not settings.drive_has_oauth:
        raise ValueError("Google OAuth not configured — set GOOGLE_CLIENT_ID/SECRET")
    state = state or secrets.token_urlsafe(16)
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    return f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}", state


def exchange_code(code: str) -> dict:
    """Exchange auth code for tokens via google-auth-oauthlib."""
    from google_auth_oauthlib.flow import Flow

    flow = Flow.from_client_config(
        {
            "web": {
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": [settings.google_redirect_uri],
            }
        },
        scopes=SCOPES,
    )
    flow.redirect_uri = settings.google_redirect_uri
    flow.fetch_token(code=code)
    creds = flow.credentials
    # id_token contains email if openid scope
    return {
        "refresh_token": creds.refresh_token,
        "access_token": creds.token,
        "expiry": creds.expiry.isoformat() if creds.expiry else None,
        "scopes": " ".join(creds.scopes or SCOPES),
        "id_token": getattr(creds, "id_token", None),
    }


def get_user_info(access_token: str) -> dict:
    import urllib.request
    import json

    req = urllib.request.Request(
        "https://www.googleapis.com/oauth2/v2/userinfo",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read().decode())
        return {
            "user_id": data.get("id", ""),
            "email": data.get("email", ""),
            "name": data.get("name", ""),
        }


def drive_status_for_user(user_id: str, email: str) -> dict:
    return {
        "connected": True,
        "user_id": user_id,
        "email": email,
        "scopes": SCOPES,
        # no tokens
    }
