from contextlib import asynccontextmanager

import redis
from celery.result import AsyncResult
from fastapi import FastAPI

from app.celery_app import celery_app
from app.config import settings
from app.db import SessionLocal, get_db_status, init_db
from app.indexing import create_indexing_job, job_to_dict
from app.models import IndexingJob
from app.tasks import index_workspace_task
from app.files import FileServiceError, discover_files, read_file
from app.tasks import ping_task
from app.workspace import Workspace, WorkspaceError

@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="OmniFind AI API", version="0.1.0", lifespan=lifespan)
workspace = Workspace(settings.local_workspace_root)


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


@app.get("/workspace")
def workspace_info() -> dict:
    return workspace.info()


@app.get("/workspace/files")
def workspace_files() -> dict:
    files = discover_files(workspace)
    return {"count": len(files), "files": files}


@app.get("/workspace/files/read")
def workspace_file_read(path: str) -> dict:
    try:
        return read_file(workspace, path)
    except WorkspaceError as exc:
        return {"error": {"code": "PATH_OUTSIDE_WORKSPACE", "message": str(exc)}}
    except FileServiceError as exc:
        return {"error": {"code": exc.code, "message": str(exc)}}


@app.post("/indexing/start")
def start_indexing() -> dict:
    with SessionLocal() as session:
        job = create_indexing_job(session)
        task = index_workspace_task.delay(job.id)
        job.celery_task_id = task.id
        session.commit()
        return {"job_id": job.id, "task_id": task.id, "status": job.status}


@app.get("/indexing/jobs/{job_id}")
def indexing_job(job_id: int) -> dict:
    with SessionLocal() as session:
        job = session.get(IndexingJob, job_id)
        if job is None:
            return {"error": {"code": "NOT_FOUND", "message": f"No indexing job {job_id}"}}
        return job_to_dict(job)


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
