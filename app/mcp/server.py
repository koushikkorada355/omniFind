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


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
