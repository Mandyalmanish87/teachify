"""Shared fixtures and synthetic PDF generators for Phase 1 tests."""

from pathlib import Path
import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    storage_dir = tmp_path / "storage"
    return Settings(
        storage_dir=storage_dir,
        database_path=storage_dir / "test_learning_studio.db",
        max_upload_mb=2,
    )


@pytest.fixture
def client(test_settings: Settings):
    app = create_app(settings=test_settings)
    with TestClient(app) as test_client:
        yield test_client


def make_toc_pdf() -> bytes:
    """Create a 3-page PDF with metadata and an embedded table of contents."""
    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_text((72, 72), "1. Foundations of Calculus\nDerivatives measure instantaneous rate of change.")
    p2 = doc.new_page()
    p2.insert_text((72, 72), "1.1 Limits and Continuity\nA function is continuous when its limit equals its value.")
    p3 = doc.new_page()
    p3.insert_text((72, 72), "2. Integration\nDefinite integrals accumulate signed area under a curve.")

    doc.set_metadata({"title": "Calculus Primer", "author": "Prof. Ada Lovelace", "subject": "Mathematics"})
    doc.set_toc(
        [
            [1, "1. Foundations of Calculus", 1],
            [2, "1.1 Limits and Continuity", 2],
            [1, "2. Integration", 3],
        ]
    )
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def make_typography_pdf() -> bytes:
    """Create a 3-page PDF without TOC, relying on font sizes and bold headings."""
    doc = pymupdf.open()
    body = (
        "Thermodynamics studies heat, work, and energy transfer across physical systems. "
        "State variables describe macroscopic equilibrium properties independent of path history."
    )

    p1 = doc.new_page()
    p1.insert_text((72, 30), "Physics 101 Lecture Notes", fontsize=9, fontname="helv")
    p1.insert_text((72, 90), "Chapter 1: Laws of Thermodynamics", fontsize=20, fontname="hebo")
    p1.insert_text((72, 130), "1.1 Zeroth Law and Thermal Equilibrium", fontsize=14, fontname="hebo")
    p1.insert_text((72, 165), body, fontsize=11, fontname="helv")

    p2 = doc.new_page()
    p2.insert_text((72, 30), "Physics 101 Lecture Notes", fontsize=9, fontname="helv")
    p2.insert_text((72, 90), body + " Internal energy changes with heat and work.", fontsize=11, fontname="helv")

    p3 = doc.new_page()
    p3.insert_text((72, 30), "Physics 101 Lecture Notes", fontsize=9, fontname="helv")
    p3.insert_text((72, 90), "Chapter 2: Entropy and Disorder", fontsize=20, fontname="hebo")
    p3.insert_text((72, 130), "Entropy quantifies the multiplicity of microstates in a system.", fontsize=11, fontname="helv")

    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def make_image_only_pdf() -> bytes:
    """Create a 1-page PDF containing vector shapes only (no selectable text)."""
    doc = pymupdf.open()
    page = doc.new_page()
    page.draw_rect(pymupdf.Rect(50, 50, 200, 200), color=(0.2, 0.3, 0.2), width=2)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def make_encrypted_pdf() -> bytes:
    """Create a password-protected PDF requiring a user password to open."""
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Confidential lecture notes")
    pdf_bytes = doc.tobytes(
        encryption=pymupdf.PDF_ENCRYPT_AES_256,
        user_pw="student123",
        owner_pw="teacher456",
    )
    doc.close()
    return pdf_bytes
