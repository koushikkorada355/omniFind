from pathlib import Path
import tempfile

from app.services.drive_extract import extract_drive_file, is_drive_supported, export_mime_for_google, GOOGLE_MIME_EXPORT
from app.services.extract import Segment


def test_drive_supported_mimes():
    assert is_drive_supported("application/pdf")
    assert is_drive_supported("application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    assert is_drive_supported("application/vnd.google-apps.document")
    assert not is_drive_supported("image/jpeg")


def test_google_export_mapping():
    assert export_mime_for_google("application/vnd.google-apps.document").endswith("wordprocessingml.document")
    assert export_mime_for_google("application/vnd.google-apps.spreadsheet").endswith("spreadsheetml.sheet")
    assert export_mime_for_google("application/pdf") is None


def test_extract_txt_reuses_pipeline():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "hello.txt"
        p.write_text("Hello Drive")
        segs = extract_drive_file(p)
        assert len(segs) == 1
        assert "Hello Drive" in segs[0].text


def test_extract_docx():
    from docx import Document

    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "t.docx"
        doc = Document()
        doc.add_paragraph("Drive docx line 1")
        doc.add_paragraph("Line 2")
        doc.save(str(p))
        segs = extract_drive_file(p)
        assert len(segs) == 1
        assert "Drive docx line 1" in segs[0].text


def test_extract_pptx():
    from pptx import Presentation

    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "t.pptx"
        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[0])
        slide.shapes.title.text = "Slide Title"
        slide.placeholders[1].text = "Body text"
        prs.save(str(p))
        segs = extract_drive_file(p)
        assert len(segs) >= 1
        assert any("Slide Title" in s.text for s in segs)
        assert segs[0].page_number == 1
        assert "slide 1" in segs[0].section


def test_extract_pdf_reuses():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "x.pdf"
        import pymupdf

        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((72, 72), "PDF via Drive")
        doc.save(str(p))
        doc.close()
        segs = extract_drive_file(p)
        assert len(segs) == 1
        assert "PDF via Drive" in segs[0].text


def test_no_llm_for_extraction():
    # Ensure extraction is deterministic — same input → same segments
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "a.txt"
        p.write_text("deterministic")
        assert [s.text for s in extract_drive_file(p)] == [s.text for s in extract_drive_file(p)]
