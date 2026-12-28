"""Constrained system & development operations (Step 11).

Read-only by design: every command runs without a shell, inside the
authorized workspace, with a timeout and truncated output. Anything not
on the allowlist is rejected - there is no unrestricted shell.
"""

import platform
import subprocess
import sys
from pathlib import Path

from app.services.files import FileServiceError
from app.services.workspace import Workspace, WorkspaceError

COMMAND_TIMEOUT = 30
MAX_OUTPUT_CHARS = 20_000

ALLOWED_COMMANDS = {
    "python_version": [sys.executable, "--version"],
    "pip_list": [sys.executable, "-m", "pip", "list", "--format=freeze"],
    "pytest_collect": [sys.executable, "-m", "pytest", "--collect-only", "-q", "."],
}


class SystemServiceError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _resolve_cwd(workspace: Workspace, subpath: str = "") -> Path:
    resolved = workspace.resolve(subpath)  # WorkspaceError on escape
    if not resolved.exists():
        raise FileServiceError("NOT_FOUND", f"No such directory: {subpath or '.'}")
    if not resolved.is_dir():
        raise FileServiceError("NOT_A_DIRECTORY", f"Not a directory: {subpath}")
    return resolved


def _run(argv: list[str], cwd: Path) -> dict:
    try:
        proc = subprocess.run(
            argv,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=COMMAND_TIMEOUT,
            shell=False,
        )
    except subprocess.TimeoutExpired:
        raise SystemServiceError(
            "COMMAND_TIMEOUT", f"Command timed out after {COMMAND_TIMEOUT}s"
        )
    except FileNotFoundError:
        raise SystemServiceError("COMMAND_NOT_FOUND", f"Executable not found: {argv[0]}")
    output = (proc.stdout or "") + (proc.stderr or "")
    return {
        "returncode": proc.returncode,
        "output": output[:MAX_OUTPUT_CHARS],
        "truncated": len(output) > MAX_OUTPUT_CHARS,
    }


def _ensure_git_repo(cwd: Path) -> None:
    result = _run(["git", "rev-parse", "--is-inside-work-tree"], cwd)
    if result["returncode"] != 0 or "true" not in result["output"]:
        raise SystemServiceError("NOT_A_GIT_REPO", f"Not a git repository: {cwd}")


def get_git_status(workspace: Workspace, subpath: str = "") -> dict:
    cwd = _resolve_cwd(workspace, subpath)
    _ensure_git_repo(cwd)
    result = _run(["git", "status", "--short", "--branch"], cwd)
    if result["returncode"] != 0:
        raise SystemServiceError("GIT_ERROR", result["output"][:500])
    lines = [line for line in result["output"].splitlines() if line]
    branch = lines[0].lstrip("#").strip() if lines and lines[0].startswith("##") else None
    changes = [line for line in lines if not line.startswith("##")]
    return {
        "path": subpath or ".",
        "branch": branch,
        "clean": len(changes) == 0,
        "changes": changes,
    }


def get_git_log(workspace: Workspace, subpath: str = "", max_count: int = 20) -> dict:
    if not 1 <= max_count <= 50:
        raise SystemServiceError("INVALID_ARGUMENT", "max_count must be between 1 and 50")
    cwd = _resolve_cwd(workspace, subpath)
    _ensure_git_repo(cwd)
    result = _run(
        ["git", "log", "--oneline", "--no-color", f"--max-count={max_count}"], cwd
    )
    if result["returncode"] != 0:
        raise SystemServiceError("GIT_ERROR", result["output"][:500])
    commits = [
        {"hash": parts[0], "message": " ".join(parts[1:])}
        for line in result["output"].splitlines()
        if (parts := line.split())
    ]
    return {"path": subpath or ".", "commits": commits}


def get_git_diff(workspace: Workspace, subpath: str = "", path: str | None = None) -> dict:
    cwd = _resolve_cwd(workspace, subpath)
    _ensure_git_repo(cwd)
    if path is not None:
        # Path is relative to the git directory (subpath), not the workspace root.
        target = (cwd / path).resolve()
        if not target.is_relative_to(workspace.root):
            raise WorkspaceError(f"Path escapes authorized workspace: {path}")
        try:
            relative = str(target.relative_to(cwd))
        except ValueError:
            raise SystemServiceError(
                "PATH_OUTSIDE_CWD", f"File is outside the git directory: {path}"
            )
        argv = ["git", "diff", "--no-color", "--", relative]
    else:
        argv = ["git", "diff", "--stat", "--no-color"]
    result = _run(argv, cwd)
    if result["returncode"] != 0:
        raise SystemServiceError("GIT_ERROR", result["output"][:500])
    return {
        "path": subpath or ".",
        "file": path,
        "diff": result["output"],
        "truncated": result["truncated"],
    }


def get_env_info() -> dict:
    return {
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "executable": sys.executable,
    }


def run_allowed_command(workspace: Workspace, command: str, subpath: str = "") -> dict:
    if command not in ALLOWED_COMMANDS:
        raise SystemServiceError(
            "COMMAND_NOT_ALLOWED",
            f"Unknown command '{command}'. Allowed: {sorted(ALLOWED_COMMANDS)}",
        )
    cwd = _resolve_cwd(workspace, subpath)
    result = _run(list(ALLOWED_COMMANDS[command]), cwd)
    return {
        "command": command,
        "path": subpath or ".",
        "returncode": result["returncode"],
        "output": result["output"],
        "truncated": result["truncated"],
    }
