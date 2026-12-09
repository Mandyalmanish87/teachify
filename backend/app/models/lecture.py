"""Pydantic schemas and strict source/equation/visual validators for Day 13 AI Lectures."""

import hashlib
import json
import re
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.core.exceptions import AIInvalidResponseError
from app.models.knowledge import KnowledgeVariable
from app.models.lesson import (
    MAX_LATEX_LENGTH,
    SourceReference,
    assert_safe_latex,
    assert_safe_strings,
    assert_safe_text,
)
from app.models.visuals import VisualComponentSpec

CURRENT_LECTURE_VERSION = "1.0"

LectureStatus = Literal["pending", "generating", "partially_completed", "completed", "failed"]

LectureSegmentType = Literal[
    "introduction",
    "explanation",
    "definition",
    "equation",
    "derivation",
    "worked_example",
    "visual_demonstration",
    "comparison",
    "checkpoint",
    "summary",
    "transition",
]

LectureGroundingStatus = Literal[
    "directly_supported",
    "derived",
    "supplementary",
    "insufficient_source",
]

LectureCheckpointPromptType = Literal[
    "recall",
    "conceptual",
    "reasoning",
    "predict_result",
    "equation_interpretation",
]


def stable_lecture_id(prefix: str, seed: str, *parts: str) -> str:
    """Create a deterministic identifier scoped cleanly to document/topic/version."""
    normalized = "|".join(re.sub(r"\s+", " ", part.strip().lower()) for part in parts if part.strip())
    digest = hashlib.sha1(f"{prefix}|{seed}|{normalized}".encode("utf-8")).hexdigest()[:16]
    return f"{prefix}_{digest}"


def compute_lecture_request_signature(
    *,
    document_id: str,
    curriculum_id: str | None = None,
    lesson_id: str | None = None,
    topic_id: str | None = None,
    focus_prompt: str = "",
) -> str:
    """Canonical deduplication signature for a topic lecture request."""
    canonical = {
        "document_id": document_id,
        "curriculum_id": curriculum_id or "",
        "lesson_id": lesson_id or "",
        "topic_id": topic_id or "",
        "focus_prompt": re.sub(r"\s+", " ", focus_prompt.strip().lower()),
        "version": CURRENT_LECTURE_VERSION,
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()[:32]


class LectureDerivationStep(BaseModel):
    """Single ordered mathematical or logical step in a lecture derivation."""

    step_number: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=200)
    latex: str | None = Field(default=None, max_length=MAX_LATEX_LENGTH)
    explanation: str = Field(min_length=1, max_length=2000)
    transformation_or_assumption: str = Field(default="", max_length=500)
    source_refs: list[SourceReference] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_safety(self) -> "LectureDerivationStep":
        assert_safe_text(self.title, "derivation_step.title")
        if self.latex is not None and self.latex.strip():
            assert_safe_latex(self.latex, "derivation_step.latex")
        else:
            self.latex = None
        assert_safe_text(self.explanation, "derivation_step.explanation")
        assert_safe_text(
            self.transformation_or_assumption,
            "derivation_step.transformation_or_assumption",
        )
        return self


class LectureEquationBlock(BaseModel):
    """Formal numbered equation panel with variable glossary and source grounding."""

    equation_id: str | None = None
    number: str = Field(default="", max_length=24)
    label: str = Field(min_length=1, max_length=200)
    latex: str = Field(min_length=1, max_length=MAX_LATEX_LENGTH)
    assumptions: list[str] = Field(default_factory=list, max_length=12)
    variables: list[KnowledgeVariable] = Field(default_factory=list, max_length=16)
    interpretation: str = Field(default="", max_length=1000)
    source_refs: list[SourceReference] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_safety(self) -> "LectureEquationBlock":
        assert_safe_text(self.number, "lecture_equation.number")
        assert_safe_text(self.label, "lecture_equation.label")
        assert_safe_latex(self.latex, "lecture_equation.latex")
        assert_safe_strings(self.assumptions, "lecture_equation.assumptions")
        assert_safe_text(self.interpretation, "lecture_equation.interpretation")
        return self


class LectureWorkedExample(BaseModel):
    """Step-by-step worked example strictly separating PDF values from illustrative problems."""

    title: str = Field(min_length=1, max_length=220)
    problem_statement: str = Field(min_length=1, max_length=2000)
    is_illustrative: bool = False
    solution_steps: list[str] = Field(min_length=1, max_length=16)
    final_result: str = Field(default="", max_length=600)
    takeaway: str = Field(default="", max_length=600)
    source_refs: list[SourceReference] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_safety(self) -> "LectureWorkedExample":
        assert_safe_text(self.title, "worked_example.title")
        assert_safe_text(self.problem_statement, "worked_example.problem_statement")
        assert_safe_strings(self.solution_steps, "worked_example.solution_steps")
        assert_safe_text(self.final_result, "worked_example.final_result")
        assert_safe_text(self.takeaway, "worked_example.takeaway")
        return self


class LectureVisualDemonstration(BaseModel):
    """Typed link to a validated Day 12 visual component rendered inline and openable on the whiteboard."""

    visual_id: str = Field(min_length=1, max_length=120)
    visual_type: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=220)
    what_to_observe: str = Field(min_length=1, max_length=1500)
    key_points: list[str] = Field(default_factory=list, max_length=10)
    whiteboard_scene_id: str | None = None
    visual_spec: VisualComponentSpec | None = None
    source_refs: list[SourceReference] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_safety(self) -> "LectureVisualDemonstration":
        assert_safe_text(self.visual_id, "visual_demo.visual_id")
        assert_safe_text(self.visual_type, "visual_demo.visual_type")
        assert_safe_text(self.title, "visual_demo.title")
        assert_safe_text(self.what_to_observe, "visual_demo.what_to_observe")
        assert_safe_strings(self.key_points, "visual_demo.key_points")
        return self


class LectureCheckpointData(BaseModel):
    """Lightweight formative teaching checkpoint (not a Day 16 assessment engine)."""

    checkpoint_id: str = Field(min_length=1, max_length=120)
    prompt_type: LectureCheckpointPromptType = "conceptual"
    question: str = Field(min_length=1, max_length=1000)
    choices: list[str] = Field(default_factory=list, max_length=6)
    expected_answer: str = Field(min_length=1, max_length=1200)
    explanation: str = Field(min_length=1, max_length=1800)
    hint: str = Field(default="", max_length=600)
    source_refs: list[SourceReference] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_safety(self) -> "LectureCheckpointData":
        assert_safe_text(self.question, "checkpoint.question")
        assert_safe_strings(self.choices, "checkpoint.choices")
        assert_safe_text(self.expected_answer, "checkpoint.expected_answer")
        assert_safe_text(self.explanation, "checkpoint.explanation")
        assert_safe_text(self.hint, "checkpoint.hint")
        return self


class LectureEvidenceExcerpt(BaseModel):
    """Server-verified verbatim excerpt resolving to a persisted PDF evidence passage."""

    evidence_id: str = Field(min_length=1)
    document_id: str = Field(min_length=1)
    page_number: int = Field(ge=1)
    paragraph_index: int = Field(ge=0)
    section_id: str | None = None
    start_offset: int = Field(ge=0)
    end_offset: int = Field(ge=1)
    excerpt: str = Field(default="", max_length=320)


class LectureSegment(BaseModel):
    """Single focused teaching unit inside a lecture section."""

    id: str = Field(min_length=1)
    section_id: str = Field(min_length=1)
    lecture_id: str = Field(min_length=1)
    order_index: int = Field(ge=0)
    segment_type: LectureSegmentType
    heading: str = Field(min_length=1, max_length=220)
    body: str = Field(min_length=1, max_length=5000)
    key_points: list[str] = Field(default_factory=list, max_length=12)
    common_misunderstandings: list[str] = Field(default_factory=list, max_length=8)
    derivation_steps: list[LectureDerivationStep] = Field(default_factory=list, max_length=16)
    equations: list[LectureEquationBlock] = Field(default_factory=list, max_length=10)
    worked_example: LectureWorkedExample | None = None
    visual_demonstration: LectureVisualDemonstration | None = None
    checkpoint: LectureCheckpointData | None = None
    grounding_status: LectureGroundingStatus = "directly_supported"
    grounding_note: str = Field(default="", max_length=500)
    estimated_duration_seconds: int = Field(default=90, ge=15, le=1800)
    source_refs: list[SourceReference] = Field(default_factory=list)
    evidence_excerpts: list[LectureEvidenceExcerpt] = Field(default_factory=list)
    related_concept_ids: list[str] = Field(default_factory=list, max_length=20)
    related_equation_ids: list[str] = Field(default_factory=list, max_length=20)
    visual_id: str | None = None

    @model_validator(mode="after")
    def validate_segment_consistency(self) -> "LectureSegment":
        assert_safe_text(self.heading, "segment.heading")
        assert_safe_text(self.body, "segment.body")
        assert_safe_strings(self.key_points, "segment.key_points")
        assert_safe_strings(self.common_misunderstandings, "segment.common_misunderstandings")
        assert_safe_text(self.grounding_note, "segment.grounding_note")
        if self.segment_type == "visual_demonstration" and self.visual_demonstration is not None:
            if not self.visual_id:
                self.visual_id = self.visual_demonstration.visual_id
            elif self.visual_id != self.visual_demonstration.visual_id:
                raise ValueError("segment.visual_id must match visual_demonstration.visual_id.")
        if self.segment_type == "checkpoint" and self.checkpoint is None:
            raise ValueError("checkpoint segment must provide checkpoint payload.")
        if self.segment_type == "worked_example" and self.worked_example is None:
            raise ValueError("worked_example segment must provide worked_example payload.")
        if self.segment_type == "derivation" and not self.derivation_steps and not self.equations:
            raise ValueError("derivation segment must contain ordered derivation_steps or equations.")
        return self


class LectureSection(BaseModel):
    """Logical chapter/stage inside a structured lecture containing ordered teaching segments."""

    id: str = Field(min_length=1)
    lecture_id: str = Field(min_length=1)
    order_index: int = Field(ge=0)
    title: str = Field(min_length=1, max_length=220)
    description: str = Field(default="", max_length=1000)
    learning_objective_refs: list[str] = Field(default_factory=list, max_length=12)
    estimated_duration_seconds: int = Field(default=180, ge=15, le=3600)
    source_refs: list[SourceReference] = Field(default_factory=list)
    segments: list[LectureSegment] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_section(self) -> "LectureSection":
        assert_safe_text(self.title, "section.title")
        assert_safe_text(self.description, "section.description")
        assert_safe_strings(self.learning_objective_refs, "section.learning_objective_refs")
        for idx, seg in enumerate(self.segments):
            if seg.section_id != self.id:
                raise ValueError(
                    f"Segment '{seg.id}' section_id='{seg.section_id}' does not match section '{self.id}'."
                )
            if seg.lecture_id != self.lecture_id:
                raise ValueError(
                    f"Segment '{seg.id}' lecture_id='{seg.lecture_id}' does not match section lecture '{self.lecture_id}'."
                )
            if seg.order_index != idx:
                raise ValueError(
                    f"Segment '{seg.id}' order_index={seg.order_index} does not match expected position {idx}."
                )
        return self


class LectureProgress(BaseModel):
    """Persistent playback/reading bookmark & completed segment tracker for a lecture."""

    lecture_id: str = Field(min_length=1)
    current_section_id: str | None = None
    current_segment_id: str | None = None
    completed_segment_ids: list[str] = Field(default_factory=list)
    is_completed: bool = False
    started_at: str = ""
    last_accessed_at: str = ""


class LectureGenerationMetadata(BaseModel):
    """Operational telemetry & checkpoint status for lecture generation."""

    provider: str = ""
    model: str = ""
    planner_version: str = CURRENT_LECTURE_VERSION
    completed_sections: int = Field(default=0, ge=0)
    total_sections: int = Field(default=0, ge=0)
    fallback_used: bool = False
    resumed_from_partial: bool = False
    reused_cached: bool = False
    error_code: str = ""
    error_detail: str = ""
    latency_ms: int = Field(default=0, ge=0)


class LectureSummary(BaseModel):
    """Compact summary item returned when listing lectures for a document."""

    id: str
    document_id: str
    curriculum_id: str | None = None
    lesson_id: str | None = None
    topic_id: str | None = None
    topic_title: str
    title: str
    description: str
    subject: str
    version_number: int = 1
    is_active: bool = True
    estimated_duration_minutes: int
    estimated_duration_seconds: int
    status: LectureStatus
    section_count: int = 0
    segment_count: int = 0
    completed_sections: int = 0
    total_sections: int = 0
    completed_segment_count: int = 0
    is_progress_completed: bool = False
    current_segment_id: str | None = None
    error_code: str = ""
    error_detail: str = ""
    created_at: str
    updated_at: str


class Lecture(BaseModel):
    """Complete source-grounded, section-ordered educational lecture."""

    id: str = Field(min_length=1)
    document_id: str = Field(min_length=1)
    document_title: str = Field(default="")
    curriculum_id: str | None = None
    lesson_id: str | None = None
    topic_id: str | None = None
    topic_title: str = Field(min_length=1)
    title: str = Field(min_length=1, max_length=240)
    description: str = Field(min_length=1, max_length=1500)
    subject: str = Field(min_length=1, max_length=160)
    version_number: int = Field(default=1, ge=1)
    is_active: bool = True
    learning_objectives: list[str] = Field(default_factory=list, max_length=16)
    prerequisites: list[str] = Field(default_factory=list, max_length=16)
    estimated_duration_minutes: int = Field(default=10, ge=1, le=240)
    estimated_duration_seconds: int = Field(default=600, ge=60, le=14400)
    status: LectureStatus = "completed"
    generation_metadata: LectureGenerationMetadata = Field(default_factory=LectureGenerationMetadata)
    key_takeaways: list[str] = Field(default_factory=list, max_length=12)
    suggested_follow_ups: list[str] = Field(default_factory=list, max_length=8)
    sections: list[LectureSection] = Field(default_factory=list)
    progress: LectureProgress | None = None
    created_at: str = ""
    updated_at: str = ""

    @model_validator(mode="after")
    def validate_lecture_hierarchy(self) -> "Lecture":
        assert_safe_text(self.title, "lecture.title")
        assert_safe_text(self.description, "lecture.description")
        assert_safe_text(self.subject, "lecture.subject")
        assert_safe_strings(self.learning_objectives, "lecture.learning_objectives")
        assert_safe_strings(self.prerequisites, "lecture.prerequisites")
        assert_safe_strings(self.key_takeaways, "lecture.key_takeaways")
        assert_safe_strings(self.suggested_follow_ups, "lecture.suggested_follow_ups")
        for idx, sec in enumerate(self.sections):
            if sec.lecture_id != self.id:
                raise ValueError(
                    f"Section '{sec.id}' lecture_id='{sec.lecture_id}' does not match lecture '{self.id}'."
                )
            if sec.order_index != idx:
                raise ValueError(
                    f"Section '{sec.id}' order_index={sec.order_index} does not match expected position {idx}."
                )
        return self


class LectureGenerateRequest(BaseModel):
    """Request payload for generating or resuming a structured source-grounded lecture."""

    document_id: str = Field(min_length=1)
    curriculum_id: str | None = None
    lesson_id: str | None = None
    topic_id: str | None = None
    topic_title: str = Field(default="", max_length=200)
    focus_prompt: str = Field(default="", max_length=600)
    resume: bool = True
    force_regenerate: bool = False

    @model_validator(mode="after")
    def validate_safety(self) -> "LectureGenerateRequest":
        if self.topic_title:
            assert_safe_text(self.topic_title, "lecture_request.topic_title")
        if self.focus_prompt:
            assert_safe_text(self.focus_prompt, "lecture_request.focus_prompt")
        return self


class LectureRegenerateRequest(BaseModel):
    """Request payload for regenerating a lecture with explicit version retention control."""

    focus_prompt: str | None = Field(default=None, max_length=600)
    replace_version: bool = False

    @model_validator(mode="after")
    def validate_safety(self) -> "LectureRegenerateRequest":
        if self.focus_prompt:
            assert_safe_text(self.focus_prompt, "lecture_regenerate.focus_prompt")
        return self


class LectureProgressUpdateRequest(BaseModel):
    """Idempotent payload for saving active lecture section/segment and completed segments."""

    current_section_id: str | None = None
    current_segment_id: str | None = None
    completed_segment_id: str | None = None
    completed_segment_ids: list[str] | None = None
    mark_segment_complete: bool | None = None
    is_completed: bool | None = None


class LectureGenerationStatusResponse(BaseModel):
    """Live section-level generation status for progressive UI feedback and retry."""

    lecture_id: str
    document_id: str
    status: LectureStatus
    completed_sections: int = 0
    total_sections: int = 0
    error_code: str = ""
    error_detail: str = ""
    provider: str = ""
    model: str = ""
    updated_at: str = ""


class LectureContextSnapshot(BaseModel):
    """Bounded lecture segment snapshot passed to the Interactive Tutor without altering chat history."""

    lecture_id: str = Field(min_length=1)
    lecture_title: str = Field(default="", max_length=240)
    topic_title: str = Field(default="", max_length=220)
    section_id: str = Field(default="", max_length=120)
    section_title: str = Field(default="", max_length=220)
    segment_id: str = Field(min_length=1, max_length=120)
    segment_heading: str = Field(default="", max_length=220)
    segment_type: str = Field(default="", max_length=64)
    segment_excerpt: str = Field(default="", max_length=1200)
    previous_section_title: str = Field(default="", max_length=220)
    previous_segment_heading: str = Field(default="", max_length=220)
    equations: list[str] = Field(default_factory=list, max_length=8)
    visual_id: str | None = Field(default=None, max_length=120)
    visual_title: str = Field(default="", max_length=220)
    source_pages: list[int] = Field(default_factory=list, max_length=16)

    @model_validator(mode="after")
    def validate_safety(self) -> "LectureContextSnapshot":
        assert_safe_text(self.lecture_title, "lecture_ctx.lecture_title")
        assert_safe_text(self.topic_title, "lecture_ctx.topic_title")
        assert_safe_text(self.section_title, "lecture_ctx.section_title")
        assert_safe_text(self.segment_heading, "lecture_ctx.segment_heading")
        assert_safe_text(self.segment_excerpt, "lecture_ctx.segment_excerpt")
        assert_safe_text(self.previous_section_title, "lecture_ctx.previous_section_title")
        assert_safe_text(self.previous_segment_heading, "lecture_ctx.previous_segment_heading")
        assert_safe_strings(self.equations, "lecture_ctx.equations")
        assert_safe_text(self.visual_title, "lecture_ctx.visual_title")
        return self


def validate_lecture_references(
    lecture: Lecture,
    *,
    page_count: int,
    valid_concept_ids: set[str] | None = None,
    valid_equation_ids: set[str] | None = None,
    valid_visual_ids: set[str] | None = None,
) -> None:
    """Verify structural integrity, page bounds, and entity references on a completed lecture."""
    if not lecture.sections:
        raise AIInvalidResponseError("Lecture must contain at least one section.")

    for s_idx, section in enumerate(lecture.sections):
        if section.order_index != s_idx:
            raise AIInvalidResponseError(f"Lecture section '{section.title}' has out-of-order index {section.order_index}.")
        if not section.segments:
            raise AIInvalidResponseError(f"Lecture section '{section.title}' must contain at least one segment.")
        for seg_idx, seg in enumerate(section.segments):
            if seg.order_index != seg_idx:
                raise AIInvalidResponseError(f"Lecture segment '{seg.heading}' has out-of-order index {seg.order_index}.")
            for ref in seg.source_refs:
                if ref.document_id != lecture.document_id or ref.page_number < 1 or ref.page_number > page_count:
                    raise AIInvalidResponseError(
                        f"Segment '{seg.heading}' cited out-of-range page {ref.page_number}."
                    )
            if valid_concept_ids is not None:
                for cid in seg.related_concept_ids:
                    if cid not in valid_concept_ids:
                        raise AIInvalidResponseError(
                            f"Segment '{seg.heading}' referenced unknown concept_id '{cid}'."
                        )
            if valid_equation_ids is not None:
                for eid in seg.related_equation_ids:
                    if eid not in valid_equation_ids:
                        raise AIInvalidResponseError(
                            f"Segment '{seg.heading}' referenced unknown equation_id '{eid}'."
                        )
            if valid_visual_ids is not None and seg.visual_id is not None:
                if seg.visual_id not in valid_visual_ids:
                    raise AIInvalidResponseError(
                        f"Segment '{seg.heading}' referenced unknown visual_id '{seg.visual_id}'."
                    )
