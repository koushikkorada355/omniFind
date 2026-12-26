from fastapi import APIRouter, Depends

from app.api.deps import get_workspace
from app.schemas.workspace import FileListOut, FileReadOut, WorkspaceOut
from app.services.code import get_file_outline
from app.services.data_analysis import group_by_data, inspect_data_file
from app.services.documents import MAX_DOCUMENT_CHARS, get_document_text
from app.services.files import FileServiceError, discover_files, read_file
from app.services.workspace import Workspace, WorkspaceError

router = APIRouter(prefix="/workspace", tags=["workspace"])


@router.get("", response_model=WorkspaceOut)
def workspace_info(workspace: Workspace = Depends(get_workspace)) -> dict:
    return workspace.info()


@router.get("/files", response_model=FileListOut)
def workspace_files(workspace: Workspace = Depends(get_workspace)) -> dict:
    files = discover_files(workspace)
    return {"count": len(files), "files": files}


@router.get("/files/read")
def workspace_file_read(path: str, workspace: Workspace = Depends(get_workspace)):
    try:
        return read_file(workspace, path)
    except WorkspaceError as exc:
        return {"error": {"code": "PATH_OUTSIDE_WORKSPACE", "message": str(exc)}}
    except FileServiceError as exc:
        return {"error": {"code": exc.code, "message": str(exc)}}


@router.get("/data/inspect")
def workspace_data_inspect(
    path: str, sheet: str | None = None, workspace: Workspace = Depends(get_workspace)
):
    try:
        return inspect_data_file(workspace, path, sheet)
    except WorkspaceError as exc:
        return {"error": {"code": "PATH_OUTSIDE_WORKSPACE", "message": str(exc)}}
    except FileServiceError as exc:
        return {"error": {"code": exc.code, "message": str(exc)}}


@router.get("/data/group")
def workspace_data_group(
    path: str,
    group_column: str,
    value_column: str | None = None,
    agg: str = "count",
    sheet: str | None = None,
    workspace: Workspace = Depends(get_workspace),
):
    try:
        return group_by_data(workspace, path, group_column, value_column, agg, sheet)
    except WorkspaceError as exc:
        return {"error": {"code": "PATH_OUTSIDE_WORKSPACE", "message": str(exc)}}
    except FileServiceError as exc:
        return {"error": {"code": exc.code, "message": str(exc)}}


@router.get("/code/outline")
def workspace_code_outline(path: str, workspace: Workspace = Depends(get_workspace)):
    try:
        return get_file_outline(workspace, path)
    except WorkspaceError as exc:
        return {"error": {"code": "PATH_OUTSIDE_WORKSPACE", "message": str(exc)}}
    except FileServiceError as exc:
        return {"error": {"code": exc.code, "message": str(exc)}}


@router.get("/documents/content")
def workspace_document_content(
    path: str,
    max_chars: int = MAX_DOCUMENT_CHARS,
    workspace: Workspace = Depends(get_workspace),
):
    try:
        return get_document_text(workspace, path, max_chars)
    except WorkspaceError as exc:
        return {"error": {"code": "PATH_OUTSIDE_WORKSPACE", "message": str(exc)}}
    except FileServiceError as exc:
        return {"error": {"code": exc.code, "message": str(exc)}}
