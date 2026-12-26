import pytest

from app.services.code import get_file_outline
from app.services.extract import extract_file
from app.services.files import FileServiceError, discover_files
from app.services.workspace import Workspace, WorkspaceError

PY_SOURCE = '''"""Auth module."""
import hashlib


class AuthService:
    def hash_password(self, password):
        return hashlib.sha256(password.encode()).hexdigest()


def verify_token(token):
    return token.startswith("jwt.")


def login(username, password):
    return verify_token("jwt." + username)
'''

JS_SOURCE = """export function createToken(user) {
  return 'jwt.' + user;
}

class SessionStore {
  save(session) { return session; }
}
"""


@pytest.fixture
def ws(tmp_path):
    (tmp_path / "auth.py").write_text(PY_SOURCE)
    (tmp_path / "app.js").write_text(JS_SOURCE)
    (tmp_path / "config.json").write_text('{"debug": true, "port": 8000}')
    (tmp_path / "notes.txt").write_text("hello")
    (tmp_path / "broken.py").write_text("def broken(:\n  pass\n")
    return Workspace(tmp_path)


def test_discovery_includes_code_and_config(ws):
    paths = {f["path"] for f in discover_files(ws)}
    assert {"auth.py", "app.js", "config.json", "notes.txt", "broken.py"} <= paths


def test_python_extraction_segments_by_symbol(ws):
    segments = extract_file(ws.root / "auth.py")
    sections = [s.section for s in segments]
    assert "AuthService" in sections
    assert "verify_token" in sections
    assert "login" in sections
    auth = next(s for s in segments if s.section == "AuthService")
    assert "hash_password" in auth.text


def test_broken_python_falls_back_to_lines(ws):
    segments = extract_file(ws.root / "broken.py")
    assert segments and "def broken" in segments[0].text
    assert (segments[0].section or "").startswith("lines ")


def test_js_extraction_line_segments(ws):
    segments = extract_file(ws.root / "app.js")
    assert any("createToken" in s.text for s in segments)


def test_python_outline_with_nesting_and_lines(ws):
    result = get_file_outline(ws, "auth.py")
    by_name = {s["name"]: s for s in result["symbols"]}
    assert by_name["AuthService"]["kind"] == "class"
    assert by_name["AuthService"]["line"] == 5
    assert by_name["hash_password"]["parent"] == "AuthService"
    assert by_name["verify_token"]["parent"] is None


def test_js_outline_patterns(ws):
    result = get_file_outline(ws, "app.js")
    names = {s["name"] for s in result["symbols"]}
    assert {"createToken", "SessionStore"} <= names


def test_json_outline_top_level_keys(ws):
    result = get_file_outline(ws, "config.json")
    assert [s["name"] for s in result["symbols"]] == ["debug", "port"]


def test_outline_errors(ws):
    with pytest.raises(FileServiceError) as exc:
        get_file_outline(ws, "notes.txt")
    assert exc.value.code == "UNSUPPORTED_FORMAT"
    with pytest.raises(FileServiceError) as exc:
        get_file_outline(ws, "missing.py")
    assert exc.value.code == "NOT_FOUND"
    with pytest.raises(WorkspaceError):
        get_file_outline(ws, "../outside.py")
