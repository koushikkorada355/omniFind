from celery.result import AsyncResult
from fastapi import APIRouter

from app.core.celery import celery_app
from app.tasks.jobs import ping_task

router = APIRouter(tags=["tasks"])


@router.post("/tasks/ping")
def trigger_ping() -> dict:
    task = ping_task.delay()
    return {"task_id": task.id, "status": task.status}


@router.get("/tasks/{task_id}")
def task_status(task_id: str) -> dict:
    result = AsyncResult(task_id, app=celery_app)
    return {
        "task_id": task_id,
        "status": result.status,
        "result": result.result if result.ready() else None,
    }
