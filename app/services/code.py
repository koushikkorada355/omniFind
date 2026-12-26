"""Code outline extraction (Step 9).

Python uses AST (precise symbols with line ranges and nesting);
other languages use declaration patterns; JSON/YAML expose top-level keys.
Deterministic code only - no LLM.
"""

import ast
import json
import re

from app.services.files import CODE_EXTENSIONS, FileServiceError
from app.services.workspace import Workspace

_DECLARATION_PATTERNS = [
    (re.compile(r"^\s*(?:export\s+)?(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\("), "function"),
    (re.compile(r"^\s*(?:export\s+)?class\s+([A-Za-z_$][\w$]*)"), "class"),
    (re.compile(r"^\s*func\s+(?:\([^)]*\)\s*)?([A-Za-z_][\w]*)\s*\("), "function"),
    (re.compile(r"^\s*(?:public|private|protected|static|\s)+[\w<>\[\]]+\s+([A-Za-z_][\w]*)\s*\([^)]*\)\s*(?:throws[\w\s,]*)?\{"), "function"),
    (re.compile(r"^\s*(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?\("), "function"),
    (re.compile(r"^\s*(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?function"), "function"),
]


def _python_outline(source: str) -> list[dict]:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return _pattern_outline(source)

    symbols: list[dict] = []

    def visit(node: ast.AST, parent: str | None) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                kind = "class"
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                kind = "function"
            else:
                visit(child, parent)
                continue
            symbols.append(
                {
                    "name": child.name,
                    "kind": kind,
                    "line": child.lineno,
                    "end_line": child.end_lineno,
                    "parent": parent,
                }
            )
            visit(child, child.name)

    visit(tree, None)
    return symbols


def _pattern_outline(source: str) -> list[dict]:
    symbols = []
    for number, line in enumerate(source.splitlines(), start=1):
        for pattern, kind in _DECLARATION_PATTERNS:
            match = pattern.search(line)
            if match:
                symbols.append(
                    {"name": match.group(1), "kind": kind, "line": number, "end_line": None, "parent": None}
                )
                break
    return symbols


def _config_outline(path) -> list[dict]:
    suffix = path.suffix.lower()
    symbols = []
    if suffix == ".json":
        try:
            data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
        except json.JSONDecodeError:
            return []
        if isinstance(data, dict):
            symbols = [
                {"name": key, "kind": "key", "line": None, "end_line": None, "parent": None}
                for key in data
            ]
    else:  # yaml/yml: top-level keys
        for number, line in enumerate(
            path.read_text(encoding="utf-8", errors="replace").splitlines(), start=1
        ):
            match = re.match(r"^([A-Za-z_][\w.-]*)\s*:", line)
            if match:
                symbols.append(
                    {"name": match.group(1), "kind": "key", "line": number, "end_line": None, "parent": None}
                )
    return symbols


def get_file_outline(workspace: Workspace, relative_path: str) -> dict:
    resolved = workspace.resolve(relative_path)  # WorkspaceError on escape
    if not resolved.exists():
        raise FileServiceError("NOT_FOUND", f"No such file: {relative_path}")
    if not resolved.is_file():
        raise FileServiceError("NOT_A_FILE", f"Not a file: {relative_path}")
    suffix = resolved.suffix.lower()
    if suffix not in CODE_EXTENSIONS:
        raise FileServiceError("UNSUPPORTED_FORMAT", f"Not a code file: {relative_path}")

    if suffix == ".py":
        symbols = _python_outline(resolved.read_text(encoding="utf-8", errors="replace"))
    elif suffix in {".json", ".yaml", ".yml"}:
        symbols = _config_outline(resolved)
    else:
        symbols = _pattern_outline(resolved.read_text(encoding="utf-8", errors="replace"))

    return {"path": relative_path, "language": suffix.lstrip("."), "symbols": symbols}
