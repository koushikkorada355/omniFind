"""OmniFind AI backend application.

Thin entrypoint only: lifespan + router registration. Business logic
lives in app.services, HTTP handling in app.api.routes.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes import drive, drive_search, github, gmail, health, indexing, search, system, tasks, telegram, workspace
from app.core.database import init_db


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="OmniFind AI API", version="0.1.0", lifespan=lifespan)
app.include_router(health.router)
app.include_router(workspace.router)
app.include_router(indexing.router)
app.include_router(search.router)
app.include_router(tasks.router)
app.include_router(system.router)
app.include_router(github.router)
app.include_router(drive.router)
app.include_router(drive_search.router)
app.include_router(telegram.router)
app.include_router(gmail.router)
