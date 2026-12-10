"""SQLite repository and path-confined file storage for Day 14 lecture audio."""

from __future__ import annotations

import json
import os
import re
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app.core.exceptions import InvalidAudioStorageKeyError
from app.db.database import get_connection
from app.models.audio import (
    AudioGenerationJobStatus,
    AudioJobItemResult,
    SegmentAudioMetadata,
)
from app.services.narration_builder import AudioSegmentPart

_SAFE_SEGMENT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,120}$")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sanitize_path_component(value: str, label: str) -> str:
    cleaned = value.strip()
    if not _SAFE_SEGMENT_RE.fullmatch(cleaned):
        raise InvalidAudioStorageKeyError(f"Unsafe {label} identifier for audio storage.")
    return cleaned


def build_audio_storage_key(
    *,
    document_id: str,
    lecture_id: str,
    segment_id: str,
    part: AudioSegmentPart,
    voice_config_hash: str,
    audio_format: str,
) -> str:
    """Construct a safe relative POSIX storage key inside the audio root directory."""
    safe_doc = _sanitize_path_component(document_id, "document_id")
    safe_lec = _sanitize_path_component(lecture_id, "lecture_id")
    safe_seg = _sanitize_path_component(segment_id, "segment_id")
    safe_part = _sanitize_path_component(part, "part")
    safe_cfg = _sanitize_path_component(voice_config_hash, "voice_config_hash")
    safe_ext = _sanitize_path_component(audio_format.lower(), "audio_format")
    return f"{safe_doc}/{safe_lec}/{safe_seg}/{safe_part}_{safe_cfg}.{safe_ext}"


def resolve_safe_audio_path(audio_root: Path, storage_key: str) -> Path:
    """Resolve `storage_key` strictly inside `audio_root`, rejecting traversal."""
    if (
        not storage_key
        or "\x00" in storage_key
        or "\\" in storage_key
        or storage_key.startswith("/")
        or ":" in storage_key
    ):
        raise InvalidAudioStorageKeyError("Audio storage key contains disallowed path characters.")

    parts = [p for p in storage_key.split("/") if p]
    if any(p in {".", ".."} for p in parts):
        raise InvalidAudioStorageKeyError("Audio storage key cannot traverse directories.")

    root_resolved = audio_root.resolve()
    target = (root_resolved / Path(*parts)).resolve()
    try:
        target.relative_to(root_resolved)
    except ValueError as exc:
        raise InvalidAudioStorageKeyError("Resolved audio path escapes audio directory.") from exc
    return target


def write_audio_bytes_atomic(audio_root: Path, storage_key: str, data: bytes) -> Path:
    """Atomically persist audio bytes inside `audio_root` using a temporary sibling file."""
    target = resolve_safe_audio_path(audio_root, storage_key)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target.with_name(f".{target.name}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        tmp_path.write_bytes(data)
        os.replace(tmp_path, target)
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return target


def _row_to_audio_metadata(row, *, cached: bool = False) -> SegmentAudioMetadata:
    raw_boundaries = row["boundaries_json"] if "boundaries_json" in row.keys() else "[]"
    return SegmentAudioMetadata(
        audio_id=str(row["id"]),
        document_id=str(row["document_id"]),
        lecture_id=str(row["lecture_id"]),
        section_id=str(row["section_id"]),
        segment_id=str(row["segment_id"]),
        part=row["part"],
        provider=str(row["provider"]),
        voice=str(row["voice"]),
        style=row["style"],
        speaking_rate=float(row["speaking_rate"]),
        audio_format=str(row["audio_format"]),
        mime_type=str(row["mime_type"]),
        byte_size=int(row["byte_size"]),
        duration_seconds=float(row["duration_seconds"]),
        narration_text=str(row["narration_text"]),
        narration_hash=str(row["narration_hash"]),
        voice_config_hash=str(row["voice_config_hash"]),
        status=row["status"],
        error_message=row["error_message"],
        audio_url=f"/api/audio/{row['id']}/stream",
        cached=cached,
        boundaries=json.loads(raw_boundaries or "[]"),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def _row_to_job(row) -> AudioGenerationJobStatus:
    raw_results = json.loads(row["results_json"] or "[]")
    return AudioGenerationJobStatus(
        job_id=str(row["id"]),
        lecture_id=str(row["lecture_id"]),
        document_id=str(row["document_id"]),
        status=row["status"],
        voice=str(row["voice"]),
        style=row["style"],
        speaking_rate=float(row["speaking_rate"]),
        total_segments=int(row["total_segments"]),
        completed_segments=int(row["completed_segments"]),
        failed_segments=int(row["failed_segments"]),
        current_segment_id=row["current_segment_id"],
        error_message=row["error_message"],
        results=[AudioJobItemResult.model_validate(item) for item in raw_results],
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


class AudioRepository:
    """SQLite persistence + path-safe disk management for segment audio assets and batch jobs."""

    def __init__(self, db_path: Path, audio_root: Path) -> None:
        self._db_path = db_path
        self._audio_root = audio_root

    def get_by_id(self, audio_id: str) -> tuple[SegmentAudioMetadata, str] | None:
        with get_connection(self._db_path) as conn:
            row = conn.execute(
                "SELECT * FROM audio_assets WHERE id = ?",
                (audio_id,),
            ).fetchone()
        if row is None:
            return None
        return _row_to_audio_metadata(row, cached=True), str(row["storage_key"])

    def find_cached_asset(
        self,
        *,
        segment_id: str,
        part: AudioSegmentPart,
        voice_config_hash: str,
    ) -> tuple[SegmentAudioMetadata, str] | None:
        with get_connection(self._db_path) as conn:
            row = conn.execute(
                """
                SELECT * FROM audio_assets
                WHERE segment_id = ? AND part = ? AND voice_config_hash = ?
                """,
                (segment_id, part, voice_config_hash),
            ).fetchone()
        if row is None:
            return None
        return _row_to_audio_metadata(row, cached=True), str(row["storage_key"])

    def list_lecture_assets(self, lecture_id: str) -> list[tuple[SegmentAudioMetadata, str]]:
        with get_connection(self._db_path) as conn:
            rows = conn.execute(
                """
                SELECT * FROM audio_assets
                WHERE lecture_id = ? AND status = 'completed'
                ORDER BY updated_at DESC
                """,
                (lecture_id,),
            ).fetchall()
        return [(_row_to_audio_metadata(row, cached=True), str(row["storage_key"])) for row in rows]

    def list_segment_assets(self, segment_id: str) -> list[tuple[SegmentAudioMetadata, str]]:
        with get_connection(self._db_path) as conn:
            rows = conn.execute(
                """
                SELECT * FROM audio_assets
                WHERE segment_id = ? AND status = 'completed'
                ORDER BY updated_at DESC
                """,
                (segment_id,),
            ).fetchall()
        return [(_row_to_audio_metadata(row, cached=True), str(row["storage_key"])) for row in rows]

    def upsert_asset(
        self,
        *,
        audio_id: str,
        document_id: str,
        lecture_id: str,
        section_id: str,
        segment_id: str,
        part: AudioSegmentPart,
        provider: str,
        voice: str,
        style: str,
        speaking_rate: float,
        audio_format: str,
        mime_type: str,
        storage_key: str,
        byte_size: int,
        duration_seconds: float,
        narration_text: str,
        narration_hash: str,
        voice_config_hash: str,
        boundaries: list | None = None,
    ) -> SegmentAudioMetadata:
        now = _utc_now_iso()
        serialized_boundaries = json.dumps(
            [
                b.model_dump() if hasattr(b, "model_dump") else dict(b)
                for b in (boundaries or [])
            ],
            ensure_ascii=False,
        )
        with get_connection(self._db_path) as conn:
            conn.execute(
                """
                INSERT INTO audio_assets (
                    id, document_id, lecture_id, section_id, segment_id, part,
                    provider, voice, style, speaking_rate, audio_format, mime_type,
                    storage_key, byte_size, duration_seconds, narration_text,
                    narration_hash, voice_config_hash, boundaries_json, status, error_message,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'completed', NULL, ?, ?)
                ON CONFLICT(segment_id, part, voice_config_hash) DO UPDATE SET
                    id = excluded.id,
                    provider = excluded.provider,
                    voice = excluded.voice,
                    style = excluded.style,
                    speaking_rate = excluded.speaking_rate,
                    audio_format = excluded.audio_format,
                    mime_type = excluded.mime_type,
                    storage_key = excluded.storage_key,
                    byte_size = excluded.byte_size,
                    duration_seconds = excluded.duration_seconds,
                    narration_text = excluded.narration_text,
                    narration_hash = excluded.narration_hash,
                    boundaries_json = excluded.boundaries_json,
                    status = 'completed',
                    error_message = NULL,
                    updated_at = excluded.updated_at
                """,
                (
                    audio_id,
                    document_id,
                    lecture_id,
                    section_id,
                    segment_id,
                    part,
                    provider,
                    voice,
                    style,
                    float(speaking_rate),
                    audio_format,
                    mime_type,
                    storage_key,
                    int(byte_size),
                    float(duration_seconds),
                    narration_text,
                    narration_hash,
                    voice_config_hash,
                    serialized_boundaries,
                    now,
                    now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM audio_assets WHERE segment_id = ? AND part = ? AND voice_config_hash = ?",
                (segment_id, part, voice_config_hash),
            ).fetchone()
            conn.commit()
        return _row_to_audio_metadata(row, cached=False)

    def delete_asset_record(self, audio_id: str) -> None:
        with get_connection(self._db_path) as conn:
            conn.execute("DELETE FROM audio_assets WHERE id = ?", (audio_id,))
            conn.commit()

    def is_file_valid(self, storage_key: str, expected_bytes: int) -> bool:
        try:
            path = resolve_safe_audio_path(self._audio_root, storage_key)
        except InvalidAudioStorageKeyError:
            return False
        if not path.exists() or not path.is_file():
            return False
        try:
            size = path.stat().st_size
        except OSError:
            return False
        return size > 0 and (expected_bytes <= 0 or size == expected_bytes)

    def delete_lecture_audio(self, *, document_id: str, lecture_id: str) -> tuple[int, int]:
        """Remove all audio DB records and audio files safely confined to the lecture directory."""
        safe_doc = _sanitize_path_component(document_id, "document_id")
        safe_lec = _sanitize_path_component(lecture_id, "lecture_id")
        with get_connection(self._db_path) as conn:
            rows = conn.execute(
                "SELECT id, storage_key FROM audio_assets WHERE lecture_id = ?",
                (lecture_id,),
            ).fetchall()
            deleted_records = len(rows)
            conn.execute("DELETE FROM audio_assets WHERE lecture_id = ?", (lecture_id,))
            conn.execute("DELETE FROM audio_generation_jobs WHERE lecture_id = ?", (lecture_id,))
            conn.commit()

        deleted_files = 0
        for row in rows:
            try:
                path = resolve_safe_audio_path(self._audio_root, str(row["storage_key"]))
                if path.exists() and path.is_file():
                    path.unlink(missing_ok=True)
                    deleted_files += 1
            except (InvalidAudioStorageKeyError, OSError):
                continue

        # Also clean empty lecture folder safely inside audio_root
        lec_dir = resolve_safe_audio_path(self._audio_root, f"{safe_doc}/{safe_lec}")
        if lec_dir.exists() and lec_dir.is_dir():
            shutil.rmtree(lec_dir, ignore_errors=True)

        return deleted_records, deleted_files

    def create_job(
        self,
        *,
        job_id: str,
        lecture_id: str,
        document_id: str,
        voice: str,
        style: str,
        speaking_rate: float,
        total_segments: int,
    ) -> AudioGenerationJobStatus:
        now = _utc_now_iso()
        with get_connection(self._db_path) as conn:
            conn.execute(
                """
                INSERT INTO audio_generation_jobs (
                    id, lecture_id, document_id, status, voice, style, speaking_rate,
                    total_segments, completed_segments, failed_segments, current_segment_id,
                    error_message, results_json, created_at, updated_at
                ) VALUES (?, ?, ?, 'running', ?, ?, ?, ?, 0, 0, NULL, NULL, '[]', ?, ?)
                """,
                (
                    job_id,
                    lecture_id,
                    document_id,
                    voice,
                    style,
                    float(speaking_rate),
                    int(total_segments),
                    now,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM audio_generation_jobs WHERE id = ?", (job_id,)).fetchone()
            conn.commit()
        return _row_to_job(row)

    def update_job(
        self,
        *,
        job_id: str,
        status: str,
        completed_segments: int,
        failed_segments: int,
        current_segment_id: str | None,
        error_message: str | None,
        results: list[AudioJobItemResult],
    ) -> AudioGenerationJobStatus:
        now = _utc_now_iso()
        serialized = json.dumps([item.model_dump() for item in results], ensure_ascii=False)
        with get_connection(self._db_path) as conn:
            conn.execute(
                """
                UPDATE audio_generation_jobs
                SET status = ?,
                    completed_segments = ?,
                    failed_segments = ?,
                    current_segment_id = ?,
                    error_message = ?,
                    results_json = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    status,
                    int(completed_segments),
                    int(failed_segments),
                    current_segment_id,
                    error_message,
                    serialized,
                    now,
                    job_id,
                ),
            )
            row = conn.execute("SELECT * FROM audio_generation_jobs WHERE id = ?", (job_id,)).fetchone()
            conn.commit()
        return _row_to_job(row)

    def get_job(self, job_id: str) -> AudioGenerationJobStatus | None:
        with get_connection(self._db_path) as conn:
            row = conn.execute("SELECT * FROM audio_generation_jobs WHERE id = ?", (job_id,)).fetchone()
        return _row_to_job(row) if row is not None else None

    def get_latest_lecture_job(self, lecture_id: str) -> AudioGenerationJobStatus | None:
        with get_connection(self._db_path) as conn:
            row = conn.execute(
                """
                SELECT * FROM audio_generation_jobs
                WHERE lecture_id = ?
                ORDER BY updated_at DESC
                LIMIT 1
                """,
                (lecture_id,),
            ).fetchone()
        return _row_to_job(row) if row is not None else None
