import pytest

from app.services.files import FileServiceError
from app.services.workspace import Workspace
from app.services.workspace_analysis import (
    find_duplicate_files,
    find_empty_folders,
    find_large_files,
    get_workspace_stats,
    suggest_organization,
)


@pytest.fixture
def ws(tmp_path):
    (tmp_path / "a.txt").write_text("same content")
    (tmp_path / "b.txt").write_text("same content")
    (tmp_path / "c.txt").write_text("unique")
    (tmp_path / "big.bin.txt").write_bytes(b"x" * 2048)
    (tmp_path / "empty_dir").mkdir()
    (tmp_path / "nested").mkdir()
    (tmp_path / "nested" / "inner_empty").mkdir()
    (tmp_path / "with_file").mkdir()
    (tmp_path / "with_file" / "x.txt").write_text("hi")
    return Workspace(tmp_path)


def test_stats(ws):
    stats = get_workspace_stats(ws)
    assert stats["total_files"] == 5  # a,b,c,big,with_file/x
    assert stats["total_bytes"] > 0
    assert stats["by_extension"][".txt"] == 5


def test_duplicates(ws):
    result = find_duplicate_files(ws)
    assert result["duplicate_groups"] == 1
    assert result["duplicate_files"] == 2
    assert {f["path"] for f in result["groups"][0]["files"]} == {"a.txt", "b.txt"}


def test_large_files(ws):
    result = find_large_files(ws, threshold_bytes=1000)
    assert result["count"] == 1
    assert result["files"][0]["path"] == "big.bin.txt"
    with pytest.raises(FileServiceError) as exc:
        find_large_files(ws, threshold_bytes=0)
    assert exc.value.code == "INVALID_ARGUMENT"


def test_empty_folders(ws):
    result = find_empty_folders(ws)
    assert "empty_dir" in result["folders"]
    assert "nested/inner_empty" in result["folders"]
    assert "with_file" not in result["folders"]
    # nested contains only an empty subfolder and no file, so it is also empty
    assert "nested" in result["folders"]


def test_suggest_organization(ws, tmp_path):
    # Root has 4 .txt files, so suggest grouping.
    result = suggest_organization(ws)
    assert any(s["extension"] == ".txt" for s in result["suggestions"])
    txt_suggestion = next(s for s in result["suggestions"] if s["extension"] == ".txt")
    assert "a.txt" in txt_suggestion["files"]
    # Already-organized file not suggested.
    assert "with_file/x.txt" not in txt_suggestion["files"]
