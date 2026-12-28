import pytest

from app.services.workspace import Workspace, WorkspaceError


@pytest.fixture
def ws(tmp_path):
    (tmp_path / "notes.txt").write_text("hello")
    sub = tmp_path / "docs"
    sub.mkdir()
    (sub / "ml.pdf").write_bytes(b"%PDF-fake")
    return Workspace(tmp_path)


def test_resolve_inside_workspace(ws, tmp_path):
    assert ws.resolve("notes.txt") == tmp_path / "notes.txt"
    assert ws.resolve("docs/ml.pdf") == tmp_path / "docs" / "ml.pdf"
    assert ws.resolve("") == tmp_path


def test_resolve_absolute_inside_workspace(ws, tmp_path):
    assert ws.resolve(tmp_path / "notes.txt") == tmp_path / "notes.txt"


@pytest.mark.parametrize("evil", ["../secret.txt", "docs/../../secret.txt", "/etc/passwd"])
def test_traversal_rejected(ws, evil):
    with pytest.raises(WorkspaceError):
        ws.resolve(evil)


def test_symlink_escape_rejected(ws, tmp_path):
    outside = tmp_path.parent / "outside.txt"
    outside.write_text("secret")
    (tmp_path / "link.txt").symlink_to(outside)
    with pytest.raises(WorkspaceError):
        ws.resolve("link.txt")


def test_symlink_inside_workspace_allowed(ws, tmp_path):
    (tmp_path / "alias.txt").symlink_to(tmp_path / "notes.txt")
    assert ws.resolve("alias.txt") == tmp_path / "notes.txt"


def test_info_reports_permissions_with_approval_gated_writes(ws):
    info = ws.info()
    assert info["exists"] is True
    # Mutations exist but are gated by the preview + preview_token approval
    # flow in app.services.file_ops (Step 12).
    assert info["permissions"] == ["read", "search", "create", "edit", "move", "copy", "delete"]
