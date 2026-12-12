"""Transactional SQLite repository for Classroom Decks, Scenes, Generation Runs, and Events."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any
from uuid import uuid4

from app.core.exceptions import (
    ClassroomDeckNotFoundError,
    ClassroomRunNotFoundError,
)
from app.db.database import get_connection
from app.models.classroom_run import (
    ACTIVE_RUN_STATUSES,
    ClassroomDeckDetailResponse,
    ClassroomDeckScenesResponse,
    ClassroomOutlineItem,
    ClassroomRunCreateRequest,
    ClassroomRunEvent,
    ClassroomRunPreferences,
    ClassroomRunResponse,
    ClassroomSceneRecordMeta,
    RESUMABLE_RUN_STATUSES,
    TeacherPreparationPlan,
    assert_valid_run_transition,
    sanitize_event_payload,
)
from app.models.classroom_scene import CLASSROOM_SCENE_SCHEMA_VERSION, ClassroomScene


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_outline(raw: str | None) -> list[ClassroomOutlineItem]:
    if not raw:
        return []
    try:
        items = json.loads(raw)
        return [ClassroomOutlineItem.model_validate(item) for item in items]
    except Exception:
        return []


def _parse_prefs(raw: str | None) -> ClassroomRunPreferences:
    if not raw:
        return ClassroomRunPreferences()
    try:
        return ClassroomRunPreferences.model_validate_json(raw)
    except Exception:
        return ClassroomRunPreferences()


class ClassroomRunRepository:
    """Persists classroom decks, checkpointed scenes, run state transitions, and ordered SSE events."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    # ------------------------------------------------------------------
    # Internal row mapping & atomic event writing
    # ------------------------------------------------------------------

    def _append_event_tx(
        self,
        conn: sqlite3.Connection,
        *,
        run_id: str,
        event_type: str,
        payload: dict[str, Any],
        now: str | None = None,
    ) -> ClassroomRunEvent:
        ts = now or _utc_now()
        row = conn.execute(
            "SELECT COALESCE(MAX(sequence_number), 0) AS max_seq FROM generation_run_events WHERE run_id = ?",
            (run_id,),
        ).fetchone()
        next_seq = int(row["max_seq"]) + 1 if row else 1
        safe_payload = sanitize_event_payload({**payload, "sequence_number": next_seq, "event_type": event_type})
        event_id = f"ev_{uuid4().hex[:14]}"
        conn.execute(
            """
            INSERT INTO generation_run_events (id, run_id, sequence_number, event_type, event_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                event_id,
                run_id,
                next_seq,
                event_type,
                json.dumps(safe_payload, ensure_ascii=False),
                ts,
            ),
        )
        return ClassroomRunEvent(
            id=event_id,
            run_id=run_id,
            sequence_number=next_seq,
            event_type=event_type,
            payload=safe_payload,
            created_at=ts,
        )

    def _row_to_run(
        self,
        row: sqlite3.Row,
        *,
        deduplicated: bool = False,
    ) -> ClassroomRunResponse:
        status_val = str(row["status"])
        prefs = _parse_prefs(row["preferences_json"])
        return ClassroomRunResponse(
            id=str(row["id"]),
            deck_id=str(row["deck_id"]),
            document_id=str(row["document_id"]),
            document_title=str(row["document_title"] or ""),
            deck_title=str(row["deck_title"] or ""),
            status=status_val,  # type: ignore[arg-type]
            current_stage=str(row["current_stage"]),
            resume_stage=str(row["resume_stage"] or "analyzing"),
            progress=int(row["progress"] or 0),
            total_scenes=int(row["total_scenes"] or 0),
            completed_scenes=int(row["completed_scenes"] or 0),
            failed_scenes=int(row["failed_scenes"] or 0),
            outline=_parse_outline(row["outline_json"]),
            preferences=prefs,
            teacher_plan=prefs.teacher_plan,
            error_code=str(row["error_code"] or ""),
            error_message=str(row["error_message"] or ""),
            retry_count=int(row["retry_count"] or 0),
            resumable=status_val in RESUMABLE_RUN_STATUSES,
            deduplicated=deduplicated,
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
            completed_at=str(row["completed_at"]) if row["completed_at"] else None,
        )

    def _fetch_run_row(self, conn: sqlite3.Connection, run_id: str) -> sqlite3.Row | None:
        return conn.execute(
            """
            SELECT r.*, d.title AS deck_title, COALESCE(NULLIF(doc.title, ''), doc.filename, '') AS document_title
            FROM classroom_generation_runs r
            JOIN classroom_decks d ON d.id = r.deck_id
            JOIN documents doc ON doc.id = r.document_id
            WHERE r.id = ?
            """,
            (run_id,),
        ).fetchone()

    # ------------------------------------------------------------------
    # Run Creation, Idempotency & Querying
    # ------------------------------------------------------------------

    def create_or_reuse_run(
        self,
        *,
        owner_id: str,
        document_id: str,
        document_title: str,
        request: ClassroomRunCreateRequest,
    ) -> tuple[ClassroomRunResponse, bool]:
        """Atomically return an existing matching run (idempotency/dedup) or create a new queued run + deck."""
        req_sig = request.compute_request_signature()
        prefs = ClassroomRunPreferences(
            learning_goal=request.learning_goal,
            target_depth=request.target_depth,
            include_simulations=request.include_simulations,
            include_discussions=request.include_discussions,
            max_scenes=request.max_scenes,
        )
        now = _utc_now()

        with get_connection(self.db_path) as conn:
            # 1. Explicit Idempotency-Key deduplication scoped strictly per owner_id
            if request.idempotency_key:
                existing = conn.execute(
                    """
                    SELECT r.*, d.title AS deck_title, COALESCE(NULLIF(doc.title, ''), doc.filename, '') AS document_title
                    FROM classroom_generation_runs r
                    JOIN classroom_decks d ON d.id = r.deck_id
                    JOIN documents doc ON doc.id = r.document_id
                    WHERE r.owner_id = ? AND r.idempotency_key = ?
                    LIMIT 1
                    """,
                    (owner_id, request.idempotency_key),
                ).fetchone()
                if existing is not None:
                    return self._row_to_run(existing, deduplicated=True), False

            # 2. Automatic duplicate-request guard when an active/awaiting run already matches signature
            active_placeholders = ",".join("?" for _ in (*ACTIVE_RUN_STATUSES, "awaiting_outline_confirmation"))
            in_flight = conn.execute(
                f"""
                SELECT r.*, d.title AS deck_title, COALESCE(NULLIF(doc.title, ''), doc.filename, '') AS document_title
                FROM classroom_generation_runs r
                JOIN classroom_decks d ON d.id = r.deck_id
                JOIN documents doc ON doc.id = r.document_id
                WHERE r.owner_id = ? AND r.document_id = ? AND r.request_signature = ?
                  AND r.status IN ({active_placeholders})
                ORDER BY r.created_at DESC
                LIMIT 1
                """,
                (owner_id, document_id, req_sig, *ACTIVE_RUN_STATUSES, "awaiting_outline_confirmation"),
            ).fetchone()
            if in_flight is not None:
                return self._row_to_run(in_flight, deduplicated=True), False

            deck_id = f"deck_{uuid4().hex[:14]}"
            run_id = f"crun_{uuid4().hex[:14]}"
            deck_title = request.title.strip() or f"{document_title or 'Document'} — AI Classroom"

            conn.execute(
                """
                INSERT INTO classroom_decks (
                    id, owner_id, document_id, title, description, subject, target_depth,
                    status, schema_version, outline_json, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, '', '', ?, 'draft', ?, '[]', ?, ?)
                """,
                (
                    deck_id,
                    owner_id,
                    document_id,
                    deck_title,
                    request.target_depth,
                    CLASSROOM_SCENE_SCHEMA_VERSION,
                    now,
                    now,
                ),
            )
            conn.execute(
                """
                INSERT INTO classroom_generation_runs (
                    id, deck_id, owner_id, document_id, idempotency_key, request_signature,
                    status, current_stage, resume_stage, progress, total_scenes, completed_scenes,
                    failed_scenes, outline_json, preferences_json, error_code, error_message,
                    retry_count, lease_owner, heartbeat_at, created_at, updated_at, completed_at
                )
                VALUES (?, ?, ?, ?, ?, ?, 'queued', 'queued', 'analyzing', 0, 0, 0, 0, '[]', ?, '', '', 0, '', ?, ?, ?, NULL)
                """,
                (
                    run_id,
                    deck_id,
                    owner_id,
                    document_id,
                    request.idempotency_key,
                    req_sig,
                    prefs.model_dump_json(),
                    now,
                    now,
                    now,
                ),
            )
            self._append_event_tx(
                conn,
                run_id=run_id,
                event_type="run_created",
                payload={
                    "run_id": run_id,
                    "deck_id": deck_id,
                    "document_id": document_id,
                    "status": "queued",
                    "current_stage": "queued",
                    "progress": 0,
                    "message": "Classroom generation queued.",
                },
                now=now,
            )
            created_row = self._fetch_run_row(conn, run_id)
            assert created_row is not None
            return self._row_to_run(created_row, deduplicated=False), True

    def get_run(self, run_id: str) -> ClassroomRunResponse:
        with get_connection(self.db_path) as conn:
            row = self._fetch_run_row(conn, run_id)
        if row is None:
            raise ClassroomRunNotFoundError(run_id)
        return self._row_to_run(row)

    def list_runs(
        self,
        *,
        owner_id: str,
        document_id: str | None = None,
        limit: int = 30,
    ) -> list[ClassroomRunResponse]:
        with get_connection(self.db_path) as conn:
            if document_id:
                rows = conn.execute(
                    """
                    SELECT r.*, d.title AS deck_title, COALESCE(NULLIF(doc.title, ''), doc.filename, '') AS document_title
                    FROM classroom_generation_runs r
                    JOIN classroom_decks d ON d.id = r.deck_id
                    JOIN documents doc ON doc.id = r.document_id
                    WHERE r.owner_id = ? AND r.document_id = ?
                    ORDER BY r.created_at DESC
                    LIMIT ?
                    """,
                    (owner_id, document_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT r.*, d.title AS deck_title, COALESCE(NULLIF(doc.title, ''), doc.filename, '') AS document_title
                    FROM classroom_generation_runs r
                    JOIN classroom_decks d ON d.id = r.deck_id
                    JOIN documents doc ON doc.id = r.document_id
                    WHERE r.owner_id = ?
                    ORDER BY r.created_at DESC
                    LIMIT ?
                    """,
                    (owner_id, limit),
                ).fetchall()
        return [self._row_to_run(r) for r in rows]

    def list_events(self, run_id: str, *, after_seq: int = 0) -> list[ClassroomRunEvent]:
        with get_connection(self.db_path) as conn:
            if self._fetch_run_row(conn, run_id) is None:
                raise ClassroomRunNotFoundError(run_id)
            rows = conn.execute(
                """
                SELECT * FROM generation_run_events
                WHERE run_id = ? AND sequence_number > ?
                ORDER BY sequence_number ASC
                """,
                (run_id, after_seq),
            ).fetchall()
        events: list[ClassroomRunEvent] = []
        for r in rows:
            events.append(
                ClassroomRunEvent(
                    id=str(r["id"]),
                    run_id=str(r["run_id"]),
                    sequence_number=int(r["sequence_number"]),
                    event_type=str(r["event_type"]),
                    payload=json.loads(str(r["event_json"]) or "{}"),
                    created_at=str(r["created_at"]),
                )
            )
        return events

    def append_event(
        self,
        *,
        run_id: str,
        event_type: str,
        payload: dict[str, Any],
    ) -> ClassroomRunEvent:
        with get_connection(self.db_path) as conn:
            return self._append_event_tx(conn, run_id=run_id, event_type=event_type, payload=payload)

    # ------------------------------------------------------------------
    # State Machine Transitions & Checkpoints
    # ------------------------------------------------------------------

    def transition_run(
        self,
        run_id: str,
        *,
        target_status: str,
        current_stage: str | None = None,
        resume_stage: str | None = None,
        progress: int | None = None,
        total_scenes: int | None = None,
        completed_scenes: int | None = None,
        failed_scenes: int | None = None,
        outline: list[ClassroomOutlineItem] | None = None,
        teacher_plan: TeacherPreparationPlan | None = None,
        deck_status: str | None = None,
        deck_title: str | None = None,
        deck_description: str | None = None,
        deck_subject: str | None = None,
        error_code: str | None = None,
        error_message: str | None = None,
        increment_retry: bool = False,
        event_type: str | None = None,
        event_message: str = "",
        extra_event_payload: dict[str, Any] | None = None,
    ) -> ClassroomRunResponse:
        now = _utc_now()
        with get_connection(self.db_path) as conn:
            row = self._fetch_run_row(conn, run_id)
            if row is None:
                raise ClassroomRunNotFoundError(run_id)
            curr_status = str(row["status"])
            assert_valid_run_transition(curr_status, target_status)

            next_stage = current_stage if current_stage is not None else target_status
            next_resume = resume_stage if resume_stage is not None else str(row["resume_stage"] or "analyzing")
            next_progress = max(0, min(100, progress)) if progress is not None else int(row["progress"] or 0)
            next_total = total_scenes if total_scenes is not None else int(row["total_scenes"] or 0)
            next_completed = (
                completed_scenes if completed_scenes is not None else int(row["completed_scenes"] or 0)
            )
            next_failed = failed_scenes if failed_scenes is not None else int(row["failed_scenes"] or 0)
            next_outline_json = (
                json.dumps([item.model_dump() for item in outline], ensure_ascii=False)
                if outline is not None
                else str(row["outline_json"] or "[]")
            )
            if teacher_plan is not None:
                cur_prefs = _parse_prefs(row["preferences_json"])
                cur_prefs = cur_prefs.model_copy(update={"teacher_plan": teacher_plan})
                next_prefs_json = cur_prefs.model_dump_json()
            else:
                next_prefs_json = str(row["preferences_json"] or "{}")
            next_err_code = error_code if error_code is not None else str(row["error_code"] or "")
            next_err_msg = error_message if error_message is not None else str(row["error_message"] or "")
            next_retry = int(row["retry_count"] or 0) + (1 if increment_retry else 0)
            completed_at = now if target_status == "completed" else None

            conn.execute(
                """
                UPDATE classroom_generation_runs
                SET status = ?, current_stage = ?, resume_stage = ?, progress = ?,
                    total_scenes = ?, completed_scenes = ?, failed_scenes = ?,
                    outline_json = ?, preferences_json = ?, error_code = ?, error_message = ?,
                    retry_count = ?, heartbeat_at = ?, updated_at = ?,
                    completed_at = COALESCE(?, completed_at)
                WHERE id = ?
                """,
                (
                    target_status,
                    next_stage,
                    next_resume,
                    next_progress,
                    next_total,
                    next_completed,
                    next_failed,
                    next_outline_json,
                    next_prefs_json,
                    next_err_code,
                    next_err_msg,
                    next_retry,
                    now,
                    now,
                    completed_at,
                    run_id,
                ),
            )

            deck_updates: list[str] = ["updated_at = ?"]
            deck_params: list[Any] = [now]
            if deck_status is not None:
                deck_updates.append("status = ?")
                deck_params.append(deck_status)
            if deck_title is not None:
                deck_updates.append("title = ?")
                deck_params.append(deck_title)
            if deck_description is not None:
                deck_updates.append("description = ?")
                deck_params.append(deck_description)
            if deck_subject is not None:
                deck_updates.append("subject = ?")
                deck_params.append(deck_subject)
            if outline is not None:
                deck_updates.append("outline_json = ?")
                deck_params.append(next_outline_json)
            deck_params.append(str(row["deck_id"]))
            conn.execute(
                f"UPDATE classroom_decks SET {', '.join(deck_updates)} WHERE id = ?",
                deck_params,
            )

            if event_type:
                ev_payload: dict[str, Any] = {
                    "run_id": run_id,
                    "deck_id": str(row["deck_id"]),
                    "status": target_status,
                    "current_stage": next_stage,
                    "progress": next_progress,
                    "completed_scenes": next_completed,
                    "total_scenes": next_total,
                    "failed_scenes": next_failed,
                    "message": event_message,
                }
                if extra_event_payload:
                    ev_payload.update(extra_event_payload)
                self._append_event_tx(
                    conn,
                    run_id=run_id,
                    event_type=event_type,
                    payload=ev_payload,
                    now=now,
                )

            updated = self._fetch_run_row(conn, run_id)
            assert updated is not None
            return self._row_to_run(updated)

    def seed_pending_scenes(
        self,
        *,
        deck_id: str,
        owner_id: str,
        outline: list[ClassroomOutlineItem],
    ) -> None:
        """Align classroom_scenes placeholders with confirmed outline while preserving already completed valid positions when unchanged."""
        now = _utc_now()
        with get_connection(self.db_path) as conn:
            existing_rows = conn.execute(
                "SELECT * FROM classroom_scenes WHERE deck_id = ?",
                (deck_id,),
            ).fetchall()
            existing_by_pos = {int(r["position"]): r for r in existing_rows}

            # Clear positions beyond new outline length cleanly
            conn.execute(
                "DELETE FROM classroom_scenes WHERE deck_id = ? AND position >= ?",
                (deck_id, len(outline)),
            )

            for idx, item in enumerate(outline):
                prev = existing_by_pos.get(idx)
                if prev is not None and str(prev["generation_status"]) == "completed":
                    # Update type/metadata only if outline position was edited differently
                    if str(prev["scene_type"]) == item.scene_type:
                        continue
                scene_row_id = f"cscene_{uuid4().hex[:14]}"
                if prev is not None:
                    conn.execute(
                        """
                        UPDATE classroom_scenes
                        SET scene_type = ?, scene_json = '{}', generation_status = 'pending',
                            error_message = '', updated_at = ?
                        WHERE deck_id = ? AND position = ?
                        """,
                        (item.scene_type, now, deck_id, idx),
                    )
                else:
                    conn.execute(
                        """
                        INSERT INTO classroom_scenes (
                            id, deck_id, owner_id, position, scene_type, scene_json,
                            generation_status, error_message, created_at, updated_at
                        )
                        VALUES (?, ?, ?, ?, ?, '{}', 'pending', '', ?, ?)
                        """,
                        (scene_row_id, deck_id, owner_id, idx, item.scene_type, now, now),
                    )

    def save_generated_scene(
        self,
        *,
        run_id: str,
        deck_id: str,
        owner_id: str,
        position: int,
        scene: ClassroomScene,
        total_scenes: int,
    ) -> tuple[ClassroomRunResponse, ClassroomSceneRecordMeta]:
        """Atomically persist a validated ClassroomScene and advance run checkpoint & events."""
        now = _utc_now()
        serialized = scene.model_dump_json()
        with get_connection(self.db_path) as conn:
            deck_row = conn.execute(
                "SELECT owner_id FROM classroom_decks WHERE id = ?",
                (deck_id,),
            ).fetchone()
            resolved_owner = str(deck_row["owner_id"]) if deck_row and deck_row["owner_id"] else owner_id
            existing = conn.execute(
                "SELECT id FROM classroom_scenes WHERE deck_id = ? AND position = ?",
                (deck_id, position),
            ).fetchone()
            scene_row_id = str(existing["id"]) if existing else f"cscene_{uuid4().hex[:14]}"
            if existing:
                conn.execute(
                    """
                    UPDATE classroom_scenes
                    SET scene_type = ?, scene_json = ?, generation_status = 'completed',
                        error_message = '', updated_at = ?
                    WHERE id = ?
                    """,
                    (scene.scene_type, serialized, now, scene_row_id),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO classroom_scenes (
                        id, deck_id, owner_id, position, scene_type, scene_json,
                        generation_status, error_message, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, 'completed', '', ?, ?)
                    """,
                    (scene_row_id, deck_id, resolved_owner, position, scene.scene_type, serialized, now, now),
                )

            counts = conn.execute(
                """
                SELECT
                    SUM(CASE WHEN generation_status = 'completed' THEN 1 ELSE 0 END) AS done_cnt,
                    SUM(CASE WHEN generation_status = 'failed' THEN 1 ELSE 0 END) AS fail_cnt
                FROM classroom_scenes
                WHERE deck_id = ?
                """,
                (deck_id,),
            ).fetchone()
            done_cnt = int(counts["done_cnt"] or 0) if counts else 0
            fail_cnt = int(counts["fail_cnt"] or 0) if counts else 0
            progress = min(96, 35 + int(round((done_cnt / max(1, total_scenes)) * 60)))

            conn.execute(
                """
                UPDATE classroom_generation_runs
                SET completed_scenes = ?, failed_scenes = ?, progress = ?,
                    heartbeat_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (done_cnt, fail_cnt, progress, now, now, run_id),
            )
            conn.execute(
                "UPDATE classroom_decks SET updated_at = ? WHERE id = ?",
                (now, deck_id),
            )
            self._append_event_tx(
                conn,
                run_id=run_id,
                event_type="scene_completed",
                payload={
                    "run_id": run_id,
                    "deck_id": deck_id,
                    "position": position,
                    "scene_id": scene.scene_id,
                    "scene_type": scene.scene_type,
                    "title": scene.title,
                    "completed_scenes": done_cnt,
                    "total_scenes": total_scenes,
                    "progress": progress,
                    "message": f"Generated scene {position + 1}/{total_scenes}: {scene.title}",
                },
                now=now,
            )
            updated_run = self._fetch_run_row(conn, run_id)
            assert updated_run is not None
            meta = ClassroomSceneRecordMeta(
                id=scene_row_id,
                deck_id=deck_id,
                position=position,
                scene_type=scene.scene_type,
                generation_status="completed",
                error_message="",
                created_at=now,
                updated_at=now,
            )
            return self._row_to_run(updated_run), meta

    def record_scene_failure(
        self,
        *,
        run_id: str,
        deck_id: str,
        owner_id: str,
        position: int,
        scene_type: str,
        error_message: str,
    ) -> ClassroomRunResponse:
        """Persist scene failure without erasing earlier completed scenes, then fail the run recoverably."""
        now = _utc_now()
        safe_err = error_message[:500]
        with get_connection(self.db_path) as conn:
            deck_row = conn.execute(
                "SELECT owner_id FROM classroom_decks WHERE id = ?",
                (deck_id,),
            ).fetchone()
            resolved_owner = str(deck_row["owner_id"]) if deck_row and deck_row["owner_id"] else owner_id
            existing = conn.execute(
                "SELECT id FROM classroom_scenes WHERE deck_id = ? AND position = ?",
                (deck_id, position),
            ).fetchone()
            if existing:
                conn.execute(
                    """
                    UPDATE classroom_scenes
                    SET generation_status = 'failed', error_message = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (safe_err, now, str(existing["id"])),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO classroom_scenes (
                        id, deck_id, owner_id, position, scene_type, scene_json,
                        generation_status, error_message, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, '{}', 'failed', ?, ?, ?)
                    """,
                    (f"cscene_{uuid4().hex[:14]}", deck_id, resolved_owner, position, scene_type, safe_err, now, now),
                )

            counts = conn.execute(
                """
                SELECT
                    SUM(CASE WHEN generation_status = 'completed' THEN 1 ELSE 0 END) AS done_cnt,
                    SUM(CASE WHEN generation_status = 'failed' THEN 1 ELSE 0 END) AS fail_cnt
                FROM classroom_scenes
                WHERE deck_id = ?
                """,
                (deck_id,),
            ).fetchone()
            done_cnt = int(counts["done_cnt"] or 0) if counts else 0
            fail_cnt = int(counts["fail_cnt"] or 0) if counts else 0

            row = self._fetch_run_row(conn, run_id)
            if row is None:
                raise ClassroomRunNotFoundError(run_id)
            if str(row["status"]) == "generating":
                assert_valid_run_transition("generating", "failed")

            deck_status = "partial" if done_cnt > 0 else "failed"
            conn.execute(
                """
                UPDATE classroom_generation_runs
                SET status = 'failed', current_stage = 'failed', resume_stage = 'generating',
                    completed_scenes = ?, failed_scenes = ?,
                    error_code = 'scene_generation_failed', error_message = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (done_cnt, fail_cnt, safe_err, now, run_id),
            )
            conn.execute(
                "UPDATE classroom_decks SET status = ?, updated_at = ? WHERE id = ?",
                (deck_status, now, deck_id),
            )
            self._append_event_tx(
                conn,
                run_id=run_id,
                event_type="scene_failed",
                payload={
                    "run_id": run_id,
                    "deck_id": deck_id,
                    "position": position,
                    "scene_type": scene_type,
                    "completed_scenes": done_cnt,
                    "failed_scenes": fail_cnt,
                    "error_message": safe_err,
                    "message": f"Scene {position + 1} failed: {safe_err}",
                },
                now=now,
            )
            updated = self._fetch_run_row(conn, run_id)
            assert updated is not None
            return self._row_to_run(updated)

    def get_completed_scene_positions(self, deck_id: str) -> set[int]:
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT position FROM classroom_scenes
                WHERE deck_id = ? AND generation_status = 'completed'
                """,
                (deck_id,),
            ).fetchall()
        return {int(r["position"]) for r in rows}

    # ------------------------------------------------------------------
    # Recovery after Restart / Interruption
    # ------------------------------------------------------------------

    def recover_interrupted_runs(self) -> list[ClassroomRunResponse]:
        """Mark runs left in active worker states after an unexpected shutdown as safely paused & resumable."""
        placeholders = ",".join("?" for _ in ACTIVE_RUN_STATUSES)
        now = _utc_now()
        recovered: list[ClassroomRunResponse] = []
        with get_connection(self.db_path) as conn:
            stale_rows = conn.execute(
                f"SELECT * FROM classroom_generation_runs WHERE status IN ({placeholders})",
                tuple(ACTIVE_RUN_STATUSES),
            ).fetchall()
            for r in stale_rows:
                run_id = str(r["id"])
                deck_id = str(r["deck_id"])
                prev_status = str(r["status"])
                resume_stage = "analyzing" if prev_status == "queued" else prev_status
                done_cnt = int(r["completed_scenes"] or 0)
                conn.execute(
                    """
                    UPDATE classroom_generation_runs
                    SET status = 'paused', current_stage = 'paused', resume_stage = ?,
                        error_code = 'interrupted_by_restart',
                        error_message = 'Generation was interrupted by a server restart after saving checkpoints. Resume to continue.',
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (resume_stage, now, run_id),
                )
                deck_status = "partial" if done_cnt > 0 and resume_stage == "generating" else "paused"
                conn.execute(
                    "UPDATE classroom_decks SET status = ?, updated_at = ? WHERE id = ?",
                    (deck_status, now, deck_id),
                )
                self._append_event_tx(
                    conn,
                    run_id=run_id,
                    event_type="run_interrupted",
                    payload={
                        "run_id": run_id,
                        "deck_id": deck_id,
                        "status": "paused",
                        "resume_stage": resume_stage,
                        "completed_scenes": done_cnt,
                        "message": "Run interrupted by restart and preserved as paused for safe resume.",
                    },
                    now=now,
                )
                updated_row = self._fetch_run_row(conn, run_id)
                if updated_row is not None:
                    recovered.append(self._row_to_run(updated_row))
        return recovered

    # ------------------------------------------------------------------
    # Deck & Scenes Queries
    # ------------------------------------------------------------------

    def get_deck(self, deck_id: str) -> ClassroomDeckDetailResponse:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT d.*,
                       COALESCE(NULLIF(doc.title, ''), doc.filename, '') AS document_title,
                       (SELECT id FROM classroom_generation_runs r WHERE r.deck_id = d.id ORDER BY r.created_at DESC LIMIT 1) AS latest_run_id,
                       (SELECT preferences_json FROM classroom_generation_runs r WHERE r.deck_id = d.id ORDER BY r.created_at DESC LIMIT 1) AS latest_prefs_json
                FROM classroom_decks d
                JOIN documents doc ON doc.id = d.document_id
                WHERE d.id = ?
                """,
                (deck_id,),
            ).fetchone()
            if row is None:
                raise ClassroomDeckNotFoundError(deck_id)
            counts = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_cnt,
                    SUM(CASE WHEN generation_status = 'completed' THEN 1 ELSE 0 END) AS done_cnt,
                    SUM(CASE WHEN generation_status = 'failed' THEN 1 ELSE 0 END) AS fail_cnt
                FROM classroom_scenes
                WHERE deck_id = ?
                """,
                (deck_id,),
            ).fetchone()

        outline = _parse_outline(row["outline_json"])
        prefs = _parse_prefs(row["latest_prefs_json"])
        total_cnt = max(len(outline), int(counts["total_cnt"] or 0) if counts else 0)
        done_cnt = int(counts["done_cnt"] or 0) if counts else 0
        fail_cnt = int(counts["fail_cnt"] or 0) if counts else 0

        return ClassroomDeckDetailResponse(
            id=str(row["id"]),
            document_id=str(row["document_id"]),
            document_title=str(row["document_title"] or ""),
            title=str(row["title"]),
            description=str(row["description"] or ""),
            subject=str(row["subject"] or ""),
            target_depth=str(row["target_depth"] or "balanced"),  # type: ignore[arg-type]
            status=str(row["status"] or "draft"),  # type: ignore[arg-type]
            schema_version=str(row["schema_version"] or CLASSROOM_SCENE_SCHEMA_VERSION),
            outline=outline,
            teacher_plan=prefs.teacher_plan,
            total_scenes=total_cnt,
            completed_scenes=done_cnt,
            failed_scenes=fail_cnt,
            latest_run_id=str(row["latest_run_id"]) if row["latest_run_id"] else None,
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )

    def get_deck_scenes(self, deck_id: str) -> ClassroomDeckScenesResponse:
        deck = self.get_deck(deck_id)
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT * FROM classroom_scenes
                WHERE deck_id = ?
                ORDER BY position ASC
                """,
                (deck_id,),
            ).fetchall()

        scenes: list[ClassroomScene] = []
        records: list[ClassroomSceneRecordMeta] = []
        for r in rows:
            gen_status = str(r["generation_status"])
            records.append(
                ClassroomSceneRecordMeta(
                    id=str(r["id"]),
                    deck_id=str(r["deck_id"]),
                    position=int(r["position"]),
                    scene_type=str(r["scene_type"]),  # type: ignore[arg-type]
                    generation_status=gen_status,  # type: ignore[arg-type]
                    error_message=str(r["error_message"] or ""),
                    created_at=str(r["created_at"]),
                    updated_at=str(r["updated_at"]),
                )
            )
            if gen_status == "completed":
                raw_json = str(r["scene_json"] or "{}")
                scenes.append(ClassroomScene.model_validate_json(raw_json))

        done_cnt = sum(1 for rec in records if rec.generation_status == "completed")
        fail_cnt = sum(1 for rec in records if rec.generation_status == "failed")
        total_cnt = max(deck.total_scenes, len(records))

        return ClassroomDeckScenesResponse(
            deck_id=deck.id,
            document_id=deck.document_id,
            status=deck.status,
            schema_version=deck.schema_version,
            total_scenes=total_cnt,
            completed_scenes=done_cnt,
            failed_scenes=fail_cnt,
            scenes=scenes,
            scene_records=records,
        )
