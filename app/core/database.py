from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.core.config import settings

engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def init_db() -> None:
    """Create tables if missing. Schema changes later go through migrations."""
    from app.models import Base as LocalBase
    from app.models.drive import Base as DriveBase
    from app.models.gmail import Base as GmailBase

    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    LocalBase.metadata.create_all(engine)
    DriveBase.metadata.create_all(engine)
    GmailBase.metadata.create_all(engine)
    # Lightweight column additions until Alembic is introduced.
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE indexing_jobs ADD COLUMN IF NOT EXISTS moved_files INTEGER DEFAULT 0"))
        conn.execute(text("ALTER TABLE indexing_jobs ADD COLUMN IF NOT EXISTS deleted_files INTEGER DEFAULT 0"))
        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_document_chunks_fts "
                "ON document_chunks USING GIN (to_tsvector('english', content))"
            )
        )


def get_db_status() -> dict:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            version = conn.execute(
                text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
            ).scalar()
        return {"status": "ok", "pgvector": version}
    except Exception as exc:
        return {"status": "error", "detail": str(exc), "pgvector": None}
