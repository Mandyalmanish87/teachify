"""Day 4 comprehensive unit tests for PDF extraction, Unicode, empty/image pages, and metadata."""

import pymupdf
import pytest

from app.core.exceptions import InvalidDocumentError
from app.services.pdf_extractor import CURRENT_EXTRACTOR_VERSION, extract_pdf_content
from tests.conftest import (
    make_encrypted_pdf,
    make_image_only_pdf,
    make_toc_pdf,
    make_typography_pdf,
)


def _make_mixed_unicode_and_empty_pdf() -> bytes:
    """Create a 4-page PDF with Unicode math, blank page, image-only page, and minimal metadata."""
    doc = pymupdf.open()

    p1 = doc.new_page()
    p1.insert_text(
        (72, 72),
        "Vector Calculus & Signals\nLet a = 3, delta = 0.01, sum = 15, approx <= 100.\n"
        "Greek alpha beta gamma and symbols -> +/-.",
    )
    # Also test supplementary Unicode characters supported in PyMuPDF fonts or UTF-8
    p1.insert_text((72, 130), "Temperature: 25 deg C | Resistance: 4.7 kOhm")

    # Page 2: genuinely empty white page
    doc.new_page()

    # Page 3: image/drawing-only page without selectable text
    p3 = doc.new_page()
    p3.draw_circle((200, 200), 60, color=(0.1, 0.2, 0.3), width=2)

    # Page 4: normal concluding page with repeated blank lines normalized
    p4 = doc.new_page()
    p4.insert_text((72, 72), "Summary Notes\n\n\n\nEnergy conservation holds across closed paths.")

    doc.set_metadata({"creator": "Day4 Unit Suite", "creationDate": "D:20261209143000+05'30'"})
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def test_extract_toc_pdf_preserves_pages_and_sections():
    result = extract_pdf_content(make_toc_pdf(), document_id="doc-toc")

    assert result.page_count == 3
    assert result.text_page_count == 3
    assert result.empty_page_count == 0
    assert result.ocr_needed_page_count == 0
    assert result.has_selectable_text is True
    assert result.heading_source == "toc"
    assert result.extractor_version == CURRENT_EXTRACTOR_VERSION
    assert result.metadata.title == "Calculus Primer"
    assert result.metadata.author == "Prof. Ada Lovelace"

    assert [page.page_number for page in result.pages] == [1, 2, 3]
    assert all(page.has_meaningful_text for page in result.pages)
    assert all(not page.needs_ocr for page in result.pages)
    assert "instantaneous rate of change" in result.pages[0].text

    assert len(result.sections) == 3
    assert result.sections[0].title == "1. Foundations of Calculus"
    assert result.sections[0].level == 1
    assert result.sections[0].page_start == 1
    assert result.sections[0].page_end == 2
    assert result.sections[1].title == "1.1 Limits and Continuity"
    assert result.sections[1].level == 2
    assert result.sections[1].page_start == 2
    assert result.sections[1].page_end == 2
    assert result.sections[2].title == "2. Integration"
    assert result.sections[2].page_start == 3
    assert result.sections[2].page_end == 3


def test_extract_mixed_empty_image_and_sparse_metadata():
    result = extract_pdf_content(_make_mixed_unicode_and_empty_pdf(), document_id="doc-mixed")

    assert result.page_count == 4
    assert result.text_page_count == 2
    assert result.empty_page_count == 2
    assert result.ocr_needed_page_count == 1
    assert [p.page_number for p in result.pages] == [1, 2, 3, 4]

    # Missing title/author/subject remain optional empty strings rather than fabricated
    assert result.metadata.title == ""
    assert result.metadata.author == ""
    assert result.metadata.creator == "Day4 Unit Suite"
    assert result.metadata.creation_date == "2026-12-09T14:30:00+05:30"

    # Page 1: extracted text; Page 2: empty without OCR needed; Page 3: drawing needs OCR; Page 4: normalized
    assert result.pages[0].has_meaningful_text is True
    assert result.pages[1].has_meaningful_text is False
    assert result.pages[1].needs_ocr is False
    assert result.pages[1].text == ""
    assert result.pages[2].has_meaningful_text is False
    assert result.pages[2].needs_ocr is True
    assert result.pages[3].has_meaningful_text is True
    assert "\n\n\n" not in result.pages[3].text


def test_extract_typography_headings_when_toc_is_absent():
    result = extract_pdf_content(make_typography_pdf(), document_id="doc-typo")

    assert result.page_count == 3
    assert result.heading_source == "typography"
    titles = [sec.title for sec in result.sections]
    assert "Chapter 1: Laws of Thermodynamics" in titles
    assert "1.1 Zeroth Law and Thermal Equilibrium" in titles
    assert "Chapter 2: Entropy and Disorder" in titles
    assert "Physics 101 Lecture Notes" not in titles

    ch1 = next(sec for sec in result.sections if sec.title.startswith("Chapter 1"))
    assert ch1.page_start == 1
    assert ch1.page_end == 2
    assert ch1.level == 1


def test_extract_image_only_pdf_reports_no_selectable_text_and_ocr_needed():
    result = extract_pdf_content(make_image_only_pdf(), document_id="doc-scan")

    assert result.page_count == 1
    assert result.extracted_characters == 0
    assert result.text_page_count == 0
    assert result.empty_page_count == 1
    assert result.ocr_needed_page_count == 1
    assert result.has_selectable_text is False
    assert result.pages[0].has_meaningful_text is False
    assert result.pages[0].needs_ocr is True
    assert result.heading_source == "none"
    assert result.sections == []


def test_reject_invalid_header_and_corrupt_and_encrypted_pdfs():
    with pytest.raises(InvalidDocumentError) as header_exc:
        extract_pdf_content(b"Not a real PDF file", document_id="bad-1")
    assert header_exc.value.code == "invalid_pdf_header"

    with pytest.raises(InvalidDocumentError) as corrupt_exc:
        extract_pdf_content(b"%PDF-1.7\n%%corrupted-bytes", document_id="bad-2")
    assert corrupt_exc.value.code == "malformed_pdf"

    with pytest.raises(InvalidDocumentError) as encrypted_exc:
        extract_pdf_content(make_encrypted_pdf(), document_id="bad-3")
    assert encrypted_exc.value.code == "encrypted_pdf"
