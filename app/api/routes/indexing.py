from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.models import IndexingJob
from app.schemas.indexing import IndexingJobOut, IndexingStartOut
from app.services.indexing import create_indexing_job, job_to_dict
from app.tasks.jobs import index_workspace_task

router = APIRouter(prefix="/indexing", tags=["indexing"])


@router.post("/start", response_model=IndexingStartOut)
def start_indexing(session: Session = Depends(get_db)) -> dict:
    job = create_indexing_job(session)
    task = index_workspace_task.delay(job.id)
    job.celery_task_id = task.id
    session.commit()
    return {"job_id": job.id, "task_id": task.id, "status": job.status}


@router.get("/jobs/{job_id}")
def indexing_job(job_id: int, session: Session = Depends(get_db)):
    job = session.get(IndexingJob, job_id)
    if job is None:
        return {"error": {"code": "NOT_FOUND", "message": f"No indexing job {job_id}"}}
    return job_to_dict(job)
