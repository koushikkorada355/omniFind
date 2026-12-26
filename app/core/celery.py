from celery import Celery

from app.core.config import settings

celery_app = Celery(
    "omnifind",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)

import app.tasks.jobs  # noqa: E402, F401  (registers tasks with the worker)
