from datetime import UTC, datetime

from app.celery_app import celery_app
from app.config import settings
from app.db import SessionLocal, init_db
from app.embeddings import get_embedding_provider
from app.indexing import job_to_dict, run_indexing
from app.models import IndexingJob
from app.workspace import Workspace


@celery_app.task(name="app.tasks.ping")
def ping_task() -> dict:
    return {"status": "pong", "timestamp": datetime.now(UTC).isoformat()}


@celery_app.task(name="app.tasks.index_workspace")
def index_workspace_task(job_id: int) -> dict:
    init_db()
    with SessionLocal() as session:
        job = session.get(IndexingJob, job_id)
        if job is None:
            return {"job_id": job_id, "status": "not_found"}
        result = run_indexing(
            session,
            Workspace(settings.local_workspace_root),
            get_embedding_provider(),
            job,
        )
        return job_to_dict(result)
