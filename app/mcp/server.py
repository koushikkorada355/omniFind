"""Shared Local MCP Server — workspace tools only (Step 2).

All tools go through the Step 1 Workspace guard; no path can escape the
single authorized workspace. Errors are structured, never raw tracebacks.
"""

from mcp.server.fastmcp import FastMCP

from app.core.config import settings
from app.core.database import SessionLocal, init_db
from app.services.files import FileServiceError, discover_files, read_file
from app.services.indexing import create_indexing_job, job_to_dict
from app.models import IndexingJob
from app.services.embeddings import get_embedding_provider
from app.services.code import get_file_outline
from app.services.data_analysis import group_by_data, inspect_data_file
from app.services.documents import get_document_text
from app.services.workspace_analysis import (
    find_duplicate_files,
    find_empty_folders,
    find_large_files,
    get_workspace_stats,
    suggest_organization,
)
from app.services.file_ops import (
    FileOpError,
    copy_file,
    create_file,
    delete_file,
    edit_file,
    move_file,
)
from app.services.search import hybrid_search, search_by_name, search_code
from app.services.system import (
    SystemServiceError,
    get_env_info,
    get_git_diff,
    get_git_log,
    get_git_status,
    run_allowed_command,
)
from app.tasks.jobs import index_workspace_task
from app.services.workspace import Workspace, WorkspaceError

WORKSPACE = Workspace(settings.local_workspace_root)

mcp = FastMCP("omnifind-local", host="0.0.0.0", port=8002)


def _error(code: str, message: str) -> dict:
    return {"error": {"code": code, "message": message}}


@mcp.tool()
def get_workspace_info() -> dict:
    """Return the authorized workspace root and its permissions."""
    return WORKSPACE.info()


@mcp.tool()
def check_path(relative_path: str = "") -> dict:
    """Check whether a path is inside the authorized workspace."""
    try:
        resolved = WORKSPACE.resolve(relative_path)
    except WorkspaceError as exc:
        return _error("PATH_OUTSIDE_WORKSPACE", str(exc))
    kind = "directory" if resolved.is_dir() else "file" if resolved.is_file() else None
    return {
        "allowed": True,
        "path": relative_path,
        "exists": resolved.exists(),
        "type": kind,
    }


@mcp.tool()
def list_files(relative_path: str = "") -> dict:
    """List entries of a directory inside the authorized workspace."""
    try:
        resolved = WORKSPACE.resolve(relative_path)
    except WorkspaceError as exc:
        return _error("PATH_OUTSIDE_WORKSPACE", str(exc))
    if not resolved.exists():
        return _error("NOT_FOUND", f"No such file or directory: {relative_path}")
    if not resolved.is_dir():
        return _error("NOT_A_DIRECTORY", f"Not a directory: {relative_path}")

    entries = []
    for entry in sorted(resolved.iterdir(), key=lambda p: p.name):
        stat = entry.stat()
        entries.append(
            {
                "name": entry.name,
                "path": str(entry.relative_to(WORKSPACE.root)),
                "type": "directory" if entry.is_dir() else "file",
                "size_bytes": stat.st_size if entry.is_file() else None,
            }
        )
    return {"path": relative_path, "entries": entries}


@mcp.tool()
def discover_workspace_files() -> dict:
    """Discover supported files (TXT, MD, PDF) in the authorized workspace."""
    files = discover_files(WORKSPACE)
    return {"count": len(files), "files": files}


@mcp.tool()
def read_workspace_file(relative_path: str) -> dict:
    """Read a text file (TXT, MD) from the authorized workspace."""
    try:
        return read_file(WORKSPACE, relative_path)
    except WorkspaceError as exc:
        return _error("PATH_OUTSIDE_WORKSPACE", str(exc))
    except FileServiceError as exc:
        return _error(exc.code, str(exc))


@mcp.tool()
def start_indexing() -> dict:
    """Start background indexing of the authorized workspace."""
    init_db()
    with SessionLocal() as session:
        job = create_indexing_job(session)
        task = index_workspace_task.delay(job.id)
        job.celery_task_id = task.id
        session.commit()
        return {"job_id": job.id, "task_id": task.id, "status": job.status}


@mcp.tool()
def get_indexing_status(job_id: int) -> dict:
    """Get the status of an indexing job."""
    init_db()
    with SessionLocal() as session:
        job = session.get(IndexingJob, job_id)
        if job is None:
            return _error("NOT_FOUND", f"No indexing job {job_id}")
        return job_to_dict(job)


@mcp.tool()
def search_workspace(query: str, limit: int = 10) -> dict:
    """Hybrid (keyword + semantic) search over indexed workspace content."""
    init_db()
    with SessionLocal() as session:
        results = hybrid_search(session, query, get_embedding_provider(), limit)
    return {"query": query, "count": len(results), "results": results}


@mcp.tool()
def search_workspace_by_name(query: str, limit: int = 10) -> dict:
    """Find indexed files by filename or path."""
    init_db()
    with SessionLocal() as session:
        results = search_by_name(session, query, limit)
    return {"query": query, "count": len(results), "results": results}


@mcp.tool()
def search_code(query: str, limit: int = 10) -> dict:
    """Hybrid search restricted to source-code and config files."""
    init_db()
    with SessionLocal() as session:
        results = search_code(session, query, get_embedding_provider(), limit)
    return {"query": query, "count": len(results), "results": results}


@mcp.tool()
def get_outline(relative_path: str) -> dict:
    """Return the declaration outline (classes/functions/keys) of a code file."""
    try:
        return get_file_outline(WORKSPACE, relative_path)
    except WorkspaceError as exc:
        return _error("PATH_OUTSIDE_WORKSPACE", str(exc))
    except FileServiceError as exc:
        return _error(exc.code, str(exc))


@mcp.tool()
def get_document_content(relative_path: str, max_chars: int = 30_000) -> dict:
    """Get extracted text sections (with page/section) of a workspace document."""
    try:
        return get_document_text(WORKSPACE, relative_path, max_chars)
    except WorkspaceError as exc:
        return _error("PATH_OUTSIDE_WORKSPACE", str(exc))
    except FileServiceError as exc:
        return _error(exc.code, str(exc))


@mcp.tool()
def inspect_data(relative_path: str, sheet: str | None = None) -> dict:
    """Inspect a CSV/Excel file: columns, dtypes, missing values, numeric stats, sample rows."""
    try:
        return inspect_data_file(WORKSPACE, relative_path, sheet)
    except WorkspaceError as exc:
        return _error("PATH_OUTSIDE_WORKSPACE", str(exc))
    except FileServiceError as exc:
        return _error(exc.code, str(exc))


@mcp.tool()
def group_data(
    relative_path: str,
    group_column: str,
    value_column: str | None = None,
    agg: str = "count",
    sheet: str | None = None,
) -> dict:
    """Aggregate a CSV/Excel file by a column (agg: count/sum/mean/min/max), largest first."""
    try:
        return group_by_data(WORKSPACE, relative_path, group_column, value_column, agg, sheet)
    except WorkspaceError as exc:
        return _error("PATH_OUTSIDE_WORKSPACE", str(exc))
    except FileServiceError as exc:
        return _error(exc.code, str(exc))


@mcp.tool()
def git_status(subpath: str = "") -> dict:
    """Show git branch and changed files for a directory in the workspace."""
    try:
        return get_git_status(WORKSPACE, subpath)
    except WorkspaceError as exc:
        return _error("PATH_OUTSIDE_WORKSPACE", str(exc))
    except (FileServiceError, SystemServiceError) as exc:
        return _error(exc.code, str(exc))


@mcp.tool()
def git_log(subpath: str = "", max_count: int = 20) -> dict:
    """Show recent git commits (hash + message) for a directory in the workspace."""
    try:
        return get_git_log(WORKSPACE, subpath, max_count)
    except WorkspaceError as exc:
        return _error("PATH_OUTSIDE_WORKSPACE", str(exc))
    except (FileServiceError, SystemServiceError) as exc:
        return _error(exc.code, str(exc))


@mcp.tool()
def git_diff(subpath: str = "", path: str | None = None) -> dict:
    """Show uncommitted changes: per-file stats, or the full diff of one file."""
    try:
        return get_git_diff(WORKSPACE, subpath, path)
    except WorkspaceError as exc:
        return _error("PATH_OUTSIDE_WORKSPACE", str(exc))
    except (FileServiceError, SystemServiceError) as exc:
        return _error(exc.code, str(exc))


@mcp.tool()
def env_info() -> dict:
    """Show safe runtime environment info (Python version, platform)."""
    return get_env_info()


@mcp.tool()
def run_allowed_command_tool(command: str, subpath: str = "") -> dict:
    """Run an allowlisted read-only command (python_version, pip_list, pytest_collect)."""
    try:
        return run_allowed_command(WORKSPACE, command, subpath)
    except WorkspaceError as exc:
        return _error("PATH_OUTSIDE_WORKSPACE", str(exc))
    except (FileServiceError, SystemServiceError) as exc:
        return _error(exc.code, str(exc))


def _file_op_call(fn, *args, **kwargs):
    try:
        return fn(WORKSPACE, *args, **kwargs)
    except WorkspaceError as exc:
        return _error("PATH_OUTSIDE_WORKSPACE", str(exc))
    except (FileServiceError, FileOpError) as exc:
        return _error(exc.code, str(exc))


@mcp.tool()
def create_workspace_file(
    relative_path: str,
    content: str = "",
    overwrite: bool = False,
    confirm: bool = False,
    preview_token: str | None = None,
) -> dict:
    """Create a text file. With confirm=false returns a preview + preview_token; execute with confirm=true and the token."""
    return _file_op_call(create_file, relative_path, content, overwrite, confirm, preview_token)


@mcp.tool()
def edit_workspace_file(
    relative_path: str,
    old_text: str,
    new_text: str,
    replace_all: bool = False,
    confirm: bool = False,
    preview_token: str | None = None,
) -> dict:
    """Edit a text file by replacing exact text. Previews first; executes only with matching preview_token."""
    return _file_op_call(edit_file, relative_path, old_text, new_text, replace_all, confirm, preview_token)


@mcp.tool()
def move_workspace_file(
    src: str,
    dest: str,
    confirm: bool = False,
    preview_token: str | None = None,
) -> dict:
    """Rename/move a single file. Previews first; executes only with matching preview_token."""
    return _file_op_call(move_file, src, dest, confirm, preview_token)


@mcp.tool()
def copy_workspace_file(
    src: str,
    dest: str,
    confirm: bool = False,
    preview_token: str | None = None,
) -> dict:
    """Copy a single file. Previews first; executes only with matching preview_token."""
    return _file_op_call(copy_file, src, dest, confirm, preview_token)


@mcp.tool()
def delete_workspace_file(
    relative_path: str,
    confirm: bool = False,
    preview_token: str | None = None,
) -> dict:
    """Delete a single file (explicit confirmation required). Previews first; executes only with matching preview_token."""
    return _file_op_call(delete_file, relative_path, confirm, preview_token)


@mcp.tool()
def workspace_stats() -> dict:
    """Overall workspace statistics: file counts, total bytes, breakdown by extension."""
    return get_workspace_stats(WORKSPACE)


@mcp.tool()
def find_duplicates() -> dict:
    """Find groups of files with identical content (by hash)."""
    return find_duplicate_files(WORKSPACE)


@mcp.tool()
def find_large_files_tool(threshold_bytes: int = 1_048_576) -> dict:
    """Find files larger than a threshold (default 1 MiB)."""
    try:
        return find_large_files(WORKSPACE, threshold_bytes)
    except FileServiceError as exc:
        return _error(exc.code, str(exc))


@mcp.tool()
def find_empty_folders_tool() -> dict:
    """Find empty folders (no files at any depth, excluding .git etc.)."""
    return find_empty_folders(WORKSPACE)


@mcp.tool()
def suggest_organization_tool() -> dict:
    """Suggest organizing root-level files into folders by extension."""
    return suggest_organization(WORKSPACE)


@mcp.tool()
def gmail_hybrid_search(query: str, limit: int = 10, sender: str | None = None) -> dict:
    """Indexed Gmail hybrid search (keyword+semantic pgvector). For content Q&A; live ops use official Gmail MCP."""
    init_db()
    from app.models.gmail import GmailConnection

    with SessionLocal() as session:
        conn = session.query(GmailConnection).first()
        if conn is None:
            return _error("NOT_CONNECTED", "Gmail not connected — complete /gmail/auth/url flow first")
        try:
            from app.services.gmail_search import hybrid_search_gmail

            results = hybrid_search_gmail(session, conn.user_id, query, get_embedding_provider(), limit, sender=sender)
        except Exception as exc:
            return _error("SEARCH_FAILED", str(exc)[:500])
    return {"query": query, "count": len(results), "results": results}


@mcp.tool()
def gmail_find_attachments(query: str = "", limit: int = 10) -> dict:
    """Find indexed Gmail attachments (metadata + linked message/thread)."""
    init_db()
    from app.models.gmail import GmailAttachment, GmailConnection, GmailMessage

    with SessionLocal() as session:
        conn = session.query(GmailConnection).first()
        if conn is None:
            return _error("NOT_CONNECTED", "Gmail not connected")
        q = session.query(GmailAttachment, GmailMessage).join(GmailMessage, GmailAttachment.message_pk == GmailMessage.id).filter(GmailMessage.user_id == conn.user_id)
        if query:
            q = q.filter(GmailAttachment.filename.ilike(f"%{query}%"))
        rows = q.order_by(GmailMessage.received_at.desc()).limit(limit).all()
        return {"count": len(rows), "attachments": [
            {"filename": a.filename, "mime_type": a.mime_type, "size_bytes": a.size_bytes,
             "extraction_status": a.extraction_status, "message_id": m.message_id, "thread_id": m.thread_id, "subject": m.subject}
            for a, m in rows]}


@mcp.tool()
def gmail_prepare_send(to: str, subject: str, body: str) -> dict:
    """Preview a send (Undo-Send path). Returns preview_token; nothing is sent."""
    import hashlib
    import json as _json

    op = {"op": "gmail_send", "to": to, "subject": subject, "body_sha": hashlib.sha256(body.encode()).hexdigest()}
    token = hashlib.sha256(_json.dumps(op, sort_keys=True).encode()).hexdigest()[:16]
    return {"preview": True, "requires_confirmation": True, "to": to, "subject": subject,
            "body_preview": body[:500], "preview_token": token, "undo_window_seconds": settings.gmail_undo_send_seconds}


@mcp.tool()
def gmail_schedule_send(to: str, subject: str, body: str, preview_token: str) -> dict:
    """Schedule send after undo window (confirm with token from gmail_prepare_send). Cancellable via gmail_cancel_send(task_id)."""
    import hashlib
    import json as _json

    from app.models.gmail import GmailConnection

    op = {"op": "gmail_send", "to": to, "subject": subject, "body_sha": hashlib.sha256(body.encode()).hexdigest()}
    expected = hashlib.sha256(_json.dumps(op, sort_keys=True).encode()).hexdigest()[:16]
    if preview_token != expected:
        return _error("PREVIEW_MISMATCH", "preview_token does not match — call gmail_prepare_send again")
    init_db()
    with SessionLocal() as session:
        conn = session.query(GmailConnection).first()
        if conn is None:
            return _error("NOT_CONNECTED", "Gmail not connected")
        user_id = conn.user_id
    from app.tasks.gmail_jobs import send_gmail_with_undo_task

    task = send_gmail_with_undo_task.apply_async(args=[user_id, to, subject, body], countdown=settings.gmail_undo_send_seconds)
    return {"scheduled": True, "task_id": task.id, "undo_window_seconds": settings.gmail_undo_send_seconds,
            "note": "Cancel with gmail_cancel_send(task_id) before the window expires. After execution the email is delivered and cannot be recalled."}


@mcp.tool()
def gmail_cancel_send(task_id: str) -> dict:
    """Cancel a scheduled (not yet executed) Undo-Send."""
    from app.core.celery import celery_app

    celery_app.control.revoke(task_id)
    return {"cancelled": True, "task_id": task_id}


@mcp.tool()
def drive_hybrid_search(query: str, limit: int = 10) -> dict:
    """Indexed Drive hybrid search (keyword + semantic via pgvector) — for content Q&A. Cites drive_id/name/chunk."""
    init_db()
    from app.models.drive import DriveConnection

    with SessionLocal() as session:
        conn = session.query(DriveConnection).first()
        if conn is None:
            return _error("NOT_CONNECTED", "Drive not connected — complete /drive/auth/url flow first")
        try:
            from app.services.drive_search import hybrid_search_drive

            results = hybrid_search_drive(session, conn.user_id, query, get_embedding_provider(), limit)
        except Exception as exc:
            return _error("SEARCH_FAILED", str(exc)[:500])
    return {"query": query, "count": len(results), "results": results}


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
