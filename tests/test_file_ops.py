import pytest

from app.services.file_ops import (
    copy_file,
    create_file,
    delete_file,
    edit_file,
    move_file,
    FileOpError,
)
from app.services.workspace import Workspace, WorkspaceError


@pytest.fixture
def ws(tmp_path):
    (tmp_path / "notes.txt").write_text("hello world")
    (tmp_path / "docs").mkdir()
    return Workspace(tmp_path)


def execute(fn, *args, **kwargs):
    preview = fn(*args, confirm=False, **kwargs)
    assert preview["preview"] is True
    assert preview["requires_confirmation"] is True
    return fn(*args, confirm=True, preview_token=preview["preview_token"], **kwargs)


def test_create_and_read_back(ws, tmp_path):
    result = execute(create_file, ws, "docs/new.txt", content="hi")
    assert result == {"path": "docs/new.txt", "created": True, "overwritten": False}
    assert (tmp_path / "docs" / "new.txt").read_text() == "hi"


def test_create_existing_needs_overwrite(ws):
    with pytest.raises(FileOpError) as exc:
        create_file(ws, "notes.txt", content="x")
    assert exc.value.code == "DEST_EXISTS"
    result = execute(create_file, ws, "notes.txt", content="x", overwrite=True)
    assert result["overwritten"] is True


def test_create_missing_parent(ws):
    with pytest.raises(FileOpError) as exc:
        execute(create_file, ws, "nodir/f.txt", content="x")
    assert exc.value.code == "PARENT_NOT_FOUND"


def test_edit_single_replacement(ws, tmp_path):
    result = execute(edit_file, ws, "notes.txt", old_text="world", new_text="there")
    assert result["replacements"] == 1
    assert (tmp_path / "notes.txt").read_text() == "hello there"


def test_edit_ambiguous_without_replace_all(ws):
    (ws.root / "multi.txt").write_text("a a a")
    with pytest.raises(FileOpError) as exc:
        edit_file(ws, "multi.txt", old_text="a", new_text="b")
    assert exc.value.code == "AMBIGUOUS_MATCH"
    result = execute(edit_file, ws, "multi.txt", old_text="a", new_text="b", replace_all=True)
    assert result["replacements"] == 3


def test_edit_text_not_found(ws):
    with pytest.raises(FileOpError) as exc:
        edit_file(ws, "notes.txt", old_text="zzz", new_text="y")
    assert exc.value.code == "TEXT_NOT_FOUND"


def test_move_and_copy(ws, tmp_path):
    moved = execute(move_file, ws, "notes.txt", "docs/notes.txt")
    assert moved["moved"] is True
    assert not (tmp_path / "notes.txt").exists()

    copied = execute(copy_file, ws, "docs/notes.txt", "copy.txt")
    assert copied["copyd"] is True
    assert (tmp_path / "copy.txt").exists()
    assert (tmp_path / "docs" / "notes.txt").exists()


def test_move_dest_exists_and_directory_rejected(ws):
    with pytest.raises(FileOpError) as exc:
        move_file(ws, "notes.txt", "docs")
    assert exc.value.code in ("DEST_EXISTS", "DIRECTORY_NOT_SUPPORTED")
    with pytest.raises(FileOpError) as exc:
        move_file(ws, "docs", "docs2")
    assert exc.value.code == "DIRECTORY_NOT_SUPPORTED"


def test_delete_requires_confirm_and_token(ws, tmp_path):
    with pytest.raises(FileOpError) as exc:
        delete_file(ws, "notes.txt", confirm=True)
    assert exc.value.code == "CONFIRMATION_REQUIRED"

    preview = delete_file(ws, "notes.txt")
    with pytest.raises(FileOpError) as exc:
        delete_file(ws, "notes.txt", confirm=True, preview_token="tampered-token-00")
    assert exc.value.code == "PREVIEW_MISMATCH"

    result = delete_file(ws, "notes.txt", confirm=True, preview_token=preview["preview_token"])
    assert result == {"path": "notes.txt", "deleted": True}
    assert not (tmp_path / "notes.txt").exists()


def test_delete_directory_rejected(ws):
    with pytest.raises(FileOpError) as exc:
        delete_file(ws, "docs")
    assert exc.value.code == "DIRECTORY_NOT_SUPPORTED"


def test_token_bound_to_params(ws):
    preview = create_file(ws, "a.txt", content="one")
    with pytest.raises(FileOpError) as exc:
        create_file(ws, "a.txt", content="two", confirm=True, preview_token=preview["preview_token"])
    assert exc.value.code == "PREVIEW_MISMATCH"


def test_traversal_blocked(ws):
    with pytest.raises(WorkspaceError):
        create_file(ws, "../escape.txt", content="x")
    with pytest.raises(WorkspaceError):
        delete_file(ws, "/etc/passwd")
