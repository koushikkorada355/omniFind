from collections.abc import Generator

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal
from app.services.workspace import Workspace

_workspace = Workspace(settings.local_workspace_root)


def get_workspace() -> Workspace:
    return _workspace


def get_db() -> Generator[Session, None, None]:
    with SessionLocal() as session:
        yield session
