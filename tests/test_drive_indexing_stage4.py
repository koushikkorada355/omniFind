import base64
import tempfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models.drive import Base as DriveBase, DriveDocument, DriveDocumentChunk
from app.services.drive_indexing import index_drive_file_from_path, get_drive_status_summary, mark_drive_deleted


class FakeProvider:
    model = "fake-embed"
    dim = 3

    def embed_documents(self, texts):
        # deterministic fake vectors
        return [[float(len(t) % 10), 0.1, 0.2] for t in texts]

    def embed_query(self, q):
        return [1.0, 0.1, 0.2]


def _engine():
    # In-memory sqlite — pgvector type stored as JSON string for test
    engine = create_engine("sqlite:///:memory:")
    # Create tables without vector extension for test — monkeypatch vector column to String
    DriveBase.metadata.create_all(engine)
    return engine


def test_index_idempotent_and_duplicate_prevention():
    engine = _engine()
    Session = sessionmaker(bind=engine)
    provider = FakeProvider()
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "doc.txt"
        p.write_text("hello drive content")
        with Session() as session:
            s1 = index_drive_file_from_path(session, "userA", "drive1", "doc.txt", "text/plain", None, None, p, provider)
            assert s1 == "indexed"
            # Same content again → skipped
            s2 = index_drive_file_from_path(session, "userA", "drive1", "doc.txt", "text/plain", None, None, p, provider)
            assert s2 == "skipped"
            # Same user, different drive_id but same content — indexed (per-doc, dedup future)
            s3 = index_drive_file_from_path(session, "userA", "drive2", "copy.txt", "text/plain", None, None, p, provider)
            assert s3 == "indexed"


def test_per_user_isolation():
    engine = _engine()
    Session = sessionmaker(bind=engine)
    provider = FakeProvider()
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "a.txt"
        p.write_text("user isolation")
        with Session() as session:
            index_drive_file_from_path(session, "alice", "d1", "a.txt", "text/plain", None, None, p, provider)
            index_drive_file_from_path(session, "bob", "d1", "a.txt", "text/plain", None, None, p, provider)
            assert session.query(DriveDocument).filter_by(user_id="alice").count() == 1
            assert session.query(DriveDocument).filter_by(user_id="bob").count() == 1
            # ensure drive_id collision across users doesn't overwrite
            assert session.query(DriveDocument).filter_by(user_id="alice", drive_id="d1").one().name == "a.txt"


def test_resumable_and_failed_handling():
    engine = _engine()
    Session = sessionmaker(bind=engine)
    provider = FakeProvider()
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "bad.bin"
        p.write_bytes(b"")  # empty → no extractable text → should fail
        # Write as unsupported? We'll use txt with empty to trigger ValueError
        p2 = Path(d) / "empty.txt"
        p2.write_text("")
        with Session() as session:
            try:
                index_drive_file_from_path(session, "u1", "bad1", "empty.txt", "text/plain", None, None, p2, provider)
                assert False, "should raise"
            except ValueError as e:
                assert "No extractable text" in str(e)
            # Caller would mark failed — simulate
            from app.services.drive_indexing import mark_drive_failed

            mark_drive_failed(session, "u1", "bad1", "empty.txt", "text/plain", "No extractable text")
            doc = session.query(DriveDocument).filter_by(user_id="u1", drive_id="bad1").one()
            assert doc.indexing_status == "failed"


def test_large_document_processing():
    engine = _engine()
    Session = sessionmaker(bind=engine)
    provider = FakeProvider()
    # Generate large text > chunk max_tokens (500) to ensure chunking splits
    large_text = "word " * 2000  # 2000 tokens
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "big.txt"
        p.write_text(large_text)
        with Session() as session:
            status = index_drive_file_from_path(session, "u1", "big1", "big.txt", "text/plain", None, None, p, provider)
            assert status == "indexed"
            doc = session.query(DriveDocument).filter_by(user_id="u1", drive_id="big1").one()
            chunks = session.query(DriveDocumentChunk).filter_by(document_id=doc.id).all()
            assert len(chunks) > 1
            # Chunks remain searchable (indexed status)
            assert doc.indexing_status == "indexed"


def test_delete_handling():
    engine = _engine()
    Session = sessionmaker(bind=engine)
    provider = FakeProvider()
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "t.txt"
        p.write_text("to delete")
        with Session() as session:
            index_drive_file_from_path(session, "u1", "deldoc", "t.txt", "text/plain", None, None, p, provider)
            assert session.query(DriveDocument).filter_by(user_id="u1", drive_id="deldoc").count() == 1
            mark_drive_deleted(session, "u1", "deldoc")
            assert session.query(DriveDocument).filter_by(user_id="u1", drive_id="deldoc").count() == 0


def test_status_tracking():
    engine = _engine()
    Session = sessionmaker(bind=engine)
    provider = FakeProvider()
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "x.txt"
        p.write_text("status")
        with Session() as session:
            index_drive_file_from_path(session, "uX", "d1", "x.txt", "text/plain", None, None, p, provider)
            # create pending and failed manually
            from app.models.drive import DriveDocument

            pending = DriveDocument(user_id="uX", drive_id="d2", name="p.txt", mime_type="text/plain", indexing_status="pending")
            session.add(pending)
            failed = DriveDocument(user_id="uX", drive_id="d3", name="f.txt", mime_type="text/plain", indexing_status="failed")
            session.add(failed)
            session.commit()
            summary = get_drive_status_summary(session, "uX")
            assert summary["total"] == 3
            assert summary["indexed"] == 1
            assert summary["pending"] == 1
            assert summary["failed"] == 1
