"""Per-file synchronization for Watchdog events (incremental).

Handles the four filesystem cases without full scans, reusing the existing
indexing pipeline. Content-hash checks ensure modified files only re-embed
when data actually changed, and moves reuse embeddings when hash matches.
"""

from pathlib import Path

from sqlalchemy.orm import Session

from app.models import Document, DocumentChunk
from app.services.chunk import chunk_segments
from app.services.embeddings import EmbeddingProvider
from app.services.extract import extract_file
from app.services.files import EXCLUDED_DIRS, SUPPORTED_EXTENSIONS, FileServiceError, file_metadata
from app.services.indexing import embed_chunks
from app.services.workspace import Workspace
from datetime import UTC, datetime


def _now():
    return datetime.now(UTC)


def _is_excluded(relative: Path) -> bool:
    return any(part in EXCLUDED_DIRS for part in relative.parts[:-1])


def _is_supported(path: Path) -> bool:
    return path.suffix.lower() in SUPPORTED_EXTENSIONS


def _stable_file(path: Path, checks: int = 2, delay: float = 0.25) -> bool:
    """Wait until file size is stable (avoids indexing a half-written file)."""
    import time

    if not path.is_file():
        return False
    try:
        prev = path.stat().st_size
        for _ in range(checks):
            time.sleep(delay)
            cur = path.stat().st_size
            if cur != prev:
                prev = cur
            else:
                return True
        return False
    except FileNotFoundError:
        return False


def _index_single_file(
    session: Session,
    workspace: Workspace,
    relative_path: str,
    provider: EmbeddingProvider,
    preserve_doc: Document | None = None,
) -> str:
    """Index one file by relative path. Reuses preserve_doc on moves to avoid delete+recreate."""
    resolved = workspace.resolve(relative_path)
    if not resolved.exists() or not resolved.is_file():
        raise FileServiceError("NOT_FOUND", f"File not found: {relative_path}")
    if _is_excluded(Path(relative_path)):
        raise FileServiceError("EXCLUDED", f"Path is in excluded directory: {relative_path}")
    if not _is_supported(resolved):
        raise FileServiceError("UNSUPPORTED_FORMAT", f"Unsupported: {relative_path}")

    meta = file_metadata(workspace, resolved)

    # If we are reusing a moved doc, check hash before touching DB.
    if preserve_doc is not None:
        if preserve_doc.content_hash == meta["content_hash"]:
            # Content unchanged — just rename.
            preserve_doc.path = meta["path"]
            preserve_doc.name = meta["name"]
            preserve_doc.extension = meta["extension"]
            preserve_doc.size_bytes = meta["size_bytes"]
            session.commit()
            return "moved"
        # Content changed — fall through to re-index this doc.
        doc = preserve_doc
        doc.path = meta["path"]
        doc.name = meta["name"]
        doc.extension = meta["extension"]
        doc.size_bytes = meta["size_bytes"]
        doc.content_hash = meta["content_hash"]
        session.flush()
    else:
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

    segments = extract_file(resolved)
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


def sync_created(session: Session, workspace: Workspace, relative_path: str, provider: EmbeddingProvider) -> str:
    """New file — index it. Wait for stability if file is still being written."""
    resolved = workspace.resolve(relative_path)
    # Ignore non-files and excluded dirs (WorkspaceError already handled by caller).
    if _is_excluded(Path(relative_path)):
        return "ignored"
    if not _is_supported(resolved):
        return "ignored"
    if not _stable_file(resolved):
        # File disappeared or never stabilized — let next event handle it.
        existing = session.query(Document).filter_by(path=relative_path).one_or_none()
        if existing is None:
            return "ignored"
    return _index_single_file(session, workspace, relative_path, provider)


def sync_modified(session: Session, workspace: Workspace, relative_path: str, provider: EmbeddingProvider) -> str:
    """Modified file — re-index only if content hash changed."""
    if _is_excluded(Path(relative_path)):
        return "ignored"
    resolved = workspace.resolve(relative_path)
    if not resolved.is_file() or not _is_supported(resolved):
        return "ignored"
    if not _stable_file(resolved):
        return "ignored"
    # Let _index_single_file do the hash check and skip if unchanged.
    return _index_single_file(session, workspace, relative_path, provider)


def sync_deleted(session: Session, relative_path: str) -> str:
    """Deleted file — remove Document and cascade chunks."""
    doc = session.query(Document).filter_by(path=relative_path).one_or_none()
    if doc is None:
        return "not_found"
    session.delete(doc)
    session.commit()
    return "deleted"


def sync_moved(
    session: Session, workspace: Workspace, src_relative: str, dest_relative: str, provider: EmbeddingProvider
) -> str:
    """Moved/renamed — update path without re-embedding if content unchanged."""
    # Ignore excluded dests
    if _is_excluded(Path(dest_relative)):
        # Treat move into excluded dir as delete of src.
        return sync_deleted(session, src_relative)

    dest_resolved = workspace.resolve(dest_relative)
    if not dest_resolved.is_file() or not _is_supported(dest_resolved):
        # Unsupported dest — delete src if it existed.
        return sync_deleted(session, src_relative)

    if not _stable_file(dest_resolved):
        return "ignored"

    src_doc = session.query(Document).filter_by(path=src_relative).one_or_none()
    dest_meta_path = dest_relative  # for readability

    if src_doc is None:
        # Src not indexed — treat as created at dest.
        return _index_single_file(session, workspace, dest_meta_path, provider)

    # If dest already exists in DB (rare — overwrite), delete dest doc first.
    dest_doc = session.query(Document).filter_by(path=dest_relative).one_or_none()
    if dest_doc is not None and dest_doc.id != src_doc.id:
        session.delete(dest_doc)
        session.flush()

    # Try to reuse src_doc's chunks if hash matches.
    # Compute dest hash without hitting DB yet.
    try:
        dest_meta = file_metadata(workspace, dest_resolved)
    except FileNotFoundError:
        return "ignored"

    if src_doc.content_hash == dest_meta["content_hash"]:
        # Pure rename — no re-embedding.
        src_doc.path = dest_meta["path"]
        src_doc.name = dest_meta["name"]
        src_doc.extension = dest_meta["extension"]
        src_doc.size_bytes = dest_meta["size_bytes"]
        session.commit()
        return "moved"

    # Content changed during move — re-index dest using src_doc row.
    return _index_single_file(session, workspace, dest_relative, provider, preserve_doc=src_doc)
