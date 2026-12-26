from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.services.embeddings import get_embedding_provider
from app.services.search import (
    hybrid_search,
    keyword_search,
    search_by_name,
    search_code,
    semantic_search,
)

router = APIRouter(prefix="/search", tags=["search"])

MODES = ("filename", "keyword", "semantic", "hybrid", "code")


@router.get("")
def search(
    q: str = Query(min_length=1),
    mode: str = "hybrid",
    limit: int = Query(default=10, ge=1, le=50),
    session: Session = Depends(get_db),
) -> dict:
    if mode not in MODES:
        return {"error": {"code": "INVALID_MODE", "message": f"mode must be one of {MODES}"}}
    if mode == "filename":
        results = search_by_name(session, q, limit)
    elif mode == "keyword":
        results = keyword_search(session, q, limit)
    elif mode == "semantic":
        results = semantic_search(session, q, get_embedding_provider(), limit)
    elif mode == "code":
        results = search_code(session, q, get_embedding_provider(), limit)
    else:
        results = hybrid_search(session, q, get_embedding_provider(), limit)
    return {"query": q, "mode": mode, "count": len(results), "results": results}
