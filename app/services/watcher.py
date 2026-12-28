"""Filesystem watcher that enqueues per-file Celery sync tasks (Watchdog).

Debounces rapid duplicate events per path and coalesces bursts so the
indexing pipeline is not hammered. All path checks go through Workspace
so nothing outside the authorized root is ever enqueued.
"""

import logging
import threading
import time
from pathlib import Path

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from app.core.config import settings
from app.services.files import EXCLUDED_DIRS, SUPPORTED_EXTENSIONS
from app.services.workspace import Workspace

log = logging.getLogger(__name__)

DEBOUNCE_SECONDS = 0.8


def _relative_or_none(workspace: Workspace, abs_path: str) -> str | None:
    """Return workspace-relative path or None if outside / excluded."""
    try:
        p = Path(abs_path)
        # Resolve the path relative to workspace root for containment check.
        # Use workspace.resolve to enforce the boundary.
        # For performance, do a quick prefix check first.
        resolved = p.resolve()
        if not resolved.is_relative_to(workspace.root):
            return None
        rel = str(resolved.relative_to(workspace.root))
        # Exclude .git etc. at any level.
        if any(part in EXCLUDED_DIRS for part in Path(rel).parts):
            return None
        return rel
    except Exception:
        return None


class DebouncedHandler(FileSystemEventHandler):
    """Coalesces rapid events per path; enqueues Celery tasks after debounce window."""

    def __init__(self, workspace: Workspace):
        super().__init__()
        self.workspace = workspace
        # path -> (kind, dest, timer)
        self._pending: dict[str, tuple[str, str | None, threading.Timer]] = {}
        self._lock = threading.Lock()

    def _schedule(self, key: str, kind: str, dest: str | None = None) -> None:
        with self._lock:
            # Cancel existing timer for this key and replace.
            existing = self._pending.get(key)
            if existing:
                try:
                    existing[2].cancel()
                except Exception:
                    pass

            # Coalesce: if we already had a pending move for this key, keep move semantics.
            # For file paths, key is dest for moved, else path.
            # Simple strategy: always replace with latest kind, but if prior was created
            # and new is modified, keep as created (more accurate).
            if existing and existing[0] == "created" and kind == "modified":
                kind = "created"
                dest = existing[1]

            timer = threading.Timer(DEBOUNCE_SECONDS, self._fire, args=(key, kind, dest))
            timer.daemon = True
            self._pending[key] = (kind, dest, timer)
            timer.start()
            log.debug("scheduled %s %s dest=%s", kind, key, dest)

    def _fire(self, key: str, kind: str, dest: str | None) -> None:
        with self._lock:
            self._pending.pop(key, None)
        # Import here to avoid circular import at module load.
        from app.tasks.jobs import sync_created_task, sync_deleted_task, sync_modified_task, sync_moved_task

        try:
            if kind == "created":
                log.info("enqueue sync_created %s", key)
                sync_created_task.delay(key)
            elif kind == "modified":
                log.info("enqueue sync_modified %s", key)
                sync_modified_task.delay(key)
            elif kind == "deleted":
                log.info("enqueue sync_deleted %s", key)
                sync_deleted_task.delay(key)
            elif kind == "moved":
                log.info("enqueue sync_moved %s -> %s", key, dest)
                sync_moved_task.delay(key, dest or "")
        except Exception as exc:
            log.exception("failed to enqueue %s %s: %s", kind, key, exc)

    # ---- Watchdog callbacks -------------------------------------------------

    def on_created(self, event: FileSystemEvent) -> None:
        if event.is_directory:
            return
        rel = _relative_or_none(self.workspace, event.src_path)
        if rel is None:
            return
        # Only enqueue supported extensions.
        if Path(rel).suffix.lower() not in SUPPORTED_EXTENSIONS:
            return
        self._schedule(rel, "created")

    def on_modified(self, event: FileSystemEvent) -> None:
        if event.is_directory:
            return
        rel = _relative_or_none(self.workspace, event.src_path)
        if rel is None:
            return
        if Path(rel).suffix.lower() not in SUPPORTED_EXTENSIONS:
            return
        self._schedule(rel, "modified")

    def on_deleted(self, event: FileSystemEvent) -> None:
        if event.is_directory:
            return
        # For deletes, src_path may not resolve (file gone), so try without resolve.
        # Fall back to string manipulation.
        try:
            rel = str(Path(event.src_path).resolve().relative_to(self.workspace.root))
        except Exception:
            try:
                rel = str(Path(event.src_path).relative_to(str(self.workspace.root)))
            except Exception:
                return
        if any(part in EXCLUDED_DIRS for part in Path(rel).parts):
            return
        # For deletes we don't filter by extension — the indexed file could be any supported type.
        self._schedule(rel, "deleted")

    def on_moved(self, event: FileSystemEvent) -> None:
        if event.is_directory:
            return
        # src -> dest
        src_rel = _relative_or_none(self.workspace, event.src_path)
        dest_rel = _relative_or_none(self.workspace, event.dest_path)
        # If dest is outside workspace, treat as delete of src.
        if dest_rel is None:
            if src_rel is not None:
                self._schedule(src_rel, "deleted")
            return
        if src_rel is None:
            # Move into workspace from outside — treat as created at dest.
            if Path(dest_rel).suffix.lower() not in SUPPORTED_EXTENSIONS:
                return
            self._schedule(dest_rel, "created")
            return
        # Both inside — coalesce as moved.
        # Cancel any pending for src, and schedule moved keyed by src.
        with self._lock:
            pending_src = self._pending.pop(src_rel, None)
            if pending_src:
                try:
                    pending_src[2].cancel()
                except Exception:
                    pass
        # Also cancel any pending for dest (overwrite case).
        with self._lock:
            pending_dest = self._pending.pop(dest_rel, None)
            if pending_dest:
                try:
                    pending_dest[2].cancel()
                except Exception:
                    pass
        # Schedule moved with key=src, dest=dest.
        self._schedule(src_rel, "moved", dest_rel)


def start_watcher(stop_event: threading.Event | None = None) -> Observer:
    workspace = Workspace(settings.local_workspace_root)
    handler = DebouncedHandler(workspace)
    observer = Observer()
    observer.schedule(handler, str(workspace.root), recursive=True)
    observer.start()
    log.info("watching %s (recursive)", workspace.root)

    if stop_event is not None:
        # Caller will manage lifecycle.
        return observer

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        observer.stop()
    observer.join()
    return observer


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    start_watcher()
