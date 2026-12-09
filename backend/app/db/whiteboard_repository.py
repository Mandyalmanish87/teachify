"""SQLite persistence repository for Day 10 validated WhiteboardSceneSequence records."""

from datetime import datetime, timezone
import hashlib
from pathlib import Path
import sqlite3

from app.db.database import get_connection
from app.models.whiteboard import WhiteboardSceneSequence


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def compute_whiteboard_scope_key(
    *,
    lesson_id: str | None = None,
    topic_id: str | None = None,
    focus_prompt: str = "",
    visual_type: str | None = None,
) -> str:
    """Create a deterministic lookup key for caching whiteboard sequences without duplication."""
    raw = f"{lesson_id or ''}|{topic_id or ''}|{focus_prompt.strip().lower()}"
    if visual_type and visual_type != "auto":
        raw = f"{raw}|vt:{visual_type}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:20]


class WhiteboardRepository:
    """Transaction-safe repository storing progressive teaching whiteboard scenes."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def get_scene_by_scope(
        self,
        document_id: str,
        *,
        lesson_id: str | None = None,
        topic_id: str | None = None,
        focus_prompt: str = "",
        visual_type: str | None = None,
    ) -> WhiteboardSceneSequence | None:
        scope_key = compute_whiteboard_scope_key(
            lesson_id=lesson_id,
            topic_id=topic_id,
            focus_prompt=focus_prompt,
            visual_type=visual_type,
        )
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT * FROM whiteboard_scenes
                WHERE document_id = ? AND scope_key = ?
                LIMIT 1
                """,
                (document_id, scope_key),
            ).fetchone()
        return self._row_to_scene(row, reused_cached=True) if row is not None else None

    def get_scene_by_id(self, scene_id: str) -> WhiteboardSceneSequence | None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                "SELECT * FROM whiteboard_scenes WHERE id = ?",
                (scene_id,),
            ).fetchone()
        return self._row_to_scene(row, reused_cached=True) if row is not None else None

    def list_for_document(self, document_id: str) -> list[WhiteboardSceneSequence]:
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT * FROM whiteboard_scenes
                WHERE document_id = ?
                ORDER BY updated_at DESC
                """,
                (document_id,),
            ).fetchall()
        return [self._row_to_scene(r, reused_cached=True) for r in rows]

    def save_scene(
        self,
        scene: WhiteboardSceneSequence,
        *,
        focus_prompt: str = "",
        visual_type: str | None = None,
    ) -> WhiteboardSceneSequence:
        scope_key = compute_whiteboard_scope_key(
            lesson_id=scene.lesson_id,
            topic_id=scene.topic_id,
            focus_prompt=focus_prompt,
            visual_type=visual_type,
        )
        now = _utc_now()
        payload_json = scene.model_dump_json()

        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO whiteboard_scenes (
                    id, document_id, curriculum_id, lesson_id, topic_id,
                    scope_key, title, scene_json, scene_version,
                    provider, model, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(document_id, scope_key) DO UPDATE SET
                    curriculum_id = excluded.curriculum_id,
                    lesson_id = excluded.lesson_id,
                    topic_id = excluded.topic_id,
                    title = excluded.title,
                    scene_json = excluded.scene_json,
                    scene_version = excluded.scene_version,
                    provider = excluded.provider,
                    model = excluded.model,
                    updated_at = excluded.updated_at
                """,
                (
                    scene.id,
                    scene.document_id,
                    scene.curriculum_id,
                    scene.lesson_id,
                    scene.topic_id,
                    scope_key,
                    scene.title,
                    payload_json,
                    scene.scene_version,
                    scene.provider,
                    scene.model,
                    now,
                    now,
                ),
            )
            saved_row = conn.execute(
                """
                SELECT * FROM whiteboard_scenes
                WHERE document_id = ? AND scope_key = ?
                """,
                (scene.document_id, scope_key),
            ).fetchone()

        assert saved_row is not None
        return self._row_to_scene(saved_row, reused_cached=False)

    @staticmethod
    def _row_to_scene(
        row: sqlite3.Row, *, reused_cached: bool
    ) -> WhiteboardSceneSequence:
        scene = WhiteboardSceneSequence.model_validate_json(str(row["scene_json"]))
        return scene.model_copy(update={"reused_cached": reused_cached})
