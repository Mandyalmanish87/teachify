"""API integration tests for health, upload, SQLite persistence, and errors."""

from tests.conftest import (
    make_encrypted_pdf,
    make_image_only_pdf,
    make_toc_pdf,
    make_typography_pdf,
)


def test_health_endpoint_confirms_database_ready(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["database"] == "ok"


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

    # Spoofed PDF extension with text payload
    res_spoof = client.post(
        "/api/documents/upload",
        files={"file": ("fake.pdf", b"plain text pretending to be pdf", "application/pdf")},
    )
    assert res_spoof.status_code == 422
    assert res_spoof.json()["code"] == "invalid_pdf_header"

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

    # Missing document lookups
    assert client.get("/api/documents/nonexistent-id").status_code == 404
    assert client.delete("/api/documents/nonexistent-id").status_code == 404
