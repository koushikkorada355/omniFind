from celery import Celery

from app.core.config import settings

celery_app = Celery(
    "omnifind",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)

celery_app.conf.update(
    beat_schedule={
        "periodic-reconciliation": {
            "task": "app.tasks.jobs.periodic_reconciliation",
            "schedule": 300.0,  # every 5 minutes — catches missed watchdog events
        },
        "periodic-drive-reconciliation": {
            "task": "app.tasks.drive_jobs.periodic_drive_reconciliation",
            "schedule": 300.0,
        },
        "periodic-gmail-reconciliation": {
            "task": "app.tasks.gmail_jobs.periodic_gmail_reconciliation",
            "schedule": 300.0,
        },
        "periodic-gmail-watch-renewal": {
            "task": "app.tasks.gmail_jobs.renew_gmail_watches_task",
            "schedule": 86400.0,  # daily; Gmail watch expires in 7 days
        },
    },
    timezone="UTC",
)

import app.tasks.jobs  # noqa: E402, F401  (registers tasks with the worker)
import app.tasks.drive_jobs  # noqa: E402, F401
import app.tasks.gmail_jobs  # noqa: E402, F401
