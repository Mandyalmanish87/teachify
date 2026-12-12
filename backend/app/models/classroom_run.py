"""Pydantic v2 models and explicit state machine transitions for Day 2 Classroom Generation Runs."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from app.core.exceptions import InvalidRunTransitionError
from app.models.classroom_scene import (
    CLASSROOM_SCENE_SCHEMA_VERSION,
    ClassroomScene,
    ClassroomSceneType,
)
from app.models.lesson import assert_safe_strings, assert_safe_text

ClassroomRunStatus = Literal[
    "queued",
    "analyzing",
    "outlining",
    "awaiting_outline_confirmation",
    "generating",
    "paused",
    "completed",
    "failed",
    "cancelled",
]

ClassroomDeckStatus = Literal[
    "draft",
    "outlining",
    "awaiting_outline_confirmation",
    "generating",
    "paused",
    "completed",
    "partial",
    "failed",
    "cancelled",
]

ClassroomSceneGenStatus = Literal["pending", "completed", "failed"]

TERMINAL_RUN_STATUSES: frozenset[str] = frozenset({"completed", "cancelled"})
ACTIVE_RUN_STATUSES: frozenset[str] = frozenset({"queued", "analyzing", "outlining", "generating"})
RESUMABLE_RUN_STATUSES: frozenset[str] = frozenset({"paused", "failed"})

ALLOWED_RUN_TRANSITIONS: dict[str, frozenset[str]] = {
    "queued": frozenset({"analyzing", "paused", "failed", "cancelled"}),
    "analyzing": frozenset({"outlining", "paused", "failed", "cancelled"}),
    "outlining": frozenset({"awaiting_outline_confirmation", "paused", "failed", "cancelled"}),
    "awaiting_outline_confirmation": frozenset({"generating", "paused", "cancelled"}),
    "generating": frozenset({"completed", "paused", "failed", "cancelled"}),
    "paused": frozenset(
        {"queued", "analyzing", "outlining", "awaiting_outline_confirmation", "generating", "cancelled"}
    ),
    "failed": frozenset({"queued", "analyzing", "outlining", "generating", "cancelled"}),
    "completed": frozenset(),
    "cancelled": frozenset(),
}

_SENSITIVE_KEY_RE = re.compile(
    r"(?:api[_-]?key|secret|password|token|authorization|cookie|credential)",
    re.IGNORECASE,
)


def assert_valid_run_transition(current_status: str, target_status: str) -> None:
    """Enforce explicit classroom generation state machine transitions."""
    allowed = ALLOWED_RUN_TRANSITIONS.get(current_status)
    if allowed is None or target_status not in allowed:
        raise InvalidRunTransitionError(current_status, target_status)


def sanitize_event_payload(value: Any) -> Any:
    """Scrub sensitive credential keys before persisting or emitting run events."""
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for k, v in value.items():
            key_str = str(k)
            if _SENSITIVE_KEY_RE.search(key_str):
                continue
            cleaned[key_str] = sanitize_event_payload(v)
        return cleaned
    if isinstance(value, list):
        return [sanitize_event_payload(item) for item in value]
    return value


class ClassroomOutlineItem(BaseModel):
    """Single editable item in a proposed or confirmed classroom teaching outline."""

    outline_id: str = Field(min_length=2, max_length=64)
    position: int = Field(ge=0)
    title: str = Field(min_length=1, max_length=180)
    scene_type: ClassroomSceneType = "lecture_slide"
    learning_objective: str = Field(min_length=1, max_length=400)
    key_concepts: list[str] = Field(default_factory=list, max_length=12)
    source_pages: list[int] = Field(default_factory=list, max_length=24)
    estimated_duration_seconds: int = Field(default=90, ge=15, le=1200)
    teacher_guidance: str = Field(default="", max_length=400)

    @model_validator(mode="after")
    def validate_fields(self) -> "ClassroomOutlineItem":
        assert_safe_text(self.title, "outline_item.title")
        assert_safe_text(self.learning_objective, "outline_item.learning_objective")
        assert_safe_strings(self.key_concepts, "outline_item.key_concepts")
        assert_safe_text(self.teacher_guidance, "outline_item.teacher_guidance")
        self.source_pages = sorted({p for p in self.source_pages if isinstance(p, int) and p >= 1})
        return self


class TeacherPreparationPlan(BaseModel):
    """Internal pedagogical blueprint built before proposing/generating scenes."""

    subject: str = Field(default="", max_length=120)
    learning_objectives: list[str] = Field(default_factory=list, max_length=10)
    prerequisites: list[str] = Field(default_factory=list, max_length=8)
    concept_dependencies: list[str] = Field(default_factory=list, max_length=12)
    teaching_order: list[str] = Field(default_factory=list, max_length=12)
    difficult_concepts: list[str] = Field(default_factory=list, max_length=8)
    likely_misconceptions: list[str] = Field(default_factory=list, max_length=8)
    worked_examples_plan: list[str] = Field(default_factory=list, max_length=6)
    required_diagrams: list[str] = Field(default_factory=list, max_length=6)
    interactive_opportunities: list[str] = Field(default_factory=list, max_length=6)
    assessment_objectives: list[str] = Field(default_factory=list, max_length=8)
    source_limitations: list[str] = Field(default_factory=list, max_length=6)

    @model_validator(mode="after")
    def validate_safety(self) -> "TeacherPreparationPlan":
        assert_safe_text(self.subject, "teacher_plan.subject")
        assert_safe_strings(self.learning_objectives, "teacher_plan.learning_objectives")
        assert_safe_strings(self.prerequisites, "teacher_plan.prerequisites")
        assert_safe_strings(self.concept_dependencies, "teacher_plan.concept_dependencies")
        assert_safe_strings(self.teaching_order, "teacher_plan.teaching_order")
        assert_safe_strings(self.difficult_concepts, "teacher_plan.difficult_concepts")
        assert_safe_strings(self.likely_misconceptions, "teacher_plan.likely_misconceptions")
        assert_safe_strings(self.worked_examples_plan, "teacher_plan.worked_examples_plan")
        assert_safe_strings(self.required_diagrams, "teacher_plan.required_diagrams")
        assert_safe_strings(self.interactive_opportunities, "teacher_plan.interactive_opportunities")
        assert_safe_strings(self.assessment_objectives, "teacher_plan.assessment_objectives")
        assert_safe_strings(self.source_limitations, "teacher_plan.source_limitations")
        return self


class ClassroomRunPreferences(BaseModel):
    """Learner preferences and internal teacher prep plan persisted with the run and deck."""

    learning_goal: str = Field(default="", max_length=400)
    target_depth: Literal["intuitive", "balanced", "rigorous", "exam_prep"] = "balanced"
    include_simulations: bool = True
    include_discussions: bool = True
    max_scenes: int = Field(default=5, ge=2, le=10)
    teacher_plan: TeacherPreparationPlan | None = None

    @model_validator(mode="after")
    def validate_safety(self) -> "ClassroomRunPreferences":
        assert_safe_text(self.learning_goal, "preferences.learning_goal")
        return self


class ClassroomRunCreateRequest(BaseModel):
    """Payload to initiate a persistent classroom generation run."""

    document_id: str = Field(min_length=1, max_length=120)
    title: str = Field(default="", max_length=180)
    learning_goal: str = Field(default="", max_length=400)
    target_depth: Literal["intuitive", "balanced", "rigorous", "exam_prep"] = "balanced"
    include_simulations: bool = True
    include_discussions: bool = True
    max_scenes: int = Field(default=5, ge=2, le=10)
    idempotency_key: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def validate_safety(self) -> "ClassroomRunCreateRequest":
        assert_safe_text(self.title, "run.title")
        assert_safe_text(self.learning_goal, "run.learning_goal")
        if self.idempotency_key is not None:
            stripped = self.idempotency_key.strip()
            self.idempotency_key = stripped or None
        return self

    def compute_request_signature(self) -> str:
        payload = {
            "document_id": self.document_id,
            "title": self.title.strip(),
            "learning_goal": self.learning_goal.strip(),
            "target_depth": self.target_depth,
            "include_simulations": self.include_simulations,
            "include_discussions": self.include_discussions,
            "max_scenes": self.max_scenes,
        }
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()[:24]


class OutlineConfirmRequest(BaseModel):
    """Student-reviewed and optionally edited teaching outline confirmation."""

    title: str | None = Field(default=None, max_length=180)
    description: str | None = Field(default=None, max_length=600)
    outline: list[ClassroomOutlineItem] = Field(min_length=1, max_length=12)

    @model_validator(mode="after")
    def normalize_and_validate(self) -> "OutlineConfirmRequest":
        if self.title is not None:
            assert_safe_text(self.title, "confirm.title")
            self.title = self.title.strip() or None
        if self.description is not None:
            assert_safe_text(self.description, "confirm.description")
            self.description = self.description.strip()
        seen_ids: set[str] = set()
        normalized: list[ClassroomOutlineItem] = []
        for idx, item in enumerate(self.outline):
            if item.outline_id in seen_ids:
                raise ValueError(f"Duplicate outline_id '{item.outline_id}' in outline confirmation.")
            seen_ids.add(item.outline_id)
            normalized.append(item.model_copy(update={"position": idx}))
        self.outline = normalized
        return self


class ClassroomRunResponse(BaseModel):
    """Status, outline, and checkpoint summary for a classroom generation run."""

    id: str
    deck_id: str
    document_id: str
    document_title: str = ""
    deck_title: str = ""
    status: ClassroomRunStatus
    current_stage: str
    resume_stage: str = "analyzing"
    progress: int = Field(ge=0, le=100)
    total_scenes: int = Field(default=0, ge=0)
    completed_scenes: int = Field(default=0, ge=0)
    failed_scenes: int = Field(default=0, ge=0)
    outline: list[ClassroomOutlineItem] = Field(default_factory=list)
    preferences: ClassroomRunPreferences = Field(default_factory=ClassroomRunPreferences)
    teacher_plan: TeacherPreparationPlan | None = None
    error_code: str = ""
    error_message: str = ""
    retry_count: int = Field(default=0, ge=0)
    resumable: bool = False
    deduplicated: bool = False
    created_at: str
    updated_at: str
    completed_at: str | None = None


class ClassroomRunEvent(BaseModel):
    """Ordered, persisted event emitted by a classroom generation run."""

    id: str
    run_id: str
    sequence_number: int = Field(ge=1)
    event_type: str
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class ClassroomRunEventsResponse(BaseModel):
    """Ordered event list response supporting polling and reconnection catch-up."""

    run_id: str
    status: ClassroomRunStatus
    last_sequence_number: int = 0
    events: list[ClassroomRunEvent] = Field(default_factory=list)


class ClassroomSceneRecordMeta(BaseModel):
    """Per-scene generation status metadata stored alongside serialized ClassroomScene JSON."""

    id: str
    deck_id: str
    position: int
    scene_type: ClassroomSceneType
    generation_status: ClassroomSceneGenStatus
    error_message: str = ""
    created_at: str
    updated_at: str


class ClassroomDeckDetailResponse(BaseModel):
    """Completed or partial persisted classroom deck metadata and outline."""

    id: str
    document_id: str
    document_title: str = ""
    title: str
    description: str = ""
    subject: str = ""
    target_depth: Literal["intuitive", "balanced", "rigorous", "exam_prep"] = "balanced"
    status: ClassroomDeckStatus
    schema_version: str = CLASSROOM_SCENE_SCHEMA_VERSION
    outline: list[ClassroomOutlineItem] = Field(default_factory=list)
    teacher_plan: TeacherPreparationPlan | None = None
    total_scenes: int = 0
    completed_scenes: int = 0
    failed_scenes: int = 0
    latest_run_id: str | None = None
    created_at: str
    updated_at: str


class ClassroomDeckScenesResponse(BaseModel):
    """Ordered validated scenes for a classroom deck, preserving completed checkpoints."""

    deck_id: str
    document_id: str
    status: ClassroomDeckStatus
    schema_version: str = CLASSROOM_SCENE_SCHEMA_VERSION
    total_scenes: int = 0
    completed_scenes: int = 0
    failed_scenes: int = 0
    scenes: list[ClassroomScene] = Field(default_factory=list)
    scene_records: list[ClassroomSceneRecordMeta] = Field(default_factory=list)
