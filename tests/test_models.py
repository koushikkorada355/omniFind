from typing import cast

from pgvector.sqlalchemy import Vector

from app.core.config import settings
from app.models import Base, Document, DocumentChunk, IndexingJob


def test_tables_registered():
    assert set(Base.metadata.tables) == {"documents", "document_chunks", "indexing_jobs"}


def test_document_columns():
    cols = Document.__table__.columns
    for name in ("path", "content_hash", "indexing_status", "last_indexed_at"):
        assert name in cols
    assert cols["path"].unique is True


def test_chunk_embedding_dimension_matches_config():
    col = DocumentChunk.__table__.columns["embedding"]
    assert cast(Vector, col.type).dim == settings.embedding_dim == 768


def test_chunk_cascade_and_job_defaults():
    fk = next(iter(DocumentChunk.__table__.columns["document_id"].foreign_keys))
    assert fk.ondelete == "CASCADE"
    assert IndexingJob.__table__.columns["status"].default.arg == "pending"
