"""Drive indexing — per-user, idempotent, background-friendly, no LLM.

Pipeline: download → hash → extract (drive_extract) → chunk → embed → pgvector.
Reuses chunk/embed/storage patterns from local indexing.
"""

import hashlib
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.models.drive import DriveDocument, DriveDocumentChunk
from app.services.chunk import chunk_segments
from app.services.drive_extract import extract_drive_file, is_drive_supported, export_mime_for_google
from app.services.embeddings import EmbeddingProvider

EMBED_BATCH_SIZE = 32


def _now() -> datetime:
    return datetime.now(UTC)


def _hash_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _hash_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for blk in iter(lambda: f.read(64 * 1024), b""):
            h.update(blk)
    return h.hexdigest()


def embed_chunks(provider: EmbeddingProvider, chunks) -> list[list[float]]:
    vectors: list[list[float]] = []
    for start in range(0, len(chunks), EMBED_BATCH_SIZE):
        batch = chunks[start : start + EMBED_BATCH_SIZE]
        vectors.extend(provider.embed_documents([c.content for c in batch]))
    if len(vectors) != len(chunks):
        raise ValueError(f"Embedding count mismatch: {len(vectors)} != {len(chunks)}")
    return vectors


def index_drive_file_from_path(
    session: Session,
    user_id: str,
    drive_id: str,
    name: str,
    mime_type: str,
    modified_time: datetime | None,
    web_view_link: str | None,
    file_path: Path,
    provider: EmbeddingProvider,
) -> str:
    """Idempotent indexing from a local file path (downloaded/exported Drive file).

    Returns 'indexed' | 'skipped'. Raises on failure (caller handles failed status).
    Duplicate prevention via content_hash; per-user isolation via user_id+drive_id.
    """
    content_hash = _hash_file(file_path)
    doc = session.query(DriveDocument).filter_by(user_id=user_id, drive_id=drive_id).one_or_none()
    if doc and doc.content_hash == content_hash and doc.indexing_status == "indexed":
        return "skipped"
    if doc is None:
        doc = DriveDocument(user_id=user_id, drive_id=drive_id, name=name, mime_type=mime_type)
        session.add(doc)
        session.flush()

    # If same content_hash exists for another drive_id of same user, we could reuse chunks
    # For stage4 we re-embed (dedup optimization for future); keep per-doc store.

    if not is_drive_supported(mime_type) and not mime_type.startswith("text/") and file_path.suffix.lower() not in {".txt", ".md", ".pdf", ".docx", ".pptx", ".xlsx", ".csv"}:
        # Still try extract — will raise FileServiceError if unsupported
        pass

    segments = extract_drive_file(file_path)
    if not segments:
        raise ValueError("No extractable text")

    chunks = chunk_segments(segments)
    if not chunks:
        raise ValueError("No chunks produced")

    vectors = embed_chunks(provider, chunks)

    # Atomic replace: delete old chunks, insert new
    session.query(DriveDocumentChunk).filter_by(document_id=doc.id).delete()
    session.add_all(
        DriveDocumentChunk(
            document_id=doc.id,
            chunk_index=ch.chunk_index,
            content=ch.content,
            page_number=ch.page_number,
            section=ch.section,
            token_count=ch.token_count,
            embedding_model=provider.model,
            embedding=vec,
        )
        for ch, vec in zip(chunks, vectors, strict=True)
    )

    doc.name = name
    doc.mime_type = mime_type
    doc.size_bytes = file_path.stat().st_size
    doc.content_hash = content_hash
    doc.modified_time = modified_time
    doc.web_view_link = web_view_link
    doc.indexing_status = "indexed"
    doc.error_message = None
    doc.last_indexed_at = _now()
    session.commit()
    return "indexed"


def mark_drive_failed(session: Session, user_id: str, drive_id: str, name: str, mime_type: str, error: str):
    doc = session.query(DriveDocument).filter_by(user_id=user_id, drive_id=drive_id).one_or_none()
    if doc is None:
        doc = DriveDocument(user_id=user_id, drive_id=drive_id, name=name, mime_type=mime_type)
        session.add(doc)
    doc.name = name
    doc.mime_type = mime_type
    doc.indexing_status = "failed"
    doc.error_message = error[:500]
    session.commit()


def mark_drive_deleted(session: Session, user_id: str, drive_id: str):
    doc = session.query(DriveDocument).filter_by(user_id=user_id, drive_id=drive_id).one_or_none()
    if doc:
        session.delete(doc)
        session.commit()


def get_drive_status_summary(session: Session, user_id: str) -> dict:
    from sqlalchemy import func

    total = session.query(DriveDocument).filter_by(user_id=user_id).count()
    indexed = session.query(DriveDocument).filter_by(user_id=user_id, indexing_status="indexed").count()
    pending = session.query(DriveDocument).filter_by(user_id=user_id, indexing_status="pending").count()
    failed = session.query(DriveDocument).filter_by(user_id=user_id, indexing_status="failed").count()
    return {"user_id": user_id, "total": total, "indexed": indexed, "pending": pending, "failed": failed}
