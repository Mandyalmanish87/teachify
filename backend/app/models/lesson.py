"""Pydantic schemas and citation/safety validators for AI-generated lesson plans."""

import re
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.core.exceptions import AIInvalidResponseError
from app.models.document import DocumentDetail

_UNSAFE_MARKUP_RE = re.compile(
    r"<\s*(?:script|iframe|object|embed|style|svg)\b|javascript\s*:|on(?:load|error|click|mouseover)\s*=",
    re.IGNORECASE,
)

MAX_LATEX_LENGTH = 2000

_UNSAFE_LATEX_COMMAND_RE = re.compile(
    r"\\(?:url|href|includegraphics|htmlClass|htmlId|htmlStyle|htmlData|write18|input|include|catcode)\b"
    r"|<\s*/?\s*(?:svg|img|div|span|a|html|body|script|iframe|object|embed|style)\b",
    re.IGNORECASE,
)


def assert_safe_text(value: str, field_name: str) -> str:
    if _UNSAFE_MARKUP_RE.search(value):
        raise ValueError(f"Field '{field_name}' contains disallowed HTML or script content.")
    return value


def assert_safe_latex(value: str, field_name: str, *, max_length: int = MAX_LATEX_LENGTH) -> str:
    """Validate LaTeX length, safety, and extreme nesting bounds while preserving original expression."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Field '{field_name}' must be a non-empty mathematical expression.")
    assert_safe_text(value, field_name)
    if _UNSAFE_LATEX_COMMAND_RE.search(value):
        raise ValueError(f"Field '{field_name}' contains disallowed LaTeX/HTML extension command.")
    if len(value) > max_length:
        raise ValueError(
            f"Field '{field_name}' exceeds maximum LaTeX length ({max_length} characters)."
        )
    depth = 0
    max_depth = 0
    i = 0
    while i < len(value):
        ch = value[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "{":
            depth += 1
            if depth > max_depth:
                max_depth = depth
                if max_depth > 20:
                    raise ValueError(
                        f"Field '{field_name}' exceeds maximum brace nesting depth (20)."
                    )
        elif ch == "}" and depth > 0:
            depth -= 1
        i += 1
    return value


def assert_safe_strings(values: list[str], field_name: str) -> list[str]:
    for item in values:
        assert_safe_text(item, field_name)
    return values


_assert_safe_text = assert_safe_text
_assert_safe_strings = assert_safe_strings


class SourceReference(BaseModel):
    """Strict source citation anchoring AI content to an uploaded PDF page, section, and optional evidence passage."""

    document_id: str = Field(min_length=1)
    page_number: int = Field(ge=1)
    section_id: str | None = None
    quote_snippet: str = Field(default="", max_length=240)
    evidence_id: str | None = None
    paragraph_index: int | None = Field(default=None, ge=0)
    start_offset: int | None = Field(default=None, ge=0)
    end_offset: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_safety(self) -> "SourceReference":
        _assert_safe_text(self.quote_snippet, "quote_snippet")
        return self


class LearningObjective(BaseModel):
    """Measurable learning objective backed by source references."""

    id: str = Field(min_length=1)
    description: str = Field(min_length=1)
    bloom_level: Literal["remember", "understand", "apply", "analyze", "evaluate", "create"] = (
        "understand"
    )
    source_refs: list[SourceReference] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_safety(self) -> "LearningObjective":
        _assert_safe_text(self.description, "learning_objective.description")
        return self


class TeachingStrategy(BaseModel):
    """Pedagogical approach selected for teaching a topic."""

    approach: str = Field(min_length=1)
    rationale: str = Field(min_length=1)
    pacing_minutes: int = Field(default=10, ge=1, le=180)
    adaptation_notes: str = ""

    @model_validator(mode="after")
    def validate_safety(self) -> "TeachingStrategy":
        _assert_safe_text(self.approach, "teaching_strategy.approach")
        _assert_safe_text(self.rationale, "teaching_strategy.rationale")
        _assert_safe_text(self.adaptation_notes, "teaching_strategy.adaptation_notes")
        return self


class KeyConcept(BaseModel):
    """Important concept distinguishing document-stated definition from supplementary AI context."""

    term: str = Field(min_length=1)
    source_definition: str = Field(min_length=1)
    teacher_explanation: str = ""
    source_refs: list[SourceReference] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_safety(self) -> "KeyConcept":
        _assert_safe_text(self.term, "key_concept.term")
        _assert_safe_text(self.source_definition, "key_concept.source_definition")
        _assert_safe_text(self.teacher_explanation, "key_concept.teacher_explanation")
        return self


class Equation(BaseModel):
    """Mathematical or symbolic relation extracted from the document."""

    label: str = Field(min_length=1)
    latex: str = Field(min_length=1, max_length=MAX_LATEX_LENGTH)
    meaning: str = Field(min_length=1)
    source_refs: list[SourceReference] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_safety(self) -> "Equation":
        _assert_safe_text(self.label, "equation.label")
        assert_safe_latex(self.latex, "equation.latex")
        _assert_safe_text(self.meaning, "equation.meaning")
        return self


class VisualSuggestion(BaseModel):
    """Structured recommendation for a visual diagram, plot, or derivation."""

    visual_type: Literal[
        "diagram",
        "graph",
        "equation_derivation",
        "timeline",
        "comparison_table",
        "code_trace",
    ]
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    key_elements: list[str] = Field(default_factory=list)
    source_refs: list[SourceReference] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_safety(self) -> "VisualSuggestion":
        _assert_safe_text(self.title, "visual_suggestion.title")
        _assert_safe_text(self.description, "visual_suggestion.description")
        _assert_safe_strings(self.key_elements, "visual_suggestion.key_elements")
        return self


class Example(BaseModel):
    """Worked or illustrative example clearly flagged if supplementary to the PDF."""

    title: str = Field(min_length=1)
    walkthrough: str = Field(min_length=1)
    is_supplementary_ai_example: bool = False
    source_refs: list[SourceReference] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_safety(self) -> "Example":
        _assert_safe_text(self.title, "example.title")
        _assert_safe_text(self.walkthrough, "example.walkthrough")
        return self


class QuizQuestion(BaseModel):
    """Conceptual checkpoint or quiz question anchored to source pages."""

    id: str = Field(min_length=1)
    question_type: Literal["conceptual", "multiple_choice", "short_answer"] = "conceptual"
    prompt: str = Field(min_length=1)
    options: list[str] = Field(default_factory=list)
    expected_answer: str = Field(min_length=1)
    hint: str = ""
    explanation: str = Field(min_length=1)
    source_refs: list[SourceReference] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_safety(self) -> "QuizQuestion":
        _assert_safe_text(self.prompt, "quiz_question.prompt")
        _assert_safe_strings(self.options, "quiz_question.options")
        _assert_safe_text(self.expected_answer, "quiz_question.expected_answer")
        _assert_safe_text(self.hint, "quiz_question.hint")
        _assert_safe_text(self.explanation, "quiz_question.explanation")
        return self


class LessonTopic(BaseModel):
    """Ordered instructional unit inside a LessonPlan."""

    id: str = Field(min_length=1)
    order_index: int = Field(ge=0)
    title: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    supplementary_guidance: str = ""
    subtopics: list[str] = Field(default_factory=list)
    prerequisites: list[str] = Field(default_factory=list)
    estimated_minutes: int = Field(default=15, ge=1, le=240)
    teaching_strategy: TeachingStrategy
    learning_objectives: list[LearningObjective] = Field(min_length=1)
    key_concepts: list[KeyConcept] = Field(default_factory=list)
    equations: list[Equation] = Field(default_factory=list)
    visual_suggestions: list[VisualSuggestion] = Field(default_factory=list)
    examples: list[Example] = Field(default_factory=list)
    quiz_questions: list[QuizQuestion] = Field(min_length=1)
    source_refs: list[SourceReference] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_safety(self) -> "LessonTopic":
        _assert_safe_text(self.title, "topic.title")
        _assert_safe_text(self.summary, "topic.summary")
        _assert_safe_text(self.supplementary_guidance, "topic.supplementary_guidance")
        _assert_safe_strings(self.subtopics, "topic.subtopics")
        _assert_safe_strings(self.prerequisites, "topic.prerequisites")
        return self


class LessonPreferences(BaseModel):
    """Optional learner preferences shaping depth, goal, and pacing."""

    learning_goal: str = Field(default="", max_length=500)
    target_level: Literal["beginner", "intermediate", "advanced", "auto"] = "auto"
    pacing: Literal["concise", "balanced", "deep_dive"] = "balanced"
    focus_notes: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def validate_safety(self) -> "LessonPreferences":
        _assert_safe_text(self.learning_goal, "learning_preferences.learning_goal")
        _assert_safe_text(self.focus_notes, "learning_preferences.focus_notes")
        return self


class LessonGenerateRequest(BaseModel):
    """API request payload for POST /api/lessons/generate."""

    document_id: str = Field(min_length=1)
    learning_preferences: LessonPreferences | None = None
    selected_section_id: str | None = None
    force_regenerate: bool = False


class GenerationMetadata(BaseModel):
    """Execution and grounding metadata for a generated lesson plan."""

    provider: str
    model: str
    latency_ms: int = Field(ge=0)
    context_strategy: Literal["full_document", "section_focused", "keyword_and_outline_sampled"]
    pages_used: list[int] = Field(min_length=1)
    context_truncated: bool = False
    selected_section_id: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    reused_cached: bool = False
    fallback_used: bool = False
    staged_generation: bool = True


class LessonSummary(BaseModel):
    """Compact summary item for listing generated lessons for a document."""

    lesson_id: str
    document_id: str
    document_title: str
    document_type: Literal[
        "textbook",
        "research_paper",
        "programming_guide",
        "presentation",
        "manual",
        "lecture_notes",
        "other",
    ]
    subject: str
    overview: str
    topic_count: int = Field(ge=1)
    selected_section_id: str | None = None
    provider: str
    model: str
    created_at: str


class LessonPlan(BaseModel):
    """Full validated, source-grounded AI lesson plan persisted in SQLite."""

    lesson_id: str
    document_id: str
    document_title: str
    document_type: Literal[
        "textbook",
        "research_paper",
        "programming_guide",
        "presentation",
        "manual",
        "lecture_notes",
        "other",
    ]
    subject: str = Field(min_length=1)
    overview: str = Field(min_length=1)
    teaching_sequence_rationale: str = Field(min_length=1)
    topics: list[LessonTopic] = Field(min_length=1)
    source_refs: list[SourceReference] = Field(min_length=1)
    generation_metadata: GenerationMetadata
    created_at: str

    @model_validator(mode="after")
    def validate_safety(self) -> "LessonPlan":
        _assert_safe_text(self.document_title, "lesson_plan.document_title")
        _assert_safe_text(self.subject, "lesson_plan.subject")
        _assert_safe_text(self.overview, "lesson_plan.overview")
        _assert_safe_text(self.teaching_sequence_rationale, "lesson_plan.teaching_sequence_rationale")
        return self


class LessonGenerationStatus(BaseModel):
    """Real-time SQLite-backed status of an in-flight, partial, or completed lesson job."""

    job_id: str | None = None
    document_id: str
    status: Literal["idle", "running", "partial_failed", "completed", "failed"]
    stage: Literal[
        "idle",
        "building_context",
        "generating_outline",
        "generating_topics",
        "validating_citations",
        "saving",
        "completed",
        "failed",
    ]
    message: str
    total_topics: int = Field(default=0, ge=0)
    completed_topics: int = Field(default=0, ge=0)
    current_topic_title: str = ""
    active_model: str = ""
    resumed_from_partial: bool = False
    error_code: str = ""
    error_detail: str = ""
    lesson_id: str | None = None
    updated_at: str = ""


def collect_topic_source_refs(topic: LessonTopic, prefix: str = "topic") -> list[tuple[str, SourceReference]]:
    """Collect every SourceReference inside a single LessonTopic."""
    refs: list[tuple[str, SourceReference]] = [
        (f"{prefix}.source_refs[{idx}]", ref) for idx, ref in enumerate(topic.source_refs)
    ]
    for o_idx, obj in enumerate(topic.learning_objectives):
        for idx, ref in enumerate(obj.source_refs):
            refs.append((f"{prefix}.learning_objectives[{o_idx}].source_refs[{idx}]", ref))
    for c_idx, concept in enumerate(topic.key_concepts):
        for idx, ref in enumerate(concept.source_refs):
            refs.append((f"{prefix}.key_concepts[{c_idx}].source_refs[{idx}]", ref))
    for e_idx, eq in enumerate(topic.equations):
        for idx, ref in enumerate(eq.source_refs):
            refs.append((f"{prefix}.equations[{e_idx}].source_refs[{idx}]", ref))
    for v_idx, vis in enumerate(topic.visual_suggestions):
        for idx, ref in enumerate(vis.source_refs):
            refs.append((f"{prefix}.visual_suggestions[{v_idx}].source_refs[{idx}]", ref))
    for ex_idx, ex in enumerate(topic.examples):
        for idx, ref in enumerate(ex.source_refs):
            refs.append((f"{prefix}.examples[{ex_idx}].source_refs[{idx}]", ref))
    for q_idx, q in enumerate(topic.quiz_questions):
        for idx, ref in enumerate(q.source_refs):
            refs.append((f"{prefix}.quiz_questions[{q_idx}].source_refs[{idx}]", ref))
    return refs


def collect_all_source_refs(plan: LessonPlan) -> list[tuple[str, SourceReference]]:
    """Collect every SourceReference across a LessonPlan with its path label for auditing."""
    refs: list[tuple[str, SourceReference]] = [
        (f"lesson.source_refs[{idx}]", ref) for idx, ref in enumerate(plan.source_refs)
    ]
    for t_idx, topic in enumerate(plan.topics):
        refs.extend(collect_topic_source_refs(topic, prefix=f"topics[{t_idx}]"))
    return refs


def validate_source_ref_items(
    refs: list[tuple[str, SourceReference]],
    document: DocumentDetail,
) -> None:
    """Verify a list of labeled SourceReferences against the stored DocumentDetail."""
    valid_pages = {page.page_number for page in document.pages if page.char_count > 0}
    sections_by_id = {section.id: section for section in document.sections}

    for ref_path, ref in refs:
        if ref.document_id != document.document_id:
            raise AIInvalidResponseError(
                f"Citation at {ref_path} referenced unexpected document_id '{ref.document_id}'."
            )
        if ref.page_number < 1 or ref.page_number > document.page_count:
            raise AIInvalidResponseError(
                f"Citation at {ref_path} references non-existent page {ref.page_number} "
                f"(document has {document.page_count} page(s))."
            )
        if ref.page_number not in valid_pages:
            raise AIInvalidResponseError(
                f"Citation at {ref_path} references page {ref.page_number}, which has no selectable text."
            )
        if ref.section_id is not None:
            section = sections_by_id.get(ref.section_id)
            if section is None:
                raise AIInvalidResponseError(
                    f"Citation at {ref_path} references unknown section_id '{ref.section_id}'."
                )
            if not (section.page_start <= ref.page_number <= section.page_end):
                raise AIInvalidResponseError(
                    f"Citation at {ref_path} pairs page {ref.page_number} with section "
                    f"'{section.title}' (pages {section.page_start}-{section.page_end})."
                )


def validate_topic_source_references(
    topic: LessonTopic,
    document: DocumentDetail,
    *,
    topic_index: int = 0,
) -> None:
    """Validate all citations inside a single LessonTopic immediately after generation."""
    validate_source_ref_items(
        collect_topic_source_refs(topic, prefix=f"topics[{topic_index}]"),
        document,
    )


def validate_lesson_source_references(plan: LessonPlan, document: DocumentDetail) -> None:
    """Verify every SourceReference points to an existing text page and valid section in the PDF."""
    if plan.document_id != document.document_id:
        raise AIInvalidResponseError(
            f"Lesson document_id '{plan.document_id}' does not match '{document.document_id}'."
        )
    validate_source_ref_items(collect_all_source_refs(plan), document)
