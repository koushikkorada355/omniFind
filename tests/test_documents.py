import pymupdf
import pytest

from app.services.documents import get_document_text
from app.services.files import FileServiceError
from app.services.workspace import Workspace, WorkspaceError


@pytest.fixture
def ws(tmp_path):
    path = tmp_path / "Notes_01.pdf"
    with pymupdf.open() as doc:
        for text in ("Machine learning introduction.", "Gradient descent optimizes loss."):
            page = doc.new_page()
            page.insert_text((72, 72), text)
        doc.save(path)
    (tmp_path / "guide.md").write_text("# ML\n\nSupervised learning.\n\n## DL\n\nNeural networks.")
    (tmp_path / "empty.txt").write_text("   ")
    return Workspace(tmp_path)


def test_pdf_sections_carry_page_numbers(ws):
    result = get_document_text(ws, "Notes_01.pdf")
    assert [s["page_number"] for s in result["sections"]] == [1, 2]
    assert "Machine learning" in result["sections"][0]["text"]
    assert result["truncated"] is False


def test_markdown_sections_carry_headings(ws):
    result = get_document_text(ws, "guide.md")
    assert [(s["section"], s["text"]) for s in result["sections"]] == [
        ("ML", "Supervised learning."),
        ("DL", "Neural networks."),
    ]


def test_truncation_budget(ws):
    result = get_document_text(ws, "Notes_01.pdf", max_chars=10)
    assert result["truncated"] is True
    assert sum(len(s["text"]) for s in result["sections"]) == 10


def test_empty_and_missing(ws):
    with pytest.raises(FileServiceError) as exc:
        get_document_text(ws, "empty.txt")
    assert exc.value.code == "NO_EXTRACTABLE_TEXT"
    with pytest.raises(FileServiceError) as exc:
        get_document_text(ws, "nope.pdf")
    assert exc.value.code == "NOT_FOUND"


def test_traversal_blocked(ws):
    with pytest.raises(WorkspaceError):
        get_document_text(ws, "../secret.pdf")
