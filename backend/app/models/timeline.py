"""Strict validated Pydantic schemas for Day 15 Audio & Whiteboard Synchronization."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.models.lesson import SourceReference, assert_safe_text

TeachingCueType = Literal[
    "narration",
    "reveal_text",
    "highlight_equation",
    "show_equation",
    "highlight_visual",
    "show_visual",
    "focus_component",
    "show_annotation",
    "reveal_derivation_step",
    "checkpoint_pause",
    "section_transition",
    "summary",
]

PRIMARY_SEQUENCE_CUES: set[str] = {
    "narration",
    "reveal_text",
    "show_equation",
    "show_visual",
    "reveal_derivation_step",
    "checkpoint_pause",
    "section_transition",
    "summary",
}

OVERLAY_HIGHLIGHT_CUES: set[str] = {
    "highlight_equation",
    "highlight_visual",
    "focus_component",
    "show_annotation",
}

TimelineAlignmentMethod = Literal[
    "provider_sentence_boundary",
    "provider_word_boundary",
    "estimated_proportional",
    "static_fallback",
]

TimelineConfidence = Literal["high", "moderate", "estimated"]
TimelineSyncStatus = Literal["synced", "estimated", "missing_audio", "stale"]
SyncClassroomMode = Literal["synchronized", "manual"]

CueTargetKind = Literal[
    "segment",
    "paragraph",
    "key_point",
    "equation",
    "derivation_step",
    "worked_example_step",
    "visual",
    "visual_component",
    "checkpoint",
    "summary",
]


class CueContentReference(BaseModel):
    """Validated reference linking a teaching cue to concrete lecture/visual elements."""

    target_kind: CueTargetKind
    target_id: str | None = Field(default=None, max_length=120)
    target_index: int | None = Field(default=None, ge=0)
    visual_id: str | None = Field(default=None, max_length=120)
    component_ids: list[str] = Field(default_factory=list, max_length=24)
    annotation_text: str | None = Field(default=None, max_length=320)

    @model_validator(mode="after")
    def validate_safety(self) -> "CueContentReference":
        if self.annotation_text:
            assert_safe_text(self.annotation_text, "cue.annotation_text")
        return self


class TeachingCue(BaseModel):
    """Single deterministic event along a segment's audio-synchronized timeline."""

    cue_id: str = Field(..., min_length=1, max_length=120)
    segment_id: str = Field(..., min_length=1, max_length=120)
    sequence_number: int = Field(..., ge=0)
    start_ms: int = Field(..., ge=0)
    end_ms: int = Field(..., gt=0)
    cue_type: TeachingCueType
    content_ref: CueContentReference
    narration_text: str | None = Field(default=None, max_length=2000)
    source_ref: SourceReference | None = None

    @model_validator(mode="after")
    def validate_timestamps(self) -> "TeachingCue":
        if self.start_ms < 0:
            raise ValueError("TeachingCue start_ms cannot be negative.")
        if self.end_ms <= self.start_ms:
            raise ValueError(
                f"TeachingCue '{self.cue_id}' end_ms ({self.end_ms}) must exceed start_ms ({self.start_ms})."
            )
        if self.narration_text:
            assert_safe_text(self.narration_text, "cue.narration_text")
        return self


class TeachingTimeline(BaseModel):
    """Complete ordered synchronization timeline for one lecture segment."""

    timeline_id: str = Field(..., min_length=1, max_length=120)
    lecture_id: str = Field(..., min_length=1, max_length=120)
    segment_id: str = Field(..., min_length=1, max_length=120)
    audio_asset_id: str | None = Field(default=None, max_length=120)
    duration_ms: int = Field(..., gt=0)
    timeline_version: str = Field(default="1.0", min_length=1, max_length=16)
    synchronization_status: TimelineSyncStatus = "synced"
    alignment_method: TimelineAlignmentMethod
    alignment_confidence: TimelineConfidence
    alignment_note: str = Field(default="", max_length=320)
    source_signature: str = Field(..., min_length=8, max_length=64)
    ordered_cues: list[TeachingCue] = Field(default_factory=list)
    cached: bool = False
    created_at: str = ""
    updated_at: str = ""

    @model_validator(mode="after")
    def validate_timeline_integrity(self) -> "TeachingTimeline":
        prev_start = -1
        prev_primary_end = -1
        for idx, cue in enumerate(self.ordered_cues):
            if cue.segment_id != self.segment_id:
                raise ValueError(
                    f"Cue '{cue.cue_id}' segment_id '{cue.segment_id}' does not match timeline '{self.segment_id}'."
                )
            if cue.sequence_number != idx:
                raise ValueError(
                    f"Cue '{cue.cue_id}' sequence_number={cue.sequence_number} does not match expected index {idx}."
                )
            if cue.end_ms > self.duration_ms:
                raise ValueError(
                    f"Cue '{cue.cue_id}' end_ms ({cue.end_ms}) exceeds audio duration_ms ({self.duration_ms})."
                )
            if cue.start_ms < prev_start:
                raise ValueError(
                    f"Cue '{cue.cue_id}' start_ms ({cue.start_ms}) is out of order (< {prev_start})."
                )
            if cue.cue_type in PRIMARY_SEQUENCE_CUES:
                if cue.start_ms < prev_primary_end:
                    raise ValueError(
                        f"Primary sequence cue '{cue.cue_id}' ({cue.start_ms}ms) overlaps previous primary cue ending at {prev_primary_end}ms."
                    )
                prev_primary_end = cue.end_ms
            prev_start = cue.start_ms
        return self


class TimelineGenerateRequest(BaseModel):
    """Request options for generating or refreshing segment/lecture timelines."""

    voice: str | None = Field(default=None, max_length=120)
    style: str | None = Field(default=None, max_length=40)
    speaking_rate: float | None = Field(default=None, ge=0.5, le=2.0)
    force_regenerate: bool = False
    refresh_audio_boundaries: bool = False


class SyncProgressState(BaseModel):
    """Persistent synchronized classroom playback state for reload/resume."""

    lecture_id: str
    current_segment_id: str | None = None
    playback_position_ms: int = Field(default=0, ge=0)
    active_cue_id: str | None = None
    completed_segment_ids: list[str] = Field(default_factory=list)
    sync_mode: SyncClassroomMode = "synchronized"
    updated_at: str = ""


class SyncProgressUpdateRequest(BaseModel):
    """PATCH payload updating synchronized classroom progress safely."""

    current_segment_id: str | None = None
    playback_position_ms: int | None = Field(default=None, ge=0, le=3_600_000)
    active_cue_id: str | None = Field(default=None, max_length=120)
    completed_segment_id: str | None = None
    mark_segment_complete: bool = True
    sync_mode: SyncClassroomMode | None = None


class TimelineJobItemResult(BaseModel):
    segment_id: str
    timeline_id: str | None = None
    status: Literal["completed", "cached", "failed"]
    alignment_method: TimelineAlignmentMethod | None = None
    error_message: str | None = None


class TimelineGenerationJobStatus(BaseModel):
    job_id: str
    lecture_id: str
    document_id: str
    status: Literal["completed", "partially_completed", "failed"]
    total_segments: int
    completed_segments: int
    failed_segments: int
    error_message: str | None = None
    results: list[TimelineJobItemResult] = Field(default_factory=list)
    created_at: str
    updated_at: str


class LectureTimelineBundleResponse(BaseModel):
    """Full synchronized classroom bundle for a lecture."""

    lecture_id: str
    document_id: str
    timelines: list[TeachingTimeline] = Field(default_factory=list)
    sync_progress: SyncProgressState
    latest_job: TimelineGenerationJobStatus | None = None
