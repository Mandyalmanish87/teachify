"""API integration tests for health, upload, SQLite persistence, and errors."""

from pathlib import Path
import pytest

from tests.conftest import (
    make_encrypted_pdf,
    make_image_only_pdf,
    make_toc_pdf,
    make_typography_pdf,
)


def test_health_endpoint_confirms_database_ready(client, test_settings):
    response = client.get("/api/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["database"] == "ok"
    assert payload["max_upload_mb"] == test_settings.max_upload_mb


def test_upload_list_get_and_delete_document_lifecycle(client, test_settings):
    pdf_bytes = make_toc_pdf()
    upload_res = client.post(
        "/api/documents/upload",
        files={"file": ("calculus-primer.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_res.status_code == 201
    uploaded = upload_res.json()
    doc_id = uploaded["document_id"]

    assert uploaded["filename"] == "calculus-primer.pdf"
    assert uploaded["page_count"] == 3
    assert uploaded["section_count"] == 3
    assert uploaded["heading_source"] == "toc"
    assert uploaded["metadata"]["title"] == "Calculus Primer"
    assert len(uploaded["pages"]) == 3
    assert len(uploaded["sections"]) == 3
    assert uploaded["note"] is None

    # Confirm PDF file exists on disk
    stored_files = list(test_settings.resolve_uploads_dir().glob(f"{doc_id}_*"))
    assert len(stored_files) == 1

    # List endpoint reflects persisted SQLite entry
    list_res = client.get("/api/documents")
    assert list_res.status_code == 200
    items = list_res.json()
    assert len(items) == 1
    assert items[0]["document_id"] == doc_id
    assert items[0]["section_count"] == 3

    # Detail endpoint retrieves identical pages & sections from SQLite
    detail_res = client.get(f"/api/documents/{doc_id}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["document_id"] == doc_id
    assert detail["pages"] == uploaded["pages"]
    assert detail["sections"] == uploaded["sections"]

    # Delete removes DB rows and PDF file on disk
    delete_res = client.delete(f"/api/documents/{doc_id}")
    assert delete_res.status_code == 200
    assert delete_res.json() == {"document_id": doc_id, "deleted": True}
    assert list(test_settings.resolve_uploads_dir().glob(f"{doc_id}_*")) == []
    assert client.get(f"/api/documents/{doc_id}").status_code == 404
    assert client.get("/api/documents").json() == []


def test_upload_typography_and_scanned_pdfs(client):
    typo_res = client.post(
        "/api/documents/upload",
        files={"file": ("thermo.pdf", make_typography_pdf(), "application/pdf")},
    )
    assert typo_res.status_code == 201
    typo_data = typo_res.json()
    assert typo_data["heading_source"] == "typography"
    assert typo_data["section_count"] >= 3

    scan_res = client.post(
        "/api/documents/upload",
        files={"file": ("scan.pdf", make_image_only_pdf(), "application/pdf")},
    )
    assert scan_res.status_code == 201
    scan_data = scan_res.json()
    assert scan_data["has_selectable_text"] is False
    assert scan_data["extracted_characters"] == 0
    assert "scanned" in scan_data["note"].lower()


def test_upload_error_handling(client, test_settings):
    # Wrong extension
    res_ext = client.post(
        "/api/documents/upload",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert res_ext.status_code == 400

    # Empty PDF
    res_empty = client.post(
        "/api/documents/upload",
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )
    assert res_empty.status_code == 400

    # Spoofed MIME type on .pdf extension
    res_mime = client.post(
        "/api/documents/upload",
        files={"file": ("spoofed.pdf", make_toc_pdf(), "image/png")},
    )
    assert res_mime.status_code == 400
    assert res_mime.json()["code"] == "invalid_mime_type"

    # Spoofed PDF extension with text payload
    res_spoof = client.post(
        "/api/documents/upload",
        files={"file": ("fake.pdf", b"plain text pretending to be pdf", "application/pdf")},
    )
    assert res_spoof.status_code == 422
    assert res_spoof.json()["code"] == "invalid_pdf_header"

    # Corrupted PDF with valid %PDF header
    res_corrupt = client.post(
        "/api/documents/upload",
        files={"file": ("broken.pdf", b"%PDF-1.7\n%%not-a-valid-xref-structure", "application/pdf")},
    )
    assert res_corrupt.status_code == 422
    assert res_corrupt.json()["code"] == "malformed_pdf"

    # Zero-page PDF
    zero_page_pdf = (
        b"%PDF-1.4\n"
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
        b"2 0 obj\n<< /Type /Pages /Kids [] /Count 0 >>\nendobj\n"
        b"trailer\n<< /Root 1 0 R >>\n%%EOF\n"
    )
    res_zero = client.post(
        "/api/documents/upload",
        files={"file": ("zero-pages.pdf", zero_page_pdf, "application/pdf")},
    )
    assert res_zero.status_code == 422
    assert res_zero.json()["code"] == "empty_pdf_pages"

    # Encrypted PDF
    res_enc = client.post(
        "/api/documents/upload",
        files={"file": ("locked.pdf", make_encrypted_pdf(), "application/pdf")},
    )
    assert res_enc.status_code == 422
    assert res_enc.json()["code"] == "encrypted_pdf"

    # Oversized PDF (limit configured to 2 MB in test_settings)
    oversized = b"%PDF-1.4\n" + (b"0" * (test_settings.max_upload_bytes + 64))
    res_big = client.post(
        "/api/documents/upload",
        files={"file": ("huge.pdf", oversized, "application/pdf")},
    )
    assert res_big.status_code == 413
    assert res_big.json()["code"] == "document_too_large"
    assert list(test_settings.resolve_uploads_dir().iterdir()) == []

    # Missing document lookups
    assert client.get("/api/documents/nonexistent-id").status_code == 404
    assert client.delete("/api/documents/nonexistent-id").status_code == 404


def test_upload_duplicate_filenames_and_traversal_sanitization(client, test_settings):
    pdf_bytes = make_toc_pdf()

    # Duplicate original filenames get independent IDs and unique stored blobs
    r1 = client.post(
        "/api/documents/upload",
        files={"file": ("lecture.pdf", pdf_bytes, "application/pdf")},
    )
    r2 = client.post(
        "/api/documents/upload",
        files={"file": ("lecture.pdf", pdf_bytes, "application/pdf")},
    )
    assert r1.status_code == 201 and r2.status_code == 201
    id1, id2 = r1.json()["document_id"], r2.json()["document_id"]
    assert id1 != id2
    assert r1.json()["filename"] == "lecture.pdf"
    assert r2.json()["filename"] == "lecture.pdf"

    stored = list(test_settings.resolve_uploads_dir().glob("*.pdf"))
    assert len(stored) == 2

    # Path traversal sequences in client filename are stripped safely
    r_trav = client.post(
        "/api/documents/upload",
        files={"file": ("../../../etc/..\\..\\hacked.pdf", pdf_bytes, "application/octet-stream")},
    )
    assert r_trav.status_code == 201
    trav_doc = r_trav.json()
    assert trav_doc["filename"] == "hacked.pdf"
    uploads_root = test_settings.resolve_uploads_dir().resolve()
    matching = list(uploads_root.glob(f"{trav_doc['document_id']}_*"))
    assert len(matching) == 1
    assert matching[0].resolve().is_relative_to(uploads_root)


def test_upload_db_failure_cleans_up_stored_file_and_prevents_outside_delete(
    client, test_settings, monkeypatch
):
    from app.db.document_repository import DocumentRepository

    def boom(*_args, **_kwargs):
        raise RuntimeError("Simulated SQLite failure")

    monkeypatch.setattr(DocumentRepository, "create_document", boom)
    with pytest.raises(RuntimeError, match="Simulated SQLite failure"):
        client.post(
            "/api/documents/upload",
            files={"file": ("rollback.pdf", make_toc_pdf(), "application/pdf")},
        )
    # Uploaded PDF and staging files must be completely cleaned up when SQLite fails.
    assert list(test_settings.resolve_uploads_dir().iterdir()) == []
    assert client.get("/api/documents").json() == []


def test_delete_refuses_to_unlink_outside_uploads_dir(test_settings):
    from app.db.database import init_db
    from app.db.document_repository import DocumentRepository
    from app.models.document import DocumentMetadata, DocumentPage
    from app.services.document_service import DocumentService

    outside_file = test_settings.resolve_storage_dir() / "important_outside.pdf"
    outside_file.parent.mkdir(parents=True, exist_ok=True)
    outside_file.write_bytes(b"do-not-delete")

    db_path = test_settings.resolve_database_path()
    init_db(db_path)
    repo = DocumentRepository(db_path)
    repo.create_document(
        document_id="doc-outside",
        filename="outside.pdf",
        stored_path="../storage/important_outside.pdf",
        file_size_bytes=100,
        sha256="abc",
        metadata=DocumentMetadata(),
        page_count=1,
        extracted_characters=5,
        has_selectable_text=True,
        heading_source="none",
        created_at="2026-12-09T00:00:00Z",
        pages=[DocumentPage(page_number=1, text="hello", char_count=5, word_count=1)],
        sections=[],
    )

    service = DocumentService(test_settings, repo)
    service.delete_document("doc-outside")
    assert outside_file.exists()
