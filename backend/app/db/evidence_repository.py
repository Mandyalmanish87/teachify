"""SQLite persistence repository for deterministic PDF evidence units and index state."""

from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import threading

from app.db.database import get_connection
from app.models.document import DocumentDetail
from app.models.evidence import (
    CURRENT_EVIDENCE_INDEX_VERSION,
    DocumentEvidenceIndexInfo,
    DocumentEvidenceUnit,
)
from app.services.evidence_indexer import build_document_evidence_units


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def save_document_evidence_in_conn(
    conn: sqlite3.Connection,
    *,
    document_id: str,
    units: list[DocumentEvidenceUnit],
    extraction_version: str,
    evidence_index_version: str = CURRENT_EVIDENCE_INDEX_VERSION,
    updated_at: str | None = None,
) -> None:
    """Atomically replace persisted evidence units & state inside an existing DB transaction."""
    ts = updated_at or _utc_now()
    conn.execute("DELETE FROM document_evidence_units WHERE document_id = ?", (document_id,))
    conn.execute("DELETE FROM document_evidence_index_state WHERE document_id = ?", (document_id,))

    if units:
        conn.executemany(
            """
            INSERT INTO document_evidence_units (
                evidence_id, document_id, page_number, paragraph_index,
                text, start_offset, end_offset, section_id,
                extraction_version, evidence_index_version
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    u.evidence_id,
                    document_id,
                    u.page_number,
                    u.paragraph_index,
                    u.text,
                    u.start_offset,
                    u.end_offset,
                    u.section_id,
                    u.extraction_version,
                    u.evidence_index_version,
                )
                for u in units
            ],
        )

    conn.execute(
        """
        INSERT INTO document_evidence_index_state (
            document_id, extraction_version, evidence_index_version,
            unit_count, status, error_detail, updated_at
        ) VALUES (?, ?, ?, ?, 'completed', '', ?)
        """,
        (document_id, extraction_version, evidence_index_version, len(units), ts),
    )


class EvidenceRepository:
    """Thread-safe SQLite repository managing versioned passage indexes per document."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._doc_locks: dict[str, threading.RLock] = {}
        self._meta_lock = threading.Lock()

    def _lock_for(self, document_id: str) -> threading.RLock:
        with self._meta_lock:
            lock = self._doc_locks.get(document_id)
            if lock is None:
                lock = threading.RLock()
                self._doc_locks[document_id] = lock
            return lock

    def get_index_info(self, document_id: str) -> DocumentEvidenceIndexInfo | None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                "SELECT * FROM document_evidence_index_state WHERE document_id = ?",
                (document_id,),
            ).fetchone()
        if row is None:
            return None
        return DocumentEvidenceIndexInfo(
            document_id=str(row["document_id"]),
            extraction_version=str(row["extraction_version"]),
            evidence_index_version=str(row["evidence_index_version"]),
            unit_count=int(row["unit_count"]),
            status=row["status"],
            error_detail=str(row["error_detail"]),
            updated_at=str(row["updated_at"]),
            reused_cached=True,
        )

    def ensure_indexed(
        self,
        document: DocumentDetail,
        *,
        force: bool = False,
    ) -> tuple[list[DocumentEvidenceUnit], DocumentEvidenceIndexInfo]:
        """Return cached persisted evidence units or rebuild atomically if missing/stale."""
        lock = self._lock_for(document.document_id)
        with lock:
            state = self.get_index_info(document.document_id)
            has_text_pages = any(
                p.has_meaningful_text and p.text.strip() and not p.needs_ocr
                for p in document.pages
            )
            is_fresh = (
                state is not None
                and state.status == "completed"
                and state.extraction_version == document.extractor_version
                and state.evidence_index_version == CURRENT_EVIDENCE_INDEX_VERSION
                and (not has_text_pages or state.unit_count > 0)
            )
            if is_fresh and not force:
                cached = self.list_evidence(document.document_id, limit=5000)
                if not has_text_pages or cached:
                    return cached, state

            try:
                units = build_document_evidence_units(
                    document,
                    evidence_index_version=CURRENT_EVIDENCE_INDEX_VERSION,
                )
                now = _utc_now()
                with get_connection(self.db_path) as conn:
                    save_document_evidence_in_conn(
                        conn,
                        document_id=document.document_id,
                        units=units,
                        extraction_version=document.extractor_version,
                        evidence_index_version=CURRENT_EVIDENCE_INDEX_VERSION,
                        updated_at=now,
                    )
            except Exception as exc:
                now = _utc_now()
                try:
                    with get_connection(self.db_path) as conn:
                        conn.execute(
                            """
                            INSERT INTO document_evidence_index_state (
                                document_id, extraction_version, evidence_index_version,
                                unit_count, status, error_detail, updated_at
                            ) VALUES (?, ?, ?, 0, 'failed', ?, ?)
                            ON CONFLICT(document_id) DO UPDATE SET
                                extraction_version = excluded.extraction_version,
                                evidence_index_version = excluded.evidence_index_version,
                                unit_count = 0,
                                status = 'failed',
                                error_detail = excluded.error_detail,
                                updated_at = excluded.updated_at
                            """,
                            (
                                document.document_id,
                                document.extractor_version,
                                CURRENT_EVIDENCE_INDEX_VERSION,
                                str(exc)[:400],
                                now,
                            ),
                        )
                except Exception:
                    pass
                raise

            updated_info = DocumentEvidenceIndexInfo(
                document_id=document.document_id,
                extraction_version=document.extractor_version,
                evidence_index_version=CURRENT_EVIDENCE_INDEX_VERSION,
                unit_count=len(units),
                status="completed",
                error_detail="",
                updated_at=now,
                reused_cached=False,
            )
            return units, updated_info

    def list_evidence(
        self,
        document_id: str,
        *,
        page_number: int | None = None,
        offset: int = 0,
        limit: int = 500,
    ) -> list[DocumentEvidenceUnit]:
        with get_connection(self.db_path) as conn:
            if page_number is not None:
                rows = conn.execute(
                    """
                    SELECT * FROM document_evidence_units
                    WHERE document_id = ? AND page_number = ?
                    ORDER BY paragraph_index ASC
                    LIMIT ? OFFSET ?
                    """,
                    (document_id, page_number, limit, offset),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM document_evidence_units
                    WHERE document_id = ?
                    ORDER BY page_number ASC, paragraph_index ASC
                    LIMIT ? OFFSET ?
                    """,
                    (document_id, limit, offset),
                ).fetchall()
        return [self._row_to_unit(row) for row in rows]

    def get_evidence_by_ids(
        self, document_id: str, evidence_ids: Sequence[str]
    ) -> dict[str, DocumentEvidenceUnit]:
        ids = [eid for eid in dict.fromkeys(evidence_ids) if eid]
        if not ids:
            return {}
        placeholders = ",".join("?" for _ in ids)
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                f"""
                SELECT * FROM document_evidence_units
                WHERE document_id = ? AND evidence_id IN ({placeholders})
                """,
                (document_id, *ids),
            ).fetchall()
        return {str(row["evidence_id"]): self._row_to_unit(row) for row in rows}

    @staticmethod
    def _row_to_unit(row: sqlite3.Row) -> DocumentEvidenceUnit:
        return DocumentEvidenceUnit(
            evidence_id=str(row["evidence_id"]),
            document_id=str(row["document_id"]),
            page_number=int(row["page_number"]),
            paragraph_index=int(row["paragraph_index"]),
            text=str(row["text"]),
            start_offset=int(row["start_offset"]),
            end_offset=int(row["end_offset"]),
            section_id=row["section_id"],
            extraction_version=str(row["extraction_version"]),
            evidence_index_version=str(row["evidence_index_version"]),
        )
