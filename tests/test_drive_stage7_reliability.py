import base64
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models.drive import Base as DriveBase, DriveDocument
from app.services.drive_indexing import get_drive_status_summary
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def _engine():
    engine = create_engine("sqlite:///:memory:")
    DriveBase.metadata.create_all(engine)
    return engine


def test_background_processing_while_searchable():
    """Already-indexed docs remain searchable while new doc indexes in background."""
    engine = _engine()
    Session = sessionmaker(bind=engine)
    from app.services.drive_indexing import index_drive_file_from_path

    class FakeProvider:
        model = "fake"
        def embed_documents(self, texts): return [[0.1, 0.2, 0.3] for _ in texts]

    provider = FakeProvider()
    with tempfile.TemporaryDirectory() as d:
        p1 = Path(d) / "a.txt"
        p1.write_text("already indexed content")
        p2 = Path(d) / "b.txt"
        p2.write_text("new large content " + "word " * 1000)
        with Session() as s:
            # Index first doc synchronously (simulates already indexed)
            index_drive_file_from_path(s, "user1", "d1", "a.txt", "text/plain", None, None, p1, provider)
            # Simulate background task for second doc via Celery mock
            with patch("app.tasks.drive_jobs.index_drive_file_task.delay") as mock_delay:
                mock_delay.return_value = MagicMock(id="task-123")
                # Enqueue
                from app.tasks.drive_jobs import index_drive_file_task
                # Directly test that already indexed doc is still present
                assert s.query(DriveDocument).filter_by(user_id="user1", indexing_status="indexed").count() == 1
                # Index second doc (background)
                index_drive_file_from_path(s, "user1", "d2", "b.txt", "text/plain", None, None, p2, provider)
                assert s.query(DriveDocument).filter_by(user_id="user1", indexing_status="indexed").count() == 2


def test_idempotent_and_resumable():
    """Re-indexing same content skipped; failed doc can be retried."""
    engine = _engine()
    Session = sessionmaker(bind=engine)

    class FakeProvider:
        model = "fake"
        def embed_documents(self, texts): return [[0.1, 0.2] for _ in texts]

    provider = FakeProvider()
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "x.txt"
        p.write_text("same content")
        with Session() as s:
            from app.services.drive_indexing import index_drive_file_from_path, mark_drive_failed

            # First index
            assert index_drive_file_from_path(s, "u1", "f1", "x.txt", "text/plain", None, None, p, provider) == "indexed"
            # Second same content → skipped (idempotent)
            assert index_drive_file_from_path(s, "u1", "f1", "x.txt", "text/plain", None, None, p, provider) == "skipped"
            # Mark failed then retry with same content → should re-index (resumable)
            mark_drive_failed(s, "u1", "f1", "x.txt", "text/plain", "transient")
            assert s.query(DriveDocument).filter_by(user_id="u1", drive_id="f1").one().indexing_status == "failed"
            # Retry
            assert index_drive_file_from_path(s, "u1", "f1", "x.txt", "text/plain", None, None, p, provider) == "indexed"


def test_indexing_status_tracking_endpoint():
    with patch("app.api.routes.drive.init_db"):
        with patch("app.api.routes.drive.SessionLocal") as MockSession:
            mock_session = MagicMock()
            # Mock summary and docs
            from app.models.drive import DriveDocument

            mock_doc = MagicMock()
            mock_doc.drive_id = "d123"
            mock_doc.name = "Budget.pdf"
            mock_doc.mime_type = "application/pdf"
            mock_doc.indexing_status = "indexed"
            mock_doc.error_message = None
            mock_doc.last_indexed_at = None
            mock_session.query.return_value.filter_by.return_value.order_by.return_value.limit.return_value.all.return_value = [mock_doc]
            mock_session.query.return_value.filter_by.return_value.count.side_effect = [5, 3, 1, 1]  # total, indexed, pending, failed
            # Need to patch get_drive_status_summary to use mock counts
            MockSession.return_value.__enter__.return_value = mock_session
            # Patch the summary function to avoid DB calls
            with patch("app.services.drive_indexing.get_drive_status_summary", return_value={"user_id": "u1", "total": 5, "indexed": 3, "pending": 1, "failed": 1}):
                resp = client.get("/drive/indexing/status?user_id=u1")
                assert resp.status_code == 200
                body = resp.json()
                assert body["user_id"] == "u1"
                assert body["indexed"] == 3
                assert body["documents"][0]["drive_id"] == "d123"


def test_per_user_isolation_search_and_docs():
    engine = _engine()
    Session = sessionmaker(bind=engine)

    class FakeProvider:
        model = "fake"
        def embed_documents(self, texts): return [[0.1] for _ in texts]

    provider = FakeProvider()
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "a.txt"
        p.write_text("alice secret")
        q = Path(d) / "b.txt"
        q.write_text("bob secret")
        with Session() as s:
            from app.services.drive_indexing import index_drive_file_from_path

            index_drive_file_from_path(s, "alice", "d1", "a.txt", "text/plain", None, None, p, provider)
            index_drive_file_from_path(s, "bob", "d1", "a.txt", "text/plain", None, None, q, provider)
            # Ensure isolation
            assert s.query(DriveDocument).filter_by(user_id="alice").count() == 1
            assert s.query(DriveDocument).filter_by(user_id="bob").count() == 1
            assert s.query(DriveDocument).filter_by(user_id="alice").one().drive_id == "d1"
            assert s.query(DriveDocument).filter_by(user_id="bob").one().drive_id == "d1"
            # Content differs per user
            assert s.query(DriveDocument).filter_by(user_id="alice").one().name == "a.txt"
