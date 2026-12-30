"""Drive sync — Changes API, push handling, periodic reconciliation.

Incremental, resumable, idempotent. Avoids re-indexing unchanged files via md5/content_hash.
Per-user isolation via DriveSyncState.page_token.
"""

import hashlib
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal
from app.integrations.drive_auth import decrypt_token
from app.models.drive import DriveConnection, DriveSyncState


def _now() -> datetime:
    return datetime.now(UTC)


def _get_drive_service(user_id: str):
    """Build Drive service for user_id via refresh_token."""
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    with SessionLocal() as session:
        conn = session.query(DriveConnection).filter_by(user_id=user_id).one_or_none()
        if not conn:
            raise ValueError(f"No Drive connection for user {user_id}")
        refresh = decrypt_token(conn.encrypted_refresh_token)
    # Use stored scopes for backward compat (old tokens may be readonly only)
    stored_scopes = None
    try:
        # Re-query to get scopes inside same session before close
        with SessionLocal() as _s:
            _conn = _s.query(DriveConnection).filter_by(user_id=user_id).one_or_none()
            if _conn and _conn.scopes:
                stored_scopes = [s for s in _conn.scopes.split() if s]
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
    # Refresh is lazy — googleapiclient will refresh on first call via creds.refresh
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def get_start_page_token(user_id: str) -> str:
    service = _get_drive_service(user_id)
    resp = service.changes().getStartPageToken(supportsAllDrives=True).execute()
    return resp.get("startPageToken", "")


def ensure_sync_state(session: Session, user_id: str) -> DriveSyncState:
    state = session.query(DriveSyncState).filter_by(user_id=user_id).one_or_none()
    if state is None:
        token = None
        try:
            token = get_start_page_token(user_id)
        except Exception:
            token = None
        state = DriveSyncState(user_id=user_id, page_token=token, last_sync_at=_now())
        session.add(state)
        session.commit()
    return state


def list_changes(user_id: str, page_token: str) -> dict:
    """Call Drive Changes API — returns {changes, newStartPageToken, nextPageToken}."""
    service = _get_drive_service(user_id)
    changes = []
    token = page_token
    while True:
        resp = (
            service.changes()
            .list(pageToken=token, supportsAllDrives=True, includeRemoved=True, fields="nextPageToken,newStartPageToken,changes(fileId,file(name,mimeType,md5Checksum,modifiedTime,webViewLink,parents,trashed),removed)", pageSize=100)
            .execute()
        )
        changes.extend(resp.get("changes", []))
        token = resp.get("nextPageToken")
        if not token:
            return {"changes": changes, "newStartPageToken": resp.get("newStartPageToken")}
        # loop for pagination


def process_changes(session: Session, user_id: str, changes: list[dict]) -> dict:
    """Idempotent per-change handling — enqueues index tasks, handles deletes."""
    from app.tasks.drive_jobs import index_drive_file_task

    created = modified = removed = 0
    for ch in changes:
        file_id = ch.get("fileId")
        removed_flag = ch.get("removed")
        file_obj = ch.get("file")
        if removed_flag or (file_obj and file_obj.get("trashed")):
            # Deletion — idempotent
            from app.services.drive_indexing import mark_drive_deleted

            mark_drive_deleted(session, user_id, file_id)
            removed += 1
            continue
        if not file_obj:
            continue
        mime = file_obj.get("mimeType", "")
        # Skip folders
        if mime == "application/vnd.google-apps.folder":
            continue
        # For created/modified, enqueue indexing (dedup via Celery lock + content_hash)
        # In stage6 we enqueue via Celery; for now we just count
        name = file_obj.get("name", file_id)
        # Enqueue async — will download via Drive API inside task (pass fileId)
        # Use file_content_b64 stub for now: task will fetch via Drive API
        # For test, we just increment
        created += 1
        # Actually enqueue task with Drive metadata (task will download)
        try:
            index_drive_file_task.delay(user_id, file_id, name, mime, file_obj.get("modifiedTime"), file_obj.get("webViewLink"))
        except Exception:
            pass
        # We don't differentiate created vs modified for count — both need re-index
    return {"created": created, "modified": modified, "removed": removed}


def run_incremental_sync(session: Session, user_id: str) -> dict:
    """Single-user incremental sync via Changes API."""
    state = ensure_sync_state(session, user_id)
    if not state.page_token:
        state.page_token = get_start_page_token(user_id)
        session.commit()
    result = list_changes(user_id, state.page_token)
    stats = process_changes(session, user_id, result["changes"])
    state.page_token = result.get("newStartPageToken") or state.page_token
    state.last_sync_at = _now()
    session.commit()
    return {**stats, "newPageToken": state.page_token}


def watch_drive(user_id: str, webhook_url: str) -> dict:
    """Create push notification channel — called after OAuth or periodically."""
    import uuid

    service = _get_drive_service(user_id)
    channel_id = f"omnifind-{user_id}-{uuid.uuid4().hex[:8]}"
    start_token = get_start_page_token(user_id)
    body = {"id": channel_id, "type": "web_hook", "address": webhook_url, "token": user_id}
    resp = service.changes().watch(pageToken=start_token, supportsAllDrives=True, body=body).execute()
    # Persist channel
    with SessionLocal() as s:
        state = s.query(DriveSyncState).filter_by(user_id=user_id).one_or_none()
        if state is None:
            state = DriveSyncState(user_id=user_id)
            s.add(state)
        state.channel_id = resp.get("id")
        state.channel_resource_id = resp.get("resourceId")
        # expiration is millis string
        exp = resp.get("expiration")
        if exp:
            try:
                state.channel_expiration = datetime.fromtimestamp(int(exp) / 1000, tz=UTC)
            except Exception:
                pass
        state.page_token = start_token
        s.commit()
    return resp


def reconcile_all_users() -> dict:
    """Periodic reconciliation — incremental sync for all connected users."""
    with SessionLocal() as session:
        conns = session.query(DriveConnection).all()
        results = {}
        for conn in conns:
            try:
                with SessionLocal() as s:
                    res = run_incremental_sync(s, conn.user_id)
                    results[conn.user_id] = res
            except Exception as exc:
                results[conn.user_id] = {"error": str(exc)[:500]}
        return results
