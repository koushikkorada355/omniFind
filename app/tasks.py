from datetime import UTC, datetime

from app.celery_app import celery_app


@celery_app.task(name="app.tasks.ping")
def ping_task() -> dict:
    return {"status": "pong", "timestamp": datetime.now(UTC).isoformat()}
