"""Validated Pydantic schemas and integrity checks for the Day 16 Quiz Engine."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.models.lesson import SourceReference, assert_safe_latex, assert_safe_strings, assert_safe_text
from app.models.visuals import VisualComponentSpec

QuizQuestionType = Literal[
    "single_choice",
    "multiple_choice",
    "true_false",
    "short_answer",
    "numerical",
    "fill_blank",
    "conceptual_reasoning",
    "equation_interpretation",
    "sequence_ordering",
]

ALL_QUIZ_QUESTION_TYPES: tuple[QuizQuestionType, ...] = (
    "single_choice",
    "multiple_choice",
    "true_false",
    "short_answer",
    "numerical",
    "fill_blank",
    "conceptual_reasoning",
    "equation_interpretation",
    "sequence_ordering",
)

QuizPreset = Literal["quick_5", "topic_10", "lesson_15", "comprehensive_20", "custom"]
QuizScope = Literal["document", "curriculum", "lesson", "topic", "lecture"]
QuizDifficulty = Literal["easy", "medium", "hard", "mixed"]
QuestionDifficulty = Literal["easy", "medium", "hard"]
QuizMode = Literal["practice", "assessment"]
QuizStatus = Literal["generating", "ready", "partial", "failed"]
AttemptStatus = Literal["in_progress", "submitted", "expired"]
RetryFilter = Literal["all", "wrong_only", "flagged_only"]
GradingMethod = Literal[
    "deterministic",
    "numerical_tolerance",
    "keyword_rubric",
    "ordering_exact",
    "ai_evaluated",
    "unanswered",
    "pending",
]


PRESET_QUESTION_COUNTS: dict[QuizPreset, int] = {
    "quick_5": 5,
    "topic_10": 10,
    "lesson_15": 15,
    "comprehensive_20": 20,
    "custom": 10,
}


class QuizOption(BaseModel):
    """Single sanitized choice or ordering item exposed to the student."""

    id: str = Field(min_length=1, max_length=64)
    text: str = Field(min_length=1, max_length=800)
    latex: str | None = None

    @model_validator(mode="after")
    def validate_safety(self) -> "QuizOption":
        assert_safe_text(self.text, "option.text")
        if self.latex and self.latex.strip():
            assert_safe_latex(self.latex, "option.latex")
        return self


class FillBlankSlot(BaseModel):
    """Public blank descriptor without accepted answer strings."""

    blank_id: str = Field(min_length=1, max_length=40)
    label: str = Field(min_length=1, max_length=160)
    unit: str | None = Field(default=None, max_length=32)
    placeholder: str = Field(default="", max_length=80)

    @model_validator(mode="after")
    def validate_safety(self) -> "FillBlankSlot":
        assert_safe_text(self.label, "blank.label")
        assert_safe_text(self.placeholder, "blank.placeholder")
        return self


class QuestionExplanation(BaseModel):
    """Structured pedagogical explanation revealed only when permitted."""

    summary: str = Field(min_length=1, max_length=1400)
    reasoning_steps: list[str] = Field(min_length=1, max_length=8)
    common_misconception: str = Field(default="", max_length=700)
    key_takeaway: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def validate_safety(self) -> "QuestionExplanation":
        assert_safe_text(self.summary, "explanation.summary")
        assert_safe_strings(self.reasoning_steps, "explanation.reasoning_steps")
        assert_safe_text(self.common_misconception, "explanation.common_misconception")
        assert_safe_text(self.key_takeaway, "explanation.key_takeaway")
        return self


class QuizAnswerKey(BaseModel):
    """Confidential server-only answer key and grading specification."""

    correct_option_id: str | None = None
    correct_option_ids: list[str] = Field(default_factory=list)
    correct_bool: bool | None = None
    expected_answer: str = ""
    accepted_keywords: list[str] = Field(default_factory=list)
    min_keyword_matches: int = Field(default=2, ge=1, le=12)
    expected_value: float | None = None
    tolerance: float = Field(default=0.05, ge=0.0)
    tolerance_type: Literal["absolute", "percent"] = "percent"
    expected_unit: str = ""
    accepted_units: list[str] = Field(default_factory=list)
    blank_answers: dict[str, list[str]] = Field(default_factory=dict)
    rubric_points: list[str] = Field(default_factory=list)
    correct_order_ids: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_safety(self) -> "QuizAnswerKey":
        assert_safe_text(self.expected_answer, "expected_answer")
        assert_safe_strings(self.accepted_keywords, "accepted_keywords")
        assert_safe_strings(self.rubric_points, "rubric_points")
        return self


class PublicQuizQuestionView(BaseModel):
    """Confidentiality-safe question payload sent to frontend clients before submission."""

    id: str
    quiz_id: str
    order_index: int
    question_type: QuizQuestionType
    difficulty: QuestionDifficulty
    points: float
    negative_points: float
    prompt: str
    prompt_latex: str | None = None
    visual_component: VisualComponentSpec | None = None
    topic_id: str | None = None
    topic_title: str = ""
    concept_ids: list[str] = Field(default_factory=list)
    equation_ids: list[str] = Field(default_factory=list)
    options: list[QuizOption] = Field(default_factory=list)
    blanks: list[FillBlankSlot] = Field(default_factory=list)
    hint: str = ""
    source_refs: list[SourceReference] = Field(default_factory=list)
    lecture_id: str | None = None
    lecture_segment_id: str | None = None


class StoredQuizQuestion(BaseModel):
    """Internal complete question model stored in SQLite (includes confidential answer key)."""

    id: str = Field(min_length=1)
    quiz_id: str = Field(min_length=1)
    order_index: int = Field(ge=0)
    question_type: QuizQuestionType
    difficulty: QuestionDifficulty = "medium"
    points: float = Field(default=1.0, gt=0.0, le=20.0)
    negative_points: float = Field(default=0.0, ge=0.0, le=10.0)
    prompt: str = Field(min_length=5, max_length=1800)
    prompt_latex: str | None = None
    visual_component: VisualComponentSpec | None = None
    topic_id: str | None = None
    topic_title: str = Field(default="", max_length=240)
    concept_ids: list[str] = Field(default_factory=list)
    equation_ids: list[str] = Field(default_factory=list)
    options: list[QuizOption] = Field(default_factory=list)
    blanks: list[FillBlankSlot] = Field(default_factory=list)
    hint: str = Field(default="", max_length=500)
    answer_key: QuizAnswerKey
    explanation: QuestionExplanation
    source_refs: list[SourceReference] = Field(min_length=1)
    lecture_id: str | None = None
    lecture_segment_id: str | None = None
    question_hash: str = ""
    created_at: str = ""

    @model_validator(mode="after")
    def validate_integrity(self) -> "StoredQuizQuestion":
        assert_safe_text(self.prompt, "question.prompt")
        assert_safe_text(self.hint, "question.hint")
        if self.prompt_latex and self.prompt_latex.strip():
            assert_safe_latex(self.prompt_latex, "question.prompt_latex")

        opt_ids = [o.id for o in self.options]
        opt_id_set = set(opt_ids)
        if len(opt_id_set) != len(opt_ids):
            raise ValueError("Question options must have unique IDs.")

        if self.question_type == "single_choice":
            if len(self.options) < 2:
                raise ValueError("single_choice question requires at least 2 options.")
            if not self.answer_key.correct_option_id or self.answer_key.correct_option_id not in opt_id_set:
                raise ValueError("single_choice requires exactly one valid correct_option_id.")

        elif self.question_type == "multiple_choice":
            if len(self.options) < 2:
                raise ValueError("multiple_choice question requires at least 2 options.")
            valid_picks = [oid for oid in self.answer_key.correct_option_ids if oid in opt_id_set]
            if not valid_picks:
                raise ValueError("multiple_choice requires at least one valid correct_option_id.")
            self.answer_key.correct_option_ids = list(dict.fromkeys(valid_picks))

        elif self.question_type == "true_false":
            if self.answer_key.correct_bool is None:
                raise ValueError("true_false question requires correct_bool.")
            self.options = [
                QuizOption(id="true", text="True"),
                QuizOption(id="false", text="False"),
            ]
            self.answer_key.correct_option_id = "true" if self.answer_key.correct_bool else "false"

        elif self.question_type == "numerical":
            if self.answer_key.expected_value is None:
                raise ValueError("numerical question requires expected_value.")
            if self.answer_key.tolerance < 0:
                raise ValueError("numerical tolerance cannot be negative.")

        elif self.question_type == "fill_blank":
            if not self.blanks:
                raise ValueError("fill_blank question requires at least one blank slot.")
            for blank in self.blanks:
                accepted = self.answer_key.blank_answers.get(blank.blank_id, [])
                cleaned = [val.strip() for val in accepted if val and val.strip()]
                if not cleaned:
                    raise ValueError(
                        f"fill_blank slot '{blank.blank_id}' requires at least one accepted answer."
                    )
                self.answer_key.blank_answers[blank.blank_id] = cleaned

        elif self.question_type == "sequence_ordering":
            if len(self.options) < 2:
                raise ValueError("sequence_ordering question requires at least 2 items.")
            expected_ids = self.answer_key.correct_order_ids or opt_ids
            if sorted(expected_ids) != sorted(opt_ids):
                raise ValueError(
                    "sequence_ordering correct_order_ids must match the exact set of item IDs."
                )
            self.answer_key.correct_order_ids = expected_ids

        elif self.question_type in ("short_answer", "conceptual_reasoning"):
            if not (
                self.answer_key.expected_answer.strip()
                or self.answer_key.accepted_keywords
                or self.answer_key.rubric_points
            ):
                raise ValueError(
                    f"{self.question_type} requires expected_answer, accepted_keywords, or rubric_points."
                )

        elif self.question_type == "equation_interpretation":
            if self.options:
                if (
                    not self.answer_key.correct_option_id
                    or self.answer_key.correct_option_id not in opt_id_set
                ):
                    raise ValueError(
                        "equation_interpretation with options requires a valid correct_option_id."
                    )
            elif not (
                self.answer_key.expected_answer.strip() or self.answer_key.accepted_keywords
            ):
                raise ValueError(
                    "equation_interpretation requires options or expected interpretation criteria."
                )

        return self

    def to_public_view(
        self,
        *,
        order_override: int | None = None,
        option_order: list[str] | None = None,
        expose_hint: bool = True,
    ) -> PublicQuizQuestionView:
        """Project strictly into public question payload with zero answer leakage."""
        opts = list(self.options)
        if option_order and opts and self.question_type != "true_false":
            by_id = {opt.id: opt for opt in opts}
            ordered = [by_id[oid] for oid in option_order if oid in by_id]
            remaining = [opt for opt in opts if opt.id not in set(option_order)]
            opts = ordered + remaining
        return PublicQuizQuestionView(
            id=self.id,
            quiz_id=self.quiz_id,
            order_index=self.order_index if order_override is None else order_override,
            question_type=self.question_type,
            difficulty=self.difficulty,
            points=self.points,
            negative_points=self.negative_points,
            prompt=self.prompt,
            prompt_latex=self.prompt_latex,
            visual_component=self.visual_component,
            topic_id=self.topic_id,
            topic_title=self.topic_title,
            concept_ids=self.concept_ids,
            equation_ids=self.equation_ids,
            options=opts,
            blanks=self.blanks,
            hint=self.hint if expose_hint else "",
            source_refs=self.source_refs,
            lecture_id=self.lecture_id,
            lecture_segment_id=self.lecture_segment_id,
        )


class QuizGenerateRequest(BaseModel):
    """Configuration payload for generating a new source-grounded quiz."""

    document_id: str = Field(min_length=1)
    curriculum_id: str | None = None
    lesson_id: str | None = None
    lecture_id: str | None = None
    topic_ids: list[str] = Field(default_factory=list)
    scope: QuizScope = "topic"
    preset: QuizPreset = "topic_10"
    question_count: int | None = Field(default=None, ge=1, le=25)
    difficulty: QuizDifficulty = "mixed"
    question_types: list[QuizQuestionType] = Field(default_factory=list)
    mode: QuizMode = "practice"
    time_limit_seconds: int | None = Field(default=None, ge=30, le=10800)
    negative_marking_enabled: bool = False
    negative_marking_fraction: float = Field(default=0.25, ge=0.0, le=1.0)
    randomize_question_order: bool = False
    randomize_option_order: bool = True
    focus_prompt: str = Field(default="", max_length=600)
    title: str = Field(default="", max_length=200)
    force_regenerate: bool = False

    @model_validator(mode="after")
    def validate_config(self) -> "QuizGenerateRequest":
        assert_safe_text(self.focus_prompt, "focus_prompt")
        assert_safe_text(self.title, "title")
        if self.question_count is None:
            self.question_count = PRESET_QUESTION_COUNTS.get(self.preset, 10)
        return self


class QuizSummary(BaseModel):
    """Metadata summary for a generated quiz and its recent attempt status."""

    id: str
    document_id: str
    curriculum_id: str | None = None
    lesson_id: str | None = None
    lecture_id: str | None = None
    topic_ids: list[str] = Field(default_factory=list)
    title: str
    description: str = ""
    preset: QuizPreset = "topic_10"
    scope: QuizScope = "topic"
    difficulty: QuizDifficulty = "mixed"
    default_mode: QuizMode = "practice"
    question_count: int = 0
    total_points: float = 0.0
    time_limit_seconds: int | None = None
    negative_marking_enabled: bool = False
    negative_marking_fraction: float = 0.25
    randomize_question_order: bool = False
    randomize_option_order: bool = True
    question_types: list[QuizQuestionType] = Field(default_factory=list)
    focus_prompt: str = ""
    status: QuizStatus = "ready"
    provider: str = ""
    model: str = ""
    generation_note: str = ""
    attempt_count: int = 0
    latest_attempt: "QuizAttemptSummary | None" = None
    best_accuracy_percent: float | None = None
    created_at: str
    updated_at: str


class StudentAnswerResponse(BaseModel):
    """Structured response submitted by a learner for one question."""

    selected_option_id: str | None = None
    selected_option_ids: list[str] = Field(default_factory=list)
    selected_bool: bool | None = None
    text_answer: str = Field(default="", max_length=3000)
    numeric_value: float | None = None
    numeric_unit: str = Field(default="", max_length=40)
    blank_values: dict[str, str] = Field(default_factory=dict)
    ordered_ids: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_safety(self) -> "StudentAnswerResponse":
        assert_safe_text(self.text_answer, "response.text_answer")
        assert_safe_text(self.numeric_unit, "response.numeric_unit")
        for v in self.blank_values.values():
            assert_safe_text(v, "response.blank_values")
        return self

    def has_content(self) -> bool:
        return bool(
            self.selected_option_id
            or self.selected_option_ids
            or self.selected_bool is not None
            or self.text_answer.strip()
            or self.numeric_value is not None
            or any(v.strip() for v in self.blank_values.values())
            or self.ordered_ids
        )


class QuizAttemptStartRequest(BaseModel):
    """Start or resume a quiz attempt (practice or assessment)."""

    mode: QuizMode | None = None
    time_limit_seconds: int | None = Field(default=None, ge=30, le=10800)
    randomize_question_order: bool | None = None
    randomize_option_order: bool | None = None
    parent_attempt_id: str | None = None
    retry_filter: RetryFilter = "all"


class QuizRetryRequest(BaseModel):
    """Request to launch a targeted retry attempt from a prior finalized attempt."""

    retry_filter: RetryFilter = "wrong_only"
    mode: QuizMode = "practice"
    time_limit_seconds: int | None = Field(default=None, ge=30, le=10800)


class SaveAnswerRequest(BaseModel):
    """Save answer draft, review flag, and optional Practice Mode check."""

    response: StudentAnswerResponse | None = None
    flagged_for_review: bool | None = None
    check_answer: bool = False
    time_spent_seconds: int | None = Field(default=None, ge=0, le=7200)
    use_ai_grading: bool = False


class SavedAnswerState(BaseModel):
    """Per-question answer state returned inside an attempt; feedback strictly gated by mode/status."""

    question_id: str
    response: StudentAnswerResponse
    flagged_for_review: bool = False
    checked_in_practice: bool = False
    has_answer: bool = False
    time_spent_seconds: int = 0
    answered_at: str | None = None
    updated_at: str
    # Fields below remain None in active Assessment attempts before final submission
    is_correct: bool | None = None
    is_partial: bool = False
    earned_points: float | None = None
    grading_method: GradingMethod | None = None
    grading_feedback: str | None = None
    answer_key: QuizAnswerKey | None = None
    explanation: QuestionExplanation | None = None


class QuizAttemptSummary(BaseModel):
    """Attempt status, server-authoritative timing, and scores (nullable pre-submit)."""

    id: str
    quiz_id: str
    document_id: str
    mode: QuizMode
    status: AttemptStatus
    parent_attempt_id: str | None = None
    retry_filter: RetryFilter = "all"
    question_ids: list[str] = Field(default_factory=list)
    time_limit_seconds: int | None = None
    started_at: str
    expires_at: str | None = None
    remaining_seconds: int | None = None
    submitted_at: str | None = None
    elapsed_seconds: int = 0
    score: float | None = None
    max_score: float = 0.0
    accuracy_percent: float | None = None
    correct_count: int = 0
    partial_count: int = 0
    wrong_count: int = 0
    unanswered_count: int = 0
    negative_deductions: float = 0.0
    auto_submitted: bool = False
    answered_count: int = 0
    flagged_count: int = 0


class QuizDetailResponse(BaseModel):
    """Sanitized quiz details + questions + optional latest attempt summary."""

    quiz: QuizSummary
    questions: list[PublicQuizQuestionView]
    attempts: list[QuizAttemptSummary] = Field(default_factory=list)


class QuizAttemptDetailResponse(BaseModel):
    """Active or completed attempt bundle preserving strict pre-submit confidentiality."""

    quiz: QuizSummary
    attempt: QuizAttemptSummary
    questions: list[PublicQuizQuestionView]
    answers: list[SavedAnswerState]


class TopicBreakdownItem(BaseModel):
    """Performance breakdown for one topic across graded questions."""

    topic_id: str | None = None
    topic_title: str
    question_count: int
    correct_count: int
    partial_count: int
    wrong_count: int
    unanswered_count: int
    earned_points: float
    max_points: float
    accuracy_percent: float


class DifficultyBreakdownItem(BaseModel):
    """Performance breakdown for one difficulty tier."""

    difficulty: QuestionDifficulty
    question_count: int
    correct_count: int
    earned_points: float
    max_points: float
    accuracy_percent: float


class QuizQuestionReviewItem(BaseModel):
    """Full post-submission review entry for one question."""

    question: PublicQuizQuestionView
    student_answer: SavedAnswerState
    answer_key: QuizAnswerKey
    explanation: QuestionExplanation


class QuizResultSummary(BaseModel):
    """Full post-submission summary, score breakdowns, and source-grounded explanations."""

    quiz: QuizSummary
    attempt: QuizAttemptSummary
    topic_breakdown: list[TopicBreakdownItem] = Field(default_factory=list)
    difficulty_breakdown: list[DifficultyBreakdownItem] = Field(default_factory=list)
    weak_topics: list[str] = Field(default_factory=list)
    review_items: list[QuizQuestionReviewItem] = Field(default_factory=list)


class QuizAttemptSubmitRequest(BaseModel):
    """Optional request metadata when finalizing an attempt."""

    use_ai_grading: bool = False


class DocumentQuizAnalyticsResponse(BaseModel):
    """Authentic aggregated quiz analytics computed purely from stored SQLite attempts."""

    document_id: str
    total_quizzes: int = 0
    total_completed_attempts: int = 0
    average_accuracy_percent: float | None = None
    best_accuracy_percent: float | None = None
    total_questions_answered: int = 0
    recent_attempts: list[QuizAttemptSummary] = Field(default_factory=list)
    topic_mastery: list[TopicBreakdownItem] = Field(default_factory=list)
    difficulty_mastery: list[DifficultyBreakdownItem] = Field(default_factory=list)
    weak_topics: list[str] = Field(default_factory=list)
