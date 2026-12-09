"""Unit tests for PyMuPDF text, metadata, and heading/section extraction."""

import pytest

from app.core.exceptions import InvalidDocumentError
from app.services.pdf_extractor import extract_pdf_content
from tests.conftest import (
    make_encrypted_pdf,
    make_image_only_pdf,
    make_toc_pdf,
    make_typography_pdf,
)


def test_extract_toc_pdf_preserves_pages_and_sections():
    result = extract_pdf_content(make_toc_pdf(), document_id="doc-toc")

    assert result.page_count == 3
    assert result.has_selectable_text is True
    assert result.heading_source == "toc"
    assert result.metadata.title == "Calculus Primer"
    assert result.metadata.author == "Prof. Ada Lovelace"

    assert [page.page_number for page in result.pages] == [1, 2, 3]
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


def test_extract_typography_headings_when_toc_is_absent():
    result = extract_pdf_content(make_typography_pdf(), document_id="doc-typo")

    assert result.page_count == 3
    assert result.heading_source == "typography"
    titles = [sec.title for sec in result.sections]
    assert "Chapter 1: Laws of Thermodynamics" in titles
    assert "1.1 Zeroth Law and Thermal Equilibrium" in titles
    assert "Chapter 2: Entropy and Disorder" in titles
    # Repeated running margin header should not be treated as a heading.
    assert "Physics 101 Lecture Notes" not in titles

    ch1 = next(sec for sec in result.sections if sec.title.startswith("Chapter 1"))
    assert ch1.page_start == 1
    assert ch1.page_end == 2
    assert ch1.level == 1


def test_extract_image_only_pdf_reports_no_selectable_text():
    result = extract_pdf_content(make_image_only_pdf(), document_id="doc-scan")

    assert result.page_count == 1
    assert result.extracted_characters == 0
    assert result.has_selectable_text is False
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
