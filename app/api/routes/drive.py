"""Drive OAuth + status — multi-user, encrypted refresh tokens."""

import secrets
from fastapi import APIRouter, Request, Depends, HTTPException
from fastapi.responses import RedirectResponse

from app.core.config import settings
from app.core.database import init_db, SessionLocal
from app.integrations.drive_auth import get_auth_url, exchange_code, get_user_info, encrypt_token, drive_status_for_user
from app.models.drive import DriveConnection
from app.integrations.drive_mcp import check_drive_connection

router = APIRouter(prefix="/drive", tags=["drive"])

# In-memory state store for demo — use Redis in prod (omitted for stage1 simplicity)
_state_store: dict[str, str] = {}


@router.get("/auth/url")
def drive_auth_url():
    if not settings.drive_has_oauth:
        raise HTTPException(status_code=400, detail="Google OAuth not configured — set GOOGLE_CLIENT_ID/SECRET")
    url, state = get_auth_url()
    _state_store[state] = "pending"
    return {"auth_url": url, "state": state}


@router.get("/auth/callback")
def drive_auth_callback(code: str = "", state: str = "", error: str | None = None):
    if error:
        raise HTTPException(status_code=400, detail=error)
    if state not in _state_store:
        raise HTTPException(status_code=400, detail="Invalid state")
    _state_store.pop(state, None)
    if not code:
        raise HTTPException(status_code=400, detail="Missing code")
    tokens = exchange_code(code)
    refresh = tokens.get("refresh_token")
    if not refresh:
        raise HTTPException(status_code=400, detail="No refresh_token — ensure prompt=consent and drive scopes")
    user = get_user_info(tokens["access_token"])
    if not user["user_id"]:
        raise HTTPException(status_code=400, detail="Could not resolve user info")
    init_db()
    with SessionLocal() as session:
        conn = session.query(DriveConnection).filter_by(user_id=user["user_id"]).one_or_none()
        if conn is None:
            conn = DriveConnection(user_id=user["user_id"], email=user["email"], display_name=user.get("name"))
            session.add(conn)
        conn.email = user["email"]
        conn.display_name = user.get("name")
        conn.encrypted_refresh_token = encrypt_token(refresh)
        conn.scopes = tokens.get("scopes", "")
        session.commit()
        return {"connected": True, "user_id": user["user_id"], "email": user["email"]}


@router.get("/connections")
def drive_connections():
    try:
        init_db()
        with SessionLocal() as session:
            conns = session.query(DriveConnection).all()
            return [{"user_id": c.user_id, "email": c.email, "display_name": c.display_name, "scopes": c.scopes} for c in conns]
    except Exception:
        return []


@router.get("/status")
async def drive_status():
    users = []
    try:
        init_db()
        with SessionLocal() as session:
            conns = session.query(DriveConnection).all()
            users = [{"user_id": c.user_id, "email": c.email} for c in conns]
    except Exception:
        users = []
    mcp = await check_drive_connection(timeout=5)
    return {
        "configured": settings.drive_has_oauth,
        "connection_count": len(users),
        "users": users,
        "mcp": mcp,
        # never expose tokens
    }


@router.post("/webhook")
async def drive_webhook(request: Request):
    """Push notification endpoint — stage6 will process channel notifications."""
    # Google sends X-Goog-Channel-ID, X-Goog-Resource-State, X-Goog-Resource-ID
    headers = dict(request.headers)
    body = await request.body()
    # For stage1 just acknowledge
    return {"received": True, "headers": {k: v for k, v in headers.items() if k.lower().startswith("x-goog")}, "len": len(body)}


@router.get("/auth/user")
def drive_auth_user_info(email: str = ""):
    try:
        init_db()
        with SessionLocal() as session:
            q = session.query(DriveConnection)
            if email:
                q = q.filter(DriveConnection.email == email)
            conns = q.all()
            return [{"user_id": c.user_id, "email": c.email} for c in conns]
    except Exception:
        return []
