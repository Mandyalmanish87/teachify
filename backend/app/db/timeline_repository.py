"""SQLite persistence for Day 15 synchronized teaching timelines, cues, jobs, and sync progress."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from app.db.database import get_connection
from app.models.lesson import SourceReference
from app.models.timeline import (
    CueContentReference,
    SyncProgressState,
    SyncProgressUpdateRequest,
    TeachingCue,
    TeachingTimeline,
    TimelineGenerationJobStatus,
    TimelineJobItemResult,
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _row_to_cue(row) -> TeachingCue:
    src_raw = row["source_ref_json"]
    return TeachingCue(
        cue_id=str(row["cue_id"]),
        segment_id=str(row["segment_id"]),
        sequence_number=int(row["sequence_number"]),
        start_ms=int(row["start_ms"]),
        end_ms=int(row["end_ms"]),
        cue_type=row["cue_type"],
        content_ref=CueContentReference.model_validate(json.loads(row["content_ref_json"])),
        narration_text=row["narration_text"],
        source_ref=SourceReference.model_validate(json.loads(src_raw)) if src_raw else None,
    )


def _row_to_timeline(row, cue_rows, *, cached: bool = True) -> TeachingTimeline:
    return TeachingTimeline(
        timeline_id=str(row["timeline_id"]),
        lecture_id=str(row["lecture_id"]),
        segment_id=str(row["segment_id"]),
        audio_asset_id=row["audio_asset_id"],
        duration_ms=int(row["duration_ms"]),
        timeline_version=str(row["timeline_version"]),
        synchronization_status=row["synchronization_status"],
        alignment_method=row["alignment_method"],
        alignment_confidence=row["alignment_confidence"],
        alignment_note=str(row["alignment_note"] or ""),
        source_signature=str(row["source_signature"]),
        ordered_cues=[_row_to_cue(c) for c in cue_rows],
        cached=cached,
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def _row_to_job(row) -> TimelineGenerationJobStatus:
    raw = json.loads(row["results_json"] or "[]")
    return TimelineGenerationJobStatus(
        job_id=str(row["job_id"]),
        lecture_id=str(row["lecture_id"]),
        document_id=str(row["document_id"]),
        status=row["status"],
        total_segments=int(row["total_segments"]),
        completed_segments=int(row["completed_segments"]),
        failed_segments=int(row["failed_segments"]),
        error_message=row["error_message"],
        results=[TimelineJobItemResult.model_validate(item) for item in raw],
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


class TimelineRepository:
    """Transactional SQLite store for Day 15 synchronization artifacts."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path

    def get_segment_timeline(
        self, lecture_id: str, segment_id: str
    ) -> TeachingTimeline | None:
        with get_connection(self._db_path) as conn:
            row = conn.execute(
                """
                SELECT * FROM teaching_timelines
                WHERE lecture_id = ? AND segment_id = ?
                """,
                (lecture_id, segment_id),
            ).fetchone()
            if row is None:
                return None
            cue_rows = conn.execute(
                """
                SELECT * FROM teaching_cues
                WHERE timeline_id = ?
                ORDER BY sequence_number ASC
                """,
                (row["timeline_id"],),
            ).fetchall()
        return _row_to_timeline(row, cue_rows, cached=True)

    def list_lecture_timelines(self, lecture_id: str) -> list[TeachingTimeline]:
        with get_connection(self._db_path) as conn:
            rows = conn.execute(
                """
                SELECT * FROM teaching_timelines
                WHERE lecture_id = ?
                ORDER BY updated_at ASC
                """,
                (lecture_id,),
            ).fetchall()
            timelines: list[TeachingTimeline] = []
            for row in rows:
                cue_rows = conn.execute(
                    """
                    SELECT * FROM teaching_cues
                    WHERE timeline_id = ?
                    ORDER BY sequence_number ASC
                    """,
                    (row["timeline_id"],),
                ).fetchall()
                timelines.append(_row_to_timeline(row, cue_rows, cached=True))
        return timelines

    def save_timeline(self, timeline: TeachingTimeline) -> TeachingTimeline:
        now = _utc_now_iso()
        with get_connection(self._db_path) as conn:
            existing = conn.execute(
                """
                SELECT timeline_id, created_at FROM teaching_timelines
                WHERE lecture_id = ? AND segment_id = ?
                """,
                (timeline.lecture_id, timeline.segment_id),
            ).fetchone()
            created_at = str(existing["created_at"]) if existing else now

            if existing and str(existing["timeline_id"]) != timeline.timeline_id:
                conn.execute(
                    "DELETE FROM teaching_timelines WHERE timeline_id = ?",
                    (existing["timeline_id"],),
                )

            conn.execute(
                """
                INSERT INTO teaching_timelines (
                    timeline_id, lecture_id, segment_id, audio_asset_id,
                    duration_ms, timeline_version, synchronization_status,
                    alignment_method, alignment_confidence, alignment_note,
                    source_signature, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(lecture_id, segment_id) DO UPDATE SET
                    timeline_id = excluded.timeline_id,
                    audio_asset_id = excluded.audio_asset_id,
                    duration_ms = excluded.duration_ms,
                    timeline_version = excluded.timeline_version,
                    synchronization_status = excluded.synchronization_status,
                    alignment_method = excluded.alignment_method,
                    alignment_confidence = excluded.alignment_confidence,
                    alignment_note = excluded.alignment_note,
                    source_signature = excluded.source_signature,
                    updated_at = excluded.updated_at
                """,
                (
                    timeline.timeline_id,
                    timeline.lecture_id,
                    timeline.segment_id,
                    timeline.audio_asset_id,
                    int(timeline.duration_ms),
                    timeline.timeline_version,
                    timeline.synchronization_status,
                    timeline.alignment_method,
                    timeline.alignment_confidence,
                    timeline.alignment_note,
                    timeline.source_signature,
                    created_at,
                    now,
                ),
            )
            conn.execute(
                "DELETE FROM teaching_cues WHERE timeline_id = ?",
                (timeline.timeline_id,),
            )
            for cue in timeline.ordered_cues:
                conn.execute(
                    """
                    INSERT INTO teaching_cues (
                        cue_id, timeline_id, segment_id, sequence_number,
                        start_ms, end_ms, cue_type, content_ref_json,
                        narration_text, source_ref_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        cue.cue_id,
                        timeline.timeline_id,
                        cue.segment_id,
                        int(cue.sequence_number),
                        int(cue.start_ms),
                        int(cue.end_ms),
                        cue.cue_type,
                        json.dumps(cue.content_ref.model_dump(), ensure_ascii=False),
                        cue.narration_text,
                        json.dumps(cue.source_ref.model_dump(), ensure_ascii=False)
                        if cue.source_ref is not None
                        else None,
                    ),
                )
            row = conn.execute(
                "SELECT * FROM teaching_timelines WHERE timeline_id = ?",
                (timeline.timeline_id,),
            ).fetchone()
            cue_rows = conn.execute(
                "SELECT * FROM teaching_cues WHERE timeline_id = ? ORDER BY sequence_number ASC",
                (timeline.timeline_id,),
            ).fetchall()
            conn.commit()
        return _row_to_timeline(row, cue_rows, cached=False)

    def save_job(
        self,
        *,
        job_id: str,
        lecture_id: str,
        document_id: str,
        status: str,
        total_segments: int,
        completed_segments: int,
        failed_segments: int,
        error_message: str | None,
        results: list[TimelineJobItemResult],
    ) -> TimelineGenerationJobStatus:
        now = _utc_now_iso()
        serialized = json.dumps([r.model_dump() for r in results], ensure_ascii=False)
        with get_connection(self._db_path) as conn:
            conn.execute(
                """
                INSERT INTO timeline_generation_jobs (
                    job_id, lecture_id, document_id, status, total_segments,
                    completed_segments, failed_segments, error_message,
                    results_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    job_id,
                    lecture_id,
                    document_id,
                    status,
                    int(total_segments),
                    int(completed_segments),
                    int(failed_segments),
                    error_message,
                    serialized,
                    now,
                    now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM timeline_generation_jobs WHERE job_id = ?",
                (job_id,),
            ).fetchone()
            conn.commit()
        return _row_to_job(row)

    def get_latest_job(self, lecture_id: str) -> TimelineGenerationJobStatus | None:
        with get_connection(self._db_path) as conn:
            row = conn.execute(
                """
                SELECT * FROM timeline_generation_jobs
                WHERE lecture_id = ?
                ORDER BY updated_at DESC
                LIMIT 1
                """,
                (lecture_id,),
            ).fetchone()
        return _row_to_job(row) if row is not None else None

    def get_sync_progress(self, lecture_id: str) -> SyncProgressState:
        with get_connection(self._db_path) as conn:
            row = conn.execute(
                "SELECT * FROM lecture_sync_progress WHERE lecture_id = ?",
                (lecture_id,),
            ).fetchone()
        if row is None:
            return SyncProgressState(lecture_id=lecture_id)
        return SyncProgressState(
            lecture_id=str(row["lecture_id"]),
            current_segment_id=row["current_segment_id"],
            playback_position_ms=int(row["playback_position_ms"]),
            active_cue_id=row["active_cue_id"],
            completed_segment_ids=list(json.loads(row["completed_segment_ids_json"] or "[]")),
            sync_mode=row["sync_mode"],
            updated_at=str(row["updated_at"]),
        )

    def upsert_sync_progress(
        self, lecture_id: str, update: SyncProgressUpdateRequest
    ) -> SyncProgressState:
        current = self.get_sync_progress(lecture_id)
        completed = list(current.completed_segment_ids)
        if update.completed_segment_id:
            if update.mark_segment_complete and update.completed_segment_id not in completed:
                completed.append(update.completed_segment_id)
            elif not update.mark_segment_complete and update.completed_segment_id in completed:
                completed = [cid for cid in completed if cid != update.completed_segment_id]

        next_seg = (
            update.current_segment_id
            if update.current_segment_id is not None
            else current.current_segment_id
        )
        next_pos = (
            int(update.playback_position_ms)
            if update.playback_position_ms is not None
            else current.playback_position_ms
        )
        next_cue = (
            update.active_cue_id
            if update.active_cue_id is not None
            else current.active_cue_id
        )
        next_mode = (
            update.sync_mode
            if update.sync_mode is not None
            else current.sync_mode
        )
        now = _utc_now_iso()

        with get_connection(self._db_path) as conn:
            conn.execute(
                """
                INSERT INTO lecture_sync_progress (
                    lecture_id, current_segment_id, playback_position_ms,
                    active_cue_id, completed_segment_ids_json, sync_mode, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(lecture_id) DO UPDATE SET
                    current_segment_id = excluded.current_segment_id,
                    playback_position_ms = excluded.playback_position_ms,
                    active_cue_id = excluded.active_cue_id,
                    completed_segment_ids_json = excluded.completed_segment_ids_json,
                    sync_mode = excluded.sync_mode,
                    updated_at = excluded.updated_at
                """,
                (
                    lecture_id,
                    next_seg,
                    next_pos,
                    next_cue,
                    json.dumps(completed),
                    next_mode,
                    now,
                ),
            )
            conn.commit()
        return self.get_sync_progress(lecture_id)
