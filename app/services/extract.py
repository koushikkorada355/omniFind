"""Text extraction for supported formats (Step 4B).

Returns segments that preserve source location: PDF page numbers and
Markdown headings, so chunks can cite where they came from.
"""

from dataclasses import dataclass
from pathlib import Path

import pymupdf

from app.services.files import FileServiceError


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


def extract_file(path: Path) -> list[Segment]:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return _extract_pdf(path)
    if suffix == ".md":
        return _extract_markdown(path)
    if suffix == ".txt":
        return _extract_text(path)
    raise FileServiceError("UNSUPPORTED_FORMAT", f"Unsupported file format: {path.name}")
