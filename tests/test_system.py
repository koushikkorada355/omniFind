import shutil
import subprocess

import pytest

from app.services.files import FileServiceError
from app.services.system import (
    SystemServiceError,
    get_env_info,
    get_git_diff,
    get_git_log,
    get_git_status,
    run_allowed_command,
)
from app.services.workspace import Workspace, WorkspaceError

pytestmark = pytest.mark.skipif(
    shutil.which("git") is None, reason="git executable required"
)


@pytest.fixture
def repo(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "t@t.t"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=tmp_path, check=True)
    (tmp_path / "app.py").write_text("print('hi')\n")
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-qm", "initial"], cwd=tmp_path, check=True)
    return Workspace(tmp_path)


def test_git_status_clean(repo):
    status = get_git_status(repo)
    assert status["clean"] is True
    assert status["changes"] == []
    assert status["branch"]


def test_git_status_dirty_and_diff(repo, tmp_path):
    (tmp_path / "app.py").write_text("print('changed')\n")
    status = get_git_status(repo)
    assert status["clean"] is False
    assert any("app.py" in line for line in status["changes"])

    diff = get_git_diff(repo, path="app.py")
    assert "changed" in diff["diff"]

    stat = get_git_diff(repo)
    assert "app.py" in stat["diff"]

    # Escaping the workspace root is a workspace violation.
    with pytest.raises(WorkspaceError):
        get_git_diff(repo, subpath=".", path="../outside.py")


def test_git_log(repo):
    log = get_git_log(repo)
    assert len(log["commits"]) == 1
    assert log["commits"][0]["message"] == "initial"


def test_git_log_max_count_validation(repo):
    with pytest.raises(SystemServiceError) as exc:
        get_git_log(repo, max_count=0)
    assert exc.value.code == "INVALID_ARGUMENT"


def test_not_a_git_repo(tmp_path):
    ws = Workspace(tmp_path)
    with pytest.raises(SystemServiceError) as exc:
        get_git_status(ws)
    assert exc.value.code == "NOT_A_GIT_REPO"


def test_traversal_blocked(repo):
    with pytest.raises(WorkspaceError):
        get_git_status(repo, "../outside")


def test_missing_and_file_cwd(repo, tmp_path):
    with pytest.raises(FileServiceError) as exc:
        get_git_status(repo, "nope")
    assert exc.value.code == "NOT_FOUND"
    with pytest.raises(FileServiceError) as exc:
        get_git_status(repo, "app.py")
    assert exc.value.code == "NOT_A_DIRECTORY"


def test_run_allowed_python_version(repo):
    result = run_allowed_command(repo, "python_version")
    assert result["returncode"] == 0
    assert "Python" in result["output"]


def test_run_unknown_command_rejected(repo):
    with pytest.raises(SystemServiceError) as exc:
        run_allowed_command(repo, "rm -rf /")
    assert exc.value.code == "COMMAND_NOT_ALLOWED"


def test_env_info_shape():
    info = get_env_info()
    assert info["python_version"][0].isdigit()
    assert info["platform"]
    assert info["executable"]
