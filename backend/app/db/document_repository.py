"""SQLite repository for persisted PDF documents, pages, and sections."""

from pathlib import Path
import sqlite3

from app.db.database import get_connection
from app.models.document import (
    DocumentDetail,
    DocumentMetadata,
    DocumentPage,
    DocumentSection,
    DocumentSummary,
)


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
    ) -> None:
        """Persist a document, its pages, and its detected sections atomically."""
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO documents (
                    id, filename, stored_path, file_size_bytes, sha256,
                    title, author, subject, creator,
                    page_count, extracted_characters, has_selectable_text,
                    heading_source, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                    page_count,
                    extracted_characters,
                    1 if has_selectable_text else 0,
                    heading_source,
                    created_at,
                ),
            )
            conn.executemany(
                """
                INSERT INTO document_pages (
                    document_id, page_number, text, char_count, word_count
                ) VALUES (?, ?, ?, ?, ?)
                """,
                [
                    (document_id, page.page_number, page.text, page.char_count, page.word_count)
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

    def list_documents(self) -> list[DocumentSummary]:
        """Return all uploaded documents ordered newest first."""
        with get_connection(self.db_path) as conn:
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
            doc_row = conn.execute(
                """
                SELECT
                    d.*,
                    (SELECT COUNT(*) FROM document_sections s WHERE s.document_id = d.id) AS section_count
                FROM documents d
                WHERE d.id = ?
                """,
                (document_id,),
            ).fetchone()
            if doc_row is None:
                return None

            page_rows = conn.execute(
                """
                SELECT page_number, text, char_count, word_count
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
        note = (
            "No selectable text was found. This appears to be a scanned or image-only PDF; "
            "OCR support is planned for a later phase."
            if not summary.has_selectable_text
            else None
        )
        return DocumentDetail(
            **summary.model_dump(),
            pages=[
                DocumentPage(
                    page_number=row["page_number"],
                    text=row["text"],
                    char_count=row["char_count"],
                    word_count=row["word_count"],
                )
                for row in page_rows
            ],
            sections=[
                DocumentSection(
                    id=row["id"],
                    order_index=row["order_index"],
                    title=row["title"],
                    level=row["level"],
                    page_start=row["page_start"],
                    page_end=row["page_end"],
                    source=row["source"],
                    excerpt=row["excerpt"],
                )
                for row in section_rows
            ],
            note=note,
        )

    def get_stored_path(self, document_id: str) -> str | None:
        """Return stored relative PDF path for cleanup when deleting."""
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
            metadata=DocumentMetadata(
                title=row["title"],
                author=row["author"],
                subject=row["subject"],
                creator=row["creator"],
            ),
            created_at=row["created_at"],
        )
