"""Safe file management inside the authorized workspace (Step 12).

Two-phase mutations: every mutating operation first returns a preview
(confirm=False) carrying a preview_token bound to the exact operation
parameters. Execution (confirm=True) only proceeds when the token
matches - any parameter change invalidates it. Destructive or bulk
operations are single-file-only in v1; directories are rejected.
"""

import hashlib
import json
from pathlib import Path

from app.services.files import FileServiceError
from app.services.workspace import Workspace

PREVIEW_TOKEN_CHARS = 16


class FileOpError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _preview_token(operation: dict) -> str:
    canonical = json.dumps(operation, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()[:PREVIEW_TOKEN_CHARS]


def _check_token(operation: dict, preview_token: str | None) -> None:
    if not preview_token:
        raise FileOpError(
            "CONFIRMATION_REQUIRED",
            "This operation changes files. Preview it first (confirm=false), "
            "then repeat with confirm=true and the returned preview_token.",
        )
    expected = _preview_token(operation)
    if len(preview_token) != len(expected) or not _constant_time_compare(preview_token, expected):
        raise FileOpError(
            "PREVIEW_MISMATCH",
            "preview_token does not match these parameters. Preview again "
            "before executing.",
        )


def _constant_time_compare(a: str, b: str) -> bool:
    if len(a) != len(b):
        return False
    result = 0
    for x, y in zip(a, b):
        result |= ord(x) ^ ord(y)
    return result == 0


def _preview(operation: dict, summary: str) -> dict:
    return {
        "preview": True,
        "requires_confirmation": True,
        "summary": summary,
        "operation": operation,
        "preview_token": _preview_token(operation),
    }


def create_file(
    workspace: Workspace,
    relative_path: str,
    content: str = "",
    overwrite: bool = False,
    confirm: bool = False,
    preview_token: str | None = None,
) -> dict:
    resolved = workspace.resolve(relative_path)  # WorkspaceError on escape
    if resolved.exists() and not overwrite:
        raise FileOpError(
            "DEST_EXISTS",
            f"File already exists: {relative_path}. Repeat with overwrite=true to replace it.",
        )
    operation = {
        "op": "create",
        "path": relative_path,
        "content_chars": len(content),
        "content_sha": hashlib.sha256(content.encode()).hexdigest(),
        "overwrite": overwrite and resolved.exists(),
    }
    if not confirm:
        action = "Overwrite" if operation["overwrite"] else "Create"
        return _preview(operation, f"{action} file '{relative_path}' ({len(content)} chars)")
    _check_token(operation, preview_token)
    parent = resolved.parent
    if not parent.is_dir():
        raise FileOpError("PARENT_NOT_FOUND", f"Parent directory does not exist: {parent}")
    resolved.write_text(content, encoding="utf-8")
    return {"path": relative_path, "created": True, "overwritten": operation["overwrite"]}


def edit_file(
    workspace: Workspace,
    relative_path: str,
    old_text: str,
    new_text: str,
    replace_all: bool = False,
    confirm: bool = False,
    preview_token: str | None = None,
) -> dict:
    resolved = workspace.resolve(relative_path)  # WorkspaceError on escape
    if not resolved.exists():
        raise FileOpError("NOT_FOUND", f"No such file: {relative_path}")
    if not resolved.is_file():
        raise FileOpError("NOT_A_FILE", f"Not a file: {relative_path}")
    current = resolved.read_text(encoding="utf-8", errors="replace")
    occurrences = current.count(old_text)
    if occurrences == 0:
        raise FileOpError("TEXT_NOT_FOUND", f"old_text not found in: {relative_path}")
    if occurrences > 1 and not replace_all:
        raise FileOpError(
            "AMBIGUOUS_MATCH",
            f"old_text occurs {occurrences} times in {relative_path}. "
            "Repeat with replace_all=true or narrow old_text.",
        )
    operation = {
        "op": "edit",
        "path": relative_path,
        "old_sha": hashlib.sha256(old_text.encode()).hexdigest(),
        "new_sha": hashlib.sha256(new_text.encode()).hexdigest(),
        "replacements": occurrences if replace_all else 1,
    }
    if not confirm:
        return _preview(
            operation,
            f"Replace {operation['replacements']} occurrence(s) in '{relative_path}' "
            f"({len(old_text)} chars -> {len(new_text)} chars)",
        )
    _check_token(operation, preview_token)
    updated = current.replace(old_text, new_text) if replace_all else current.replace(old_text, new_text, 1)
    resolved.write_text(updated, encoding="utf-8")
    return {"path": relative_path, "edited": True, "replacements": operation["replacements"]}


def _move_copy(
    kind: str,
    workspace: Workspace,
    src: str,
    dest: str,
    confirm: bool,
    preview_token: str | None,
) -> dict:
    src_resolved = workspace.resolve(src)  # WorkspaceError on escape
    dest_resolved = workspace.resolve(dest)  # WorkspaceError on escape
    if not src_resolved.exists():
        raise FileOpError("NOT_FOUND", f"No such file: {src}")
    if src_resolved.is_dir():
        raise FileOpError(
            "DIRECTORY_NOT_SUPPORTED",
            f"v1 supports single files only, not directories: {src}",
        )
    if dest_resolved.exists():
        raise FileOpError("DEST_EXISTS", f"Destination already exists: {dest}")
    if not dest_resolved.parent.is_dir():
        raise FileOpError("PARENT_NOT_FOUND", f"Destination directory does not exist: {dest}")
    operation = {"op": kind, "src": src, "dest": dest}
    if not confirm:
        verb = "Move" if kind == "move" else "Copy"
        return _preview(operation, f"{verb} '{src}' -> '{dest}'")
    _check_token(operation, preview_token)
    if kind == "move":
        src_resolved.rename(dest_resolved)
    else:
        dest_resolved.write_bytes(src_resolved.read_bytes())
    return {"src": src, "dest": dest, kind + "d": True}


def move_file(
    workspace: Workspace,
    src: str,
    dest: str,
    confirm: bool = False,
    preview_token: str | None = None,
) -> dict:
    return _move_copy("move", workspace, src, dest, confirm, preview_token)


def copy_file(
    workspace: Workspace,
    src: str,
    dest: str,
    confirm: bool = False,
    preview_token: str | None = None,
) -> dict:
    return _move_copy("copy", workspace, src, dest, confirm, preview_token)


def delete_file(
    workspace: Workspace,
    relative_path: str,
    confirm: bool = False,
    preview_token: str | None = None,
) -> dict:
    resolved = workspace.resolve(relative_path)  # WorkspaceError on escape
    if not resolved.exists():
        raise FileOpError("NOT_FOUND", f"No such file: {relative_path}")
    if not resolved.is_file():
        raise FileOpError(
            "DIRECTORY_NOT_SUPPORTED",
            f"v1 supports single files only, use bulk flow later: {relative_path}",
        )
    operation = {"op": "delete", "path": relative_path}
    if not confirm:
        return _preview(
            operation,
            f"Permanently delete file '{relative_path}' ({resolved.stat().st_size} bytes)",
        )
    _check_token(operation, preview_token)
    resolved.unlink()
    return {"path": relative_path, "deleted": True}
