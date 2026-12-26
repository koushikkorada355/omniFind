import pymupdf
import pytest

from app.services.chunk import chunk_segments
from app.services.extract import Segment, extract_file
from app.services.files import FileServiceError


@pytest.fixture
def pdf_file(tmp_path):
    path = tmp_path / "doc.pdf"
    with pymupdf.open() as doc:
        for text in ("Neural networks learn patterns.", "Gradient descent optimizes loss."):
            page = doc.new_page()
            page.insert_text((72, 72), text)
        doc.save(path)
    return path


def test_extract_pdf_preserves_pages(pdf_file):
    segments = extract_file(pdf_file)
    assert [s.page_number for s in segments] == [1, 2]
    assert "Neural networks" in segments[0].text


def test_extract_markdown_preserves_sections(tmp_path):
    path = tmp_path / "notes.md"
    path.write_text("# ML\n\nSupervised learning.\n\n## DL\n\nNeural networks.")
    segments = extract_file(path)
    assert [(s.section, s.text) for s in segments] == [
        ("ML", "Supervised learning."),
        ("DL", "Neural networks."),
    ]


def test_extract_txt_and_empty(tmp_path):
    path = tmp_path / "a.txt"
    path.write_text("plain text")
    assert extract_file(path)[0].text == "plain text"
    path.write_text("   ")
    assert extract_file(path) == []


def test_extract_unsupported(tmp_path):
    path = tmp_path / "x.png"
    path.write_bytes(b"png")
    with pytest.raises(FileServiceError) as exc:
        extract_file(path)
    assert exc.value.code == "UNSUPPORTED_FORMAT"


def test_chunking_splits_with_overlap_and_keeps_location():
    words = " ".join(f"w{i}" for i in range(120))
    chunks = chunk_segments([Segment(text=words, page_number=3)], max_tokens=50, overlap_tokens=10)
    assert len(chunks) == 3
    assert chunks[0].token_count == 50
    assert chunks[0].content.split()[-10:] == chunks[1].content.split()[:10]  # overlap
    assert all(c.page_number == 3 for c in chunks)
    assert [c.chunk_index for c in chunks] == [0, 1, 2]


def test_chunking_small_segment_single_chunk():
    chunks = chunk_segments([Segment(text="one two three", section="Intro")])
    assert len(chunks) == 1
    assert chunks[0].section == "Intro"
    assert chunks[0].token_count == 3


def test_chunking_invalid_overlap():
    with pytest.raises(ValueError):
        chunk_segments([Segment(text="a b")], max_tokens=10, overlap_tokens=10)
