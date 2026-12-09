"""Pydantic schemas and strict source-citation audit helpers for grounded AI Tutor QA."""

from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.core.exceptions import AIInvalidResponseError
from app.models.document import DocumentDetail
from app.models.lecture import LectureContextSnapshot
from app.models.lesson import (
    MAX_LATEX_LENGTH,
    SourceReference,
    assert_safe_latex,
    assert_safe_strings,
    assert_safe_text,
)
from app.models.whiteboard import WhiteboardContextSnapshot

TeachingMode = Literal["explain_simply", "step_by_step", "deep_dive", "exam_prep"]
GroundingStatus = Literal["grounded", "partially_grounded", "insufficient_source"]
EvidenceStatus = Literal["strong_support", "partial_support", "supplementary", "insufficient_source"]
ClaimSupportType = Literal["direct_pdf", "inferred_from_pdf", "supplementary", "insufficient_source"]


class ConversationTurn(BaseModel):
    """Single bounded turn in an interactive classroom follow-up conversation."""

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=1500)

    @model_validator(mode="after")
    def validate_safety(self) -> "ConversationTurn":
        assert_safe_text(self.content, "conversation_turn.content")
        return self


class GroundedAnswerRequest(BaseModel):
    """Payload to ask a PDF-grounded question in the AI Classroom."""

    document_id: str = Field(min_length=1)
    question: str = Field(min_length=2, max_length=1200)
    lesson_id: str | None = None
    topic_id: str | None = None
    teaching_mode: TeachingMode = "step_by_step"
    page_constraints: list[int] | None = None
    conversation_history: list[ConversationTurn] = Field(default_factory=list, max_length=10)
    whiteboard_context: WhiteboardContextSnapshot | None = None
    lecture_context: LectureContextSnapshot | None = None

    @model_validator(mode="after")
    def validate_safety(self) -> "GroundedAnswerRequest":
        assert_safe_text(self.question, "question")
        return self


class GroundedConcept(BaseModel):
    """Key definition extracted from the PDF alongside optional teacher intuition."""

    term: str = Field(min_length=1)
    definition_from_pdf: str = Field(min_length=1)
    explanation: str = ""
    source_refs: list[SourceReference] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_safety(self) -> "GroundedConcept":
        assert_safe_text(self.term, "grounded_concept.term")
        assert_safe_text(self.definition_from_pdf, "grounded_concept.definition_from_pdf")
        assert_safe_text(self.explanation, "grounded_concept.explanation")
        return self


class GroundedEquation(BaseModel):
    """Equation cited from retrieved PDF pages."""

    label: str = Field(min_length=1)
    latex: str = Field(min_length=1, max_length=MAX_LATEX_LENGTH)
    meaning: str = Field(min_length=1)
    source_refs: list[SourceReference] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_safety(self) -> "GroundedEquation":
        assert_safe_text(self.label, "grounded_equation.label")
        assert_safe_latex(self.latex, "grounded_equation.latex")
        assert_safe_text(self.meaning, "grounded_equation.meaning")
        return self


class GroundedExample(BaseModel):
    """Example supporting the answer, clearly distinguishing PDF examples vs supplementary ones."""

    title: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    is_from_pdf: bool = True
    source_refs: list[SourceReference] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_safety(self) -> "GroundedExample":
        assert_safe_text(self.title, "grounded_example.title")
        assert_safe_text(self.summary, "grounded_example.summary")
        return self


class EvidenceCitation(BaseModel):
    """Server-verified citation resolving directly to a persisted PDF evidence passage."""

    evidence_id: str = Field(min_length=1)
    document_id: str = Field(min_length=1)
    page_number: int = Field(ge=1)
    paragraph_index: int = Field(ge=0)
    section_id: str | None = None
    start_offset: int = Field(ge=0)
    end_offset: int = Field(ge=1)
    excerpt: str = Field(default="", max_length=320)

    @model_validator(mode="after")
    def validate_safety(self) -> "EvidenceCitation":
        assert_safe_text(self.excerpt, "evidence_citation.excerpt")
        return self


class GroundedClaim(BaseModel):
    """Claim-level verification unit separating PDF-proven statements from supplementary notes."""

    claim_id: str = Field(min_length=1)
    claim_text: str = Field(min_length=1)
    support_type: ClaimSupportType
    evidence_status: EvidenceStatus
    evidence_ids: list[str] = Field(default_factory=list)
    citations: list[EvidenceCitation] = Field(default_factory=list)
    supplementary_note: str = ""
    warning: str = ""

    @model_validator(mode="after")
    def validate_safety(self) -> "GroundedClaim":
        assert_safe_text(self.claim_text, "grounded_claim.claim_text")
        assert_safe_text(self.supplementary_note, "grounded_claim.supplementary_note")
        assert_safe_text(self.warning, "grounded_claim.warning")
        return self


class RetrievedEvidenceSummary(BaseModel):
    """Transparent summary of one retrieved evidence passage and its deterministic ranking reasons."""

    evidence_id: str
    page_number: int = Field(ge=1)
    paragraph_index: int = Field(ge=0)
    section_id: str | None = None
    start_offset: int = Field(ge=0)
    end_offset: int = Field(ge=1)
    excerpt: str
    score: float = 0.0
    score_reasons: list[str] = Field(default_factory=list)


class RetrievalDiagnostics(BaseModel):
    """Transparent telemetry on what extracted SQLite pages and evidence units were retrieved."""

    total_pages: int = Field(ge=1)
    text_pages_searched: int = Field(ge=0)
    ocr_needed_pages_skipped: list[int] = Field(default_factory=list)
    empty_pages_skipped: list[int] = Field(default_factory=list)
    pages_retrieved: list[int] = Field(default_factory=list)
    matched_keywords: list[str] = Field(default_factory=list)
    context_chars: int = Field(default=0, ge=0)
    truncated: bool = False
    has_relevant_matches: bool = False
    retrieved_evidence: list[RetrievedEvidenceSummary] = Field(default_factory=list)
    knowledge_matches: list[str] = Field(default_factory=list)
    retrieval_strategy: str = "hybrid_passage_kg"


class ContextPagePreview(BaseModel):
    """Single retrieved page slice returned by diagnostic context preview."""

    page_number: int = Field(ge=1)
    char_count: int = Field(ge=0)
    truncated: bool = False
    excerpt: str


class ContextPreviewResponse(BaseModel):
    """Retrieval preview without executing an upstream AI request."""

    document_id: str
    question: str
    diagnostics: RetrievalDiagnostics
    pages: list[ContextPagePreview] = Field(default_factory=list)


class AIProviderStatusResponse(BaseModel):
    """Backend AI provider health & capability report without credentials."""

    provider: str
    primary_model: str
    fallback_models: list[str] = Field(default_factory=list)
    configured: bool
    available: bool
    status_message: str
    timeout_seconds: int = Field(ge=1)
    cooling_down_models: list[str] = Field(default_factory=list)


class GroundedAnswerResponse(BaseModel):
    """Validated AI Tutor response separating PDF evidence from supplementary guidance."""

    document_id: str
    document_title: str
    question: str
    grounding_status: GroundingStatus
    evidence_status: EvidenceStatus = "strong_support"
    evidence_status_explanation: str = ""
    teaching_mode: TeachingMode = "step_by_step"
    main_explanation: str = Field(min_length=1)
    claims: list[GroundedClaim] = Field(default_factory=list)
    steps: list[str] = Field(default_factory=list)
    supplementary_explanation: str = ""
    document_evidence_summary: str = ""
    key_concepts: list[GroundedConcept] = Field(default_factory=list)
    equations: list[GroundedEquation] = Field(default_factory=list)
    examples: list[GroundedExample] = Field(default_factory=list)
    key_takeaways: list[str] = Field(default_factory=list)
    check_question: str = ""
    follow_up_resolution: str = ""
    source_refs: list[SourceReference] = Field(default_factory=list)
    follow_up_suggestions: list[str] = Field(default_factory=list)
    retrieval: RetrievalDiagnostics
    provider: str
    model: str
    latency_ms: int = Field(default=0, ge=0)
    fallback_used: bool = False
    input_tokens: int | None = None
    output_tokens: int | None = None

    @model_validator(mode="after")
    def validate_safety(self) -> "GroundedAnswerResponse":
        assert_safe_text(self.main_explanation, "main_explanation")
        assert_safe_text(self.evidence_status_explanation, "evidence_status_explanation")
        assert_safe_strings(self.steps, "steps")
        assert_safe_text(self.supplementary_explanation, "supplementary_explanation")
        assert_safe_text(self.document_evidence_summary, "document_evidence_summary")
        assert_safe_strings(self.key_takeaways, "key_takeaways")
        assert_safe_text(self.check_question, "check_question")
        assert_safe_text(self.follow_up_resolution, "follow_up_resolution")
        assert_safe_strings(self.follow_up_suggestions, "follow_up_suggestions")
        return self


def audit_grounded_answer_citations(
    answer: GroundedAnswerResponse,
    *,
    document: DocumentDetail,
    retrieved_pages: set[int],
) -> None:
    """Strictly verify all citations refer ONLY to retrieved pages and real document sections."""
    valid_section_ids = {sec.id for sec in document.sections}

    def _check_refs(refs: list[SourceReference], context_label: str) -> None:
        for ref in refs:
            if ref.document_id != document.document_id:
                raise AIInvalidResponseError(
                    f"AI citation in {context_label} referenced mismatched document '{ref.document_id}'."
                )
            if ref.page_number < 1 or ref.page_number > document.page_count:
                raise AIInvalidResponseError(
                    f"AI cited out-of-range PDF page {ref.page_number} (document has pages 1–{document.page_count})."
                )
            if retrieved_pages and ref.page_number not in retrieved_pages:
                raise AIInvalidResponseError(
                    f"AI cited PDF page {ref.page_number}, which was not among retrieved source pages "
                    f"({sorted(retrieved_pages)})."
                )
            if ref.section_id is not None and ref.section_id not in valid_section_ids:
                raise AIInvalidResponseError(
                    f"AI referenced nonexistent section_id '{ref.section_id}' in {context_label}."
                )

    _check_refs(answer.source_refs, "answer.source_refs")
    for concept in answer.key_concepts:
        _check_refs(concept.source_refs, f"key_concept '{concept.term}'")
    for eq in answer.equations:
        _check_refs(eq.source_refs, f"equation '{eq.label}'")
    for ex in answer.examples:
        if ex.is_from_pdf and not ex.source_refs:
            raise AIInvalidResponseError(
                f"PDF example '{ex.title}' must cite at least one retrieved page."
            )
        _check_refs(ex.source_refs, f"example '{ex.title}'")
