"""SQLite repository for persisted AI lesson plans, topics, and staged generation jobs."""

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3

from app.db.database import get_connection
from app.models.lesson import (
    GenerationMetadata,
    LessonGenerationStatus,
    LessonPlan,
    LessonSummary,
    LessonTopic,
    SourceReference,
)


@dataclass
class LessonJobRecord:
    """In-flight or partial SQLite checkpoint record for staged lesson generation."""

    id: str
    document_id: str
    request_signature: str
    status: str
    stage: str
    message: str
    context_strategy: str
    pages_used: list[int]
    context_truncated: bool
    selected_section_id: str | None
    outline_json: str | None
    completed_topics: list[LessonTopic]
    total_topics: int
    current_topic_title: str
    active_model: str
    total_input_tokens: int
    total_output_tokens: int
    total_latency_ms: int
    fallback_used: bool
    resumed_from_partial: bool
    error_code: str
    error_detail: str
    lesson_id: str | None
    created_at: str
    updated_at: str


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class LessonRepository:
    """Data-access layer for generated lesson plans, topics, and staged jobs in SQLite."""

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

    # ------------------------------------------------------------------
    # Staged generation job checkpointing & status queries
    # ------------------------------------------------------------------

    def get_job_by_signature(
        self,
        *,
        document_id: str,
        request_signature: str,
    ) -> LessonJobRecord | None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT * FROM lesson_generation_jobs
                WHERE document_id = ? AND request_signature = ?
                """,
                (document_id, request_signature),
            ).fetchone()
        return self._row_to_job(row) if row is not None else None

    def get_latest_job_status(self, document_id: str) -> LessonGenerationStatus:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT * FROM lesson_generation_jobs
                WHERE document_id = ?
                ORDER BY updated_at DESC
                LIMIT 1
                """,
                (document_id,),
            ).fetchone()

        if row is None:
            return LessonGenerationStatus(
                document_id=document_id,
                status="idle",
                stage="idle",
                message="No lesson generation job running.",
            )

        return LessonGenerationStatus(
            job_id=row["id"],
            document_id=row["document_id"],
            status=row["status"],
            stage=row["stage"],
            message=row["message"],
            total_topics=int(row["total_topics"]),
            completed_topics=int(row["completed_topics"]),
            current_topic_title=row["current_topic_title"],
            active_model=row["active_model"],
            resumed_from_partial=bool(row["resumed_from_partial"]),
            error_code=row["error_code"],
            error_detail=row["error_detail"],
            lesson_id=row["lesson_id"],
            updated_at=row["updated_at"],
        )

    def create_or_reset_job(
        self,
        *,
        job_id: str,
        document_id: str,
        request_signature: str,
        selected_section_id: str | None,
        stage: str,
        message: str,
    ) -> LessonJobRecord:
        now = _utc_now()
        with get_connection(self.db_path) as conn:
            conn.execute(
                "DELETE FROM lesson_generation_jobs WHERE document_id = ? AND request_signature = ?",
                (document_id, request_signature),
            )
            conn.execute(
                """
                INSERT INTO lesson_generation_jobs (
                    id, document_id, request_signature, status, stage, message,
                    selected_section_id, created_at, updated_at
                ) VALUES (?, ?, ?, 'running', ?, ?, ?, ?, ?)
                """,
                (job_id, document_id, request_signature, stage, message, selected_section_id, now, now),
            )
        job = self.get_job_by_signature(document_id=document_id, request_signature=request_signature)
        assert job is not None
        return job

    def update_job_stage(
        self,
        *,
        job_id: str,
        status: str = "running",
        stage: str,
        message: str,
        current_topic_title: str = "",
        active_model: str = "",
        resumed_from_partial: bool | None = None,
        error_code: str = "",
        error_detail: str = "",
    ) -> None:
        now = _utc_now()
        with get_connection(self.db_path) as conn:
            if resumed_from_partial is None:
                conn.execute(
                    """
                    UPDATE lesson_generation_jobs
                    SET status = ?, stage = ?, message = ?, current_topic_title = ?,
                        active_model = ?, error_code = ?, error_detail = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (status, stage, message, current_topic_title, active_model, error_code, error_detail, now, job_id),
                )
            else:
                conn.execute(
                    """
                    UPDATE lesson_generation_jobs
                    SET status = ?, stage = ?, message = ?, current_topic_title = ?,
                        active_model = ?, resumed_from_partial = ?, error_code = ?, error_detail = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        status,
                        stage,
                        message,
                        current_topic_title,
                        active_model,
                        1 if resumed_from_partial else 0,
                        error_code,
                        error_detail,
                        now,
                        job_id,
                    ),
                )

    def checkpoint_outline(
        self,
        *,
        job_id: str,
        context_strategy: str,
        pages_used: list[int],
        context_truncated: bool,
        outline_json: str,
        total_topics: int,
        active_model: str,
        input_tokens: int,
        output_tokens: int,
        latency_ms: int,
        fallback_used: bool,
    ) -> None:
        now = _utc_now()
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                UPDATE lesson_generation_jobs
                SET status = 'running',
                    stage = 'generating_topics',
                    message = ?,
                    context_strategy = ?,
                    pages_used_json = ?,
                    context_truncated = ?,
                    outline_json = ?,
                    total_topics = ?,
                    completed_topics = 0,
                    completed_topics_json = '[]',
                    active_model = ?,
                    total_input_tokens = ?,
                    total_output_tokens = ?,
                    total_latency_ms = ?,
                    fallback_used = ?,
                    error_code = '',
                    error_detail = '',
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    f"Outline ready ({total_topics} topics). Expanding topic 1 of {total_topics}…",
                    context_strategy,
                    json.dumps(pages_used),
                    1 if context_truncated else 0,
                    outline_json,
                    total_topics,
                    active_model,
                    input_tokens,
                    output_tokens,
                    latency_ms,
                    1 if fallback_used else 0,
                    now,
                    job_id,
                ),
            )

    def checkpoint_topic(
        self,
        *,
        job_id: str,
        completed_topics: list[LessonTopic],
        total_topics: int,
        active_model: str,
        add_input_tokens: int,
        add_output_tokens: int,
        add_latency_ms: int,
        fallback_used: bool,
    ) -> None:
        now = _utc_now()
        serialized_topics = json.dumps([topic.model_dump() for topic in completed_topics])
        done_count = len(completed_topics)
        msg = (
            f"Completed {done_count} of {total_topics} topics."
            if done_count >= total_topics
            else f"Saved topic {done_count} of {total_topics}. Preparing next topic…"
        )
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                UPDATE lesson_generation_jobs
                SET completed_topics_json = ?,
                    completed_topics = ?,
                    message = ?,
                    active_model = ?,
                    total_input_tokens = total_input_tokens + ?,
                    total_output_tokens = total_output_tokens + ?,
                    total_latency_ms = total_latency_ms + ?,
                    fallback_used = CASE WHEN ? = 1 THEN 1 ELSE fallback_used END,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    serialized_topics,
                    done_count,
                    msg,
                    active_model,
                    add_input_tokens,
                    add_output_tokens,
                    add_latency_ms,
                    1 if fallback_used else 0,
                    now,
                    job_id,
                ),
            )

    def mark_job_failed(
        self,
        *,
        job_id: str,
        has_partial_progress: bool,
        error_code: str,
        error_detail: str,
    ) -> None:
        now = _utc_now()
        status = "partial_failed" if has_partial_progress else "failed"
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                UPDATE lesson_generation_jobs
                SET status = ?,
                    stage = 'failed',
                    message = ?,
                    error_code = ?,
                    error_detail = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (status, error_detail, error_code, error_detail, now, job_id),
            )

    def mark_job_completed(
        self,
        *,
        job_id: str,
        lesson_id: str,
        active_model: str,
    ) -> None:
        now = _utc_now()
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                UPDATE lesson_generation_jobs
                SET status = 'completed',
                    stage = 'completed',
                    message = 'Learning path verified and saved to SQLite.',
                    current_topic_title = '',
                    active_model = ?,
                    lesson_id = ?,
                    error_code = '',
                    error_detail = '',
                    updated_at = ?
                WHERE id = ?
                """,
                (active_model, lesson_id, now, job_id),
            )

    @staticmethod
    def _row_to_job(row: sqlite3.Row) -> LessonJobRecord:
        raw_topics = json.loads(row["completed_topics_json"] or "[]")
        topics = [LessonTopic.model_validate(item) for item in raw_topics]
        return LessonJobRecord(
            id=row["id"],
            document_id=row["document_id"],
            request_signature=row["request_signature"],
            status=row["status"],
            stage=row["stage"],
            message=row["message"],
            context_strategy=row["context_strategy"],
            pages_used=list(json.loads(row["pages_used_json"] or "[]")),
            context_truncated=bool(row["context_truncated"]),
            selected_section_id=row["selected_section_id"],
            outline_json=row["outline_json"],
            completed_topics=topics,
            total_topics=int(row["total_topics"]),
            current_topic_title=row["current_topic_title"],
            active_model=row["active_model"],
            total_input_tokens=int(row["total_input_tokens"]),
            total_output_tokens=int(row["total_output_tokens"]),
            total_latency_ms=int(row["total_latency_ms"]),
            fallback_used=bool(row["fallback_used"]),
            resumed_from_partial=bool(row["resumed_from_partial"]),
            error_code=row["error_code"],
            error_detail=row["error_detail"],
            lesson_id=row["lesson_id"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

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
