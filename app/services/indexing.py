"""Workspace indexing service (Step 4D).

Deterministic pipeline: discover -> extract -> chunk -> embed -> store.
Unchanged files (same content hash) are skipped. Each file is committed
separately so job progress is observable and one bad file never blocks
the rest.
"""

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.services.chunk import Chunk, chunk_segments
from app.services.embeddings import EmbeddingProvider
from app.services.extract import extract_file
from app.services.files import discover_files
from app.models import Document, DocumentChunk, IndexingJob
from app.services.workspace import Workspace

EMBED_BATCH_SIZE = 32


def _now() -> datetime:
    return datetime.now(UTC)


def embed_chunks(provider: EmbeddingProvider, chunks: list[Chunk]) -> list[list[float]]:
    vectors: list[list[float]] = []
    for start in range(0, len(chunks), EMBED_BATCH_SIZE):
        batch = chunks[start : start + EMBED_BATCH_SIZE]
        vectors.extend(provider.embed_documents([c.content for c in batch]))
    if len(vectors) != len(chunks):
        raise ValueError(f"Embedding count mismatch: {len(vectors)} != {len(chunks)}")
    return vectors


def plan_reconciliation(existing: list[dict], discovered: list[dict]) -> dict:
    """Pure sync planner: decide moves and deletes before processing files.

    A stale path whose content hash reappears at a new path is a move
    (chunks/embeddings are reused). Remaining stale paths are deletes.
    """
    discovered_paths = {m["path"] for m in discovered}
    existing_paths = {d["path"] for d in existing}
    stale = [d for d in existing if d["path"] not in discovered_paths]
    stale_by_hash: dict[str, list[dict]] = {}
    for doc in stale:
        stale_by_hash.setdefault(doc["content_hash"], []).append(doc)

    moves = []
    for meta in discovered:
        if meta["path"] in existing_paths:
            continue
        candidates = stale_by_hash.get(meta["content_hash"])
        if candidates:
            old = candidates.pop(0)
            moves.append({"old_path": old["path"], "new_path": meta["path"]})

    moved_old = {m["old_path"] for m in moves}
    deletes = [d["path"] for d in stale if d["path"] not in moved_old]
    return {"moves": moves, "deletes": deletes}


def _apply_reconciliation(session: Session, discovered: list[dict], job: IndexingJob) -> None:
    existing = [
        {"path": doc.path, "content_hash": doc.content_hash}
        for doc in session.query(Document).all()
    ]
    plan = plan_reconciliation(existing, discovered)
    by_new_path = {m["path"]: m for m in discovered}

    for move in plan["moves"]:
        doc = session.query(Document).filter_by(path=move["old_path"]).one()
        meta = by_new_path[move["new_path"]]
        doc.path = meta["path"]
        doc.name = meta["name"]
        doc.extension = meta["extension"]
        doc.size_bytes = meta["size_bytes"]
        job.moved_files += 1

    for path in plan["deletes"]:
        doc = session.query(Document).filter_by(path=path).one_or_none()
        if doc is not None:
            session.delete(doc)  # chunks cascade
            job.deleted_files += 1
    session.commit()


def create_indexing_job(session: Session) -> IndexingJob:
    job = IndexingJob(status="pending")
    session.add(job)
    session.commit()
    session.refresh(job)
    return job


def _index_one_file(session: Session, workspace: Workspace, meta: dict, provider) -> str:
    """Returns 'indexed' or 'skipped'; raises on failure."""
    doc = session.query(Document).filter_by(path=meta["path"]).one_or_none()
    if doc and doc.content_hash == meta["content_hash"] and doc.indexing_status == "indexed":
        return "skipped"

    if doc is None:
        doc = Document(path=meta["path"])
        session.add(doc)

    doc.name = meta["name"]
    doc.extension = meta["extension"]
    doc.size_bytes = meta["size_bytes"]
    doc.content_hash = meta["content_hash"]
    session.flush()

    segments = extract_file(workspace.resolve(meta["path"]))
    if not segments:
        raise ValueError("No extractable text")
    chunks = chunk_segments(segments)
    vectors = embed_chunks(provider, chunks)

    session.query(DocumentChunk).filter_by(document_id=doc.id).delete()
    session.add_all(
        DocumentChunk(
            document_id=doc.id,
            chunk_index=chunk.chunk_index,
            content=chunk.content,
            page_number=chunk.page_number,
            section=chunk.section,
            token_count=chunk.token_count,
            embedding_model=provider.model,
            embedding=vector,
        )
        for chunk, vector in zip(chunks, vectors, strict=True)
    )
    doc.indexing_status = "indexed"
    doc.error_message = None
    doc.last_indexed_at = _now()
    session.commit()
    return "indexed"


def run_indexing(session: Session, workspace: Workspace, provider, job: IndexingJob) -> IndexingJob:
    job.status = "running"
    job.started_at = _now()
    session.commit()

    try:
        files = discover_files(workspace)
        job.total_files = len(files)
        session.commit()
        _apply_reconciliation(session, files, job)

        for meta in files:
            try:
                outcome = _index_one_file(session, workspace, meta, provider)
                if outcome == "indexed":
                    job.indexed_files += 1
                else:
                    job.skipped_files += 1
            except Exception as exc:
                session.rollback()
                doc = session.query(Document).filter_by(path=meta["path"]).one_or_none()
                if doc is None:
                    doc = Document(
                        path=meta["path"],
                        name=meta["name"],
                        extension=meta["extension"],
                        size_bytes=meta["size_bytes"],
                        content_hash=meta["content_hash"],
                    )
                    session.add(doc)
                doc.indexing_status = "failed"
                doc.error_message = str(exc)[:500]
                session.commit()
                job.failed_files += 1
            job.processed_files += 1
            session.commit()

        job.status = "completed"
    except Exception as exc:
        session.rollback()
        job.status = "failed"
        job.error_message = str(exc)[:500]
    job.finished_at = _now()
    session.commit()
    session.refresh(job)
    return job


def job_to_dict(job: IndexingJob) -> dict:
    return {
        "job_id": job.id,
        "status": job.status,
        "total_files": job.total_files,
        "processed_files": job.processed_files,
        "indexed_files": job.indexed_files,
        "skipped_files": job.skipped_files,
        "failed_files": job.failed_files,
        "moved_files": job.moved_files,
        "deleted_files": job.deleted_files,
        "error_message": job.error_message,
    }
