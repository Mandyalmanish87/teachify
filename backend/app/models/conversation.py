"""Pydantic schemas for Day 8 persistent tutoring conversations and multi-turn messages."""

from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.models.lecture import LectureContextSnapshot
from app.models.lesson import SourceReference, assert_safe_strings, assert_safe_text
from app.models.qa import (
    EvidenceStatus,
    GroundedClaim,
    GroundedConcept,
    GroundedEquation,
    GroundedExample,
    GroundingStatus,
    RetrievalDiagnostics,
    TeachingMode,
)
from app.models.whiteboard import WhiteboardContextSnapshot

ConversationStatus = Literal["active", "archived"]
MessageRole = Literal["user", "assistant"]


class ConversationCreateRequest(BaseModel):
    """Create a new persistent classroom tutoring conversation."""

    document_id: str = Field(min_length=1)
    curriculum_id: str | None = None
    lesson_id: str | None = None
    topic_id: str | None = None
    title: str = Field(default="", max_length=160)
    teaching_mode: TeachingMode = "step_by_step"

    @model_validator(mode="after")
    def validate_safety(self) -> "ConversationCreateRequest":
        if self.title:
            assert_safe_text(self.title, "conversation.title")
        return self


class ConversationUpdateRequest(BaseModel):
    """Rename a conversation, change its teaching mode, or update archive state."""

    title: str | None = Field(default=None, min_length=1, max_length=160)
    teaching_mode: TeachingMode | None = None
    status: ConversationStatus | None = None

    @model_validator(mode="after")
    def validate_safety(self) -> "ConversationUpdateRequest":
        if self.title is not None:
            cleaned = self.title.strip()
            if not cleaned:
                raise ValueError("Conversation title cannot be empty.")
            assert_safe_text(cleaned, "conversation.title")
            self.title = cleaned
        return self


class ConversationMessageCreateRequest(BaseModel):
    """Student prompt submitted inside a persistent tutoring conversation."""

    content: str = Field(min_length=1, max_length=2000)
    teaching_mode: TeachingMode | None = None
    lesson_id: str | None = None
    topic_id: str | None = None
    page_constraints: list[int] | None = None
    client_request_id: str | None = Field(default=None, max_length=80)
    whiteboard_context: WhiteboardContextSnapshot | None = None
    lecture_context: LectureContextSnapshot | None = None

    @model_validator(mode="after")
    def validate_safety(self) -> "ConversationMessageCreateRequest":
        cleaned = self.content.strip()
        if not cleaned:
            raise ValueError("Message content cannot be blank.")
        assert_safe_text(cleaned, "message.content")
        self.content = cleaned
        return self


class TutorStructuredMessage(BaseModel):
    """Validated structured tutor payload stored with assistant conversation messages."""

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
    follow_up_suggestions: list[str] = Field(default_factory=list)
    retrieval: RetrievalDiagnostics | None = None
    provider: str = ""
    model: str = ""
    latency_ms: int = 0
    fallback_used: bool = False

    @model_validator(mode="after")
    def validate_safety(self) -> "TutorStructuredMessage":
        assert_safe_text(self.main_explanation, "tutor.main_explanation")
        assert_safe_text(self.evidence_status_explanation, "tutor.evidence_status_explanation")
        assert_safe_strings(self.steps, "tutor.steps")
        assert_safe_text(self.supplementary_explanation, "tutor.supplementary_explanation")
        assert_safe_text(self.document_evidence_summary, "tutor.document_evidence_summary")
        assert_safe_strings(self.key_takeaways, "tutor.key_takeaways")
        assert_safe_text(self.check_question, "tutor.check_question")
        assert_safe_text(self.follow_up_resolution, "tutor.follow_up_resolution")
        assert_safe_strings(self.follow_up_suggestions, "tutor.follow_up_suggestions")
        return self


class ConversationMessage(BaseModel):
    """Persisted turn (student or interactive tutor) in strict sequence order."""

    id: str
    conversation_id: str
    role: MessageRole
    content: str
    teaching_mode: TeachingMode = "step_by_step"
    structured_response: TutorStructuredMessage | None = None
    citations: list[SourceReference] = Field(default_factory=list)
    sequence_number: int = Field(ge=1)
    created_at: str


class ConversationSummary(BaseModel):
    """Metadata summary for listing saved document conversations."""

    id: str
    document_id: str
    curriculum_id: str | None = None
    lesson_id: str | None = None
    topic_id: str | None = None
    title: str
    teaching_mode: TeachingMode = "step_by_step"
    status: ConversationStatus = "active"
    message_count: int = Field(default=0, ge=0)
    last_message_preview: str = ""
    created_at: str
    updated_at: str


class ConversationDetail(ConversationSummary):
    """Complete conversation state alongside ordered message history."""

    messages: list[ConversationMessage] = Field(default_factory=list)


class ConversationTurnResponse(BaseModel):
    """Response returned after sending a prompt or regenerating the last tutor answer."""

    conversation: ConversationSummary
    user_message: ConversationMessage
    assistant_message: ConversationMessage
    reused_duplicate: bool = False


class ConversationDeleteResponse(BaseModel):
    """Confirmation payload returned after deleting a conversation."""

    conversation_id: str
    deleted: bool = True
