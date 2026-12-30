"""Gmail Celery tasks — reuse existing broker/workers. Idempotent, retry w/ backoff."""

import logging

from app.core.celery import celery_app
from app.core.database import SessionLocal, init_db

log = logging.getLogger(__name__)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=30)
def fetch_and_index_message_task(self, user_id: str, message_id: str):
    """Fetch one message via Gmail API, parse, index body. Attachments indexed separately."""
    try:
        init_db()
        from app.services.embeddings import get_embedding_provider
        from app.services.gmail_service import get_gmail_service, index_message, parse_message

        service = get_gmail_service(user_id)
        msg = service.users().messages().get(userId="me", id=message_id, format="full").execute()
        parsed = parse_message(msg)
        with SessionLocal() as s:
            result = index_message(s, user_id, parsed, get_embedding_provider())
        # Enqueue attachment extraction separately so large files don't block mail flow
        for a in parsed.get("attachments", []):
            extract_attachment_task.delay(user_id, message_id, a["attachment_id"], a.get("filename"), a.get("mime_type"))
        return {"message_id": message_id, "result": result}
    except Exception as exc:
        log.warning("gmail fetch/index failed %s: %s", message_id, type(exc).__name__)
        raise self.retry(exc=exc, countdown=30 * (2 ** self.request.retries))


@celery_app.task(bind=True, max_retries=2, default_retry_delay=60)
def extract_attachment_task(self, user_id: str, message_id: str, attachment_id: str, filename=None, mime_type=None):
    """Download+extract one attachment, chunk+embed as source=attachment:<filename>."""
    try:
        init_db()
        from sqlalchemy import text

        from app.models.gmail import GmailAttachment, GmailChunk, GmailMessage
        from app.services.chunk import chunk_segments
        from app.services.embeddings import get_embedding_provider
        from app.services.extract import Segment
        from app.services.gmail_service import extract_attachment_text

        text_content = extract_attachment_text(user_id, message_id, attachment_id, filename, mime_type)
        with SessionLocal() as s:
            doc = s.query(GmailMessage).filter_by(user_id=user_id, message_id=message_id).one_or_none()
            if doc is None:
                return {"skipped": "message not indexed yet"}
            att = s.query(GmailAttachment).filter_by(message_pk=doc.id, attachment_id=attachment_id).one_or_none()
            if not text_content:
                if att:
                    att.extraction_status = "no_text"; s.commit()
                return {"attachment_id": attachment_id, "result": "no_text"}
            chunks = chunk_segments([Segment(text=text_content, page_number=None, section=filename)])
            provider = get_embedding_provider()
            vectors = provider.embed_documents([c.content for c in chunks])
            base = s.query(GmailChunk).filter_by(message_pk=doc.id).count()
            s.add_all(GmailChunk(message_pk=doc.id, chunk_index=base + i, content=c.content,
                                 source=f"attachment:{filename}", token_count=c.token_count,
                                 embedding_model=provider.model, embedding=v)
                      for i, (c, v) in enumerate(zip(chunks, vectors, strict=True)))
            if att:
                att.extraction_status = "indexed"
                import hashlib

                att.content_hash = hashlib.sha256(text_content.encode()).hexdigest()
            s.commit()
        return {"attachment_id": attachment_id, "result": "indexed"}
    except Exception as exc:
        raise self.retry(exc=exc, countdown=60 * (2 ** self.request.retries))


@celery_app.task
def delete_indexed_message_task(user_id: str, message_id: str):
    init_db()
    from app.models.gmail import GmailMessage

    with SessionLocal() as s:
        doc = s.query(GmailMessage).filter_by(user_id=user_id, message_id=message_id).one_or_none()
        if doc:
            s.delete(doc); s.commit()
    return {"deleted": message_id}


@celery_app.task
def initial_gmail_sync_task(user_id: str, max_messages: int = 500):
    from app.services.gmail_sync import initial_sync

    return initial_sync(user_id, max_messages)


@celery_app.task
def incremental_gmail_sync_task(user_id: str):
    from app.services.gmail_sync import incremental_sync

    return incremental_sync(user_id)


@celery_app.task
def periodic_gmail_reconciliation():
    from app.services.gmail_sync import reconcile_all_users

    return reconcile_all_users()


@celery_app.task
def renew_gmail_watches_task():
    from app.services.gmail_sync import renew_all_watches

    return renew_all_watches()


@celery_app.task(bind=True)
def send_gmail_with_undo_task(self, user_id: str, to: str, subject: str, body: str):
    """Actual send for Undo-Send: scheduled with countdown=gmail_undo_send_seconds.
    Cancel via celery_app.control.revoke(task_id) before it runs. Once executed,
    the email is delivered and CANNOT be recalled (stated in agent instruction).
    Sends via Gmail API directly (MCP send has no undo window)."""
    import base64
    from email.message import EmailMessage

    from app.services.gmail_service import get_gmail_service

    msg = EmailMessage()
    msg["To"], msg["Subject"] = to, subject
    msg.set_content(body)
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    service = get_gmail_service(user_id)
    sent = service.users().messages().send(userId="me", body={"raw": raw}).execute()
    return {"sent": True, "message_id": sent.get("id")}
