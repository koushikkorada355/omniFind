"""Gmail direct-API service — indexing/watch/history + undo-send (MCP is agent-facing).

Gmail MCP does not expose watch/History; those use Gmail API directly here.
Email bodies/attachments are UNTRUSTED: never executed, only extracted/chunked.
"""

import base64
import hashlib
import json
import logging
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal

log = logging.getLogger(__name__)
MAX_ATTACHMENT_BYTES = settings.gmail_max_attachment_mb * 1024 * 1024


def _now():
    return datetime.now(UTC)


def get_gmail_service(user_id: str):
    """Build Gmail API service for user_id via encrypted refresh_token (per-user)."""
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    from app.integrations.gmail_auth import SCOPES, decrypt_token
    from app.models.gmail import GmailConnection

    with SessionLocal() as session:
        conn = session.query(GmailConnection).filter_by(user_id=user_id).one_or_none()
        if not conn:
            raise ValueError(f"No Gmail connection for user {user_id}")
        refresh = decrypt_token(conn.encrypted_refresh_token)
        stored = [s for s in (conn.scopes or "").split() if s] or SCOPES
    creds = Credentials(None, refresh_token=refresh, client_id=settings.gmail_effective_client_id,
                        client_secret=settings.gmail_effective_client_secret,
                        token_uri="https://oauth2.googleapis.com/token", scopes=stored)
    return build("gmail", "v1", credentials=creds, cache_discovery=False)


def _decode_b64(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def parse_message(msg: dict) -> dict:
    """Parse Gmail API message (format=full) -> normalized dict. Bodies are untrusted text."""
    payload = msg.get("payload", {}) or {}
    headers = {h.get("name", "").lower(): h.get("value", "") for h in payload.get("headers", [])}
    body_text, attachments = "", []

    def walk(part):
        nonlocal body_text
        mime = part.get("mimeType", "")
        body = part.get("body", {}) or {}
        if body.get("data") and mime.startswith("text/plain") and not body_text:
            try:
                body_text = _decode_b64(body["data"]).decode("utf-8", errors="replace")
            except Exception:
                pass
        if body.get("attachmentId"):
            attachments.append({"attachment_id": body["attachmentId"], "filename": part.get("filename"),
                                "mime_type": mime, "size_bytes": body.get("size", 0)})
        for sub in part.get("parts", []) or []:
            walk(sub)

    walk(payload)
    if not body_text and payload.get("body", {}).get("data"):
        try:
            body_text = _decode_b64(payload["body"]["data"]).decode("utf-8", errors="replace")
        except Exception:
            pass
    internal = msg.get("internalDate")
    received = None
    if internal:
        try:
            received = datetime.fromtimestamp(int(internal) / 1000, tz=UTC)
        except Exception:
            pass
    return {
        "message_id": msg.get("id"), "thread_id": msg.get("threadId"),
        "subject": headers.get("subject"), "sender": headers.get("from"),
        "recipients": [headers.get("to", "")], "snippet": msg.get("snippet", ""),
        "labels": msg.get("labelIds", []), "received_at": received,
        "history_id": str(msg.get("historyId", "")), "body_text": body_text[:200000],
        "attachments": attachments,
    }


def index_message(session: Session, user_id: str, parsed: dict, provider) -> str:
    """Idempotent index: hash-skip, chunk body+attachment refs, embed, pgvector. Returns indexed|skipped."""
    from app.models.gmail import GmailAttachment, GmailChunk, GmailMessage
    from app.services.chunk import chunk_segments
    from app.services.extract import Segment

    content_hash = hashlib.sha256((parsed.get("body_text", "") + parsed.get("subject", "")).encode()).hexdigest()
    doc = session.query(GmailMessage).filter_by(user_id=user_id, message_id=parsed["message_id"]).one_or_none()
    if doc and doc.content_hash == content_hash and doc.indexing_status == "indexed":
        return "skipped"
    if doc is None:
        doc = GmailMessage(user_id=user_id, message_id=parsed["message_id"], thread_id=parsed["thread_id"] or "")
        session.add(doc)
        session.flush()
    doc.thread_id = parsed["thread_id"] or doc.thread_id
    doc.subject, doc.sender = parsed.get("subject"), parsed.get("sender")
    doc.recipients = json.dumps(parsed.get("recipients", []))
    doc.snippet, doc.labels = parsed.get("snippet"), json.dumps(parsed.get("labels", []))
    doc.received_at, doc.history_id, doc.content_hash = parsed.get("received_at"), parsed.get("history_id"), content_hash

    # Attachments metadata only here; content extraction is a separate Celery task (large files don't block)
    session.query(GmailAttachment).filter_by(message_pk=doc.id).delete()
    for a in parsed.get("attachments", []):
        session.add(GmailAttachment(message_pk=doc.id, attachment_id=a["attachment_id"], filename=a.get("filename"),
                                    mime_type=a.get("mime_type"), size_bytes=a.get("size_bytes"),
                                    extraction_status="pending" if (a.get("size_bytes") or 0) <= MAX_ATTACHMENT_BYTES else "skipped_too_large"))

    text = (parsed.get("subject", "") + "\n" + parsed.get("body_text", "")).strip()
    if not text:
        doc.indexing_status, doc.error_message = "failed", "No extractable text"
        session.commit()
        return "failed"
    chunks = chunk_segments([Segment(text=text, page_number=None, section=parsed.get("subject"))])
    vectors = []
    for i in range(0, len(chunks), 32):
        vectors.extend(provider.embed_documents([c.content for c in chunks[i:i + 32]]))
    session.query(GmailChunk).filter_by(message_pk=doc.id).delete()
    session.add_all(GmailChunk(message_pk=doc.id, chunk_index=c.chunk_index, content=c.content, source="body",
                                token_count=c.token_count, embedding_model=provider.model, embedding=v)
                    for c, v in zip(chunks, vectors, strict=True))
    doc.indexing_status, doc.error_message, doc.last_indexed_at = "indexed", None, _now()
    session.commit()
    return "indexed"


def extract_attachment_text(user_id: str, message_id: str, attachment_id: str, filename: str | None, mime_type: str | None) -> str:
    """Download one attachment (size-capped) and extract text via existing drive_extract. Returns text or ''."""
    service = get_gmail_service(user_id)
    att = service.users().messages().attachments().get(userId="me", messageId=message_id, id=attachment_id).execute()
    data = att.get("data", "")
    raw = _decode_b64(data) if data else b""
    if len(raw) > MAX_ATTACHMENT_BYTES:
        raise ValueError(f"Attachment exceeds {settings.gmail_max_attachment_mb}MB limit")
    suffix = Path(filename or "file.bin").suffix or ".bin"
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / f"att{suffix}"
        p.write_bytes(raw)
        try:
            from app.services.drive_extract import extract_drive_file

            segs = extract_drive_file(p)
            return "\n".join(s.text for s in segs)[:200000]
        except Exception:
            # TXT/CSV fallback
            if suffix.lower() in {".txt", ".csv", ".md"}:
                return raw.decode("utf-8", errors="replace")[:200000]
            return ""


# --- Watch / History (Gmail API direct, not MCP) ---

def ensure_watch(user_id: str) -> dict:
    if not settings.gmail_pubsub_topic:
        return {"watching": False, "error": "GMAIL_PUBSUB_TOPIC not set — watch disabled, periodic sync still runs"}
    service = get_gmail_service(user_id)
    resp = service.users().watch(userId="me", body={"topicName": settings.gmail_pubsub_topic, "labelIds": ["INBOX"]}).execute()
    with SessionLocal() as s:
        from app.models.gmail import GmailSyncState

        st = s.query(GmailSyncState).filter_by(user_id=user_id).one_or_none()
        if st is None:
            st = GmailSyncState(user_id=user_id)
            s.add(st)
        st.history_id = str(resp.get("historyId", st.history_id or ""))
        exp = resp.get("expiration")
        if exp:
            try:
                st.watch_expiration = datetime.fromtimestamp(int(exp) / 1000, tz=UTC)
            except Exception:
                pass
        s.commit()
    return {"watching": True, "history_id": resp.get("historyId"), "expiration": resp.get("expiration")}


def list_history(user_id: str, start_history_id: str) -> dict:
    service = get_gmail_service(user_id)
    changes, token = [], None
    while True:
        resp = service.users().history().list(userId="me", startHistoryId=start_history_id, pageToken=token, maxResults=settings.gmail_history_page_size).execute()
        changes.extend(resp.get("history", []))
        token = resp.get("nextPageToken")
        if not token:
            return {"history": changes, "history_id": resp.get("historyId")}
