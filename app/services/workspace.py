from pathlib import Path


class WorkspaceError(ValueError):
    """Requested path is outside the authorized workspace."""


class Workspace:
    """The single authorized workspace. All local file access goes through here."""

    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()

    def resolve(self, requested: str | Path = "") -> Path:
        target = Path(requested)
        if not target.is_absolute():
            target = self.root / target
        resolved = target.resolve()
        if not resolved.is_relative_to(self.root):
            raise WorkspaceError(f"Path escapes authorized workspace: {requested}")
        return resolved

    def info(self) -> dict:
        return {
            "root": str(self.root),
            "exists": self.root.is_dir(),
            # Mutations are gated by the preview + preview_token approval flow
            # in app.services.file_ops; delete additionally needs explicit confirm.
            "permissions": ["read", "search", "create", "edit", "move", "copy", "delete"],
        }
