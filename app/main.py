import redis
from celery.result import AsyncResult
from fastapi import FastAPI

from app.celery_app import celery_app
from app.config import settings
from app.db import get_db_status
from app.tasks import ping_task

app = FastAPI(title="OmniFind AI API", version="0.1.0")


def get_redis_status() -> dict:
    try:
        redis.from_url(settings.redis_url).ping()
        return {"status": "ok"}
    except Exception as exc:
        return {"status": "error", "detail": str(exc)}


@app.get("/health")
def health() -> dict:
    db = get_db_status()
    cache = get_redis_status()
    healthy = db["status"] == "ok" and db["pgvector"] is not None and cache["status"] == "ok"
    return {"status": "ok" if healthy else "degraded", "database": db, "redis": cache}


@app.post("/tasks/ping")
def trigger_ping() -> dict:
    task = ping_task.delay()
    return {"task_id": task.id, "status": task.status}


@app.get("/tasks/{task_id}")
def task_status(task_id: str) -> dict:
    result = AsyncResult(task_id, app=celery_app)
    return {
        "task_id": task_id,
        "status": result.status,
        "result": result.result if result.ready() else None,
    }
