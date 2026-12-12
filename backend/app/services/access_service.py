"""Centralized resource ownership & cross-user workspace isolation checks."""

from __future__ import annotations

from pathlib import Path

from app.core.exceptions import ResourceForbiddenError
from app.db.database import get_connection

LOCAL_OWNER_ID = "local"


class AccessControlService:
    """Enforces document and downstream artifact ownership across authenticated users."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def _assert_row_owner(self, row: object | None, owner_id: str) -> None:
        if row is None:
            # Let downstream domain handlers return their specific 404 NotFound error
            return
        record_owner = str(row["owner_id"] or LOCAL_OWNER_ID)  # type: ignore[index]
        if record_owner != owner_id:
            raise ResourceForbiddenError()

    def require_document_owner(self, document_id: str, owner_id: str) -> None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                "SELECT owner_id FROM documents WHERE id = ?",
                (document_id,),
            ).fetchone()
        self._assert_row_owner(row, owner_id)

    def require_lesson_plan_owner(self, lesson_id: str, owner_id: str) -> None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT d.owner_id
                FROM lesson_plans lp
                JOIN documents d ON d.id = lp.document_id
                WHERE lp.id = ?
                """,
                (lesson_id,),
            ).fetchone()
        self._assert_row_owner(row, owner_id)

    def require_any_lesson_owner(self, lesson_id: str, owner_id: str) -> None:
        """Check either Phase 2 lesson_plans or Day 7 curriculum_lessons ownership."""
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT d.owner_id
                FROM lesson_plans lp
                JOIN documents d ON d.id = lp.document_id
                WHERE lp.id = ?
                UNION ALL
                SELECT d.owner_id
                FROM curriculum_lessons cl
                JOIN curricula c ON c.id = cl.curriculum_id
                JOIN documents d ON d.id = c.document_id
                WHERE cl.id = ?
                LIMIT 1
                """,
                (lesson_id, lesson_id),
            ).fetchone()
        self._assert_row_owner(row, owner_id)

    def require_curriculum_owner(self, curriculum_id: str, owner_id: str) -> None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT d.owner_id
                FROM curricula c
                JOIN documents d ON d.id = c.document_id
                WHERE c.id = ?
                """,
                (curriculum_id,),
            ).fetchone()
        self._assert_row_owner(row, owner_id)

    def require_topic_owner(self, topic_id: str, owner_id: str) -> None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT d.owner_id
                FROM knowledge_topics kt
                JOIN documents d ON d.id = kt.document_id
                WHERE kt.id = ?
                """,
                (topic_id,),
            ).fetchone()
        self._assert_row_owner(row, owner_id)

    def require_conversation_owner(self, conversation_id: str, owner_id: str) -> None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT d.owner_id
                FROM conversations cv
                JOIN documents d ON d.id = cv.document_id
                WHERE cv.id = ?
                """,
                (conversation_id,),
            ).fetchone()
        self._assert_row_owner(row, owner_id)

    def require_lecture_owner(self, lecture_id: str, owner_id: str) -> None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT d.owner_id
                FROM lectures lec
                JOIN documents d ON d.id = lec.document_id
                WHERE lec.id = ?
                """,
                (lecture_id,),
            ).fetchone()
        self._assert_row_owner(row, owner_id)

    def require_audio_owner(self, audio_id: str, owner_id: str) -> None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT d.owner_id
                FROM audio_assets aa
                JOIN documents d ON d.id = aa.document_id
                WHERE aa.id = ?
                """,
                (audio_id,),
            ).fetchone()
        self._assert_row_owner(row, owner_id)

    def require_audio_job_owner(self, job_id: str, owner_id: str) -> None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT d.owner_id
                FROM audio_generation_jobs aj
                JOIN documents d ON d.id = aj.document_id
                WHERE aj.id = ?
                """,
                (job_id,),
            ).fetchone()
        self._assert_row_owner(row, owner_id)

    def require_quiz_owner(self, quiz_id: str, owner_id: str) -> None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT d.owner_id
                FROM quizzes q
                JOIN documents d ON d.id = q.document_id
                WHERE q.id = ?
                """,
                (quiz_id,),
            ).fetchone()
        self._assert_row_owner(row, owner_id)

    def require_attempt_owner(self, attempt_id: str, owner_id: str) -> None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT d.owner_id
                FROM quiz_attempts qa
                JOIN documents d ON d.id = qa.document_id
                WHERE qa.id = ?
                """,
                (attempt_id,),
            ).fetchone()
        self._assert_row_owner(row, owner_id)

    def require_saved_lesson_owner(self, saved_id: str, owner_id: str) -> None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT d.owner_id
                FROM saved_lessons sl
                JOIN documents d ON d.id = sl.document_id
                WHERE sl.id = ?
                """,
                (saved_id,),
            ).fetchone()
        self._assert_row_owner(row, owner_id)

    def require_note_owner(self, note_id: str, owner_id: str) -> None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT d.owner_id
                FROM lesson_notes ln
                JOIN documents d ON d.id = ln.document_id
                WHERE ln.id = ?
                """,
                (note_id,),
            ).fetchone()
        self._assert_row_owner(row, owner_id)

    def require_classroom_run_owner(self, run_id: str, owner_id: str) -> None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                "SELECT owner_id FROM classroom_generation_runs WHERE id = ?",
                (run_id,),
            ).fetchone()
        self._assert_row_owner(row, owner_id)

    def require_classroom_deck_owner(self, deck_id: str, owner_id: str) -> None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                "SELECT owner_id FROM classroom_decks WHERE id = ?",
                (deck_id,),
            ).fetchone()
        self._assert_row_owner(row, owner_id)
