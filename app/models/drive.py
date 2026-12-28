"""Drive models — per-user isolation, indexing status tracking."""

from datetime import UTC, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.core.config import settings


class Base(DeclarativeBase):
    pass


def _now() -> datetime:
    return datetime.now(UTC)


class DriveConnection(Base):
    __tablename__ = "drive_connections"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(String, unique=True, index=True)  # Google sub
    email: Mapped[str] = mapped_column(String, index=True)
    display_name: Mapped[str | None] = mapped_column(String, nullable=True)
    encrypted_refresh_token: Mapped[str] = mapped_column(Text)  # Fernet encrypted
    scopes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class DriveSyncState(Base):
    __tablename__ = "drive_sync_state"

    user_id: Mapped[str] = mapped_column(String, primary_key=True)
    page_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    channel_id: Mapped[str | None] = mapped_column(String, nullable=True)
    channel_expiration: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    channel_resource_id: Mapped[str | None] = mapped_column(String, nullable=True)


class DriveDocument(Base):
    __tablename__ = "drive_documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(String, index=True)  # owner for isolation
    drive_id: Mapped[str] = mapped_column(String, index=True)  # Google fileId
    name: Mapped[str] = mapped_column(String)
    mime_type: Mapped[str] = mapped_column(String)
    size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    md5_checksum: Mapped[str | None] = mapped_column(String, nullable=True)
    modified_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    web_view_link: Mapped[str | None] = mapped_column(Text, nullable=True)
    parents: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON list
    content_hash: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    indexing_status: Mapped[str] = mapped_column(String, default="pending", index=True)  # pending/indexed/failed
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_indexed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)

    chunks: Mapped[list["DriveDocumentChunk"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_drive_documents_user_drive", "user_id", "drive_id", unique=True),
    )


class DriveDocumentChunk(Base):
    __tablename__ = "drive_document_chunks"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("drive_documents.id", ondelete="CASCADE"), index=True
    )
    chunk_index: Mapped[int] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    section: Mapped[str | None] = mapped_column(String, nullable=True)
    token_count: Mapped[int] = mapped_column(Integer, default=0)
    embedding_model: Mapped[str] = mapped_column(String, default=settings.embedding_model)
    embedding: Mapped[list[float]] = mapped_column(Vector(settings.embedding_dim))

    document: Mapped[DriveDocument] = relationship(back_populates="chunks")

    __table_args__ = (
        Index(
            "ix_drive_chunks_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )
