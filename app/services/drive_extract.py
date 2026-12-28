"""Drive extraction — reuses extract/chunk/embed pipeline, handles Google Workspace exports.

Supported:
- PDF, TXT, MD, CSV, XLSX (reused)
- DOCX, PPTX (new)
- Google Docs/Sheets/Slides via export mime mapping

No LLM calls — deterministic.
"""

from pathlib import Path

from app.services.extract import Segment, extract_file, FileServiceError

# Google Workspace mime → export mapping
GOOGLE_MIME_EXPORT = {
    "application/vnd.google-apps.document": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",  # docx
    "application/vnd.google-apps.spreadsheet": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",  # xlsx
    "application/vnd.google-apps.presentation": "application/vnd.openxmlformats-officedocument.presentationml.presentation",  # pptx
}

DRIVE_SUPPORTED_MIMES = {
    "application/pdf",
    "text/plain",
    "text/markdown",
    "text/csv",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
} | set(GOOGLE_MIME_EXPORT.keys())


def is_drive_supported(mime_type: str) -> bool:
    return mime_type in DRIVE_SUPPORTED_MIMES or mime_type in GOOGLE_MIME_EXPORT


def export_mime_for_google(mime_type: str) -> str | None:
    return GOOGLE_MIME_EXPORT.get(mime_type)


def _extract_docx(path: Path) -> list[Segment]:
    from docx import Document as DocxDoc

    doc = DocxDoc(str(path))
    lines = []
    for para in doc.paragraphs:
        t = para.text.strip()
        if t:
            lines.append(t)
    # tables
    for table in doc.tables:
        for row in table.rows:
            vals = [c.text.strip() for c in row.cells if c.text.strip()]
            if vals:
                lines.append(" | ".join(vals))
    text = "\n".join(lines).strip()
    return [Segment(text=text)] if text else []


def _extract_pptx(path: Path) -> list[Segment]:
    from pptx import Presentation

    prs = Presentation(str(path))
    segments: list[Segment] = []
    for idx, slide in enumerate(prs.slides, start=1):
        texts = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                t = shape.text.strip()
                if t:
                    texts.append(t)
            if shape.has_table:
                for row in shape.table.rows:
                    vals = [c.text.strip() for c in row.cells if c.text.strip()]
                    if vals:
                        texts.append(" | ".join(vals))
        if texts:
            segments.append(Segment(text="\n".join(texts), page_number=idx, section=f"slide {idx}"))
    return segments


def extract_drive_file(path: Path) -> list[Segment]:
    """Drive-aware extraction — delegates to extract_file plus docx/pptx."""
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return _extract_docx(path)
    if suffix == ".pptx":
        return _extract_pptx(path)
    # fall back to local extract (pdf, txt, md, csv, xlsx, py …)
    try:
        return extract_file(path)
    except FileServiceError:
        raise
    except Exception as exc:
        raise FileServiceError("EXTRACTION_FAILED", str(exc)) from exc
