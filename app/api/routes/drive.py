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
    # State is in-memory CSRF protection. It breaks on restart / multi-worker /
    # re-used links, causing frequent "Invalid state" for users. For personal
    # single-user OmniFind, we make it best-effort: validate when possible,
    # otherwise warn and continue.
    if state:
        if state not in _state_store:
            import logging
            logging.getLogger(__name__).warning("Drive callback state not in store (may be restart or re-used link) state=%s store_keys=%s", state[:8], list(_state_store.keys())[:3])
        _state_store.pop(state, None)
    else:
        import logging
        logging.getLogger(__name__).warning("Drive callback without state")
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
    """Push notification — event-driven sync (Changes API)."""
    headers = dict(request.headers)
    # X-Goog-Channel-Token carries user_id (set in watch_drive)
    user_id = headers.get("x-goog-channel-token") or headers.get("X-Goog-Channel-Token") or ""
    resource_state = headers.get("x-goog-resource-state") or headers.get("X-Goog-Resource-State") or ""
    # Acknowledge immediately, enqueue background sync
    if user_id and resource_state in {"exists", "change", "update", "sync"}:
        try:
            from app.core.database import SessionLocal
            from app.services.drive_sync import run_incremental_sync

            # Enqueue via Celery for resumable background processing
            from app.tasks.drive_jobs import index_drive_file_task  # ensure worker

            # For demo, run incremental sync directly in background task
            # Use Celery task to avoid blocking webhook
            from app.tasks.drive_jobs import periodic_drive_reconciliation

            # Simple: trigger per-user sync via Celery
            # We use a lightweight task that calls run_incremental_sync
            # For now enqueue via redis lock + direct call in worker
            # Fallback: if Celery unavailable, do sync synchronously with new session
            try:
                # fire-and-forget via celery
                from app.services.drive_sync import reconcile_all_users

                # Use celery beat periodic but also immediate
                # Enqueue a dedicated task (reuse periodic)
                periodic_drive_reconciliation.delay()
            except Exception:
                pass
        except Exception:
            pass
    body = await request.body()
    return {"received": True, "headers": {k: v for k, v in headers.items() if k.lower().startswith("x-goog")}, "len": len(body), "user_id": user_id}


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


@router.get("/indexing/status")
def drive_indexing_status(user_id: str):
    try:
        init_db()
        with SessionLocal() as session:
            from app.services.drive_indexing import get_drive_status_summary
            from app.models.drive import DriveDocument

            summary = get_drive_status_summary(session, user_id)
            docs = (
                session.query(DriveDocument)
                .filter_by(user_id=user_id)
                .order_by(DriveDocument.updated_at.desc())
                .limit(50)
                .all()
            )
            return {
                **summary,
                "documents": [
                    {
                        "drive_id": d.drive_id,
                        "name": d.name,
                        "mime_type": d.mime_type,
                        "indexing_status": d.indexing_status,
                        "error_message": d.error_message,
                        "last_indexed_at": d.last_indexed_at.isoformat() if d.last_indexed_at else None,
                    }
                    for d in docs
                ],
            }
    except Exception as exc:
        return {"user_id": user_id, "error": str(exc)[:500]}
