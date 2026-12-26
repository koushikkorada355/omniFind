"""File discovery and reading inside the authorized workspace (Step 3)."""

import hashlib
from datetime import UTC, datetime
from pathlib import Path

from app.services.workspace import Workspace

CODE_EXTENSIONS = {
    ".py", ".js", ".ts", ".jsx", ".tsx", ".java", ".c", ".cpp", ".h", ".hpp",
    ".go", ".rs", ".json", ".yaml", ".yml",
}
DATA_EXTENSIONS = {".csv", ".xlsx"}
TEXT_EXTENSIONS = {".txt", ".md"}
SUPPORTED_EXTENSIONS = {".txt", ".md", ".pdf"} | CODE_EXTENSIONS | DATA_EXTENSIONS
EXCLUDED_DIRS = {".git", ".venv", "__pycache__", "node_modules", ".adk"}
MAX_READ_CHARS = 20_000


class FileServiceError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _content_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(64 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def file_metadata(workspace: Workspace, path: Path) -> dict:
    stat = path.stat()
    return {
        "name": path.name,
        "path": str(path.relative_to(workspace.root)),
        "extension": path.suffix.lower(),
        "size_bytes": stat.st_size,
        "modified_at": datetime.fromtimestamp(stat.st_mtime, UTC).isoformat(),
        "content_hash": _content_hash(path),
    }


def discover_files(workspace: Workspace) -> list[dict]:
    """Find supported files. Skips excluded dirs and symlinks escaping the workspace."""
    found = []
    for path in sorted(workspace.root.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(workspace.root)
        if any(part in EXCLUDED_DIRS for part in relative.parts[:-1]):
            continue
        if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue
        try:
            resolved = workspace.resolve(relative)
        except Exception:
            continue  # symlink pointing outside the workspace
        found.append(file_metadata(workspace, resolved))
    return found


def read_file(workspace: Workspace, relative_path: str, max_chars: int = MAX_READ_CHARS) -> dict:
    resolved = workspace.resolve(relative_path)
    if not resolved.exists():
        raise FileServiceError("NOT_FOUND", f"No such file: {relative_path}")
    if not resolved.is_file():
        raise FileServiceError("NOT_A_FILE", f"Not a file: {relative_path}")
    if resolved.suffix.lower() not in TEXT_EXTENSIONS:
        raise FileServiceError(
            "EXTRACTION_NOT_AVAILABLE",
            f"Reading {resolved.suffix} content arrives with the indexing step: {relative_path}",
        )
    text = resolved.read_text(encoding="utf-8", errors="replace")
    return {
        "path": relative_path,
        "content": text[:max_chars],
        "truncated": len(text) > max_chars,
        "size_bytes": resolved.stat().st_size,
    }
