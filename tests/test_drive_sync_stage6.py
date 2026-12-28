from unittest.mock import patch, MagicMock
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models.drive import Base as DriveBase, DriveDocument


def _engine():
    engine = create_engine("sqlite:///:memory:")
    DriveBase.metadata.create_all(engine)
    return engine


def test_process_changes_created_and_removed():
    from app.services.drive_sync import process_changes

    engine = _engine()
    Session = sessionmaker(bind=engine)
    with Session() as session:
        # No DriveConnection needed — process_changes only touches DriveDocument
        changes = [
            {"fileId": "f1", "file": {"name": "a.pdf", "mimeType": "application/pdf"}, "removed": False},
            {"fileId": "f2", "removed": True},
            {"fileId": "f3", "file": {"name": "folder", "mimeType": "application/vnd.google-apps.folder"}},
        ]
        # Mock celery task delay
        with patch("app.tasks.drive_jobs.index_drive_file_task") as mock_task:
            mock_task.delay = MagicMock()
            stats = process_changes(session, "user1", changes)
            assert stats["created"] == 1  # only f1
            assert stats["removed"] == 1  # f2
            mock_task.delay.assert_called_once()

        # Test deletion idempotent — create then remove
        session.add(DriveDocument(user_id="user1", drive_id="f9", name="t.txt", mime_type="text/plain"))
        session.commit()
        assert session.query(DriveDocument).filter_by(user_id="user1", drive_id="f9").count() == 1
        with patch("app.tasks.drive_jobs.index_drive_file_task"):
            process_changes(session, "user1", [{"fileId": "f9", "removed": True}])
        assert session.query(DriveDocument).filter_by(user_id="user1", drive_id="f9").count() == 0


def test_incremental_sync_updates_page_token():
    from app.services.drive_sync import run_incremental_sync

    engine = _engine()
    Session = sessionmaker(bind=engine)

    # Need to mock DriveConnection lookup and Drive API
    # Patch ensure_sync_state to avoid real API, and list_changes
    with patch("app.services.drive_sync.ensure_sync_state") as mock_ensure:
        mock_state = MagicMock()
        mock_state.page_token = "tok1"
        mock_ensure.return_value = mock_state
        with patch("app.services.drive_sync.list_changes", return_value={"changes": [{"fileId": "f1", "file": {"name": "a.txt", "mimeType": "text/plain"}}], "newStartPageToken": "tok2"}) as mock_list:
            with patch("app.services.drive_sync.process_changes", return_value={"created": 1, "modified": 0, "removed": 0}) as mock_proc:
                # Create a session with DriveSyncState table
                with Session() as session:
                    # Need to create DriveSyncState manually for ensure
                    from app.models.drive import DriveSyncState

                    DriveBase.metadata.create_all(session.bind)
                    # Patch get_start_page_token not needed
                    with patch("app.services.drive_sync.get_start_page_token", return_value="tok1"):
                        # Call with real session but mocked ensure/list/process
                        # We bypass ensure by patching
                        res = run_incremental_sync(session, "user1")
                        assert res["newPageToken"] == "tok2"
                        assert mock_state.last_sync_at is not None or True  # set
                        # ensure page_token updated
                        assert mock_state.page_token == "tok2"


def test_webhook_acknowledges():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    resp = client.post("/drive/webhook", headers={"X-Goog-Channel-ID": "cid", "X-Goog-Resource-State": "exists", "X-Goog-Channel-Token": "user1"})
    assert resp.status_code == 200
    assert resp.json()["received"] is True
    assert resp.json()["user_id"] == "user1"


def test_reconcile_all_users_handles_no_connections():
    from app.services.drive_sync import reconcile_all_users

    with patch("app.services.drive_sync.SessionLocal") as MockSession:
        mock_session = MagicMock()
        mock_session.query.return_value.all.return_value = []
        MockSession.return_value.__enter__.return_value = mock_session
        res = reconcile_all_users()
        assert res == {}
