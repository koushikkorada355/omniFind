"""Text extraction for supported formats (Step 4B).

Returns segments that preserve source location: PDF page numbers and
Markdown headings, so chunks can cite where they came from.
"""

import ast
from dataclasses import dataclass
from pathlib import Path

import pymupdf

from app.services.files import CODE_EXTENSIONS, FileServiceError

LINES_PER_SEGMENT = 200


@dataclass
class Segment:
    text: str
    page_number: int | None = None
    section: str | None = None


def _extract_pdf(path: Path) -> list[Segment]:
    segments = []
    with pymupdf.open(path) as doc:
        for page_number, page in enumerate(doc, start=1):
            text = str(page.get_text()).strip()
            if text:
                segments.append(Segment(text=text, page_number=page_number))
    return segments


def _extract_markdown(path: Path) -> list[Segment]:
    segments: list[Segment] = []
    section: str | None = None
    buffer: list[str] = []

    def flush():
        text = "\n".join(buffer).strip()
        if text:
            segments.append(Segment(text=text, section=section))

    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("#"):
            flush()
            buffer = []
            section = line.lstrip("#").strip() or None
        else:
            buffer.append(line)
    flush()
    return segments


def _extract_text(path: Path) -> list[Segment]:
    text = path.read_text(encoding="utf-8", errors="replace").strip()
    return [Segment(text=text)] if text else []


def _extract_lines(path: Path) -> list[Segment]:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    segments = []
    for start in range(0, len(lines), LINES_PER_SEGMENT):
        batch = lines[start : start + LINES_PER_SEGMENT]
        if "\n".join(batch).strip():
            segments.append(
                Segment(
                    text="\n".join(batch),
                    section=f"lines {start + 1}-{start + len(batch)}",
                )
            )
    return segments


def _extract_python(path: Path) -> list[Segment]:
    source = path.read_text(encoding="utf-8", errors="replace")
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return _extract_lines(path)

    segments: list[Segment] = []
    lines = source.splitlines()
    first_def_line = next(
        (node.lineno for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))),
        None,
    )
    if first_def_line and first_def_line > 1:
        preamble = "\n".join(lines[: first_def_line - 1]).strip()
        if preamble:
            segments.append(Segment(text=preamble, section="module"))

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            text = ast.get_source_segment(source, node) or ""
            if text.strip():
                segments.append(Segment(text=text, section=node.name))
    return segments or _extract_lines(path)


def _extract_xlsx(path: Path) -> list[Segment]:
    from openpyxl import load_workbook

    workbook = load_workbook(path, read_only=True, data_only=True)
    segments: list[Segment] = []
    try:
        for sheet in workbook.worksheets:
            lines = []
            for row in sheet.iter_rows(values_only=True):
                values = ["" if v is None else str(v) for v in row]
                if any(values):
                    lines.append(" | ".join(values))
            text = "\n".join(lines).strip()
            if text:
                segments.append(Segment(text=text, section=sheet.title))
    finally:
        workbook.close()
    return segments


def extract_file(path: Path) -> list[Segment]:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return _extract_pdf(path)
    if suffix == ".md":
        return _extract_markdown(path)
    if suffix == ".txt":
        return _extract_text(path)
    if suffix == ".py":
        return _extract_python(path)
    if suffix == ".csv":
        return _extract_lines(path)
    if suffix == ".xlsx":
        return _extract_xlsx(path)
    if suffix in CODE_EXTENSIONS:
        return _extract_lines(path)
    raise FileServiceError("UNSUPPORTED_FORMAT", f"Unsupported file format: {path.name}")
