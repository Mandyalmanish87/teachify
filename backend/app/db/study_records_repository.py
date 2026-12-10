"""SQLite repository for Day 17 Saved Lessons, Personal Notes, and Lesson History."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from app.db.database import get_connection
from app.models.study_records import (
    LessonHistoryRecord,
    LessonNoteRecord,
    LessonSourceType,
    SavedLessonRecord,
    SavedLessonSort,
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class ResolvedLessonMetadata:
    """Canonical resolved lesson reference from `lesson_plans` or `curriculum_lessons`."""

    document_id: str
    lesson_id: str
    lesson_source: LessonSourceType
    curriculum_id: str | None
    lesson_title: str
    document_title: str
    subject: str
    topic_count: int


class StudyRecordsRepository:
    """Persistent store for lesson bookmarks, personal notes, and lesson history."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def resolve_lesson(
        self, lesson_id: str, *, expected_document_id: str | None = None
    ) -> ResolvedLessonMetadata | None:
        """Resolve a lesson ID cleanly across `lesson_plans` and `curriculum_lessons`."""
        with get_connection(self.db_path) as conn:
            lp = conn.execute(
                """
                SELECT
                    lp.id AS lesson_id,
                    lp.document_id AS document_id,
                    lp.subject AS subject,
                    lp.document_title AS lp_doc_title,
                    d.title AS doc_title,
                    d.filename AS doc_filename,
                    (SELECT COUNT(*) FROM lesson_topics lt WHERE lt.lesson_plan_id = lp.id) AS topic_count
                FROM lesson_plans lp
                JOIN documents d ON d.id = lp.document_id
                WHERE lp.id = ?
                """,
                (lesson_id,),
            ).fetchone()
            if lp is not None:
                doc_id = str(lp["document_id"])
                if expected_document_id and doc_id != expected_document_id:
                    return None
                doc_title = str(lp["doc_title"] or lp["lp_doc_title"] or lp["doc_filename"])
                subject = str(lp["subject"] or doc_title)
                return ResolvedLessonMetadata(
                    document_id=doc_id,
                    lesson_id=str(lp["lesson_id"]),
                    lesson_source="lesson_plan",
                    curriculum_id=None,
                    lesson_title=subject,
                    document_title=doc_title,
                    subject=subject,
                    topic_count=int(lp["topic_count"] or 0),
                )

            cl = conn.execute(
                """
                SELECT
                    cl.id AS lesson_id,
                    cl.curriculum_id AS curriculum_id,
                    cl.title AS lesson_title,
                    c.document_id AS document_id,
                    c.subject AS cur_subject,
                    d.title AS doc_title,
                    d.filename AS doc_filename,
                    (SELECT COUNT(*) FROM curriculum_lesson_topics clt WHERE clt.lesson_id = cl.id) AS topic_count
                FROM curriculum_lessons cl
                JOIN curricula c ON c.id = cl.curriculum_id
                JOIN documents d ON d.id = c.document_id
                WHERE cl.id = ?
                """,
                (lesson_id,),
            ).fetchone()
            if cl is not None:
                doc_id = str(cl["document_id"])
                if expected_document_id and doc_id != expected_document_id:
                    return None
                doc_title = str(cl["doc_title"] or cl["doc_filename"])
                return ResolvedLessonMetadata(
                    document_id=doc_id,
                    lesson_id=str(cl["lesson_id"]),
                    lesson_source="curriculum_lesson",
                    curriculum_id=str(cl["curriculum_id"]),
                    lesson_title=str(cl["lesson_title"]),
                    document_title=doc_title,
                    subject=str(cl["cur_subject"] or cl["lesson_title"]),
                    topic_count=int(cl["topic_count"] or 0),
                )
        return None

    # ------------------------------------------------------------------
    # Saved Lessons (Bookmarks)
    # ------------------------------------------------------------------

    def save_lesson(self, meta: ResolvedLessonMetadata) -> SavedLessonRecord:
        """Persist bookmark cleanly, preventing duplicates by `lesson_id`."""
        with get_connection(self.db_path) as conn:
            existing = conn.execute(
                "SELECT * FROM saved_lessons WHERE lesson_id = ?",
                (meta.lesson_id,),
            ).fetchone()
            if existing is not None:
                return self._row_to_saved_lesson(existing, already_saved=True)

            saved_id = f"sav_{uuid4().hex[:14]}"
            now = _utc_now_iso()
            conn.execute(
                """
                INSERT INTO saved_lessons (
                    id, document_id, lesson_id, lesson_source, curriculum_id,
                    lesson_title, document_title, subject, topic_count, saved_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    saved_id,
                    meta.document_id,
                    meta.lesson_id,
                    meta.lesson_source,
                    meta.curriculum_id,
                    meta.lesson_title,
                    meta.document_title,
                    meta.subject,
                    meta.topic_count,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM saved_lessons WHERE id = ?", (saved_id,)).fetchone()
            assert row is not None
            return self._row_to_saved_lesson(row, already_saved=False)

    def list_saved_lessons(
        self,
        *,
        search: str = "",
        sort: SavedLessonSort = "newest",
        document_id: str | None = None,
        owner_id: str | None = None,
    ) -> list[SavedLessonRecord]:
        order_sql = {
            "newest": "sl.saved_at DESC",
            "oldest": "sl.saved_at ASC",
            "title": "LOWER(sl.lesson_title) ASC, sl.saved_at DESC",
        }.get(sort, "sl.saved_at DESC")

        clauses: list[str] = []
        params: list[Any] = []
        if owner_id is not None:
            clauses.append("d.owner_id = ?")
            params.append(owner_id)
        if document_id:
            clauses.append("sl.document_id = ?")
            params.append(document_id)
        q = search.strip().lower()
        if q:
            clauses.append(
                "(LOWER(sl.lesson_title) LIKE ? OR LOWER(sl.document_title) LIKE ? OR LOWER(sl.subject) LIKE ?)"
            )
            like = f"%{q}%"
            params.extend([like, like, like])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                f"""
                SELECT sl.*
                FROM saved_lessons sl
                JOIN documents d ON d.id = sl.document_id
                {where_sql}
                ORDER BY {order_sql}
                """,
                params,
            ).fetchall()
            return [self._row_to_saved_lesson(r, already_saved=False) for r in rows]

    def delete_saved_lesson(self, saved_id: str) -> bool:
        with get_connection(self.db_path) as conn:
            cursor = conn.execute("DELETE FROM saved_lessons WHERE id = ?", (saved_id,))
            return cursor.rowcount > 0

    def _row_to_saved_lesson(self, row: Any, *, already_saved: bool) -> SavedLessonRecord:
        return SavedLessonRecord(
            id=str(row["id"]),
            document_id=str(row["document_id"]),
            lesson_id=str(row["lesson_id"]),
            lesson_source=row["lesson_source"],
            curriculum_id=row["curriculum_id"],
            lesson_title=str(row["lesson_title"]),
            document_title=str(row["document_title"]),
            subject=str(row["subject"] or ""),
            topic_count=int(row["topic_count"] or 0),
            saved_at=str(row["saved_at"]),
            already_saved=already_saved,
        )

    # ------------------------------------------------------------------
    # Personal Lesson Notes
    # ------------------------------------------------------------------

    def create_note(
        self,
        *,
        meta: ResolvedLessonMetadata,
        title: str,
        body: str,
        topic_id: str | None = None,
    ) -> LessonNoteRecord:
        note_id = f"note_{uuid4().hex[:14]}"
        now = _utc_now_iso()
        clean_title = title.strip() or "Untitled note"
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO lesson_notes (
                    id, document_id, lesson_id, lesson_source,
                    lesson_title, document_title, topic_id,
                    title, body, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    note_id,
                    meta.document_id,
                    meta.lesson_id,
                    meta.lesson_source,
                    meta.lesson_title,
                    meta.document_title,
                    topic_id,
                    clean_title,
                    body,
                    now,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM lesson_notes WHERE id = ?", (note_id,)).fetchone()
            assert row is not None
            return self._row_to_note(row)

    def list_notes_for_lesson(
        self, lesson_id: str, *, search: str = ""
    ) -> list[LessonNoteRecord]:
        return self.list_notes(lesson_id=lesson_id, search=search)

    def list_notes(
        self,
        *,
        lesson_id: str | None = None,
        document_id: str | None = None,
        search: str = "",
        owner_id: str | None = None,
    ) -> list[LessonNoteRecord]:
        clauses: list[str] = []
        params: list[Any] = []
        if owner_id is not None:
            clauses.append("d.owner_id = ?")
            params.append(owner_id)
        if lesson_id:
            clauses.append("ln.lesson_id = ?")
            params.append(lesson_id)
        if document_id:
            clauses.append("ln.document_id = ?")
            params.append(document_id)
        q = search.strip().lower()
        if q:
            clauses.append(
                "(LOWER(ln.title) LIKE ? OR LOWER(ln.body) LIKE ? OR LOWER(ln.lesson_title) LIKE ? OR LOWER(ln.document_title) LIKE ?)"
            )
            like = f"%{q}%"
            params.extend([like, like, like, like])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                f"""
                SELECT ln.*
                FROM lesson_notes ln
                JOIN documents d ON d.id = ln.document_id
                {where_sql}
                ORDER BY ln.updated_at DESC, ln.created_at DESC
                """,
                params,
            ).fetchall()
            return [self._row_to_note(r) for r in rows]

    def update_note(
        self,
        note_id: str,
        *,
        title: str | None = None,
        body: str | None = None,
        topic_id: str | None = None,
    ) -> LessonNoteRecord | None:
        with get_connection(self.db_path) as conn:
            existing = conn.execute(
                "SELECT * FROM lesson_notes WHERE id = ?", (note_id,)
            ).fetchone()
            if existing is None:
                return None

            next_title = (
                (title.strip() or "Untitled note")
                if title is not None
                else str(existing["title"])
            )
            next_body = body if body is not None else str(existing["body"])
            next_topic_id = topic_id if topic_id is not None else existing["topic_id"]
            now = _utc_now_iso()

            conn.execute(
                """
                UPDATE lesson_notes
                SET title = ?, body = ?, topic_id = ?, updated_at = ?
                WHERE id = ?
                """,
                (next_title, next_body, next_topic_id, now, note_id),
            )
            row = conn.execute("SELECT * FROM lesson_notes WHERE id = ?", (note_id,)).fetchone()
            assert row is not None
            return self._row_to_note(row)

    def delete_note(self, note_id: str) -> bool:
        with get_connection(self.db_path) as conn:
            cursor = conn.execute("DELETE FROM lesson_notes WHERE id = ?", (note_id,))
            return cursor.rowcount > 0

    def _row_to_note(self, row: Any) -> LessonNoteRecord:
        return LessonNoteRecord(
            id=str(row["id"]),
            document_id=str(row["document_id"]),
            lesson_id=str(row["lesson_id"]),
            lesson_source=row["lesson_source"],
            lesson_title=str(row["lesson_title"]),
            document_title=str(row["document_title"]),
            topic_id=row["topic_id"],
            title=str(row["title"]),
            body=str(row["body"]),
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )

    # ------------------------------------------------------------------
    # Lesson History (Deduplicated Recent Access Tracking)
    # ------------------------------------------------------------------

    def record_history(
        self,
        *,
        meta: ResolvedLessonMetadata,
        topic_id: str | None = None,
        topic_title: str = "",
        sub_tab: str = "whiteboard",
    ) -> LessonHistoryRecord:
        """Upsert deduplicated history row per `lesson_id` with incremented open count."""
        now = _utc_now_iso()
        hist_id = f"hist_{uuid4().hex[:14]}"
        clean_tab = sub_tab.strip() or "whiteboard"
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO lesson_history (
                    id, document_id, lesson_id, lesson_source, curriculum_id,
                    lesson_title, document_title, subject,
                    topic_id, topic_title, sub_tab, open_count,
                    first_accessed_at, last_accessed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                ON CONFLICT(lesson_id) DO UPDATE SET
                    document_title = excluded.document_title,
                    lesson_title = excluded.lesson_title,
                    topic_id = COALESCE(excluded.topic_id, lesson_history.topic_id),
                    topic_title = CASE
                        WHEN excluded.topic_title != '' THEN excluded.topic_title
                        ELSE lesson_history.topic_title
                    END,
                    sub_tab = excluded.sub_tab,
                    open_count = lesson_history.open_count + 1,
                    last_accessed_at = excluded.last_accessed_at
                """,
                (
                    hist_id,
                    meta.document_id,
                    meta.lesson_id,
                    meta.lesson_source,
                    meta.curriculum_id,
                    meta.lesson_title,
                    meta.document_title,
                    meta.subject,
                    topic_id,
                    topic_title.strip(),
                    clean_tab,
                    now,
                    now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM lesson_history WHERE lesson_id = ?", (meta.lesson_id,)
            ).fetchone()
            assert row is not None
            return self._row_to_history(row)

    def list_history(
        self, *, document_id: str | None = None, limit: int = 30, owner_id: str | None = None
    ) -> list[LessonHistoryRecord]:
        safe_limit = max(1, min(100, int(limit)))
        clauses: list[str] = []
        params: list[Any] = []
        if owner_id is not None:
            clauses.append("d.owner_id = ?")
            params.append(owner_id)
        if document_id:
            clauses.append("lh.document_id = ?")
            params.append(document_id)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(safe_limit)
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                f"""
                SELECT lh.*
                FROM lesson_history lh
                JOIN documents d ON d.id = lh.document_id
                {where_sql}
                ORDER BY lh.last_accessed_at DESC
                LIMIT ?
                """,
                params,
            ).fetchall()
            return [self._row_to_history(r) for r in rows]

    def clear_history(self, *, document_id: str | None = None, owner_id: str | None = None) -> int:
        with get_connection(self.db_path) as conn:
            if document_id and owner_id is not None:
                cursor = conn.execute(
                    """
                    DELETE FROM lesson_history
                    WHERE document_id = ? AND document_id IN (SELECT id FROM documents WHERE owner_id = ?)
                    """,
                    (document_id, owner_id),
                )
            elif document_id:
                cursor = conn.execute(
                    "DELETE FROM lesson_history WHERE document_id = ?",
                    (document_id,),
                )
            elif owner_id is not None:
                cursor = conn.execute(
                    """
                    DELETE FROM lesson_history
                    WHERE document_id IN (SELECT id FROM documents WHERE owner_id = ?)
                    """,
                    (owner_id,),
                )
            else:
                cursor = conn.execute("DELETE FROM lesson_history")
            return int(cursor.rowcount)

    def _row_to_history(self, row: Any) -> LessonHistoryRecord:
        return LessonHistoryRecord(
            id=str(row["id"]),
            document_id=str(row["document_id"]),
            lesson_id=str(row["lesson_id"]),
            lesson_source=row["lesson_source"],
            curriculum_id=row["curriculum_id"],
            lesson_title=str(row["lesson_title"]),
            document_title=str(row["document_title"]),
            subject=str(row["subject"] or ""),
            topic_id=row["topic_id"],
            topic_title=str(row["topic_title"] or ""),
            sub_tab=str(row["sub_tab"] or "whiteboard"),
            open_count=int(row["open_count"] or 1),
            first_accessed_at=str(row["first_accessed_at"]),
            last_accessed_at=str(row["last_accessed_at"]),
        )
