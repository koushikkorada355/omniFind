"""Workspace inspection for automation (Step 13).

Deterministic analysis only: duplicates by content hash, large files by size,
empty folders, and overall stats. No LLM, no mutations here - the Automation
Agent decides what to do with the results.
"""

from collections import defaultdict
from pathlib import Path

from app.services.files import EXCLUDED_DIRS, FileServiceError, discover_files, file_metadata
from app.services.workspace import Workspace, WorkspaceError

DEFAULT_LARGE_FILE_BYTES = 1_048_576  # 1 MiB


def get_workspace_stats(workspace: Workspace) -> dict:
    files = discover_files(workspace)
    total_bytes = sum(f["size_bytes"] for f in files)
    by_extension: dict[str, int] = defaultdict(int)
    for f in files:
        by_extension[f["extension"] or "(no extension)"] += 1
    return {
        "total_files": len(files),
        "total_bytes": total_bytes,
        "by_extension": dict(sorted(by_extension.items())),
    }


def find_duplicate_files(workspace: Workspace) -> dict:
    files = discover_files(workspace)
    by_hash: dict[str, list[dict]] = defaultdict(list)
    for f in files:
        by_hash[f["content_hash"]].append(f)
    groups = []
    for content_hash, members in by_hash.items():
        if len(members) > 1:
            groups.append(
                {
                    "content_hash": content_hash,
                    "count": len(members),
                    "total_bytes": sum(m["size_bytes"] for m in members),
                    "files": sorted(members, key=lambda m: m["path"]),
                }
            )
    groups.sort(key=lambda g: g["total_bytes"], reverse=True)
    duplicate_file_count = 0
    for g in groups:
        duplicate_file_count += int(g["count"])  # type: ignore[arg-type]
    return {"groups": groups, "duplicate_groups": len(groups), "duplicate_files": duplicate_file_count}


def find_large_files(workspace: Workspace, threshold_bytes: int = DEFAULT_LARGE_FILE_BYTES) -> dict:
    if threshold_bytes <= 0:
        raise FileServiceError("INVALID_ARGUMENT", "threshold_bytes must be > 0")
    files = discover_files(workspace)
    large = [f for f in files if f["size_bytes"] >= threshold_bytes]
    large.sort(key=lambda f: f["size_bytes"], reverse=True)
    return {"threshold_bytes": threshold_bytes, "count": len(large), "files": large}


def find_empty_folders(workspace: Workspace) -> dict:
    empty: list[str] = []
    for path in sorted(workspace.root.rglob("*")):
        if not path.is_dir():
            continue
        relative = path.relative_to(workspace.root)
        if any(part in EXCLUDED_DIRS for part in relative.parts):
            continue
        try:
            resolved = workspace.resolve(relative)
        except WorkspaceError:
            continue
        # Empty if no file (any depth) and no non-excluded subdir inside it.
        has_content = False
        for child in resolved.rglob("*"):
            child_rel = child.relative_to(workspace.root)
            if any(part in EXCLUDED_DIRS for part in child_rel.parts):
                continue
            try:
                workspace.resolve(child_rel)
            except WorkspaceError:
                continue
            if child.is_file() or child.is_dir():
                # Need at least one file to count as non-empty; empty subdirs alone don't count.
                if child.is_file():
                    has_content = True
                    break
                # Check if subdir itself contains a file.
                if any(p.is_file() for p in child.rglob("*")):
                    has_content = True
                    break
        if not has_content:
            # Also ensure the directory itself is truly empty of files (not just excluded).
            if not any(p.is_file() for p in resolved.rglob("*") if not any(part in EXCLUDED_DIRS for part in p.relative_to(workspace.root).parts)):
                empty.append(str(relative))
    # Deduplicate parents that contain only empty children already listed - keep leaf empties.
    # Simpler: return all empties sorted; caller can decide.
    return {"count": len(empty), "folders": sorted(empty)}


def suggest_organization(workspace: Workspace) -> dict:
    files = discover_files(workspace)
    by_extension: dict[str, list[str]] = defaultdict(list)
    for f in files:
        # Only suggest for files at workspace root (not already organized).
        if "/" not in f["path"]:
            by_extension[f["extension"] or "(no extension)"].append(f["path"])
    suggestions = []
    for ext, paths in sorted(by_extension.items()):
        if len(paths) >= 2:
            folder = ext.lstrip(".") or "other"
            suggestions.append(
                {
                    "extension": ext,
                    "folder": folder,
                    "files": sorted(paths),
                    "count": len(paths),
                }
            )
    return {"suggestions": suggestions}
