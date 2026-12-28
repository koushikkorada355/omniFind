from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.deps import get_workspace
from app.services.files import FileServiceError
from app.services.system import (
    SystemServiceError,
    get_env_info,
    get_git_diff,
    get_git_log,
    get_git_status,
    run_allowed_command,
)
from app.services.workspace import Workspace, WorkspaceError

router = APIRouter(prefix="/workspace/system", tags=["system"])


class RunCommandIn(BaseModel):
    command: str
    subpath: str = ""


def _guarded(call):
    try:
        return call()
    except WorkspaceError as exc:
        return {"error": {"code": "PATH_OUTSIDE_WORKSPACE", "message": str(exc)}}
    except (FileServiceError, SystemServiceError) as exc:
        return {"error": {"code": exc.code, "message": str(exc)}}


@router.get("/git/status")
def git_status(subpath: str = "", workspace: Workspace = Depends(get_workspace)):
    return _guarded(lambda: get_git_status(workspace, subpath))


@router.get("/git/log")
def git_log(
    subpath: str = "", max_count: int = 20, workspace: Workspace = Depends(get_workspace)
):
    return _guarded(lambda: get_git_log(workspace, subpath, max_count))


@router.get("/git/diff")
def git_diff(
    subpath: str = "",
    path: str | None = None,
    workspace: Workspace = Depends(get_workspace),
):
    return _guarded(lambda: get_git_diff(workspace, subpath, path))


@router.get("/env")
def env():
    return get_env_info()


@router.post("/run")
def run_command(body: RunCommandIn, workspace: Workspace = Depends(get_workspace)):
    return _guarded(lambda: run_allowed_command(workspace, body.command, body.subpath))
