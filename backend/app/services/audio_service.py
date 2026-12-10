"""Day 14 AudioService: orchestrates narration preparation, TTS synthesis, caching, and batch jobs."""

from __future__ import annotations

import asyncio
import uuid
from pathlib import Path

from app.core.config import Settings
from app.core.exceptions import (
    AudioGenerationError,
    AudioNotFoundError,
    LectureNotFoundError,
    TTSTimeoutError,
    TTSUnavailableError,
)
from app.db.audio_repository import (
    AudioRepository,
    build_audio_storage_key,
    resolve_safe_audio_path,
    write_audio_bytes_atomic,
)
from app.db.lecture_repository import LectureRepository
from app.models.audio import (
    AudioCapabilitiesResponse,
    AudioGenerationJobStatus,
    AudioJobItemResult,
    LectureAudioDeleteResponse,
    LectureAudioGenerateRequest,
    LectureAudioManifestResponse,
    SegmentAudioGenerateRequest,
    SegmentAudioMetadata,
    compute_voice_config_hash,
    stable_audio_asset_id,
)
from app.models.lecture import Lecture, LectureSegment
from app.providers.tts_base import (
    NarrationStyle,
    TTSCapabilities,
    TTSProvider,
    TTSSynthesisRequest,
    TTSSynthesisResult,
    TTSVoiceInfo,
)
from app.services.narration_builder import AudioSegmentPart, prepare_segment_narration


class AudioService:
    """High-level coordinator for segment-level and whole-lecture voice synthesis."""

    def __init__(
        self,
        *,
        settings: Settings,
        tts_provider: TTSProvider,
        fallback_tts_provider: TTSProvider | None,
        lecture_repository: LectureRepository,
        audio_repository: AudioRepository,
    ) -> None:
        self._settings = settings
        self._tts_provider = tts_provider
        self._fallback_tts_provider = fallback_tts_provider
        self._lecture_repository = lecture_repository
        self._audio_repository = audio_repository
        self._segment_locks: dict[str, asyncio.Lock] = {}
        self._lecture_job_locks: dict[str, asyncio.Lock] = {}
        self._background_tasks: set[asyncio.Task[None]] = set()

    def _get_segment_lock(self, key: str) -> asyncio.Lock:
        lock = self._segment_locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            self._segment_locks[key] = lock
        return lock

    def _get_lecture_lock(self, lecture_id: str) -> asyncio.Lock:
        lock = self._lecture_job_locks.get(lecture_id)
        if lock is None:
            lock = asyncio.Lock()
            self._lecture_job_locks[lecture_id] = lock
        return lock

    def get_capabilities(self) -> AudioCapabilitiesResponse:
        primary_caps: TTSCapabilities = self._tts_provider.get_capabilities()
        voices: list[TTSVoiceInfo] = list(primary_caps.voices)
        fallback_name: str | None = None
        fallback_available = False

        if self._fallback_tts_provider is not None:
            fb_caps = self._fallback_tts_provider.get_capabilities()
            fallback_name = fb_caps.provider
            fallback_available = fb_caps.available
            if fb_caps.available:
                existing_ids = {v.voice_id for v in voices}
                for voice in fb_caps.voices:
                    if voice.voice_id not in existing_ids:
                        voices.append(voice)

        overall_available = primary_caps.available or fallback_available
        return AudioCapabilitiesResponse(
            provider=primary_caps.provider,
            fallback_provider=fallback_name,
            available=overall_available,
            supports_styles=primary_caps.supports_styles,
            supports_speed=primary_caps.supports_speed,
            supported_formats=primary_caps.supported_formats,
            default_voice=self._settings.tts_default_voice or primary_caps.default_voice,
            default_style=self._resolve_style(None),
            default_rate=self._settings.tts_default_rate,
            max_text_chars=self._settings.tts_max_text_chars,
            voices=voices,
            status_message=primary_caps.status_message,
        )

    def _resolve_style(self, requested: NarrationStyle | None) -> NarrationStyle:
        candidate = requested or self._settings.tts_default_style
        if candidate in {"calm_teacher", "clear_slow", "focused_review"}:
            return candidate  # type: ignore[return-value]
        return "calm_teacher"

    def _find_segment(
        self, lecture: Lecture, segment_id: str
    ) -> tuple[str, LectureSegment]:
        for section in lecture.sections:
            for seg in section.segments:
                if seg.id == segment_id:
                    return section.id, seg
        raise AudioNotFoundError(segment_id)

    def _pick_provider_for_voice(self, voice: str) -> tuple[TTSProvider, TTSProvider | None]:
        """Route fallback-specific voices cleanly without sending unknown voice names to primary."""
        if self._fallback_tts_provider is not None:
            fb_caps = self._fallback_tts_provider.get_capabilities()
            fb_voice_ids = {v.voice_id for v in fb_caps.voices}
            if fb_caps.available and voice in fb_voice_ids:
                return self._fallback_tts_provider, None
        return self._tts_provider, self._fallback_tts_provider

    async def _synthesize_with_fallback(
        self,
        *,
        text: str,
        voice: str,
        style: NarrationStyle,
        speaking_rate: float,
    ) -> TTSSynthesisResult:
        primary, fallback = self._pick_provider_for_voice(voice)
        synth_req = TTSSynthesisRequest(
            text=text,
            voice=voice,
            style=style,
            speaking_rate=speaking_rate,
            audio_format=self._settings.tts_audio_format,
            timeout_seconds=self._settings.tts_timeout_seconds,
        )
        try:
            return await primary.generate_audio(synth_req)
        except (TTSUnavailableError, TTSTimeoutError) as primary_err:
            if fallback is not None and fallback.get_capabilities().available:
                fb_caps = fallback.get_capabilities()
                fb_req = TTSSynthesisRequest(
                    text=text,
                    voice=fb_caps.default_voice,
                    style=style,
                    speaking_rate=speaking_rate,
                    audio_format=fb_caps.supported_formats[0] if fb_caps.supported_formats else "wav",
                    timeout_seconds=self._settings.tts_timeout_seconds,
                )
                return await fallback.generate_audio(fb_req)
            raise primary_err

    async def generate_segment_audio(
        self,
        *,
        lecture_id: str,
        segment_id: str,
        request: SegmentAudioGenerateRequest,
    ) -> SegmentAudioMetadata:
        lecture = self._lecture_repository.get_lecture(lecture_id)
        if lecture is None:
            raise LectureNotFoundError(lecture_id)

        section_id, segment = self._find_segment(lecture, segment_id)
        voice = (request.voice or self._settings.tts_default_voice).strip()
        style = self._resolve_style(request.style)
        speaking_rate = (
            float(request.speaking_rate)
            if request.speaking_rate is not None
            else float(self._settings.tts_default_rate)
        )
        part: AudioSegmentPart = request.part

        prepared = prepare_segment_narration(
            segment,
            part=part,
            max_text_chars=self._settings.tts_max_text_chars,
        )
        voice_cfg_hash = compute_voice_config_hash(
            voice=voice,
            style=style,
            speaking_rate=speaking_rate,
        )
        lock_key = f"{lecture_id}|{segment_id}|{part}|{voice_cfg_hash}"

        async with self._get_segment_lock(lock_key):
            if not request.force_regenerate:
                cached = self._audio_repository.find_cached_asset(
                    segment_id=segment.id,
                    part=part,
                    voice_config_hash=voice_cfg_hash,
                )
                if cached is not None:
                    meta, storage_key = cached
                    if (
                        meta.narration_hash == prepared.narration_hash
                        and self._audio_repository.is_file_valid(storage_key, meta.byte_size)
                    ):
                        return meta

            synth = await self._synthesize_with_fallback(
                text=prepared.narration_text,
                voice=voice,
                style=style,
                speaking_rate=speaking_rate,
            )

            audio_root = self._settings.resolve_audio_dir()
            storage_key = build_audio_storage_key(
                document_id=lecture.document_id,
                lecture_id=lecture.id,
                segment_id=segment.id,
                part=part,
                voice_config_hash=voice_cfg_hash,
                audio_format=synth.audio_format,
            )
            write_audio_bytes_atomic(audio_root, storage_key, synth.audio_bytes)

            asset_id = stable_audio_asset_id(
                lecture_id=lecture.id,
                segment_id=segment.id,
                part=part,
                voice_config_hash=voice_cfg_hash,
            )
            return self._audio_repository.upsert_asset(
                audio_id=asset_id,
                document_id=lecture.document_id,
                lecture_id=lecture.id,
                section_id=section_id,
                segment_id=segment.id,
                part=part,
                provider=synth.provider,
                voice=synth.voice,
                style=style,
                speaking_rate=speaking_rate,
                audio_format=synth.audio_format,
                mime_type=synth.mime_type,
                storage_key=storage_key,
                byte_size=synth.byte_size,
                duration_seconds=synth.duration_seconds,
                narration_text=prepared.narration_text,
                narration_hash=prepared.narration_hash,
                voice_config_hash=voice_cfg_hash,
                boundaries=synth.boundaries,
            )

    def _collect_target_items(
        self, lecture: Lecture, include_checkpoint_explanations: bool
    ) -> list[tuple[str, LectureSegment, AudioSegmentPart]]:
        items: list[tuple[str, LectureSegment, AudioSegmentPart]] = []
        for section in lecture.sections:
            for segment in section.segments:
                items.append((section.id, segment, "main"))
                if (
                    include_checkpoint_explanations
                    and segment.segment_type == "checkpoint"
                    and segment.checkpoint is not None
                ):
                    items.append((section.id, segment, "explanation"))
        return items[: self._settings.tts_lecture_max_segments_per_job]

    async def _run_lecture_job(
        self,
        *,
        job_id: str,
        lecture: Lecture,
        items: list[tuple[str, LectureSegment, AudioSegmentPart]],
        voice: str,
        style: NarrationStyle,
        speaking_rate: float,
        force_regenerate: bool,
    ) -> None:
        results: list[AudioJobItemResult] = []
        completed = 0
        failed = 0
        last_error: str | None = None

        async with self._get_lecture_lock(lecture.id):
            for _section_id, segment, part in items:
                self._audio_repository.update_job(
                    job_id=job_id,
                    status="running",
                    completed_segments=completed,
                    failed_segments=failed,
                    current_segment_id=segment.id,
                    error_message=last_error,
                    results=results,
                )
                try:
                    asset = await self.generate_segment_audio(
                        lecture_id=lecture.id,
                        segment_id=segment.id,
                        request=SegmentAudioGenerateRequest(
                            part=part,
                            voice=voice,
                            style=style,
                            speaking_rate=speaking_rate,
                            force_regenerate=force_regenerate,
                        ),
                    )
                    completed += 1
                    results.append(
                        AudioJobItemResult(
                            segment_id=segment.id,
                            part=part,
                            status="cached" if asset.cached else "completed",
                            audio_id=asset.audio_id,
                        )
                    )
                except Exception as exc:
                    failed += 1
                    err_msg = getattr(exc, "detail", None) or str(exc) or "Audio generation failed"
                    last_error = err_msg[:240]
                    results.append(
                        AudioJobItemResult(
                            segment_id=segment.id,
                            part=part,
                            status="failed",
                            error_message=last_error,
                        )
                    )

            if failed == 0:
                final_status = "completed"
            elif completed > 0:
                final_status = "partially_completed"
            else:
                final_status = "failed"

            self._audio_repository.update_job(
                job_id=job_id,
                status=final_status,
                completed_segments=completed,
                failed_segments=failed,
                current_segment_id=None,
                error_message=last_error,
                results=results,
            )

    async def start_lecture_audio_generation(
        self,
        *,
        lecture_id: str,
        request: LectureAudioGenerateRequest,
        wait: bool = False,
    ) -> AudioGenerationJobStatus:
        lecture = self._lecture_repository.get_lecture(lecture_id)
        if lecture is None:
            raise LectureNotFoundError(lecture_id)

        caps = self.get_capabilities()
        if not caps.available:
            raise TTSUnavailableError(caps.status_message)

        items = self._collect_target_items(lecture, request.include_checkpoint_explanations)
        if not items:
            raise AudioGenerationError("Lecture contains no teachable segments to narrate.", status_code=422)

        voice = (request.voice or self._settings.tts_default_voice).strip()
        style = self._resolve_style(request.style)
        speaking_rate = (
            float(request.speaking_rate)
            if request.speaking_rate is not None
            else float(self._settings.tts_default_rate)
        )

        # Reuse running job cleanly if one is already in flight for this lecture
        latest = self._audio_repository.get_latest_lecture_job(lecture.id)
        if (
            latest is not None
            and latest.status == "running"
            and not wait
        ):
            return latest

        job_id = f"audjob_{uuid.uuid4().hex[:16]}"
        job = self._audio_repository.create_job(
            job_id=job_id,
            lecture_id=lecture.id,
            document_id=lecture.document_id,
            voice=voice,
            style=style,
            speaking_rate=speaking_rate,
            total_segments=len(items),
        )

        if wait:
            await self._run_lecture_job(
                job_id=job_id,
                lecture=lecture,
                items=items,
                voice=voice,
                style=style,
                speaking_rate=speaking_rate,
                force_regenerate=request.force_regenerate,
            )
            finished = self._audio_repository.get_job(job_id)
            assert finished is not None
            return finished

        task = asyncio.create_task(
            self._run_lecture_job(
                job_id=job_id,
                lecture=lecture,
                items=items,
                voice=voice,
                style=style,
                speaking_rate=speaking_rate,
                force_regenerate=request.force_regenerate,
            )
        )
        self._background_tasks.add(task)
        task.add_done_callback(self._background_tasks.discard)
        return job

    def get_job_status(self, job_id: str) -> AudioGenerationJobStatus:
        job = self._audio_repository.get_job(job_id)
        if job is None:
            raise AudioNotFoundError(job_id)
        return job

    def get_lecture_audio_manifest(
        self,
        *,
        lecture_id: str,
        voice: str | None = None,
        style: NarrationStyle | None = None,
        speaking_rate: float | None = None,
    ) -> LectureAudioManifestResponse:
        lecture = self._lecture_repository.get_lecture(lecture_id)
        if lecture is None:
            raise LectureNotFoundError(lecture_id)

        raw_assets = self._audio_repository.list_lecture_assets(lecture.id)
        valid_assets: list[SegmentAudioMetadata] = []
        target_cfg_hash: str | None = None
        if voice is not None or style is not None or speaking_rate is not None:
            target_cfg_hash = compute_voice_config_hash(
                voice=(voice or self._settings.tts_default_voice).strip(),
                style=self._resolve_style(style),
                speaking_rate=(
                    float(speaking_rate)
                    if speaking_rate is not None
                    else float(self._settings.tts_default_rate)
                ),
            )

        for meta, storage_key in raw_assets:
            if not self._audio_repository.is_file_valid(storage_key, meta.byte_size):
                self._audio_repository.delete_asset_record(meta.audio_id)
                continue
            if target_cfg_hash is not None and meta.voice_config_hash != target_cfg_hash:
                continue
            valid_assets.append(meta)

        segment_ids = [seg.id for sec in lecture.sections for seg in sec.segments]
        ready_main_ids = {asset.segment_id for asset in valid_assets if asset.part == "main"}
        total_duration = round(
            sum(asset.duration_seconds for asset in valid_assets if asset.part == "main"),
            2,
        )

        return LectureAudioManifestResponse(
            lecture_id=lecture.id,
            document_id=lecture.document_id,
            total_segments=len(segment_ids),
            ready_main_segments=len(ready_main_ids),
            total_duration_seconds=total_duration,
            provider_available=self.get_capabilities().available,
            assets=valid_assets,
            latest_job=self._audio_repository.get_latest_lecture_job(lecture.id),
        )

    def get_segment_audio_list(
        self, *, lecture_id: str, segment_id: str
    ) -> list[SegmentAudioMetadata]:
        lecture = self._lecture_repository.get_lecture(lecture_id)
        if lecture is None:
            raise LectureNotFoundError(lecture_id)
        self._find_segment(lecture, segment_id)

        raw_assets = self._audio_repository.list_segment_assets(segment_id)
        valid: list[SegmentAudioMetadata] = []
        for meta, storage_key in raw_assets:
            if meta.lecture_id != lecture.id:
                continue
            if not self._audio_repository.is_file_valid(storage_key, meta.byte_size):
                self._audio_repository.delete_asset_record(meta.audio_id)
                continue
            valid.append(meta)
        return valid

    def delete_lecture_audio(self, lecture_id: str) -> LectureAudioDeleteResponse:
        lecture = self._lecture_repository.get_lecture(lecture_id)
        if lecture is None:
            raise LectureNotFoundError(lecture_id)

        deleted_records, deleted_files = self._audio_repository.delete_lecture_audio(
            document_id=lecture.document_id,
            lecture_id=lecture.id,
        )
        return LectureAudioDeleteResponse(
            lecture_id=lecture.id,
            deleted_records=deleted_records,
            deleted_files=deleted_files,
        )

    def resolve_stream_target(self, audio_id: str) -> tuple[SegmentAudioMetadata, Path]:
        record = self._audio_repository.get_by_id(audio_id)
        if record is None:
            raise AudioNotFoundError(audio_id)
        meta, storage_key = record
        target = resolve_safe_audio_path(self._settings.resolve_audio_dir(), storage_key)
        if not target.exists() or not target.is_file() or target.stat().st_size <= 0:
            self._audio_repository.delete_asset_record(meta.audio_id)
            raise AudioNotFoundError(audio_id)
        return meta, target

    async def shutdown(self) -> None:
        """Cancel any in-flight background audio tasks cleanly during app shutdown."""
        tasks = list(self._background_tasks)
        for task in tasks:
            if not task.done():
                task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
