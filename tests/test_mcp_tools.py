import pytest

import app.mcp.server as mcp_server
from app.services.workspace import Workspace


@pytest.fixture
def tools(tmp_path, monkeypatch):
    (tmp_path / "notes.txt").write_text("hello")
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "ml.pdf").write_bytes(b"%PDF-fake")
    monkeypatch.setattr(mcp_server, "WORKSPACE", Workspace(tmp_path))
    return mcp_server


def test_get_workspace_info(tools):
    info = tools.get_workspace_info()
    assert info["exists"] is True
    assert info["permissions"] == ["read", "search", "create", "edit", "move", "copy", "delete"]


def test_list_files_root(tools):
    result = tools.list_files("")
    names = {e["name"] for e in result["entries"]}
    assert names == {"notes.txt", "docs"}
    by_name = {e["name"]: e for e in result["entries"]}
    assert by_name["docs"]["type"] == "directory"
    assert by_name["notes.txt"]["size_bytes"] == 5


def test_list_files_subdirectory(tools):
    result = tools.list_files("docs")
    assert [e["path"] for e in result["entries"]] == ["docs/ml.pdf"]


def test_list_files_outside_workspace_returns_structured_error(tools):
    result = tools.list_files("../secret")
    assert result["error"]["code"] == "PATH_OUTSIDE_WORKSPACE"


def test_list_files_not_found(tools):
    result = tools.list_files("missing")
    assert result["error"]["code"] == "NOT_FOUND"


def test_list_files_on_file_is_not_a_directory(tools):
    result = tools.list_files("notes.txt")
    assert result["error"]["code"] == "NOT_A_DIRECTORY"


def test_check_path(tools):
    assert tools.check_path("docs/ml.pdf") == {
        "allowed": True,
        "path": "docs/ml.pdf",
        "exists": True,
        "type": "file",
    }
    outside = tools.check_path("/etc/passwd")
    assert outside["error"]["code"] == "PATH_OUTSIDE_WORKSPACE"
