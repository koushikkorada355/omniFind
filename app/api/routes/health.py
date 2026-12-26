import redis
from fastapi import APIRouter

from app.core.config import settings
from app.core.database import get_db_status

router = APIRouter(tags=["health"])


def _redis_status() -> dict:
    try:
        redis.from_url(settings.redis_url).ping()
        return {"status": "ok"}
    except Exception as exc:
        return {"status": "error", "detail": str(exc)}


@router.get("/health")
def health() -> dict:
    db = get_db_status()
    cache = _redis_status()
    healthy = db["status"] == "ok" and db["pgvector"] is not None and cache["status"] == "ok"
    return {"status": "ok" if healthy else "degraded", "database": db, "redis": cache}
