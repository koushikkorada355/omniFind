from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock
from app.main import app

client = TestClient(app)


def test_drive_search_modes_exist():
    # Mock DB and provider
    with patch("app.api.routes.drive_search.init_db"):
        with patch("app.api.routes.drive_search.SessionLocal") as MockSession:
            mock_session = MagicMock()
            MockSession.return_value.__enter__.return_value = mock_session
            with patch("app.api.routes.drive_search.get_embedding_provider"):
                with patch("app.api.routes.drive_search.keyword_search_drive", return_value=[{"chunk_id": 1, "drive_id": "d1", "document_name": "a.pdf", "snippet": "hello", "page_number": 1, "section": None, "score": 0.9, "source": "keyword"}]) as kw:
                    resp = client.get("/drive/search?user_id=u1&q=hello&mode=keyword")
                    assert resp.status_code == 200
                    body = resp.json()
                    assert body["mode"] == "keyword"
                    assert body["count"] == 1
                    kw.assert_called_once()

                with patch("app.api.routes.drive_search.hybrid_search_drive", return_value=[{"chunk_id": 2, "drive_id": "d2", "snippet": "world", "page_number": 2, "section": "intro", "score": 0.8, "source": "hybrid", "document_name": "b.pdf", "mime_type": "application/pdf", "web_view_link": None}]):
                    resp = client.get("/drive/search?user_id=u1&q=world&mode=hybrid")
                    assert resp.status_code == 200
                    assert resp.json()["results"][0]["page_number"] == 2
                    assert "section" in resp.json()["results"][0]


def test_drive_search_citation_fields():
    with patch("app.api.routes.drive_search.init_db"):
        with patch("app.api.routes.drive_search.SessionLocal") as MockSession:
            MockSession.return_value.__enter__.return_value = MagicMock()
            with patch("app.api.routes.drive_search.search_drive_by_name", return_value=[{"drive_id": "d1", "document_name": "Budget.pdf", "mime_type": "application/pdf", "web_view_link": "https://drive.google.com/123"}]):
                resp = client.get("/drive/search?user_id=u1&q=Budget&mode=name")
                assert resp.status_code == 200
                assert resp.json()["results"][0]["document_name"] == "Budget.pdf"
                assert "web_view_link" in resp.json()["results"][0]
