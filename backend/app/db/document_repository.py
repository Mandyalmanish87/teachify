"""SQLite repository for persisted PDF documents, pages, sections, and extraction state."""

from pathlib import Path
import sqlite3

from app.db.database import get_connection
from app.db.evidence_repository import save_document_evidence_in_conn
from app.models.document import (
    DocumentDetail,
    DocumentExtractionInfo,
    DocumentMetadata,
    DocumentOutlineResponse,
    DocumentPage,
    DocumentSection,
    DocumentSummary,
)
from app.models.evidence import CURRENT_EVIDENCE_INDEX_VERSION
from app.services.evidence_indexer import build_page_evidence_units


class DocumentRepository:
    """Data-access layer for extracted documents in SQLite."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def ping(self) -> bool:
        """Verify SQLite connectivity."""
        with get_connection(self.db_path) as conn:
            row = conn.execute("SELECT 1 AS ok").fetchone()
            return bool(row and row["ok"] == 1)

    def create_document(
        self,
        *,
        document_id: str,
        filename: str,
        stored_path: str,
        file_size_bytes: int,
        sha256: str,
        metadata: DocumentMetadata,
        page_count: int,
        extracted_characters: int,
        has_selectable_text: bool,
        heading_source: str,
        created_at: str,
        pages: list[DocumentPage],
        sections: list[DocumentSection],
        text_page_count: int | None = None,
        empty_page_count: int | None = None,
        ocr_needed_page_count: int | None = None,
        extraction_status: str = "completed",
        extractor_version: str = "2.0",
        extracted_at: str | None = None,
        extraction_error: str = "",
        owner_id: str = "local",
    ) -> None:
        """Persist a document, its pages, and its detected sections atomically."""
        computed_text_pages = (
            text_page_count
            if text_page_count is not None
            else sum(1 for p in pages if p.has_meaningful_text)
        )
        computed_empty_pages = (
            empty_page_count
            if empty_page_count is not None
            else max(0, page_count - computed_text_pages)
        )
        computed_ocr_pages = (
            ocr_needed_page_count
            if ocr_needed_page_count is not None
            else sum(1 for p in pages if p.needs_ocr)
        )
        effective_extracted_at = extracted_at if extracted_at is not None else created_at

        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO documents (
                    id, filename, stored_path, file_size_bytes, sha256,
                    title, author, subject, creator,
                    producer, pdf_creation_date, pdf_mod_date,
                    page_count, extracted_characters,
                    text_page_count, empty_page_count, ocr_needed_page_count,
                    has_selectable_text, heading_source,
                    extraction_status, extractor_version, extracted_at, extraction_error,
                    created_at, owner_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    document_id,
                    filename,
                    stored_path,
                    file_size_bytes,
                    sha256,
                    metadata.title,
                    metadata.author,
                    metadata.subject,
                    metadata.creator,
                    metadata.producer,
                    metadata.creation_date,
                    metadata.mod_date,
                    page_count,
                    extracted_characters,
                    computed_text_pages,
                    computed_empty_pages,
                    computed_ocr_pages,
                    1 if has_selectable_text else 0,
                    heading_source,
                    extraction_status,
                    extractor_version,
                    effective_extracted_at,
                    extraction_error,
                    created_at,
                    owner_id or "local",
                ),
            )
            self._insert_pages_and_sections(
                conn,
                document_id,
                pages,
                sections,
                extraction_version=extractor_version,
                updated_at=effective_extracted_at,
            )

    def replace_extraction(
        self,
        *,
        document_id: str,
        metadata: DocumentMetadata,
        page_count: int,
        extracted_characters: int,
        text_page_count: int,
        empty_page_count: int,
        ocr_needed_page_count: int,
        has_selectable_text: bool,
        heading_source: str,
        extractor_version: str,
        extracted_at: str,
        pages: list[DocumentPage],
        sections: list[DocumentSection],
    ) -> None:
        """Atomically replace extracted metadata, pages, and sections without duplicating rows."""
        with get_connection(self.db_path) as conn:
            cursor = conn.execute(
                """
                UPDATE documents
                SET
                    title = ?,
                    author = ?,
                    subject = ?,
                    creator = ?,
                    producer = ?,
                    pdf_creation_date = ?,
                    pdf_mod_date = ?,
                    page_count = ?,
                    extracted_characters = ?,
                    text_page_count = ?,
                    empty_page_count = ?,
                    ocr_needed_page_count = ?,
                    has_selectable_text = ?,
                    heading_source = ?,
                    extraction_status = 'completed',
                    extractor_version = ?,
                    extracted_at = ?,
                    extraction_error = ''
                WHERE id = ?
                """,
                (
                    metadata.title,
                    metadata.author,
                    metadata.subject,
                    metadata.creator,
                    metadata.producer,
                    metadata.creation_date,
                    metadata.mod_date,
                    page_count,
                    extracted_characters,
                    text_page_count,
                    empty_page_count,
                    ocr_needed_page_count,
                    1 if has_selectable_text else 0,
                    heading_source,
                    extractor_version,
                    extracted_at,
                    document_id,
                ),
            )
            if cursor.rowcount == 0:
                return
            conn.execute("DELETE FROM document_pages WHERE document_id = ?", (document_id,))
            conn.execute("DELETE FROM document_sections WHERE document_id = ?", (document_id,))
            self._insert_pages_and_sections(
                conn,
                document_id,
                pages,
                sections,
                extraction_version=extractor_version,
                updated_at=extracted_at,
            )

    def update_extraction_status(
        self,
        document_id: str,
        *,
        extraction_status: str,
        extractor_version: str,
        extracted_at: str,
        extraction_error: str = "",
    ) -> None:
        """Record extraction status or failure safely without erasing prior metadata."""
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                UPDATE documents
                SET
                    extraction_status = ?,
                    extractor_version = ?,
                    extracted_at = ?,
                    extraction_error = ?
                WHERE id = ?
                """,
                (
                    extraction_status,
                    extractor_version,
                    extracted_at,
                    extraction_error,
                    document_id,
                ),
            )

    def _insert_pages_and_sections(
        self,
        conn: sqlite3.Connection,
        document_id: str,
        pages: list[DocumentPage],
        sections: list[DocumentSection],
        *,
        extraction_version: str = "2.0",
        updated_at: str = "",
    ) -> None:
        conn.executemany(
            """
            INSERT INTO document_pages (
                document_id, page_number, text, char_count, word_count,
                has_meaningful_text, needs_ocr
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    document_id,
                    page.page_number,
                    page.text,
                    page.char_count,
                    page.word_count,
                    1 if page.has_meaningful_text else 0,
                    1 if page.needs_ocr else 0,
                )
                for page in pages
            ],
        )
        conn.executemany(
            """
            INSERT INTO document_sections (
                id, document_id, order_index, title, level,
                page_start, page_end, source, excerpt
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    section.id,
                    document_id,
                    section.order_index,
                    section.title,
                    section.level,
                    section.page_start,
                    section.page_end,
                    section.source,
                    section.excerpt,
                )
                for section in sections
            ],
        )
        evidence_units = []
        for page in sorted(pages, key=lambda item: item.page_number):
            evidence_units.extend(
                build_page_evidence_units(
                    document_id=document_id,
                    page=page,
                    sections=sections,
                    extraction_version=extraction_version,
                    evidence_index_version=CURRENT_EVIDENCE_INDEX_VERSION,
                )
            )
        save_document_evidence_in_conn(
            conn,
            document_id=document_id,
            units=evidence_units,
            extraction_version=extraction_version,
            evidence_index_version=CURRENT_EVIDENCE_INDEX_VERSION,
            updated_at=updated_at or None,
        )

    def list_documents(self, *, owner_id: str | None = None) -> list[DocumentSummary]:
        """Return uploaded documents ordered newest first (optionally scoped by owner)."""
        with get_connection(self.db_path) as conn:
            if owner_id is not None:
                rows = conn.execute(
                    """
                    SELECT
                        d.*,
                        COUNT(s.id) AS section_count
                    FROM documents d
                    LEFT JOIN document_sections s ON s.document_id = d.id
                    WHERE d.owner_id = ?
                    GROUP BY d.id
                    ORDER BY d.created_at DESC
                    """,
                    (owner_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT
                        d.*,
                        COUNT(s.id) AS section_count
                    FROM documents d
                    LEFT JOIN document_sections s ON s.document_id = d.id
                    GROUP BY d.id
                    ORDER BY d.created_at DESC
                    """
                ).fetchall()
        return [self._row_to_summary(row) for row in rows]

    def get_document(self, document_id: str) -> DocumentDetail | None:
        """Fetch full document details including pages and sections."""
        with get_connection(self.db_path) as conn:
            doc_row = self._fetch_document_row(conn, document_id)
            if doc_row is None:
                return None

            page_rows = conn.execute(
                """
                SELECT page_number, text, char_count, word_count, has_meaningful_text, needs_ocr
                FROM document_pages
                WHERE document_id = ?
                ORDER BY page_number ASC
                """,
                (document_id,),
            ).fetchall()

            section_rows = conn.execute(
                """
                SELECT id, order_index, title, level, page_start, page_end, source, excerpt
                FROM document_sections
                WHERE document_id = ?
                ORDER BY order_index ASC
                """,
                (document_id,),
            ).fetchall()

        summary = self._row_to_summary(doc_row)
        note = self._build_document_note(summary)
        return DocumentDetail(
            **summary.model_dump(),
            pages=[self._row_to_page(row) for row in page_rows],
            sections=[self._row_to_section(row) for row in section_rows],
            note=note,
        )

    def get_extraction_info(
        self,
        document_id: str,
        current_extractor_version: str,
        *,
        reused_cached: bool = True,
    ) -> DocumentExtractionInfo | None:
        """Return document extraction summary and whether re-extraction is recommended."""
        with get_connection(self.db_path) as conn:
            row = self._fetch_document_row(conn, document_id)
            if row is None:
                return None
        summary = self._row_to_summary(row)
        needs_reextraction = (
            summary.extraction_status != "completed"
            or summary.extractor_version != current_extractor_version
        )
        return DocumentExtractionInfo(
            document_id=summary.document_id,
            filename=summary.filename,
            metadata=summary.metadata,
            total_pages=summary.page_count,
            text_page_count=summary.text_page_count,
            empty_page_count=summary.empty_page_count,
            ocr_needed_page_count=summary.ocr_needed_page_count,
            extracted_characters=summary.extracted_characters,
            has_selectable_text=summary.has_selectable_text,
            heading_source=summary.heading_source,
            section_count=summary.section_count,
            extraction_status=summary.extraction_status,
            extractor_version=summary.extractor_version,
            extracted_at=summary.extracted_at,
            extraction_error=summary.extraction_error,
            needs_reextraction=needs_reextraction,
            reused_cached=reused_cached and not needs_reextraction,
        )

    def list_pages(
        self, document_id: str, *, offset: int = 0, limit: int = 50
    ) -> tuple[int, list[DocumentPage]] | None:
        """Fetch paginated 1-based extracted pages for a document."""
        with get_connection(self.db_path) as conn:
            doc_row = conn.execute(
                "SELECT page_count FROM documents WHERE id = ?",
                (document_id,),
            ).fetchone()
            if doc_row is None:
                return None

            page_rows = conn.execute(
                """
                SELECT page_number, text, char_count, word_count, has_meaningful_text, needs_ocr
                FROM document_pages
                WHERE document_id = ?
                ORDER BY page_number ASC
                LIMIT ? OFFSET ?
                """,
                (document_id, limit, offset),
            ).fetchall()
        return int(doc_row["page_count"]), [self._row_to_page(r) for r in page_rows]

    def get_page(self, document_id: str, page_number: int) -> tuple[int, DocumentPage | None] | None:
        """Fetch a single 1-based extracted page plus total page count."""
        with get_connection(self.db_path) as conn:
            doc_row = conn.execute(
                "SELECT page_count FROM documents WHERE id = ?",
                (document_id,),
            ).fetchone()
            if doc_row is None:
                return None

            row = conn.execute(
                """
                SELECT page_number, text, char_count, word_count, has_meaningful_text, needs_ocr
                FROM document_pages
                WHERE document_id = ? AND page_number = ?
                """,
                (document_id, page_number),
            ).fetchone()
        return int(doc_row["page_count"]), (self._row_to_page(row) if row else None)

    def get_outline(self, document_id: str) -> DocumentOutlineResponse | None:
        """Fetch structured outline and provenance counts for a document."""
        with get_connection(self.db_path) as conn:
            doc_row = conn.execute(
                "SELECT heading_source FROM documents WHERE id = ?",
                (document_id,),
            ).fetchone()
            if doc_row is None:
                return None

            section_rows = conn.execute(
                """
                SELECT id, order_index, title, level, page_start, page_end, source, excerpt
                FROM document_sections
                WHERE document_id = ?
                ORDER BY order_index ASC
                """,
                (document_id,),
            ).fetchall()

        sections = [self._row_to_section(r) for r in section_rows]
        verified_count = sum(1 for sec in sections if sec.source == "toc")
        heuristic_count = sum(1 for sec in sections if sec.source == "typography")
        return DocumentOutlineResponse(
            document_id=document_id,
            heading_source=doc_row["heading_source"],
            total_sections=len(sections),
            verified_outline_count=verified_count,
            heuristic_heading_count=heuristic_count,
            sections=sections,
        )

    def get_stored_path(self, document_id: str) -> str | None:
        """Return stored relative PDF path for reading or cleanup."""
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                "SELECT stored_path FROM documents WHERE id = ?",
                (document_id,),
            ).fetchone()
            return str(row["stored_path"]) if row else None

    def delete_document(self, document_id: str) -> bool:
        """Delete a document and cascade to pages and sections."""
        with get_connection(self.db_path) as conn:
            cursor = conn.execute("DELETE FROM documents WHERE id = ?", (document_id,))
            return cursor.rowcount > 0

    @staticmethod
    def _fetch_document_row(
        conn: sqlite3.Connection, document_id: str
    ) -> sqlite3.Row | None:
        return conn.execute(
            """
            SELECT
                d.*,
                (SELECT COUNT(*) FROM document_sections s WHERE s.document_id = d.id) AS section_count
            FROM documents d
            WHERE d.id = ?
            """,
            (document_id,),
        ).fetchone()

    @staticmethod
    def _row_to_page(row: sqlite3.Row) -> DocumentPage:
        return DocumentPage(
            page_number=row["page_number"],
            text=row["text"],
            char_count=row["char_count"],
            word_count=row["word_count"],
            has_meaningful_text=bool(row["has_meaningful_text"]),
            needs_ocr=bool(row["needs_ocr"]),
        )

    @staticmethod
    def _row_to_section(row: sqlite3.Row) -> DocumentSection:
        return DocumentSection(
            id=row["id"],
            order_index=row["order_index"],
            title=row["title"],
            level=row["level"],
            page_start=row["page_start"],
            page_end=row["page_end"],
            source=row["source"],
            excerpt=row["excerpt"],
        )

    @staticmethod
    def _build_document_note(summary: DocumentSummary) -> str | None:
        if summary.extraction_status == "failed":
            return (
                summary.extraction_error
                or "Text extraction failed. Retry extraction to re-parse the saved PDF."
            )
        if not summary.has_selectable_text:
            return (
                "No selectable text was found. This appears to be a scanned or image-only PDF; "
                "OCR support is planned for a later phase."
            )
        if summary.ocr_needed_page_count > 0:
            return (
                f"{summary.ocr_needed_page_count} of {summary.page_count} pages contain images "
                "without selectable text; OCR for image pages is planned for a later phase."
            )
        return None

    @staticmethod
    def _row_to_summary(row: sqlite3.Row) -> DocumentSummary:
        return DocumentSummary(
            document_id=row["id"],
            filename=row["filename"],
            file_size_bytes=row["file_size_bytes"],
            page_count=row["page_count"],
            extracted_characters=row["extracted_characters"],
            section_count=row["section_count"],
            has_selectable_text=bool(row["has_selectable_text"]),
            heading_source=row["heading_source"],
            text_page_count=row["text_page_count"],
            empty_page_count=row["empty_page_count"],
            ocr_needed_page_count=row["ocr_needed_page_count"],
            extraction_status=row["extraction_status"],
            extractor_version=row["extractor_version"],
            extracted_at=row["extracted_at"],
            extraction_error=row["extraction_error"],
            metadata=DocumentMetadata(
                title=row["title"],
                author=row["author"],
                subject=row["subject"],
                creator=row["creator"],
                producer=row["producer"],
                creation_date=row["pdf_creation_date"],
                mod_date=row["pdf_mod_date"],
            ),
            created_at=row["created_at"],
        )
