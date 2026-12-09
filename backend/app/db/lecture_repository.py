"""Normalized SQLite repository for Day 13 AI Lectures, sections, segments, and playback progress."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3

from app.core.exceptions import InvalidLectureProgressError
from app.db.database import get_connection
from app.models.knowledge import KnowledgeVariable
from app.models.lecture import (
    CURRENT_LECTURE_VERSION,
    Lecture,
    LectureCheckpointData,
    LectureDerivationStep,
    LectureEquationBlock,
    LectureGenerationMetadata,
    LectureGenerationStatusResponse,
    LectureProgress,
    LectureProgressUpdateRequest,
    LectureSection,
    LectureSegment,
    LectureStatus,
    LectureSummary,
    LectureVisualDemonstration,
    LectureWorkedExample,
    stable_lecture_id,
)
from app.models.lesson import SourceReference


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class LectureRepository:
    """Transactional normalized SQLite persistence for structured lectures & checkpoints."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    # ------------------------------------------------------------------
    # Lecture creation, checkpointing, and version retention
    # ------------------------------------------------------------------

    def find_latest_by_signature(
        self,
        *,
        document_id: str,
        request_signature: str,
    ) -> sqlite3.Row | None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT * FROM lectures
                WHERE document_id = ? AND request_signature = ?
                ORDER BY version_number DESC, updated_at DESC
                LIMIT 1
                """,
                (document_id, request_signature),
            ).fetchone()
        return row

    def get_max_version(self, *, document_id: str, request_signature: str) -> int:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT COALESCE(MAX(version_number), 0) AS max_ver
                FROM lectures
                WHERE document_id = ? AND request_signature = ?
                """,
                (document_id, request_signature),
            ).fetchone()
        return int(row["max_ver"]) if row is not None else 0

    def init_lecture_job(
        self,
        *,
        lecture_id: str,
        document_id: str,
        curriculum_id: str | None,
        lesson_id: str | None,
        topic_id: str | None,
        request_signature: str,
        version_number: int,
        topic_title: str,
        title: str,
        description: str,
        subject: str,
        provider: str,
        model: str,
        resumed_from_partial: bool = False,
        deactivate_prior: bool = True,
    ) -> None:
        now = _utc_now()
        with get_connection(self.db_path) as conn:
            if deactivate_prior:
                conn.execute(
                    """
                    UPDATE lectures SET is_active = 0
                    WHERE document_id = ? AND request_signature = ? AND id != ?
                    """,
                    (document_id, request_signature, lecture_id),
                )
            existing = conn.execute(
                "SELECT id FROM lectures WHERE id = ?",
                (lecture_id,),
            ).fetchone()
            if existing is None:
                conn.execute(
                    """
                    INSERT INTO lectures (
                        id, document_id, curriculum_id, lesson_id, topic_id,
                        request_signature, version_number, is_active,
                        topic_title, title, description, subject,
                        learning_objectives_json, prerequisites_json,
                        key_takeaways_json, suggested_follow_ups_json,
                        estimated_duration_seconds, status, planner_version,
                        outline_json, completed_sections, total_sections,
                        provider, model, fallback_used, resumed_from_partial,
                        error_code, error_detail, latency_ms, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, '[]', '[]', '[]', '[]', 600, 'generating', ?, NULL, 0, 0, ?, ?, 0, ?, '', '', 0, ?, ?)
                    """,
                    (
                        lecture_id,
                        document_id,
                        curriculum_id,
                        lesson_id,
                        topic_id,
                        request_signature,
                        version_number,
                        topic_title,
                        title,
                        description,
                        subject,
                        CURRENT_LECTURE_VERSION,
                        provider,
                        model,
                        1 if resumed_from_partial else 0,
                        now,
                        now,
                    ),
                )
            else:
                conn.execute(
                    """
                    UPDATE lectures
                    SET is_active = 1,
                        status = 'generating',
                        provider = ?,
                        model = ?,
                        resumed_from_partial = ?,
                        error_code = '',
                        error_detail = '',
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        provider,
                        model,
                        1 if resumed_from_partial else 0,
                        now,
                        lecture_id,
                    ),
                )

    def reset_for_replace(self, lecture_id: str) -> None:
        """Delete existing child sections/segments only when explicitly replacing a specific version."""
        with get_connection(self.db_path) as conn:
            conn.execute("DELETE FROM lecture_segments WHERE lecture_id = ?", (lecture_id,))
            conn.execute("DELETE FROM lecture_sections WHERE lecture_id = ?", (lecture_id,))
            conn.execute("DELETE FROM lecture_progress WHERE lecture_id = ?", (lecture_id,))
            conn.execute(
                """
                UPDATE lectures
                SET outline_json = NULL,
                    completed_sections = 0,
                    total_sections = 0,
                    status = 'generating',
                    error_code = '',
                    error_detail = '',
                    updated_at = ?
                WHERE id = ?
                """,
                (_utc_now(), lecture_id),
            )

    def get_outline_checkpoint(self, lecture_id: str) -> dict | None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                "SELECT outline_json FROM lectures WHERE id = ?",
                (lecture_id,),
            ).fetchone()
        if row is None or not row["outline_json"]:
            return None
        return json.loads(row["outline_json"])

    def save_outline_checkpoint(
        self,
        *,
        lecture_id: str,
        title: str,
        description: str,
        subject: str,
        learning_objectives: list[str],
        prerequisites: list[str],
        outline: dict,
        total_sections: int,
        model: str,
        fallback_used: bool,
    ) -> None:
        now = _utc_now()
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                UPDATE lectures
                SET title = ?,
                    description = ?,
                    subject = ?,
                    learning_objectives_json = ?,
                    prerequisites_json = ?,
                    outline_json = ?,
                    total_sections = ?,
                    model = ?,
                    fallback_used = CASE WHEN ? = 1 THEN 1 ELSE fallback_used END,
                    status = 'generating',
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    title,
                    description,
                    subject,
                    json.dumps(learning_objectives),
                    json.dumps(prerequisites),
                    json.dumps(outline),
                    total_sections,
                    model,
                    1 if fallback_used else 0,
                    now,
                    lecture_id,
                ),
            )

    def save_section_with_segments(
        self,
        *,
        section: LectureSection,
        completed_sections: int,
        model: str,
        fallback_used: bool,
    ) -> None:
        """Persist one completed section and its segments transactionally without duplicates."""
        now = _utc_now()
        with get_connection(self.db_path) as conn:
            conn.execute(
                "DELETE FROM lecture_segments WHERE section_id = ?",
                (section.id,),
            )
            conn.execute(
                "DELETE FROM lecture_sections WHERE id = ?",
                (section.id,),
            )
            conn.execute(
                """
                INSERT INTO lecture_sections (
                    id, lecture_id, order_index, title, description,
                    learning_objective_refs_json, estimated_duration_seconds, source_refs_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    section.id,
                    section.lecture_id,
                    section.order_index,
                    section.title,
                    section.description,
                    json.dumps(section.learning_objective_refs),
                    section.estimated_duration_seconds,
                    json.dumps([r.model_dump() for r in section.source_refs]),
                ),
            )

            for seg in section.segments:
                conn.execute(
                    """
                    INSERT INTO lecture_segments (
                        id, lecture_id, section_id, order_index, segment_type,
                        heading, body, grounding_status, grounding_note,
                        estimated_duration_seconds, key_points_json,
                        common_misunderstandings_json, derivation_steps_json,
                        equations_json, worked_example_json, visual_demo_json,
                        checkpoint_json, source_refs_json,
                        related_concept_ids_json, related_equation_ids_json, visual_id
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        seg.id,
                        seg.lecture_id,
                        seg.section_id,
                        seg.order_index,
                        seg.segment_type,
                        seg.heading,
                        seg.body,
                        seg.grounding_status,
                        seg.grounding_note,
                        seg.estimated_duration_seconds,
                        json.dumps(seg.key_points),
                        json.dumps(seg.common_misunderstandings),
                        json.dumps([d.model_dump() for d in seg.derivation_steps]),
                        json.dumps([e.model_dump() for e in seg.equations]),
                        seg.worked_example.model_dump_json() if seg.worked_example else None,
                        seg.visual_demonstration.model_dump_json() if seg.visual_demonstration else None,
                        seg.checkpoint.model_dump_json() if seg.checkpoint else None,
                        json.dumps([r.model_dump() for r in seg.source_refs]),
                        json.dumps(seg.related_concept_ids),
                        json.dumps(seg.related_equation_ids),
                        seg.visual_id,
                    ),
                )

            conn.execute(
                """
                UPDATE lectures
                SET completed_sections = ?,
                    model = ?,
                    fallback_used = CASE WHEN ? = 1 THEN 1 ELSE fallback_used END,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    completed_sections,
                    model,
                    1 if fallback_used else 0,
                    now,
                    section.lecture_id,
                ),
            )

    def mark_lecture_completed(
        self,
        *,
        lecture_id: str,
        key_takeaways: list[str],
        suggested_follow_ups: list[str],
        estimated_duration_seconds: int,
        completed_sections: int,
        total_sections: int,
        model: str,
        fallback_used: bool,
        latency_ms: int,
    ) -> None:
        now = _utc_now()
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                UPDATE lectures
                SET status = 'completed',
                    key_takeaways_json = ?,
                    suggested_follow_ups_json = ?,
                    estimated_duration_seconds = ?,
                    completed_sections = ?,
                    total_sections = ?,
                    model = ?,
                    fallback_used = CASE WHEN ? = 1 THEN 1 ELSE fallback_used END,
                    error_code = '',
                    error_detail = '',
                    latency_ms = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    json.dumps(key_takeaways),
                    json.dumps(suggested_follow_ups),
                    estimated_duration_seconds,
                    completed_sections,
                    total_sections,
                    model,
                    1 if fallback_used else 0,
                    latency_ms,
                    now,
                    lecture_id,
                ),
            )

    def mark_lecture_failed(
        self,
        *,
        lecture_id: str,
        error_code: str,
        error_detail: str,
    ) -> None:
        """Mark failed or partially_completed; never mark incomplete builds as completed."""
        now = _utc_now()
        with get_connection(self.db_path) as conn:
            sec_row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM lecture_sections WHERE lecture_id = ?",
                (lecture_id,),
            ).fetchone()
            saved_cnt = int(sec_row["cnt"]) if sec_row is not None else 0
            new_status: LectureStatus = "partially_completed" if saved_cnt > 0 else "failed"
            conn.execute(
                """
                UPDATE lectures
                SET status = ?,
                    completed_sections = ?,
                    error_code = ?,
                    error_detail = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (new_status, saved_cnt, error_code, error_detail, now, lecture_id),
            )

    # ------------------------------------------------------------------
    # Retrieval & hydration
    # ------------------------------------------------------------------

    def list_for_document(self, document_id: str) -> list[LectureSummary]:
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT l.*,
                       (SELECT COUNT(*) FROM lecture_sections s WHERE s.lecture_id = l.id) AS sec_count,
                       (SELECT COUNT(*) FROM lecture_segments g WHERE g.lecture_id = l.id) AS seg_count,
                       p.current_segment_id,
                       p.completed_segment_ids_json,
                       p.is_completed AS progress_completed
                FROM lectures l
                LEFT JOIN lecture_progress p ON p.lecture_id = l.id
                WHERE l.document_id = ?
                ORDER BY l.is_active DESC, l.updated_at DESC, l.version_number DESC
                """,
                (document_id,),
            ).fetchall()

        summaries: list[LectureSummary] = []
        for row in rows:
            completed_segs = json.loads(row["completed_segment_ids_json"] or "[]")
            dur_s = int(row["estimated_duration_seconds"] or 600)
            summaries.append(
                LectureSummary(
                    id=str(row["id"]),
                    document_id=str(row["document_id"]),
                    curriculum_id=row["curriculum_id"],
                    lesson_id=row["lesson_id"],
                    topic_id=row["topic_id"],
                    topic_title=str(row["topic_title"]),
                    title=str(row["title"]),
                    description=str(row["description"]),
                    subject=str(row["subject"]),
                    version_number=int(row["version_number"]),
                    is_active=bool(row["is_active"]),
                    estimated_duration_minutes=max(1, round(dur_s / 60)),
                    estimated_duration_seconds=dur_s,
                    status=str(row["status"]),  # type: ignore[arg-type]
                    section_count=int(row["sec_count"] or 0),
                    segment_count=int(row["seg_count"] or 0),
                    completed_sections=int(row["completed_sections"] or 0),
                    total_sections=int(row["total_sections"] or 0),
                    completed_segment_count=len(completed_segs),
                    is_progress_completed=bool(row["progress_completed"]),
                    current_segment_id=row["current_segment_id"],
                    error_code=str(row["error_code"] or ""),
                    error_detail=str(row["error_detail"] or ""),
                    created_at=str(row["created_at"]),
                    updated_at=str(row["updated_at"]),
                )
            )
        return summaries

    def get_status(self, lecture_id: str) -> LectureGenerationStatusResponse | None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT id, document_id, status, completed_sections, total_sections,
                       error_code, error_detail, provider, model, updated_at
                FROM lectures WHERE id = ?
                """,
                (lecture_id,),
            ).fetchone()
        if row is None:
            return None
        return LectureGenerationStatusResponse(
            lecture_id=str(row["id"]),
            document_id=str(row["document_id"]),
            status=str(row["status"]),  # type: ignore[arg-type]
            completed_sections=int(row["completed_sections"] or 0),
            total_sections=int(row["total_sections"] or 0),
            error_code=str(row["error_code"] or ""),
            error_detail=str(row["error_detail"] or ""),
            provider=str(row["provider"] or ""),
            model=str(row["model"] or ""),
            updated_at=str(row["updated_at"]),
        )

    def get_lecture(
        self,
        lecture_id: str,
        *,
        reused_cached: bool = False,
        document_title: str = "",
    ) -> Lecture | None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT l.*, d.title AS doc_title, d.filename AS doc_filename
                FROM lectures l
                JOIN documents d ON d.id = l.document_id
                WHERE l.id = ?
                """,
                (lecture_id,),
            ).fetchone()
            if row is None:
                return None

            sec_rows = conn.execute(
                "SELECT * FROM lecture_sections WHERE lecture_id = ? ORDER BY order_index ASC",
                (lecture_id,),
            ).fetchall()
            seg_rows = conn.execute(
                "SELECT * FROM lecture_segments WHERE lecture_id = ? ORDER BY section_id, order_index ASC",
                (lecture_id,),
            ).fetchall()
            prog_row = conn.execute(
                "SELECT * FROM lecture_progress WHERE lecture_id = ?",
                (lecture_id,),
            ).fetchone()

        segments_by_section: dict[str, list[LectureSegment]] = {}
        for sr in seg_rows:
            seg = self._row_to_segment(sr)
            segments_by_section.setdefault(seg.section_id, []).append(seg)

        sections: list[LectureSection] = []
        for srow in sec_rows:
            sec_id = str(srow["id"])
            segs = sorted(segments_by_section.get(sec_id, []), key=lambda s: s.order_index)
            sections.append(
                LectureSection(
                    id=sec_id,
                    lecture_id=str(srow["lecture_id"]),
                    order_index=int(srow["order_index"]),
                    title=str(srow["title"]),
                    description=str(srow["description"] or ""),
                    learning_objective_refs=json.loads(srow["learning_objective_refs_json"] or "[]"),
                    estimated_duration_seconds=int(srow["estimated_duration_seconds"] or 180),
                    source_refs=[
                        SourceReference.model_validate(item)
                        for item in json.loads(srow["source_refs_json"] or "[]")
                    ],
                    segments=segs,
                )
            )

        progress = self._row_to_progress(prog_row) if prog_row is not None else None
        dur_s = int(row["estimated_duration_seconds"] or 600)
        resolved_doc_title = (
            document_title
            or str(row["doc_title"] or "").strip()
            or str(row["doc_filename"] or "").strip()
        )
        return Lecture(
            id=str(row["id"]),
            document_id=str(row["document_id"]),
            document_title=resolved_doc_title,
            curriculum_id=row["curriculum_id"],
            lesson_id=row["lesson_id"],
            topic_id=row["topic_id"],
            topic_title=str(row["topic_title"]),
            title=str(row["title"]),
            description=str(row["description"]),
            subject=str(row["subject"]),
            version_number=int(row["version_number"] or 1),
            is_active=bool(row["is_active"]),
            learning_objectives=json.loads(row["learning_objectives_json"] or "[]"),
            prerequisites=json.loads(row["prerequisites_json"] or "[]"),
            estimated_duration_minutes=max(1, round(dur_s / 60)),
            estimated_duration_seconds=dur_s,
            status=str(row["status"]),  # type: ignore[arg-type]
            generation_metadata=LectureGenerationMetadata(
                provider=str(row["provider"] or ""),
                model=str(row["model"] or ""),
                planner_version=str(row["planner_version"] or CURRENT_LECTURE_VERSION),
                completed_sections=int(row["completed_sections"] or 0),
                total_sections=int(row["total_sections"] or 0),
                fallback_used=bool(row["fallback_used"]),
                resumed_from_partial=bool(row["resumed_from_partial"]),
                reused_cached=reused_cached,
                error_code=str(row["error_code"] or ""),
                error_detail=str(row["error_detail"] or ""),
                latency_ms=int(row["latency_ms"] or 0),
            ),
            key_takeaways=json.loads(row["key_takeaways_json"] or "[]"),
            suggested_follow_ups=json.loads(row["suggested_follow_ups_json"] or "[]"),
            sections=sections,
            progress=progress,
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )

    def get_lecture_request_context(self, lecture_id: str) -> dict | None:
        """Return scope metadata for regenerating an existing lecture."""
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT id, document_id, curriculum_id, lesson_id, topic_id,
                       request_signature, version_number, topic_title, outline_json
                FROM lectures WHERE id = ?
                """,
                (lecture_id,),
            ).fetchone()
        if row is None:
            return None
        return dict(row)

    def list_sections(self, lecture_id: str) -> list[LectureSection]:
        lecture = self.get_lecture(lecture_id)
        if lecture is None:
            return []
        return lecture.sections

    def list_segments(self, lecture_id: str) -> list[LectureSegment]:
        sections = self.list_sections(lecture_id)
        out: list[LectureSegment] = []
        for sec in sections:
            out.extend(sec.segments)
        return out

    # ------------------------------------------------------------------
    # Idempotent playback progress persistence
    # ------------------------------------------------------------------

    def update_progress(
        self,
        lecture_id: str,
        payload: LectureProgressUpdateRequest,
    ) -> LectureProgress | None:
        now = _utc_now()
        with get_connection(self.db_path) as conn:
            lec_row = conn.execute(
                "SELECT id FROM lectures WHERE id = ?",
                (lecture_id,),
            ).fetchone()
            if lec_row is None:
                return None

            sec_rows = conn.execute(
                "SELECT id FROM lecture_sections WHERE lecture_id = ?",
                (lecture_id,),
            ).fetchall()
            valid_sections = {str(r["id"]) for r in sec_rows}

            seg_rows = conn.execute(
                "SELECT id, section_id FROM lecture_segments WHERE lecture_id = ?",
                (lecture_id,),
            ).fetchall()
            seg_to_sec = {str(r["id"]): str(r["section_id"]) for r in seg_rows}

            if payload.current_section_id is not None and payload.current_section_id not in valid_sections:
                raise InvalidLectureProgressError(
                    f"Section '{payload.current_section_id}' does not belong to lecture '{lecture_id}'."
                )
            if payload.current_segment_id is not None and payload.current_segment_id not in seg_to_sec:
                raise InvalidLectureProgressError(
                    f"Segment '{payload.current_segment_id}' does not belong to lecture '{lecture_id}'."
                )
            if payload.completed_segment_id is not None and payload.completed_segment_id not in seg_to_sec:
                raise InvalidLectureProgressError(
                    f"Completed segment '{payload.completed_segment_id}' does not belong to lecture '{lecture_id}'."
                )
            if payload.completed_segment_ids is not None:
                for sid in payload.completed_segment_ids:
                    if sid not in seg_to_sec:
                        raise InvalidLectureProgressError(
                            f"Completed segment '{sid}' does not belong to lecture '{lecture_id}'."
                        )

            existing = conn.execute(
                "SELECT * FROM lecture_progress WHERE lecture_id = ?",
                (lecture_id,),
            ).fetchone()

            if existing is not None:
                cur_sec = existing["current_section_id"]
                cur_seg = existing["current_segment_id"]
                completed_list: list[str] = json.loads(existing["completed_segment_ids_json"] or "[]")
                completed_set = set(completed_list)
                started_at = str(existing["started_at"] or now)
                is_completed = bool(existing["is_completed"])
            else:
                cur_sec = None
                cur_seg = None
                completed_list = []
                completed_set = set()
                started_at = now
                is_completed = False

            if payload.current_segment_id is not None:
                cur_seg = payload.current_segment_id
                cur_sec = payload.current_section_id or seg_to_sec[cur_seg]
            elif payload.current_section_id is not None:
                cur_sec = payload.current_section_id

            if payload.completed_segment_ids is not None:
                completed_list = []
                completed_set = set()
                for sid in payload.completed_segment_ids:
                    if sid not in completed_set:
                        completed_set.add(sid)
                        completed_list.append(sid)

            if payload.completed_segment_id is not None:
                if payload.mark_segment_complete is False:
                    completed_list = [sid for sid in completed_list if sid != payload.completed_segment_id]
                    completed_set.discard(payload.completed_segment_id)
                else:
                    if payload.completed_segment_id not in completed_set:
                        completed_set.add(payload.completed_segment_id)
                        completed_list.append(payload.completed_segment_id)

            if payload.is_completed is not None:
                is_completed = payload.is_completed
            elif seg_to_sec and len(completed_set) >= len(seg_to_sec):
                is_completed = True

            conn.execute(
                """
                INSERT INTO lecture_progress (
                    lecture_id, current_section_id, current_segment_id,
                    completed_segment_ids_json, is_completed, started_at, last_accessed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(lecture_id) DO UPDATE SET
                    current_section_id = excluded.current_section_id,
                    current_segment_id = excluded.current_segment_id,
                    completed_segment_ids_json = excluded.completed_segment_ids_json,
                    is_completed = excluded.is_completed,
                    last_accessed_at = excluded.last_accessed_at
                """,
                (
                    lecture_id,
                    cur_sec,
                    cur_seg,
                    json.dumps(completed_list),
                    1 if is_completed else 0,
                    started_at,
                    now,
                ),
            )

        return LectureProgress(
            lecture_id=lecture_id,
            current_section_id=cur_sec,
            current_segment_id=cur_seg,
            completed_segment_ids=completed_list,
            is_completed=is_completed,
            started_at=started_at,
            last_accessed_at=now,
        )

    @staticmethod
    def _row_to_progress(row: sqlite3.Row) -> LectureProgress:
        return LectureProgress(
            lecture_id=str(row["lecture_id"]),
            current_section_id=row["current_section_id"],
            current_segment_id=row["current_segment_id"],
            completed_segment_ids=json.loads(row["completed_segment_ids_json"] or "[]"),
            is_completed=bool(row["is_completed"]),
            started_at=str(row["started_at"] or ""),
            last_accessed_at=str(row["last_accessed_at"] or ""),
        )

    @staticmethod
    def _row_to_segment(row: sqlite3.Row) -> LectureSegment:
        worked_ex_raw = row["worked_example_json"]
        visual_demo_raw = row["visual_demo_json"]
        checkpoint_raw = row["checkpoint_json"]
        return LectureSegment(
            id=str(row["id"]),
            section_id=str(row["section_id"]),
            lecture_id=str(row["lecture_id"]),
            order_index=int(row["order_index"]),
            segment_type=str(row["segment_type"]),  # type: ignore[arg-type]
            heading=str(row["heading"]),
            body=str(row["body"]),
            grounding_status=str(row["grounding_status"]),  # type: ignore[arg-type]
            grounding_note=str(row["grounding_note"] or ""),
            estimated_duration_seconds=int(row["estimated_duration_seconds"] or 90),
            key_points=json.loads(row["key_points_json"] or "[]"),
            common_misunderstandings=json.loads(row["common_misunderstandings_json"] or "[]"),
            derivation_steps=[
                LectureDerivationStep.model_validate(item)
                for item in json.loads(row["derivation_steps_json"] or "[]")
            ],
            equations=[
                LectureEquationBlock(
                    equation_id=item.get("equation_id"),
                    number=item.get("number", ""),
                    label=item.get("label", ""),
                    latex=item.get("latex", ""),
                    assumptions=item.get("assumptions", []),
                    variables=[
                        KnowledgeVariable.model_validate(v) for v in item.get("variables", [])
                    ],
                    interpretation=item.get("interpretation", ""),
                    source_refs=[
                        SourceReference.model_validate(r) for r in item.get("source_refs", [])
                    ],
                )
                for item in json.loads(row["equations_json"] or "[]")
            ],
            worked_example=(
                LectureWorkedExample.model_validate_json(worked_ex_raw)
                if worked_ex_raw
                else None
            ),
            visual_demonstration=(
                LectureVisualDemonstration.model_validate_json(visual_demo_raw)
                if visual_demo_raw
                else None
            ),
            checkpoint=(
                LectureCheckpointData.model_validate_json(checkpoint_raw)
                if checkpoint_raw
                else None
            ),
            source_refs=[
                SourceReference.model_validate(item)
                for item in json.loads(row["source_refs_json"] or "[]")
            ],
            related_concept_ids=json.loads(row["related_concept_ids_json"] or "[]"),
            related_equation_ids=json.loads(row["related_equation_ids_json"] or "[]"),
            visual_id=row["visual_id"],
        )
