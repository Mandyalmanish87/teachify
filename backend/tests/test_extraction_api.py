"""Integration tests for Day 4 extraction endpoints, pagination, retries, persistence, and migrations."""

import sqlite3
from pathlib import Path
from fastapi.testclient import TestClient

from app.db.database import init_db
from app.main import create_app
from app.services.pdf_extractor import CURRENT_EXTRACTOR_VERSION
from tests.conftest import make_image_only_pdf, make_toc_pdf, make_typography_pdf


def test_extraction_pages_outline_and_restart_persistence(test_settings):
    app1 = create_app(settings=test_settings)
    with TestClient(app1) as client1:
        res = client1.post(
            "/api/documents/upload",
            files={"file": ("calculus.pdf", make_toc_pdf(), "application/pdf")},
        )
        assert res.status_code == 201
        doc_id = res.json()["document_id"]

        # Document list omits full page text blobs while including Day 4 summary stats
        list_item = client1.get("/api/documents").json()[0]
        assert "pages" not in list_item
        assert list_item["text_page_count"] == 3
        assert list_item["extraction_status"] == "completed"
        assert list_item["extractor_version"] == CURRENT_EXTRACTOR_VERSION

    # Simulate backend restart by creating a new app instance bound to the same SQLite DB
    app2 = create_app(settings=test_settings)
    with TestClient(app2) as client2:
        info = client2.get(f"/api/documents/{doc_id}/extraction")
        assert info.status_code == 200
        ext = info.json()
        assert ext["total_pages"] == 3
        assert ext["text_page_count"] == 3
        assert ext["empty_page_count"] == 0
        assert ext["ocr_needed_page_count"] == 0
        assert ext["extraction_status"] == "completed"
        assert ext["needs_reextraction"] is False
        assert ext["reused_cached"] is True

        # Paginated pages slice
        paged = client2.get(f"/api/documents/{doc_id}/pages?offset=1&limit=2")
        assert paged.status_code == 200
        paged_data = paged.json()
        assert paged_data["total_pages"] == 3
        assert [p["page_number"] for p in paged_data["pages"]] == [2, 3]

        # Single page lookup & out-of-range page validation
        p2 = client2.get(f"/api/documents/{doc_id}/pages/2")
        assert p2.status_code == 200
        assert p2.json()["page_number"] == 2
        assert "Limits and Continuity" in p2.json()["text"]
        assert client2.get(f"/api/documents/{doc_id}/pages/0").status_code == 404
        assert client2.get(f"/api/documents/{doc_id}/pages/99").status_code == 404

        # Outline provenance endpoint
        outline = client2.get(f"/api/documents/{doc_id}/outline").json()
        assert outline["heading_source"] == "toc"
        assert outline["verified_outline_count"] == 3
        assert outline["heuristic_heading_count"] == 0

        # Non-forced /extract reuses cached extraction; force=true re-extracts without duplicates
        cached_res = client2.post(f"/api/documents/{doc_id}/extract", json={"force": False})
        assert cached_res.status_code == 200
        assert cached_res.json()["reused_cached"] is True

        forced_res = client2.post(f"/api/documents/{doc_id}/extract", json={"force": True})
        assert forced_res.status_code == 200
        assert forced_res.json()["reused_cached"] is False

        # Verify page rows were replaced cleanly without duplicate page numbers
        all_pages = client2.get(f"/api/documents/{doc_id}/pages?limit=50").json()["pages"]
        assert [p["page_number"] for p in all_pages] == [1, 2, 3]


def test_outline_provenance_for_heuristic_and_scanned_documents(client):
    typo = client.post(
        "/api/documents/upload",
        files={"file": ("thermo.pdf", make_typography_pdf(), "application/pdf")},
    ).json()
    outline = client.get(f"/api/documents/{typo['document_id']}/outline").json()
    assert outline["heading_source"] == "typography"
    assert outline["verified_outline_count"] == 0
    assert outline["heuristic_heading_count"] >= 3

    scanned = client.post(
        "/api/documents/upload",
        files={"file": ("scan.pdf", make_image_only_pdf(), "application/pdf")},
    ).json()
    ext = client.get(f"/api/documents/{scanned['document_id']}/extraction").json()
    assert ext["total_pages"] == 1
    assert ext["text_page_count"] == 0
    assert ext["ocr_needed_page_count"] == 1
    assert ext["has_selectable_text"] is False


def test_extraction_failure_recording_and_recovery(client, test_settings):
    res = client.post(
        "/api/documents/upload",
        files={"file": ("recoverable.pdf", make_toc_pdf(), "application/pdf")},
    )
    doc_id = res.json()["document_id"]
    blob = next(test_settings.resolve_uploads_dir().glob(f"{doc_id}_*"))
    valid_bytes = blob.read_bytes()

    # Corrupt stored PDF on disk and trigger forced extraction -> failure recorded cleanly
    blob.write_bytes(b"%PDF-1.7\ncorrupted-while-stored")
    fail_res = client.post(f"/api/documents/{doc_id}/extract", json={"force": True})
    assert fail_res.status_code == 422

    info_after_fail = client.get(f"/api/documents/{doc_id}/extraction").json()
    assert info_after_fail["extraction_status"] == "failed"
    assert info_after_fail["extraction_error"]
    assert blob.exists()  # PDF file preserved for safe retry

    # Restore valid PDF and retry extraction -> recovers cleanly
    blob.write_bytes(valid_bytes)
    recover_res = client.post(f"/api/documents/{doc_id}/extract", json={"force": True})
    assert recover_res.status_code == 200
    assert recover_res.json()["extraction_status"] == "completed"
    assert recover_res.json()["extraction_error"] == ""


def test_legacy_v1_sqlite_migration_preserves_documents_and_lessons(tmp_path: Path):
    storage_dir = tmp_path / "storage"
    uploads_dir = storage_dir / "uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    db_path = storage_dir / "legacy.db"

    pdf_bytes = make_toc_pdf()
    pdf_file = uploads_dir / "legacy-doc_primer.pdf"
    pdf_file.write_bytes(pdf_bytes)

    # Create a legacy pre-Day-4 SQLite database without Day 4 extraction columns
    with sqlite3.connect(str(db_path)) as conn:
        conn.executescript(
            """
            CREATE TABLE documents (
                id TEXT PRIMARY KEY,
                filename TEXT NOT NULL,
                stored_path TEXT NOT NULL,
                file_size_bytes INTEGER NOT NULL,
                sha256 TEXT NOT NULL,
                title TEXT NOT NULL DEFAULT '',
                author TEXT NOT NULL DEFAULT '',
                subject TEXT NOT NULL DEFAULT '',
                creator TEXT NOT NULL DEFAULT '',
                page_count INTEGER NOT NULL,
                extracted_characters INTEGER NOT NULL,
                has_selectable_text INTEGER NOT NULL,
                heading_source TEXT NOT NULL DEFAULT 'none',
                created_at TEXT NOT NULL
            );
            CREATE TABLE document_pages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_id TEXT NOT NULL,
                page_number INTEGER NOT NULL,
                text TEXT NOT NULL,
                char_count INTEGER NOT NULL,
                word_count INTEGER NOT NULL
            );
            CREATE TABLE document_sections (
                id TEXT PRIMARY KEY,
                document_id TEXT NOT NULL,
                order_index INTEGER NOT NULL,
                title TEXT NOT NULL,
                level INTEGER NOT NULL,
                page_start INTEGER NOT NULL,
                page_end INTEGER NOT NULL,
                source TEXT NOT NULL,
                excerpt TEXT NOT NULL DEFAULT ''
            );
            """
        )
        conn.execute(
            """
            INSERT INTO documents VALUES (
                'legacy-doc', 'primer.pdf', 'uploads/legacy-doc_primer.pdf', ?, 'sha',
                'Legacy Primer', 'Ada', 'Math', 'LaTeX', 3, 180, 1, 'toc', '2026-12-01T00:00:00Z'
            )
            """,
            (len(pdf_bytes),),
        )
        conn.execute(
            "INSERT INTO document_pages (document_id, page_number, text, char_count, word_count) VALUES ('legacy-doc', 1, 'Foundations text', 16, 2)"
        )
        conn.commit()

    # Running app init migrates DB in-place without losing legacy rows
    init_db(db_path)
    from app.core.config import Settings

    settings = Settings(storage_dir=storage_dir, database_path=db_path)
    app = create_app(settings=settings)
    with TestClient(app) as client:
        ext = client.get("/api/documents/legacy-doc/extraction").json()
        assert ext["extractor_version"] == "1.0"
        assert ext["needs_reextraction"] is True
        assert ext["text_page_count"] == 1

        # Running /extract upgrades legacy record cleanly to v2.0 preserving all 3 pages
        upgraded = client.post("/api/documents/legacy-doc/extract").json()
        assert upgraded["extractor_version"] == CURRENT_EXTRACTOR_VERSION
        assert upgraded["needs_reextraction"] is False
        assert upgraded["text_page_count"] == 3
