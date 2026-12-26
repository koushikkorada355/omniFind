from datetime import UTC, datetime

from app.core.celery import celery_app
from app.core.config import settings
from app.core.database import SessionLocal, init_db
from app.services.embeddings import get_embedding_provider
from app.services.indexing import job_to_dict, run_indexing
from app.models import IndexingJob
from app.services.workspace import Workspace


@celery_app.task(name="app.tasks.jobs.ping")
def ping_task() -> dict:
    return {"status": "pong", "timestamp": datetime.now(UTC).isoformat()}


@celery_app.task(name="app.tasks.jobs.index_workspace")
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
