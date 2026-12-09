"""Pydantic schemas and strict pedagogical/reference validators for Day 7 Curriculum Planner."""

import hashlib
import json
import re
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.core.exceptions import AIInvalidResponseError
from app.models.knowledge import (
    DocumentKnowledgeResponse,
    PrerequisiteEdge,
    validate_prerequisite_dag,
)
from app.models.lesson import assert_safe_strings, assert_safe_text

CURRENT_PLANNER_VERSION = "1.0"

CurriculumDifficulty = Literal["beginner", "intermediate", "advanced"]
CurriculumStatus = Literal["draft", "ready", "partially_completed", "failed"]
CurriculumDepth = Literal["beginner_friendly", "standard", "detailed_mastery"]
CurriculumFocus = Literal["balanced", "concept_first", "exam_oriented"]
CurriculumLength = Literal["short", "standard", "long"]


def stable_curriculum_id(prefix: str, document_id: str, *parts: str) -> str:
    """Create a deterministic identifier scoped cleanly to document/request."""
    normalized = "|".join(re.sub(r"\s+", " ", part.strip().lower()) for part in parts if part.strip())
    digest = hashlib.sha1(f"{document_id}|{prefix}|{normalized}".encode("utf-8")).hexdigest()[:16]
    return f"{prefix}_{digest}"


class CurriculumPreferences(BaseModel):
    """Compact learner customization shaping sequence, grouping, and depth."""

    depth: CurriculumDepth = "standard"
    focus: CurriculumFocus = "balanced"
    lesson_length: CurriculumLength = "standard"
    study_time_minutes: int | None = Field(default=None, ge=15, le=1200)


def compute_curriculum_signature(document_id: str, prefs: CurriculumPreferences) -> str:
    """Create a canonical request signature for deduplicating/caching curriculum runs."""
    canonical = {
        "document_id": document_id,
        "planner_version": CURRENT_PLANNER_VERSION,
        "depth": prefs.depth,
        "focus": prefs.focus,
        "lesson_length": prefs.lesson_length,
        "study_time_minutes": prefs.study_time_minutes,
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


class LessonCheckpoint(BaseModel):
    """Grounded understanding checkpoint anchored to real topics within the lesson."""

    id: str = Field(min_length=1)
    question: str = Field(min_length=1)
    expected_learning_outcome: str = Field(min_length=1)
    topic_ids: list[str] = Field(min_length=1)
    difficulty: CurriculumDifficulty = "intermediate"

    @model_validator(mode="after")
    def validate_safety(self) -> "LessonCheckpoint":
        assert_safe_text(self.question, "checkpoint.question")
        assert_safe_text(self.expected_learning_outcome, "checkpoint.expected_learning_outcome")
        return self


class CurriculumTeachingStrategy(BaseModel):
    """Concise instructional approach adapted to topic characteristics and learner preferences."""

    approach: str = Field(min_length=1)
    rationale: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_safety(self) -> "CurriculumTeachingStrategy":
        assert_safe_text(self.approach, "teaching_strategy.approach")
        assert_safe_text(self.rationale, "teaching_strategy.rationale")
        return self


class CurriculumLesson(BaseModel):
    """Single pedagogically cohesive lesson grounded strictly in Day 6 knowledge entities."""

    id: str = Field(min_length=1)
    curriculum_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    short_description: str = Field(min_length=1)
    detailed_description: str = Field(min_length=1)
    order_index: int = Field(ge=0)
    difficulty: CurriculumDifficulty = "intermediate"
    estimated_minutes: int = Field(ge=5, le=240)
    chapter_ids: list[str] = Field(min_length=1)
    topic_ids: list[str] = Field(min_length=1)
    concept_ids: list[str] = Field(default_factory=list)
    equation_ids: list[str] = Field(default_factory=list)
    learning_objectives: list[str] = Field(min_length=1)
    prerequisites: list[PrerequisiteEdge] = Field(default_factory=list)
    source_pages: list[int] = Field(min_length=1)
    checkpoints: list[LessonCheckpoint] = Field(min_length=1)
    teaching_strategy: CurriculumTeachingStrategy

    @model_validator(mode="after")
    def validate_fields(self) -> "CurriculumLesson":
        assert_safe_text(self.title, "lesson.title")
        assert_safe_text(self.short_description, "lesson.short_description")
        assert_safe_text(self.detailed_description, "lesson.detailed_description")
        assert_safe_strings(self.learning_objectives, "lesson.learning_objectives")
        return self


class Curriculum(BaseModel):
    """Validated dependency-ordered curriculum synthesized from Day 6 document knowledge."""

    id: str = Field(min_length=1)
    document_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    subject: str = Field(min_length=1)
    learning_level: str | None = None
    total_lessons: int = Field(ge=1)
    estimated_total_minutes: int = Field(ge=5)
    learning_objectives: list[str] = Field(min_length=1)
    sequence_rationale: str = Field(min_length=1)
    status: CurriculumStatus = "ready"
    preferences: CurriculumPreferences = Field(default_factory=CurriculumPreferences)
    lessons: list[CurriculumLesson] = Field(min_length=1)
    planner_version: str = CURRENT_PLANNER_VERSION
    knowledge_version: str = "1.0"
    provider: str = ""
    model: str = ""
    created_at: str = ""
    updated_at: str = ""
    reused_cached: bool = False

    @model_validator(mode="after")
    def validate_totals(self) -> "Curriculum":
        assert_safe_text(self.title, "curriculum.title")
        assert_safe_text(self.description, "curriculum.description")
        assert_safe_text(self.subject, "curriculum.subject")
        assert_safe_text(self.sequence_rationale, "curriculum.sequence_rationale")
        assert_safe_strings(self.learning_objectives, "curriculum.learning_objectives")
        if self.total_lessons != len(self.lessons):
            raise ValueError(
                f"total_lessons ({self.total_lessons}) does not match len(lessons) ({len(self.lessons)})."
            )
        actual_sum = sum(lesson.estimated_minutes for lesson in self.lessons)
        if self.estimated_total_minutes != actual_sum:
            raise ValueError(
                f"estimated_total_minutes ({self.estimated_total_minutes}) does not equal sum of lesson durations ({actual_sum})."
            )
        return self


class CurriculumLessonDetailResponse(BaseModel):
    """Detailed single-lesson view returned by GET /curricula/{id}/lessons/{lesson_id}."""

    curriculum_id: str
    document_id: str
    curriculum_title: str
    subject: str
    lesson: CurriculumLesson


class CurriculumGenerationStatus(BaseModel):
    """Checkpoint-backed progress and error status for curriculum generation."""

    job_id: str = ""
    document_id: str
    status: Literal["not_started", "processing", "ready", "partially_completed", "failed"] = (
        "not_started"
    )
    stage: str = "not_started"
    message: str = "Curriculum has not been generated for this document yet."
    completed_steps: int = Field(default=0, ge=0)
    total_steps: int = Field(default=0, ge=0)
    curriculum_id: str | None = None
    planner_version: str = CURRENT_PLANNER_VERSION
    provider: str = ""
    active_model: str = ""
    fallback_used: bool = False
    resumed_from_partial: bool = False
    error_code: str = ""
    error_detail: str = ""
    updated_at: str = ""


class CurriculumGenerateRequest(BaseModel):
    """Request payload for POST /api/documents/{document_id}/curriculum."""

    preferences: CurriculumPreferences | None = None
    force: bool = False
    resume: bool = True


def validate_curriculum_structure(
    curriculum: Curriculum,
    knowledge: DocumentKnowledgeResponse,
    *,
    require_full_coverage: bool = True,
) -> None:
    """Strictly verify every Day 6 entity reference, topic uniqueness, coverage, and DAG ordering."""
    chapter_ids = {ch.id for ch in knowledge.chapters}
    topics_by_id = {t.id: t for ch in knowledge.chapters for t in ch.topics}
    concepts_by_id = {c.id: t.id for t in topics_by_id.values() for c in t.key_concepts}
    equations_by_id = {eq.id: t.id for t in topics_by_id.values() for eq in t.equations}

    validate_prerequisite_dag(set(topics_by_id.keys()), knowledge.prerequisites)

    assigned_lesson_by_topic: dict[str, int] = {}
    lesson_order_pairs = sorted(enumerate(curriculum.lessons), key=lambda pair: pair[1].order_index)

    for expected_idx, (_, lesson) in enumerate(lesson_order_pairs):
        if lesson.order_index != expected_idx:
            raise AIInvalidResponseError(
                f"Lesson '{lesson.title}' has order_index {lesson.order_index}; expected contiguous index {expected_idx}."
            )
        if not lesson.topic_ids:
            raise AIInvalidResponseError(f"Lesson '{lesson.title}' has zero source topics.")

        lesson_topic_set = set(lesson.topic_ids)
        for tid in lesson.topic_ids:
            if tid not in topics_by_id:
                raise AIInvalidResponseError(
                    f"Lesson '{lesson.title}' references nonexistent topic_id '{tid}'."
                )
            if tid in assigned_lesson_by_topic:
                raise AIInvalidResponseError(
                    f"Duplicate assignment of topic_id '{tid}' in lesson '{lesson.title}'."
                )
            assigned_lesson_by_topic[tid] = lesson.order_index

        for ch_id in lesson.chapter_ids:
            if ch_id not in chapter_ids:
                raise AIInvalidResponseError(
                    f"Lesson '{lesson.title}' references nonexistent chapter_id '{ch_id}'."
                )

        for cid in lesson.concept_ids:
            owner_topic = concepts_by_id.get(cid)
            if owner_topic is None or owner_topic not in lesson_topic_set:
                raise AIInvalidResponseError(
                    f"Lesson '{lesson.title}' references invalid or unassigned concept_id '{cid}'."
                )

        for eq_id in lesson.equation_ids:
            owner_topic = equations_by_id.get(eq_id)
            if owner_topic is None or owner_topic not in lesson_topic_set:
                raise AIInvalidResponseError(
                    f"Lesson '{lesson.title}' references invalid or unassigned equation_id '{eq_id}'."
                )

        for cp in lesson.checkpoints:
            for tid in cp.topic_ids:
                if tid not in lesson_topic_set:
                    raise AIInvalidResponseError(
                        f"Checkpoint in lesson '{lesson.title}' cites topic '{tid}' outside this lesson."
                    )

        valid_pages_for_topics = {
            p for tid in lesson.topic_ids for p in topics_by_id[tid].source_pages
        }
        for page_num in lesson.source_pages:
            if page_num < 1 or page_num > knowledge.overview.total_pages:
                raise AIInvalidResponseError(
                    f"Lesson '{lesson.title}' cites page {page_num} outside document bounds."
                )
            if valid_pages_for_topics and page_num not in valid_pages_for_topics:
                # Allow chapter pages only if topic pages exist cleanly
                raise AIInvalidResponseError(
                    f"Lesson '{lesson.title}' cites unsupported page {page_num} not in its topics."
                )

    if require_full_coverage:
        missing = sorted(set(topics_by_id.keys()) - set(assigned_lesson_by_topic.keys()))
        if missing:
            raise AIInvalidResponseError(
                f"Curriculum omitted {len(missing)} knowledge topic(s): {', '.join(missing[:5])}."
            )

    # Verify prerequisite learning order across the planned curriculum sequence:
    # A prerequisite topic must never appear strictly AFTER the lesson that depends on it,
    # and if placed within the same lesson, prerequisite must precede dependent inside topic_ids.
    topic_pos_in_lesson: dict[str, tuple[int, int]] = {}
    for _, lesson in lesson_order_pairs:
        for t_pos, tid in enumerate(lesson.topic_ids):
            topic_pos_in_lesson[tid] = (lesson.order_index, t_pos)

    for edge in knowledge.prerequisites:
        src_pos = topic_pos_in_lesson.get(edge.source_topic_id)
        pre_pos = topic_pos_in_lesson.get(edge.prerequisite_topic_id)
        if src_pos is None or pre_pos is None:
            continue
        if pre_pos > src_pos:
            pre_title = topics_by_id[edge.prerequisite_topic_id].title
            src_title = topics_by_id[edge.source_topic_id].title
            raise AIInvalidResponseError(
                f"Prerequisite order violated: '{pre_title}' must appear before '{src_title}'."
            )
