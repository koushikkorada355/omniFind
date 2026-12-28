"""Drive search endpoints — per-user isolation."""

from fastapi import APIRouter, Depends, Query, HTTPException

from app.core.database import SessionLocal, init_db
from app.core.config import settings
from app.services.embeddings import get_embedding_provider
from app.services.drive_search import hybrid_search_drive, keyword_search_drive, semantic_search_drive, search_drive_by_name

router = APIRouter(prefix="/drive", tags=["drive-search"])


@router.get("/search")
def drive_search(user_id: str = Query(...), q: str = Query(...), mode: str = "hybrid", limit: int = 10):
    init_db()
    with SessionLocal() as session:
        if mode == "keyword":
            hits = keyword_search_drive(session, user_id, q, limit)
        elif mode == "name":
            hits = search_drive_by_name(session, user_id, q, limit)
            return {"query": q, "mode": mode, "count": len(hits), "results": hits}
        elif mode == "semantic":
            provider = get_embedding_provider()
            hits = semantic_search_drive(session, user_id, q, provider, limit)
        else:
            provider = get_embedding_provider()
            hits = hybrid_search_drive(session, user_id, q, provider, limit)
        return {"query": q, "mode": mode, "count": len(hits), "results": hits}
