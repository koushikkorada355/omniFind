"""Gmail models — per-user isolation, indexing/sync state (mirrors Drive models)."""

from datetime import UTC, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.core.config import settings


class Base(DeclarativeBase):
    pass


def _now() -> datetime:
    return datetime.now(UTC)


class GmailConnection(Base):
    __tablename__ = "gmail_connections"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(String, unique=True, index=True)  # Google sub
    email: Mapped[str] = mapped_column(String, index=True)
    display_name: Mapped[str | None] = mapped_column(String, nullable=True)
    encrypted_refresh_token: Mapped[str] = mapped_column(Text)  # Fernet encrypted
    scopes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class GmailSyncState(Base):
    __tablename__ = "gmail_sync_state"

    user_id: Mapped[str] = mapped_column(String, primary_key=True)
    history_id: Mapped[str | None] = mapped_column(Text, nullable=True)  # last Gmail historyId cursor
    watch_expiration: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_initial_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class GmailMessage(Base):
    __tablename__ = "gmail_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(String, index=True)
    message_id: Mapped[str] = mapped_column(String, index=True)  # Gmail message id
    thread_id: Mapped[str] = mapped_column(String, index=True)
    subject: Mapped[str | None] = mapped_column(String, nullable=True)
    sender: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    recipients: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON list
    snippet: Mapped[str | None] = mapped_column(Text, nullable=True)
    labels: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON list
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    history_id: Mapped[str | None] = mapped_column(String, nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    indexing_status: Mapped[str] = mapped_column(String, default="pending", index=True)  # pending/indexed/failed
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_indexed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)

    chunks: Mapped[list["GmailChunk"]] = relationship(back_populates="message", cascade="all, delete-orphan")
    attachments: Mapped[list["GmailAttachment"]] = relationship(back_populates="message", cascade="all, delete-orphan")

    __table_args__ = (Index("ix_gmail_messages_user_msg", "user_id", "message_id", unique=True),)


class GmailAttachment(Base):
    __tablename__ = "gmail_attachments"

    id: Mapped[int] = mapped_column(primary_key=True)
    message_pk: Mapped[int] = mapped_column(ForeignKey("gmail_messages.id", ondelete="CASCADE"), index=True)
    attachment_id: Mapped[str] = mapped_column(String, index=True)  # Gmail attachmentId
    filename: Mapped[str | None] = mapped_column(String, nullable=True)
    mime_type: Mapped[str | None] = mapped_column(String, nullable=True)
    size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    extraction_status: Mapped[str] = mapped_column(String, default="pending", index=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    message: Mapped[GmailMessage] = relationship(back_populates="attachments")


class GmailChunk(Base):
    __tablename__ = "gmail_chunks"

    id: Mapped[int] = mapped_column(primary_key=True)
    message_pk: Mapped[int] = mapped_column(ForeignKey("gmail_messages.id", ondelete="CASCADE"), index=True)
    chunk_index: Mapped[int] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String, default="body")  # body | attachment:<filename>
    token_count: Mapped[int] = mapped_column(Integer, default=0)
    embedding_model: Mapped[str] = mapped_column(String, default=settings.embedding_model)
    embedding: Mapped[list[float]] = mapped_column(Vector(settings.embedding_dim))

    message: Mapped[GmailMessage] = relationship(back_populates="chunks")

    __table_args__ = (
        Index(
            "ix_gmail_chunks_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )
