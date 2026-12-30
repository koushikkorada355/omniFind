"""Gmail OAuth/status/PubSub/search API — tokens never exposed."""

import base64
import json
import logging

from fastapi import APIRouter, HTTPException, Query, Request

from app.core.config import settings
from app.core.database import SessionLocal, init_db

log = logging.getLogger(__name__)
router = APIRouter(prefix="/gmail", tags=["gmail"])
_state_store: dict[str, str] = {}


@router.get("/auth/url")
def gmail_auth_url():
    if not settings.gmail_has_oauth:
        raise HTTPException(400, "Gmail OAuth not configured — set GMAIL_CLIENT_ID/SECRET (or GOOGLE_*)")
    from app.integrations.gmail_auth import get_auth_url

    url, state = get_auth_url()
    _state_store[state] = "pending"
    return {"auth_url": url, "state": state}


@router.get("/auth/callback")
def gmail_auth_callback(code: str = "", state: str = "", error: str | None = None):
    if error:
        raise HTTPException(400, error)
    if state:
        if state not in _state_store:
            log.warning("Gmail callback state not in store (restart/reused link) — continuing (best-effort CSRF)")
        _state_store.pop(state, None)
    if not code:
        raise HTTPException(400, "Missing code")
    from app.integrations.gmail_auth import encrypt_token, exchange_code, get_user_info
    from app.models.gmail import GmailConnection

    tokens = exchange_code(code)
    if not tokens.get("refresh_token"):
        raise HTTPException(400, "No refresh_token — ensure access_type=offline + prompt=consent")
    user = get_user_info(tokens["access_token"])
    if not user["user_id"]:
        raise HTTPException(400, "Could not resolve user info")
    init_db()
    with SessionLocal() as s:
        conn = s.query(GmailConnection).filter_by(user_id=user["user_id"]).one_or_none()
        if conn is None:
            conn = GmailConnection(user_id=user["user_id"], email=user["email"], display_name=user.get("name"))
            s.add(conn)
        conn.email, conn.display_name = user["email"], user.get("name")
        conn.encrypted_refresh_token = encrypt_token(tokens["refresh_token"])
        conn.scopes = tokens.get("scopes", "")
        s.commit()
    # Kick off batched initial indexing in background (not synchronous)
    try:
        from app.tasks.gmail_jobs import initial_gmail_sync_task

        initial_gmail_sync_task.delay(user["user_id"])
    except Exception:
        pass
    return {"connected": True, "user_id": user["user_id"], "email": user["email"]}


@router.get("/status")
async def gmail_status():
    users = []
    try:
        init_db()
        from app.models.gmail import GmailConnection

        with SessionLocal() as s:
            users = [{"user_id": c.user_id, "email": c.email} for c in s.query(GmailConnection).all()]
    except Exception:
        users = []
    from app.integrations.gmail_mcp import check_gmail_connection

    mcp = await check_gmail_connection(timeout=5)
    return {"configured": settings.gmail_has_oauth, "connection_count": len(users), "users": users, "mcp": mcp}


@router.post("/auth/revoke")
def gmail_revoke(user_id: str):
    from app.integrations.gmail_auth import decrypt_token, revoke_token
    from app.models.gmail import GmailConnection

    init_db()
    with SessionLocal() as s:
        conn = s.query(GmailConnection).filter_by(user_id=user_id).one_or_none()
        if conn is None:
            raise HTTPException(404, "No such Gmail connection")
        try:
            revoke_token(decrypt_token(conn.encrypted_refresh_token))
        except Exception:
            pass
        s.delete(conn)
        s.commit()
    return {"revoked": True, "user_id": user_id}


@router.post("/pubsub")
async def gmail_pubsub(request: Request):
    """Lightweight Pub/Sub push endpoint: decode, dedup-ish, enqueue sync only."""
    body = await request.json()
    msg = body.get("message", {})
    data_b64 = msg.get("data", "")
    try:
        data = json.loads(base64.b64decode(data_b64).decode()) if data_b64 else {}
    except Exception:
        data = {}
    email = data.get("emailAddress", "")
    # Resolve user by email; enqueue incremental sync (History API) in background
    try:
        init_db()
        from app.models.gmail import GmailConnection
        from app.tasks.gmail_jobs import incremental_gmail_sync_task

        with SessionLocal() as s:
            conn = s.query(GmailConnection).filter_by(email=email).one_or_none() if email else s.query(GmailConnection).first()
            if conn:
                incremental_gmail_sync_task.delay(conn.user_id)
    except Exception as exc:
        log.warning("gmail pubsub enqueue failed: %s", type(exc).__name__)
    return {"received": True}  # always 200/204-ish so Pub/Sub doesn't retry-storm


@router.get("/search")
def gmail_search(user_id: str = Query(...), q: str = Query(...), limit: int = 10):
    init_db()
    from app.services.embeddings import get_embedding_provider
    from app.services.gmail_search import hybrid_search_gmail

    with SessionLocal() as s:
        return {"query": q, "results": hybrid_search_gmail(s, user_id, q, get_embedding_provider(), limit)}


@router.get("/indexing/status")
def gmail_indexing_status(user_id: str):
    init_db()
    from app.models.gmail import GmailMessage, GmailSyncState

    with SessionLocal() as s:
        total = s.query(GmailMessage).filter_by(user_id=user_id).count()
        indexed = s.query(GmailMessage).filter_by(user_id=user_id, indexing_status="indexed").count()
        failed = s.query(GmailMessage).filter_by(user_id=user_id, indexing_status="failed").count()
        st = s.query(GmailSyncState).filter_by(user_id=user_id).one_or_none()
        return {"user_id": user_id, "total": total, "indexed": indexed, "failed": failed,
                "history_id": st.history_id if st else None,
                "watch_expiration": st.watch_expiration.isoformat() if st and st.watch_expiration else None,
                "last_sync_at": st.last_sync_at.isoformat() if st and st.last_sync_at else None}
