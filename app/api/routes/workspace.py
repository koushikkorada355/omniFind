from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.deps import get_workspace
from app.schemas.workspace import FileListOut, FileReadOut, WorkspaceOut
from app.services.code import get_file_outline
from app.services.data_analysis import group_by_data, inspect_data_file
from app.services.documents import MAX_DOCUMENT_CHARS, get_document_text
from app.services.file_ops import (
    FileOpError,
    copy_file,
    create_file,
    delete_file,
    edit_file,
    move_file,
)
from app.services.files import FileServiceError, discover_files, read_file
from app.services.workspace import Workspace, WorkspaceError
from app.services.workspace_analysis import (
    find_duplicate_files,
    find_empty_folders,
    find_large_files,
    get_workspace_stats,
    suggest_organization,
)

router = APIRouter(prefix="/workspace", tags=["workspace"])


class CreateFileIn(BaseModel):
    path: str
    content: str = ""
    overwrite: bool = False
    confirm: bool = False
    preview_token: str | None = None


class EditFileIn(BaseModel):
    path: str
    old_text: str
    new_text: str
    replace_all: bool = False
    confirm: bool = False
    preview_token: str | None = None


class MoveCopyIn(BaseModel):
    src: str
    dest: str
    confirm: bool = False
    preview_token: str | None = None


class DeleteFileIn(BaseModel):
    path: str
    confirm: bool = False
    preview_token: str | None = None


def _guarded_file_op(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except WorkspaceError as exc:
        return {"error": {"code": "PATH_OUTSIDE_WORKSPACE", "message": str(exc)}}
    except (FileServiceError, FileOpError) as exc:
        return {"error": {"code": exc.code, "message": str(exc)}}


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


@router.post("/files/create")
def workspace_file_create(body: CreateFileIn, workspace: Workspace = Depends(get_workspace)):
    return _guarded_file_op(
        create_file, workspace, body.path, body.content,
        body.overwrite, body.confirm, body.preview_token,
    )


@router.post("/files/edit")
def workspace_file_edit(body: EditFileIn, workspace: Workspace = Depends(get_workspace)):
    return _guarded_file_op(
        edit_file, workspace, body.path, body.old_text, body.new_text,
        body.replace_all, body.confirm, body.preview_token,
    )


@router.post("/files/move")
def workspace_file_move(body: MoveCopyIn, workspace: Workspace = Depends(get_workspace)):
    return _guarded_file_op(
        move_file, workspace, body.src, body.dest, body.confirm, body.preview_token
    )


@router.post("/files/copy")
def workspace_file_copy(body: MoveCopyIn, workspace: Workspace = Depends(get_workspace)):
    return _guarded_file_op(
        copy_file, workspace, body.src, body.dest, body.confirm, body.preview_token
    )


@router.post("/files/delete")
def workspace_file_delete(body: DeleteFileIn, workspace: Workspace = Depends(get_workspace)):
    return _guarded_file_op(
        delete_file, workspace, body.path, body.confirm, body.preview_token
    )


@router.get("/analysis/stats")
def workspace_stats(workspace: Workspace = Depends(get_workspace)):
    return get_workspace_stats(workspace)


@router.get("/analysis/duplicates")
def workspace_duplicates(workspace: Workspace = Depends(get_workspace)):
    return find_duplicate_files(workspace)


@router.get("/analysis/large-files")
def workspace_large_files(
    threshold_bytes: int = 1_048_576, workspace: Workspace = Depends(get_workspace)
):
    try:
        return find_large_files(workspace, threshold_bytes)
    except FileServiceError as exc:
        return {"error": {"code": exc.code, "message": str(exc)}}


@router.get("/analysis/empty-folders")
def workspace_empty_folders(workspace: Workspace = Depends(get_workspace)):
    return find_empty_folders(workspace)


@router.get("/analysis/suggest-organization")
def workspace_suggest_organization(workspace: Workspace = Depends(get_workspace)):
    return suggest_organization(workspace)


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
