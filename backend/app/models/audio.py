"""Pydantic API and storage schemas for Day 14 Voice Generation Engine."""

from __future__ import annotations

import hashlib
from typing import Literal

from pydantic import BaseModel, Field

from app.providers.tts_base import NarrationStyle, TTSBoundaryEvent, TTSVoiceInfo
from app.services.narration_builder import AudioSegmentPart

AudioStatus = Literal["pending", "running", "generating", "completed", "partially_completed", "failed"]


def compute_voice_config_hash(*, voice: str, style: str, speaking_rate: float) -> str:
    """Deterministic cache key hash for voice synthesis settings."""
    payload = f"{voice.strip()}|{style.strip()}|{round(speaking_rate, 2):.2f}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def stable_audio_asset_id(
    *,
    lecture_id: str,
    segment_id: str,
    part: AudioSegmentPart,
    voice_config_hash: str,
) -> str:
    digest = hashlib.sha1(
        f"{lecture_id}|{segment_id}|{part}|{voice_config_hash}".encode("utf-8")
    ).hexdigest()[:16]
    return f"aud_{digest}"


class AudioCapabilitiesResponse(BaseModel):
    """Frontend-safe TTS capabilities response (no API keys or server file paths)."""

    provider: str
    fallback_provider: str | None = None
    available: bool
    supports_styles: bool = True
    supports_speed: bool = True
    supported_formats: list[str] = Field(default_factory=list)
    default_voice: str
    default_style: NarrationStyle = "calm_teacher"
    default_rate: float = 1.0
    max_text_chars: int = 4000
    voices: list[TTSVoiceInfo] = Field(default_factory=list)
    status_message: str


class SegmentAudioGenerateRequest(BaseModel):
    """Request payload for generating or fetching cached audio for one segment."""

    part: AudioSegmentPart = "main"
    voice: str | None = Field(default=None, max_length=120)
    style: NarrationStyle | None = None
    speaking_rate: float | None = Field(default=None, ge=0.5, le=2.0)
    force_regenerate: bool = False


class LectureAudioGenerateRequest(BaseModel):
    """Request payload for sequential whole-lecture audio generation."""

    voice: str | None = Field(default=None, max_length=120)
    style: NarrationStyle | None = None
    speaking_rate: float | None = Field(default=None, ge=0.5, le=2.0)
    force_regenerate: bool = False
    include_checkpoint_explanations: bool = False


class SegmentAudioMetadata(BaseModel):
    """Client-safe audio metadata record (never exposes raw filesystem paths)."""

    audio_id: str
    document_id: str
    lecture_id: str
    section_id: str
    segment_id: str
    part: AudioSegmentPart = "main"
    provider: str
    voice: str
    style: NarrationStyle
    speaking_rate: float
    audio_format: str
    mime_type: str
    byte_size: int
    duration_seconds: float
    narration_text: str
    narration_hash: str
    voice_config_hash: str
    status: Literal["completed", "failed"] = "completed"
    error_message: str | None = None
    audio_url: str
    cached: bool = False
    boundaries: list[TTSBoundaryEvent] = Field(default_factory=list)
    created_at: str
    updated_at: str


class LectureAudioSegmentEntry(BaseModel):
    """Segment audio summary inside lecture audio overview."""

    segment_id: str
    section_id: str
    part: AudioSegmentPart = "main"
    has_audio: bool
    audio: SegmentAudioMetadata | None = None


class AudioJobItemResult(BaseModel):
    """Per-segment outcome recorded inside a batch lecture audio job."""

    segment_id: str
    part: AudioSegmentPart = "main"
    status: Literal["completed", "cached", "failed"]
    audio_id: str | None = None
    error_message: str | None = None


class AudioGenerationJobStatus(BaseModel):
    """Persistent job status for whole-lecture speech synthesis."""

    job_id: str
    lecture_id: str
    document_id: str
    status: AudioStatus
    voice: str
    style: NarrationStyle
    speaking_rate: float
    total_segments: int
    completed_segments: int
    failed_segments: int
    current_segment_id: str | None = None
    error_message: str | None = None
    results: list[AudioJobItemResult] = Field(default_factory=list)
    created_at: str
    updated_at: str


class LectureAudioManifestResponse(BaseModel):
    """Audio availability manifest for a complete lecture."""

    lecture_id: str
    document_id: str
    total_segments: int
    ready_main_segments: int
    total_duration_seconds: float
    provider_available: bool
    assets: list[SegmentAudioMetadata] = Field(default_factory=list)
    latest_job: AudioGenerationJobStatus | None = None


class LectureAudioDeleteResponse(BaseModel):
    """Summary returned when deleting cached audio for a lecture."""

    lecture_id: str
    deleted_records: int
    deleted_files: int
    status: Literal["deleted"] = "deleted"
