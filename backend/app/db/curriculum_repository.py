"""SQLite repository for Day 7 curricula, normalized lesson assignments, checkpoints, and jobs."""

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3

from app.db.database import get_connection
from app.models.curriculum import (
    CURRENT_PLANNER_VERSION,
    Curriculum,
    CurriculumGenerationStatus,
    CurriculumLesson,
    CurriculumLessonDetailResponse,
    CurriculumPreferences,
    CurriculumTeachingStrategy,
    LessonCheckpoint,
)
from app.models.knowledge import PrerequisiteEdge


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class CurriculumJobCheckpoint:
    """Intermediate checkpoint for batched curriculum generation and resume."""

    id: str
    document_id: str
    request_signature: str
    status: str
    stage: str
    message: str
    planner_version: str
    preferences: CurriculumPreferences
    completed_steps: int
    total_steps: int
    sequence: dict | None
    completed_batches: list[dict]
    curriculum_id: str | None
    provider: str
    active_model: str
    fallback_used: bool
    resumed_from_partial: bool
    error_code: str
    error_detail: str
    created_at: str
    updated_at: str


class CurriculumRepository:
    """Normalized transactional storage for generated curricula and checkpoints."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    # ------------------------------------------------------------------
    # Job checkpointing queries & updates
    # ------------------------------------------------------------------

    def get_job(self, document_id: str) -> CurriculumJobCheckpoint | None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                "SELECT * FROM curriculum_jobs WHERE document_id = ?",
                (document_id,),
            ).fetchone()
        return self._row_to_job(row) if row is not None else None

    def get_job_status(self, document_id: str) -> CurriculumGenerationStatus:
        job = self.get_job(document_id)
        latest = self.get_latest_for_document(document_id)

        if job is None and latest is None:
            return CurriculumGenerationStatus(
                document_id=document_id,
                status="not_started",
                stage="not_started",
                message="Curriculum has not been generated for this document yet.",
                planner_version=CURRENT_PLANNER_VERSION,
            )

        if job is None and latest is not None:
            return CurriculumGenerationStatus(
                document_id=document_id,
                status="ready",
                stage="completed",
                message="Curriculum ready.",
                curriculum_id=latest.id,
                planner_version=latest.planner_version,
                provider=latest.provider,
                active_model=latest.model,
                updated_at=latest.updated_at,
            )

        assert job is not None
        return CurriculumGenerationStatus(
            job_id=job.id,
            document_id=job.document_id,
            status=job.status,  # type: ignore[arg-type]
            stage=job.stage,
            message=job.message,
            completed_steps=job.completed_steps,
            total_steps=job.total_steps,
            curriculum_id=job.curriculum_id or (latest.id if latest else None),
            planner_version=job.planner_version,
            provider=job.provider,
            active_model=job.active_model,
            fallback_used=job.fallback_used,
            resumed_from_partial=job.resumed_from_partial,
            error_code=job.error_code,
            error_detail=job.error_detail,
            updated_at=job.updated_at,
        )

    def init_or_reset_job(
        self,
        *,
        job_id: str,
        document_id: str,
        request_signature: str,
        preferences: CurriculumPreferences,
        total_steps: int,
        provider: str,
        active_model: str,
        resumed_from_partial: bool = False,
        sequence: dict | None = None,
        completed_batches: list[dict] | None = None,
    ) -> CurriculumJobCheckpoint:
        now = _utc_now()
        batches = list(completed_batches or [])
        completed_steps = (1 if sequence else 0) + len(batches)
        with get_connection(self.db_path) as conn:
            conn.execute("DELETE FROM curriculum_jobs WHERE document_id = ?", (document_id,))
            conn.execute(
                """
                INSERT INTO curriculum_jobs (
                    id, document_id, request_signature, status, stage, message,
                    planner_version, preferences_json, completed_steps, total_steps,
                    sequence_json, completed_batches_json, provider, active_model,
                    fallback_used, resumed_from_partial, error_code, error_detail,
                    created_at, updated_at
                ) VALUES (?, ?, ?, 'processing', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, '', '', ?, ?)
                """,
                (
                    job_id,
                    document_id,
                    request_signature,
                    "enriching_lessons" if resumed_from_partial and sequence else "planning_sequence",
                    (
                        f"Resuming curriculum build ({completed_steps}/{total_steps} step(s) cached)…"
                        if resumed_from_partial
                        else "Planning dependency-aware teaching sequence from knowledge graph…"
                    ),
                    CURRENT_PLANNER_VERSION,
                    preferences.model_dump_json(),
                    completed_steps,
                    total_steps,
                    json.dumps(sequence) if sequence is not None else None,
                    json.dumps(batches),
                    provider,
                    active_model,
                    1 if resumed_from_partial else 0,
                    now,
                    now,
                ),
            )
        job = self.get_job(document_id)
        assert job is not None
        return job

    def save_sequence_checkpoint(
        self,
        *,
        document_id: str,
        sequence: dict,
        total_steps: int,
        active_model: str,
        fallback_used: bool,
    ) -> None:
        now = _utc_now()
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                UPDATE curriculum_jobs
                SET
                    status = 'processing',
                    stage = 'enriching_lessons',
                    message = ?,
                    completed_steps = 1,
                    total_steps = ?,
                    sequence_json = ?,
                    active_model = CASE WHEN ? != '' THEN ? ELSE active_model END,
                    fallback_used = MAX(fallback_used, ?),
                    updated_at = ?
                WHERE document_id = ?
                """,
                (
                    f"Sequence validated; building lesson modules (1/{total_steps})…",
                    total_steps,
                    json.dumps(sequence),
                    active_model,
                    active_model,
                    1 if fallback_used else 0,
                    now,
                    document_id,
                ),
            )

    def save_batch_checkpoint(
        self,
        *,
        document_id: str,
        completed_batches: list[dict],
        completed_steps: int,
        total_steps: int,
        message: str,
        active_model: str = "",
        fallback_used: bool = False,
    ) -> None:
        now = _utc_now()
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                UPDATE curriculum_jobs
                SET
                    status = 'processing',
                    stage = 'enriching_lessons',
                    message = ?,
                    completed_steps = ?,
                    total_steps = ?,
                    completed_batches_json = ?,
                    active_model = CASE WHEN ? != '' THEN ? ELSE active_model END,
                    fallback_used = MAX(fallback_used, ?),
                    updated_at = ?
                WHERE document_id = ?
                """,
                (
                    message,
                    completed_steps,
                    total_steps,
                    json.dumps(completed_batches),
                    active_model,
                    active_model,
                    1 if fallback_used else 0,
                    now,
                    document_id,
                ),
            )

    def mark_job_failed(
        self,
        *,
        document_id: str,
        completed_steps: int,
        error_code: str,
        error_detail: str,
    ) -> None:
        now = _utc_now()
        status = "partially_completed" if completed_steps > 0 else "failed"
        message = (
            f"Curriculum paused after {completed_steps} completed step(s); retry to resume."
            if completed_steps > 0
            else f"Curriculum generation failed: {error_detail}"
        )
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                UPDATE curriculum_jobs
                SET
                    status = ?,
                    stage = ?,
                    message = ?,
                    completed_steps = ?,
                    error_code = ?,
                    error_detail = ?,
                    updated_at = ?
                WHERE document_id = ?
                """,
                (status, status, message, completed_steps, error_code, error_detail, now, document_id),
            )

    def mark_job_completed(
        self,
        *,
        document_id: str,
        curriculum_id: str,
        total_steps: int,
        active_model: str,
        fallback_used: bool,
    ) -> None:
        now = _utc_now()
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                UPDATE curriculum_jobs
                SET
                    status = 'ready',
                    stage = 'completed',
                    message = 'Curriculum validated and persisted.',
                    completed_steps = ?,
                    total_steps = ?,
                    curriculum_id = ?,
                    active_model = CASE WHEN ? != '' THEN ? ELSE active_model END,
                    fallback_used = MAX(fallback_used, ?),
                    error_code = '',
                    error_detail = '',
                    updated_at = ?
                WHERE document_id = ?
                """,
                (
                    total_steps,
                    total_steps,
                    curriculum_id,
                    active_model,
                    active_model,
                    1 if fallback_used else 0,
                    now,
                    document_id,
                ),
            )

    # ------------------------------------------------------------------
    # Transactional normalized curriculum writes & reads
    # ------------------------------------------------------------------

    def save_curriculum(
        self,
        *,
        curriculum: Curriculum,
        request_signature: str,
    ) -> Curriculum:
        """Atomically persist curriculum and normalized lesson/topic/concept/equation/checkpoint links."""
        now = _utc_now()
        with get_connection(self.db_path) as conn:
            # Remove prior curriculum matching (document_id, request_signature) cleanly; FK cascade cleans children.
            conn.execute(
                "DELETE FROM curricula WHERE document_id = ? AND request_signature = ?",
                (curriculum.document_id, request_signature),
            )
            conn.execute(
                "DELETE FROM curricula WHERE id = ?",
                (curriculum.id,),
            )

            conn.execute(
                """
                INSERT INTO curricula (
                    id, document_id, request_signature, title, description, subject,
                    learning_level, total_lessons, estimated_total_minutes,
                    learning_objectives_json, sequence_rationale, preferences_json,
                    status, planner_version, knowledge_version, provider, model,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    curriculum.id,
                    curriculum.document_id,
                    request_signature,
                    curriculum.title,
                    curriculum.description,
                    curriculum.subject,
                    curriculum.learning_level,
                    curriculum.total_lessons,
                    curriculum.estimated_total_minutes,
                    json.dumps(curriculum.learning_objectives),
                    curriculum.sequence_rationale,
                    curriculum.preferences.model_dump_json(),
                    curriculum.status,
                    curriculum.planner_version,
                    curriculum.knowledge_version,
                    curriculum.provider,
                    curriculum.model,
                    curriculum.created_at or now,
                    now,
                ),
            )

            conn.executemany(
                """
                INSERT INTO curriculum_lessons (
                    id, curriculum_id, order_index, title, short_description,
                    detailed_description, difficulty, estimated_minutes,
                    chapter_ids_json, learning_objectives_json, prerequisites_json,
                    source_pages_json, teaching_strategy_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        lesson.id,
                        curriculum.id,
                        lesson.order_index,
                        lesson.title,
                        lesson.short_description,
                        lesson.detailed_description,
                        lesson.difficulty,
                        lesson.estimated_minutes,
                        json.dumps(lesson.chapter_ids),
                        json.dumps(lesson.learning_objectives),
                        json.dumps([p.model_dump() for p in lesson.prerequisites]),
                        json.dumps(lesson.source_pages),
                        lesson.teaching_strategy.model_dump_json(),
                    )
                    for lesson in curriculum.lessons
                ],
            )

            topic_links = []
            concept_links = []
            eq_links = []
            checkpoint_rows = []
            for lesson in curriculum.lessons:
                for t_idx, tid in enumerate(lesson.topic_ids):
                    topic_links.append((curriculum.id, lesson.id, tid, t_idx))
                for c_idx, cid in enumerate(lesson.concept_ids):
                    concept_links.append((lesson.id, cid, c_idx))
                for e_idx, eid in enumerate(lesson.equation_ids):
                    eq_links.append((lesson.id, eid, e_idx))
                for cp_idx, cp in enumerate(lesson.checkpoints):
                    checkpoint_rows.append(
                        (
                            cp.id,
                            lesson.id,
                            cp_idx,
                            cp.question,
                            cp.expected_learning_outcome,
                            json.dumps(cp.topic_ids),
                            cp.difficulty,
                        )
                    )

            conn.executemany(
                """
                INSERT INTO curriculum_lesson_topics (curriculum_id, lesson_id, topic_id, order_index)
                VALUES (?, ?, ?, ?)
                """,
                topic_links,
            )
            if concept_links:
                conn.executemany(
                    """
                    INSERT INTO curriculum_lesson_concepts (lesson_id, concept_id, order_index)
                    VALUES (?, ?, ?)
                    """,
                    concept_links,
                )
            if eq_links:
                conn.executemany(
                    """
                    INSERT INTO curriculum_lesson_equations (lesson_id, equation_id, order_index)
                    VALUES (?, ?, ?)
                    """,
                    eq_links,
                )
            if checkpoint_rows:
                conn.executemany(
                    """
                    INSERT INTO lesson_checkpoints (
                        id, lesson_id, order_index, question, expected_learning_outcome,
                        topic_ids_json, difficulty
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    checkpoint_rows,
                )

        saved = self.get_curriculum(curriculum.id, reused_cached=False)
        assert saved is not None
        return saved

    def get_by_signature(
        self,
        *,
        document_id: str,
        request_signature: str,
    ) -> Curriculum | None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT id FROM curricula
                WHERE document_id = ? AND request_signature = ? AND status = 'ready'
                """,
                (document_id, request_signature),
            ).fetchone()
        if row is None:
            return None
        return self.get_curriculum(str(row["id"]), reused_cached=True)

    def get_latest_for_document(self, document_id: str) -> Curriculum | None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT id FROM curricula
                WHERE document_id = ? AND status = 'ready'
                ORDER BY updated_at DESC
                LIMIT 1
                """,
                (document_id,),
            ).fetchone()
        if row is None:
            return None
        return self.get_curriculum(str(row["id"]), reused_cached=True)

    def get_curriculum(self, curriculum_id: str, *, reused_cached: bool = True) -> Curriculum | None:
        with get_connection(self.db_path) as conn:
            c_row = conn.execute(
                "SELECT * FROM curricula WHERE id = ?",
                (curriculum_id,),
            ).fetchone()
            if c_row is None:
                return None

            lesson_rows = conn.execute(
                "SELECT * FROM curriculum_lessons WHERE curriculum_id = ? ORDER BY order_index ASC",
                (curriculum_id,),
            ).fetchall()
            topic_rows = conn.execute(
                """
                SELECT lesson_id, topic_id FROM curriculum_lesson_topics
                WHERE curriculum_id = ? ORDER BY order_index ASC
                """,
                (curriculum_id,),
            ).fetchall()
            concept_rows = conn.execute(
                """
                SELECT clc.lesson_id, clc.concept_id
                FROM curriculum_lesson_concepts clc
                INNER JOIN curriculum_lessons cl ON cl.id = clc.lesson_id
                WHERE cl.curriculum_id = ?
                ORDER BY clc.order_index ASC
                """,
                (curriculum_id,),
            ).fetchall()
            eq_rows = conn.execute(
                """
                SELECT cle.lesson_id, cle.equation_id
                FROM curriculum_lesson_equations cle
                INNER JOIN curriculum_lessons cl ON cl.id = cle.lesson_id
                WHERE cl.curriculum_id = ?
                ORDER BY cle.order_index ASC
                """,
                (curriculum_id,),
            ).fetchall()
            cp_rows = conn.execute(
                """
                SELECT lc.*
                FROM lesson_checkpoints lc
                INNER JOIN curriculum_lessons cl ON cl.id = lc.lesson_id
                WHERE cl.curriculum_id = ?
                ORDER BY lc.order_index ASC
                """,
                (curriculum_id,),
            ).fetchall()

        return self._assemble_curriculum(
            c_row=c_row,
            lesson_rows=lesson_rows,
            topic_rows=topic_rows,
            concept_rows=concept_rows,
            eq_rows=eq_rows,
            cp_rows=cp_rows,
            reused_cached=reused_cached,
        )

    def get_lesson_detail(
        self, *, curriculum_id: str, lesson_id: str
    ) -> CurriculumLessonDetailResponse | None:
        curriculum = self.get_curriculum(curriculum_id, reused_cached=True)
        if curriculum is None:
            return None
        target = next((l for l in curriculum.lessons if l.id == lesson_id), None)
        if target is None:
            return None
        return CurriculumLessonDetailResponse(
            curriculum_id=curriculum.id,
            document_id=curriculum.document_id,
            curriculum_title=curriculum.title,
            subject=curriculum.subject,
            lesson=target,
        )

    # ------------------------------------------------------------------
    # Hydration helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _row_to_job(row: sqlite3.Row) -> CurriculumJobCheckpoint:
        seq_raw = row["sequence_json"]
        return CurriculumJobCheckpoint(
            id=str(row["id"]),
            document_id=str(row["document_id"]),
            request_signature=str(row["request_signature"]),
            status=str(row["status"]),
            stage=str(row["stage"]),
            message=str(row["message"]),
            planner_version=str(row["planner_version"]),
            preferences=CurriculumPreferences.model_validate_json(row["preferences_json"]),
            completed_steps=int(row["completed_steps"]),
            total_steps=int(row["total_steps"]),
            sequence=json.loads(seq_raw) if seq_raw else None,
            completed_batches=json.loads(row["completed_batches_json"]),
            curriculum_id=row["curriculum_id"],
            provider=str(row["provider"]),
            active_model=str(row["active_model"]),
            fallback_used=bool(row["fallback_used"]),
            resumed_from_partial=bool(row["resumed_from_partial"]),
            error_code=str(row["error_code"]),
            error_detail=str(row["error_detail"]),
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )

    @staticmethod
    def _assemble_curriculum(
        *,
        c_row: sqlite3.Row,
        lesson_rows: list[sqlite3.Row],
        topic_rows: list[sqlite3.Row],
        concept_rows: list[sqlite3.Row],
        eq_rows: list[sqlite3.Row],
        cp_rows: list[sqlite3.Row],
        reused_cached: bool,
    ) -> Curriculum:
        topics_by_lesson: dict[str, list[str]] = {}
        for r in topic_rows:
            topics_by_lesson.setdefault(str(r["lesson_id"]), []).append(str(r["topic_id"]))

        concepts_by_lesson: dict[str, list[str]] = {}
        for r in concept_rows:
            concepts_by_lesson.setdefault(str(r["lesson_id"]), []).append(str(r["concept_id"]))

        eqs_by_lesson: dict[str, list[str]] = {}
        for r in eq_rows:
            eqs_by_lesson.setdefault(str(r["lesson_id"]), []).append(str(r["equation_id"]))

        cps_by_lesson: dict[str, list[LessonCheckpoint]] = {}
        for r in cp_rows:
            cps_by_lesson.setdefault(str(r["lesson_id"]), []).append(
                LessonCheckpoint(
                    id=str(r["id"]),
                    question=str(r["question"]),
                    expected_learning_outcome=str(r["expected_learning_outcome"]),
                    topic_ids=json.loads(r["topic_ids_json"]),
                    difficulty=r["difficulty"],
                )
            )

        lessons: list[CurriculumLesson] = []
        for l_row in lesson_rows:
            lid = str(l_row["id"])
            raw_prereqs = json.loads(l_row["prerequisites_json"])
            lessons.append(
                CurriculumLesson(
                    id=lid,
                    curriculum_id=str(l_row["curriculum_id"]),
                    title=str(l_row["title"]),
                    short_description=str(l_row["short_description"]),
                    detailed_description=str(l_row["detailed_description"]),
                    order_index=int(l_row["order_index"]),
                    difficulty=l_row["difficulty"],
                    estimated_minutes=int(l_row["estimated_minutes"]),
                    chapter_ids=json.loads(l_row["chapter_ids_json"]),
                    topic_ids=topics_by_lesson.get(lid, []),
                    concept_ids=concepts_by_lesson.get(lid, []),
                    equation_ids=eqs_by_lesson.get(lid, []),
                    learning_objectives=json.loads(l_row["learning_objectives_json"]),
                    prerequisites=[PrerequisiteEdge.model_validate(p) for p in raw_prereqs],
                    source_pages=json.loads(l_row["source_pages_json"]),
                    checkpoints=cps_by_lesson.get(lid, []),
                    teaching_strategy=CurriculumTeachingStrategy.model_validate_json(
                        l_row["teaching_strategy_json"]
                    ),
                )
            )

        return Curriculum(
            id=str(c_row["id"]),
            document_id=str(c_row["document_id"]),
            title=str(c_row["title"]),
            description=str(c_row["description"]),
            subject=str(c_row["subject"]),
            learning_level=c_row["learning_level"],
            total_lessons=int(c_row["total_lessons"]),
            estimated_total_minutes=int(c_row["estimated_total_minutes"]),
            learning_objectives=json.loads(c_row["learning_objectives_json"]),
            sequence_rationale=str(c_row["sequence_rationale"]),
            status=c_row["status"],
            preferences=CurriculumPreferences.model_validate_json(c_row["preferences_json"]),
            lessons=lessons,
            planner_version=str(c_row["planner_version"]),
            knowledge_version=str(c_row["knowledge_version"]),
            provider=str(c_row["provider"]),
            model=str(c_row["model"]),
            created_at=str(c_row["created_at"]),
            updated_at=str(c_row["updated_at"]),
            reused_cached=reused_cached,
        )
