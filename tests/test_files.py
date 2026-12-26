import hashlib

import pytest

from app.services.files import FileServiceError, discover_files, read_file
from app.services.workspace import Workspace, WorkspaceError


@pytest.fixture
def ws(tmp_path):
    (tmp_path / "notes.txt").write_text("machine learning notes")
    (tmp_path / "guide.md").write_text("# Guide\n\nsemantic search")
    (tmp_path / "paper.pdf").write_bytes(b"%PDF-fake")
    (tmp_path / "image.png").write_bytes(b"png")
    (tmp_path / "data.csv").write_text("a,b\n1,2")
    git_dir = tmp_path / ".git"
    git_dir.mkdir()
    (git_dir / "ignored.txt").write_text("ignored")
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "nested.txt").write_text("nested")
    outside = tmp_path.parent / "outside.txt"
    outside.write_text("secret")
    (tmp_path / "escape.txt").symlink_to(outside)
    return Workspace(tmp_path)


def test_discovery_finds_supported_only(ws):
    paths = {f["path"] for f in discover_files(ws)}
    assert paths == {"notes.txt", "guide.md", "paper.pdf", "docs/nested.txt", "data.csv"}


def test_discovery_metadata_and_hash(ws, tmp_path):
    files = {f["path"]: f for f in discover_files(ws)}
    notes = files["notes.txt"]
    assert notes["extension"] == ".txt"
    assert notes["size_bytes"] == len("machine learning notes")
    expected = hashlib.sha256(b"machine learning notes").hexdigest()
    assert notes["content_hash"] == expected
    assert notes["modified_at"].endswith("+00:00")


def test_discovery_skips_symlink_escape(ws):
    paths = {f["path"] for f in discover_files(ws)}
    assert "escape.txt" not in paths


def test_read_text_and_markdown(ws):
    assert read_file(ws, "notes.txt")["content"] == "machine learning notes"
    assert "semantic search" in read_file(ws, "guide.md")["content"]


def test_read_truncation(ws):
    (ws.root / "big.txt").write_text("x" * 100)
    result = read_file(ws, "big.txt", max_chars=10)
    assert result["truncated"] is True
    assert len(result["content"]) == 10


def test_read_pdf_not_available_yet(ws):
    with pytest.raises(FileServiceError) as exc:
        read_file(ws, "paper.pdf")
    assert exc.value.code == "EXTRACTION_NOT_AVAILABLE"


def test_read_missing_and_directory(ws):
    with pytest.raises(FileServiceError) as exc:
        read_file(ws, "nope.txt")
    assert exc.value.code == "NOT_FOUND"
    with pytest.raises(FileServiceError) as exc:
        read_file(ws, "docs")
    assert exc.value.code == "NOT_A_FILE"


def test_read_traversal_blocked_by_workspace(ws):
    with pytest.raises(WorkspaceError):
        read_file(ws, "../secret.txt")
