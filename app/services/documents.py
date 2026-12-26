"""Document content retrieval for understanding tasks (Step 8).

Returns extracted segments with their source locations so answers can
cite page/section, bounded by a character budget.
"""

from app.services.extract import extract_file
from app.services.files import FileServiceError
from app.services.workspace import Workspace, WorkspaceError

MAX_DOCUMENT_CHARS = 30_000


def get_document_text(
    workspace: Workspace, relative_path: str, max_chars: int = MAX_DOCUMENT_CHARS
) -> dict:
    resolved = workspace.resolve(relative_path)  # WorkspaceError on escape
    if not resolved.exists():
        raise FileServiceError("NOT_FOUND", f"No such file: {relative_path}")
    if not resolved.is_file():
        raise FileServiceError("NOT_A_FILE", f"Not a file: {relative_path}")

    segments = extract_file(resolved)  # FileServiceError UNSUPPORTED_FORMAT
    if not segments:
        raise FileServiceError("NO_EXTRACTABLE_TEXT", f"No extractable text in: {relative_path}")

    sections: list[dict] = []
    used = 0
    truncated = False
    for segment in segments:
        remaining = max_chars - used
        if remaining <= 0:
            truncated = True
            break
        text = segment.text[:remaining]
        if len(text) < len(segment.text):
            truncated = True
        used += len(text)
        sections.append(
            {"page_number": segment.page_number, "section": segment.section, "text": text}
        )

    return {
        "path": relative_path,
        "sections": sections,
        "truncated": truncated,
        "total_chars": sum(len(s.text) for s in segments),
    }
