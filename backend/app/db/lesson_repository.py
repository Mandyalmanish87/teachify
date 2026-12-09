"""SQLite repository for persisted AI lesson plans and structured topics."""

import json
from pathlib import Path
import sqlite3

from app.db.database import get_connection
from app.models.lesson import (
    GenerationMetadata,
    LessonPlan,
    LessonSummary,
    LessonTopic,
    SourceReference,
)


class LessonRepository:
    """Data-access layer for generated lesson plans and topics in SQLite."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def get_by_request_signature(
        self,
        *,
        document_id: str,
        request_signature: str,
    ) -> LessonPlan | None:
        """Return an existing lesson matching the idempotent request signature."""
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT id FROM lesson_plans
                WHERE document_id = ? AND request_signature = ?
                """,
                (document_id, request_signature),
            ).fetchone()
        if row is None:
            return None
        return self.get_lesson(str(row["id"]))

    def save_lesson_plan(
        self,
        *,
        plan: LessonPlan,
        request_signature: str,
        replace_existing: bool = False,
    ) -> LessonPlan:
        """Persist a validated LessonPlan and its LessonTopics atomically."""
        source_refs_json = json.dumps([ref.model_dump() for ref in plan.source_refs])
        metadata_json = plan.generation_metadata.model_dump_json()

        with get_connection(self.db_path) as conn:
            if replace_existing:
                conn.execute(
                    "DELETE FROM lesson_plans WHERE document_id = ? AND request_signature = ?",
                    (plan.document_id, request_signature),
                )

            conn.execute(
                """
                INSERT INTO lesson_plans (
                    id, document_id, request_signature, selected_section_id,
                    document_title, document_type, subject, overview,
                    teaching_sequence_rationale, source_refs_json,
                    generation_metadata_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    plan.lesson_id,
                    plan.document_id,
                    request_signature,
                    plan.generation_metadata.selected_section_id,
                    plan.document_title,
                    plan.document_type,
                    plan.subject,
                    plan.overview,
                    plan.teaching_sequence_rationale,
                    source_refs_json,
                    metadata_json,
                    plan.created_at,
                ),
            )
            conn.executemany(
                """
                INSERT INTO lesson_topics (
                    id, lesson_plan_id, order_index, title, summary,
                    supplementary_guidance, estimated_minutes, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        topic.id,
                        plan.lesson_id,
                        topic.order_index,
                        topic.title,
                        topic.summary,
                        topic.supplementary_guidance,
                        topic.estimated_minutes,
                        topic.model_dump_json(),
                    )
                    for topic in plan.topics
                ],
            )

        saved = self.get_lesson(plan.lesson_id)
        if saved is None:
            raise RuntimeError("Saved lesson plan could not be loaded from SQLite.")
        return saved

    def get_lesson(self, lesson_id: str) -> LessonPlan | None:
        """Fetch a complete LessonPlan with ordered LessonTopics."""
        with get_connection(self.db_path) as conn:
            plan_row = conn.execute(
                "SELECT * FROM lesson_plans WHERE id = ?",
                (lesson_id,),
            ).fetchone()
            if plan_row is None:
                return None

            topic_rows = conn.execute(
                """
                SELECT payload_json
                FROM lesson_topics
                WHERE lesson_plan_id = ?
                ORDER BY order_index ASC
                """,
                (lesson_id,),
            ).fetchall()

        return self._rows_to_plan(plan_row, topic_rows)

    def list_lessons_for_document(self, document_id: str) -> list[LessonSummary]:
        """List generated lesson summaries for a document ordered newest first."""
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT
                    lp.*,
                    COUNT(lt.id) AS topic_count
                FROM lesson_plans lp
                LEFT JOIN lesson_topics lt ON lt.lesson_plan_id = lp.id
                WHERE lp.document_id = ?
                GROUP BY lp.id
                ORDER BY lp.created_at DESC
                """,
                (document_id,),
            ).fetchall()

        summaries: list[LessonSummary] = []
        for row in rows:
            meta = GenerationMetadata.model_validate_json(row["generation_metadata_json"])
            summaries.append(
                LessonSummary(
                    lesson_id=row["id"],
                    document_id=row["document_id"],
                    document_title=row["document_title"],
                    document_type=row["document_type"],
                    subject=row["subject"],
                    overview=row["overview"],
                    topic_count=max(1, int(row["topic_count"])),
                    selected_section_id=row["selected_section_id"],
                    provider=meta.provider,
                    model=meta.model,
                    created_at=row["created_at"],
                )
            )
        return summaries

    @staticmethod
    def _rows_to_plan(plan_row: sqlite3.Row, topic_rows: list[sqlite3.Row]) -> LessonPlan:
        source_refs = [
            SourceReference.model_validate(item)
            for item in json.loads(plan_row["source_refs_json"])
        ]
        generation_metadata = GenerationMetadata.model_validate_json(
            plan_row["generation_metadata_json"]
        )
        topics = [
            LessonTopic.model_validate_json(topic_row["payload_json"])
            for topic_row in topic_rows
        ]
        return LessonPlan(
            lesson_id=plan_row["id"],
            document_id=plan_row["document_id"],
            document_title=plan_row["document_title"],
            document_type=plan_row["document_type"],
            subject=plan_row["subject"],
            overview=plan_row["overview"],
            teaching_sequence_rationale=plan_row["teaching_sequence_rationale"],
            topics=topics,
            source_refs=source_refs,
            generation_metadata=generation_metadata,
            created_at=plan_row["created_at"],
        )
