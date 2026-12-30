"""Gmail sync orchestrator — initial (batched) + History incremental + recovery.

Notifications enqueue Celery tasks; nothing expensive runs in HTTP handlers.
History expiry (404) -> full reconciliation for that user.
"""

import logging

from app.core.database import SessionLocal
from app.models.gmail import GmailConnection, GmailSyncState
from app.services.gmail_service import ensure_watch, get_gmail_service, list_history

log = logging.getLogger(__name__)


def initial_sync(user_id: str, max_messages: int = 500) -> dict:
    """Enqueue batched fetch/index for existing mail (resumable via content_hash skip)."""
    from app.tasks.gmail_jobs import fetch_and_index_message_task

    service = get_gmail_service(user_id)
    ids, token = [], None
    while len(ids) < max_messages:
        resp = service.users().messages().list(userId="me", pageToken=token, maxResults=100).execute()
        ids.extend(m["id"] for m in resp.get("messages", []))
        token = resp.get("nextPageToken")
        if not token:
            break
    for mid in ids[:max_messages]:
        fetch_and_index_message_task.delay(user_id, mid)
    with SessionLocal() as s:
        st = s.query(GmailSyncState).filter_by(user_id=user_id).one_or_none()
        if st is None:
            st = GmailSyncState(user_id=user_id); s.add(st)
        try:
            prof = service.users().getProfile(userId="me").execute()
            st.history_id = str(prof.get("historyId", st.history_id or ""))
        except Exception:
            pass
        from datetime import UTC, datetime

        st.last_initial_sync_at = datetime.now(UTC)
        s.commit()
    return {"enqueued": min(len(ids), max_messages), "user_id": user_id}


def incremental_sync(user_id: str) -> dict:
    """History-based sync; on cursor expiry falls back to initial_sync."""
    from app.services.gmail_service import parse_message  # noqa
    from app.tasks.gmail_jobs import delete_indexed_message_task, fetch_and_index_message_task

    with SessionLocal() as s:
        st = s.query(GmailSyncState).filter_by(user_id=user_id).one_or_none()
        if st is None or not st.history_id:
            return initial_sync(user_id)
        start = st.history_id
    try:
        result = list_history(user_id, start)
    except Exception as exc:
        if "404" in str(exc) or "history" in str(exc).lower():
            log.warning("Gmail history cursor expired for %s — full resync", user_id[:8])
            return {"recovered_via_initial": True, **initial_sync(user_id)}
        raise
    added = deleted = 0
    seen = set()
    for h in result["history"]:
        for m in h.get("messagesAdded", []):
            mid = m.get("message", {}).get("id")
            if mid and mid not in seen:
                seen.add(mid); fetch_and_index_message_task.delay(user_id, mid); added += 1
        for m in h.get("messagesDeleted", []):
            mid = m.get("message", {}).get("id")
            if mid:
                delete_indexed_message_task.delay(user_id, mid); deleted += 1
        # label changes re-index the message (labels/body may have changed)
        for m in h.get("labelsAdded", []) + h.get("labelsRemoved", []):
            mid = m.get("message", {}).get("id")
            if mid and mid not in seen:
                seen.add(mid); fetch_and_index_message_task.delay(user_id, mid)
    with SessionLocal() as s:
        st = s.query(GmailSyncState).filter_by(user_id=user_id).one_or_none()
        if st:
            st.history_id = str(result.get("history_id") or st.history_id)
            from datetime import UTC, datetime

            st.last_sync_at = datetime.now(UTC); s.commit()
    return {"added": added, "deleted": deleted, "history_id": result.get("history_id")}


def reconcile_all_users() -> dict:
    with SessionLocal() as s:
        conns = s.query(GmailConnection).all()
        user_ids = [c.user_id for c in conns]
    out = {}
    for uid in user_ids:
        try:
            out[uid] = incremental_sync(uid)
        except Exception as exc:
            out[uid] = {"error": str(exc)[:300]}
    return out


def renew_all_watches() -> dict:
    with SessionLocal() as s:
        user_ids = [c.user_id for c in s.query(GmailConnection).all()]
    return {uid: ensure_watch(uid) for uid in user_ids}
