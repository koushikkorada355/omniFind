from datetime import UTC, datetime

import redis as redis_lib

from app.core.celery import celery_app
from app.core.config import settings
from app.core.database import SessionLocal, init_db
from app.services.embeddings import get_embedding_provider
from app.services.indexing import job_to_dict, run_indexing
from app.models import IndexingJob
from app.services.sync import sync_created, sync_deleted, sync_modified, sync_moved
from app.services.indexing import create_indexing_job
from app.services.workspace import Workspace, WorkspaceError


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


# --- Per-file sync tasks for Watchdog --------------------------------------

_SYNC_LOCK_TTL = 8  # seconds — deduplicates rapid duplicate events


def _acquire_sync_lock(relative_path: str) -> bool:
    """Return True if lock was acquired (caller should proceed)."""
    try:
        r = redis_lib.from_url(settings.redis_url)
        # SET NX with TTL — only one task per path within TTL proceeds.
        return bool(r.set(f"sync:lock:{relative_path}", "1", nx=True, ex=_SYNC_LOCK_TTL))
    except Exception:
        # If Redis is down, don't block sync — proceed.
        return True


@celery_app.task(name="app.tasks.jobs.sync_created", bind=True, max_retries=2)
def sync_created_task(self, relative_path: str) -> dict:
    if not _acquire_sync_lock(relative_path):
        return {"path": relative_path, "status": "debounced"}
    init_db()
    try:
        with SessionLocal() as session:
            ws = Workspace(settings.local_workspace_root)
            result = sync_created(session, ws, relative_path, get_embedding_provider())
            return {"path": relative_path, "status": result}
    except WorkspaceError as exc:
        return {"path": relative_path, "status": "error", "code": "PATH_OUTSIDE_WORKSPACE", "detail": str(exc)}
    except Exception as exc:
        # Retry once on transient embedding/DB errors.
        try:
            raise self.retry(exc=exc, countdown=2)
        except self.MaxRetriesExceededError:
            return {"path": relative_path, "status": "error", "detail": str(exc)[:500]}


@celery_app.task(name="app.tasks.jobs.sync_modified", bind=True, max_retries=2)
def sync_modified_task(self, relative_path: str) -> dict:
    if not _acquire_sync_lock(relative_path):
        return {"path": relative_path, "status": "debounced"}
    init_db()
    try:
        with SessionLocal() as session:
            ws = Workspace(settings.local_workspace_root)
            result = sync_modified(session, ws, relative_path, get_embedding_provider())
            return {"path": relative_path, "status": result}
    except WorkspaceError as exc:
        return {"path": relative_path, "status": "error", "code": "PATH_OUTSIDE_WORKSPACE", "detail": str(exc)}
    except Exception as exc:
        try:
            raise self.retry(exc=exc, countdown=2)
        except self.MaxRetriesExceededError:
            return {"path": relative_path, "status": "error", "detail": str(exc)[:500]}


@celery_app.task(name="app.tasks.jobs.sync_deleted")
def sync_deleted_task(relative_path: str) -> dict:
    init_db()
    try:
        with SessionLocal() as session:
            result = sync_deleted(session, relative_path)
            return {"path": relative_path, "status": result}
    except Exception as exc:
        return {"path": relative_path, "status": "error", "detail": str(exc)[:500]}


@celery_app.task(name="app.tasks.jobs.sync_moved", bind=True, max_retries=2)
def sync_moved_task(self, src_relative: str, dest_relative: str) -> dict:
    # Lock on dest — src is disappearing anyway.
    if not _acquire_sync_lock(dest_relative):
        return {"src": src_relative, "dest": dest_relative, "status": "debounced"}
    init_db()
    try:
        with SessionLocal() as session:
            ws = Workspace(settings.local_workspace_root)
            result = sync_moved(session, ws, src_relative, dest_relative, get_embedding_provider())
            return {"src": src_relative, "dest": dest_relative, "status": result}
    except WorkspaceError as exc:
        return {"src": src_relative, "dest": dest_relative, "status": "error", "code": "PATH_OUTSIDE_WORKSPACE", "detail": str(exc)}
    except Exception as exc:
        try:
            raise self.retry(exc=exc, countdown=2)
        except self.MaxRetriesExceededError:
            return {"src": src_relative, "dest": dest_relative, "status": "error", "detail": str(exc)[:500]}


@celery_app.task(name="app.tasks.jobs.periodic_reconciliation")
def periodic_reconciliation() -> dict:
    """Beat task — full incremental reconciliation every 5 min (catches missed watchdog events)."""
    # Prevent overlapping reconciliations.
    try:
        r = redis_lib.from_url(settings.redis_url)
        if not r.set("periodic:lock:reconciliation", "1", nx=True, ex=320):
            return {"status": "skipped", "reason": "previous reconciliation still locked"}
    except Exception:
        pass  # Redis down — proceed anyway.

    init_db()
    with SessionLocal() as session:
        job = create_indexing_job(session)
        result = run_indexing(
            session,
            Workspace(settings.local_workspace_root),
            get_embedding_provider(),
            job,
        )
        return {**job_to_dict(result), "trigger": "beat"}
