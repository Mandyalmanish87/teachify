"""Domain exceptions and consistent HTTP error handling."""

import logging
from fastapi import Request
from fastapi.responses import JSONResponse

_logger = logging.getLogger("ai_learning_studio.errors")


class AppError(Exception):
    """Base application exception mapped to a structured HTTP response."""

    def __init__(self, status_code: int, code: str, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.code = code
        self.detail = detail


class InvalidDocumentError(AppError):
    """Raised when an uploaded file is missing, non-PDF, encrypted, or malformed."""

    def __init__(self, detail: str, status_code: int = 422, code: str = "invalid_document") -> None:
        super().__init__(status_code=status_code, code=code, detail=detail)


class DocumentTooLargeError(AppError):
    """Raised when an uploaded PDF exceeds the configured maximum size."""

    def __init__(self, max_upload_mb: int) -> None:
        super().__init__(
            status_code=413,
            code="document_too_large",
            detail=f"PDF exceeds the {max_upload_mb} MB upload limit.",
        )


class DocumentNotFoundError(AppError):
    """Raised when a requested document ID does not exist."""

    def __init__(self, document_id: str) -> None:
        super().__init__(
            status_code=404,
            code="document_not_found",
            detail=f"Document '{document_id}' was not found.",
        )


class PageNotFoundError(AppError):
    """Raised when a requested PDF page number is outside the document range."""

    def __init__(self, document_id: str, page_number: int, page_count: int) -> None:
        super().__init__(
            status_code=404,
            code="page_not_found",
            detail=f"Page {page_number} does not exist in document '{document_id}' (1–{page_count}).",
        )


class DocumentUnprocessableForLessonError(AppError):
    """Raised when a document lacks selectable text required for lesson planning."""

    def __init__(self, detail: str) -> None:
        super().__init__(
            status_code=422,
            code="document_no_selectable_text",
            detail=detail,
        )


class SectionNotFoundError(AppError):
    """Raised when a requested section ID does not belong to the target document."""

    def __init__(self, section_id: str) -> None:
        super().__init__(
            status_code=404,
            code="section_not_found",
            detail=f"Section '{section_id}' was not found in this document.",
        )


class LessonNotFoundError(AppError):
    """Raised when a requested lesson plan ID does not exist."""

    def __init__(self, lesson_id: str) -> None:
        super().__init__(
            status_code=404,
            code="lesson_not_found",
            detail=f"Lesson plan '{lesson_id}' was not found.",
        )


class TopicNotFoundError(AppError):
    """Raised when a requested knowledge topic ID does not exist."""

    def __init__(self, topic_id: str) -> None:
        super().__init__(
            status_code=404,
            code="topic_not_found",
            detail=f"Knowledge topic '{topic_id}' was not found.",
        )


class KnowledgeNotFoundError(AppError):
    """Raised when a document has not yet been analyzed for structured knowledge."""

    def __init__(self, document_id: str) -> None:
        super().__init__(
            status_code=404,
            code="knowledge_not_found",
            detail=f"Knowledge structure has not been generated for document '{document_id}'.",
        )


class KnowledgeRequiredError(AppError):
    """Raised when curriculum generation is requested before Day 6 understanding completes."""

    def __init__(self, document_id: str) -> None:
        super().__init__(
            status_code=422,
            code="knowledge_required",
            detail=(
                f"Document understanding must complete for document '{document_id}' "
                "before generating a curriculum."
            ),
        )


class CurriculumNotFoundError(AppError):
    """Raised when a requested curriculum or curriculum lesson does not exist."""

    def __init__(self, identifier: str) -> None:
        super().__init__(
            status_code=404,
            code="curriculum_not_found",
            detail=f"Curriculum '{identifier}' was not found.",
        )


class CurriculumLessonNotFoundError(AppError):
    """Raised when a lesson ID does not exist inside the target curriculum."""

    def __init__(self, curriculum_id: str, lesson_id: str) -> None:
        super().__init__(
            status_code=404,
            code="curriculum_lesson_not_found",
            detail=f"Lesson '{lesson_id}' was not found in curriculum '{curriculum_id}'.",
        )


class ConversationNotFoundError(AppError):
    """Raised when a requested tutoring conversation ID does not exist."""

    def __init__(self, conversation_id: str) -> None:
        super().__init__(
            status_code=404,
            code="conversation_not_found",
            detail=f"Conversation '{conversation_id}' was not found.",
        )


class EmptyConversationRegenerateError(AppError):
    """Raised when regenerating the last response in a conversation with no messages yet."""

    def __init__(self, conversation_id: str) -> None:
        super().__init__(
            status_code=422,
            code="conversation_has_no_turns",
            detail=f"Conversation '{conversation_id}' has no student turn to regenerate yet.",
        )


class LectureNotFoundError(AppError):
    """Raised when a requested lecture ID does not exist."""

    def __init__(self, lecture_id: str) -> None:
        super().__init__(
            status_code=404,
            code="lecture_not_found",
            detail=f"Lecture '{lecture_id}' was not found.",
        )


class InvalidLectureProgressError(AppError):
    """Raised when progress update references sections or segments outside the target lecture."""

    def __init__(self, detail: str) -> None:
        super().__init__(
            status_code=422,
            code="invalid_lecture_progress",
            detail=detail,
        )


class AIConfigurationError(AppError):
    """Raised when the configured AI provider or API key is missing/invalid."""

    def __init__(self, detail: str) -> None:
        super().__init__(
            status_code=503,
            code="ai_not_configured",
            detail=detail,
        )


class AIAuthenticationError(AppError):
    """Raised when the upstream AI provider rejects backend credentials."""

    def __init__(
        self,
        detail: str = "AI provider authentication failed. Check GEMINI_API_KEY in backend/.env.",
    ) -> None:
        super().__init__(
            status_code=502,
            code="ai_authentication_failed",
            detail=detail,
        )


class AIInvalidModelError(AppError):
    """Raised when the configured AI model does not exist or rejects the request schema."""

    def __init__(
        self,
        detail: str = "The configured AI model is unavailable or unsupported. Check GEMINI_MODEL in backend/.env.",
    ) -> None:
        super().__init__(
            status_code=502,
            code="ai_invalid_model",
            detail=detail,
        )


class AIQuotaExceededError(AppError):
    """Raised when the upstream AI provider returns rate-limit or quota errors."""

    def __init__(
        self,
        detail: str = "AI provider quota or rate limit was exceeded. Please wait briefly before retrying.",
    ) -> None:
        super().__init__(
            status_code=429,
            code="ai_quota_exceeded",
            detail=detail,
        )


class AIProviderOverloadedError(AppError):
    """Raised when all configured AI models report temporary overload (503/502/500)."""

    def __init__(
        self,
        detail: str = "All configured AI models are temporarily overloaded. Any completed lesson stages were saved and can be resumed.",
    ) -> None:
        super().__init__(
            status_code=503,
            code="ai_provider_overloaded",
            detail=detail,
        )


class AITimeoutError(AppError):
    """Raised when AI generation exceeds request timeout across retries/fallbacks."""

    def __init__(
        self,
        detail: str = "The AI provider timed out before completing the response. Any completed topics were saved and can be resumed.",
    ) -> None:
        super().__init__(
            status_code=504,
            code="ai_timeout",
            detail=detail,
        )


class AIInvalidResponseError(AppError):
    """Raised when an AI provider returns malformed JSON, invalid schema, or bad citations."""

    def __init__(self, detail: str) -> None:
        super().__init__(
            status_code=502,
            code="ai_invalid_response",
            detail=detail,
        )


class AIProviderError(AppError):
    """Raised for unexpected upstream AI provider failures."""

    def __init__(self, detail: str = "AI provider request failed unexpectedly.") -> None:
        super().__init__(
            status_code=502,
            code="ai_provider_error",
            detail=detail,
        )


class AudioNotFoundError(AppError):
    """Raised when a requested audio asset or job does not exist."""

    def __init__(self, identifier: str) -> None:
        super().__init__(
            status_code=404,
            code="audio_not_found",
            detail=f"Audio resource '{identifier}' was not found.",
        )


class InvalidAudioStorageKeyError(AppError):
    """Raised when an audio storage path fails safety confinement checks."""

    def __init__(self, detail: str = "Invalid audio storage path.") -> None:
        super().__init__(
            status_code=400,
            code="invalid_audio_path",
            detail=detail,
        )


class TTSUnavailableError(AppError):
    """Raised when no configured TTS provider is available."""

    def __init__(self, detail: str = "Text-to-speech synthesis is currently unavailable.") -> None:
        super().__init__(
            status_code=503,
            code="tts_unavailable",
            detail=detail,
        )


class TTSRateLimitError(AppError):
    """Raised when the TTS provider enforces a temporary rate limit."""

    def __init__(self, detail: str = "Text-to-speech provider rate limit reached. Please retry shortly.") -> None:
        super().__init__(
            status_code=429,
            code="tts_rate_limited",
            detail=detail,
        )


class TTSTimeoutError(AppError):
    """Raised when text-to-speech synthesis exceeds the configured timeout."""

    def __init__(self, detail: str = "Text-to-speech generation timed out. Please retry.") -> None:
        super().__init__(
            status_code=504,
            code="tts_timeout",
            detail=detail,
        )


class AudioGenerationError(AppError):
    """Raised when speech synthesis or audio persistence fails."""

    def __init__(self, detail: str = "Audio generation failed.", status_code: int = 502) -> None:
        super().__init__(
            status_code=status_code,
            code="audio_generation_error",
            detail=detail,
        )


class TimelineNotFoundError(AppError):
    """Raised when a requested teaching timeline does not exist."""

    def __init__(self, identifier: str) -> None:
        super().__init__(
            status_code=404,
            code="timeline_not_found",
            detail=f"Teaching timeline for '{identifier}' was not found.",
        )


class TimelineValidationError(AppError):
    """Raised when a generated timeline fails integrity or reference checks."""

    def __init__(self, detail: str) -> None:
        super().__init__(
            status_code=422,
            code="timeline_validation_error",
            detail=detail,
        )


class QuizNotFoundError(AppError):
    """Raised when a requested quiz ID does not exist."""

    def __init__(self, quiz_id: str) -> None:
        super().__init__(
            status_code=404,
            code="quiz_not_found",
            detail=f"Quiz '{quiz_id}' was not found.",
        )


class QuizAttemptNotFoundError(AppError):
    """Raised when a requested quiz attempt ID does not exist."""

    def __init__(self, attempt_id: str) -> None:
        super().__init__(
            status_code=404,
            code="quiz_attempt_not_found",
            detail=f"Quiz attempt '{attempt_id}' was not found.",
        )


class QuizAttemptSubmittedError(AppError):
    """Raised when mutating or re-submitting a finalized quiz attempt, or reading unsubmitted assessment results."""

    def __init__(self, detail: str = "This quiz attempt has already been submitted and answers are locked.") -> None:
        super().__init__(
            status_code=409,
            code="quiz_attempt_conflict",
            detail=detail,
        )


class QuizValidationError(AppError):
    """Raised when quiz configuration, questions, or submissions fail integrity checks."""

    def __init__(self, detail: str) -> None:
        super().__init__(
            status_code=422,
            code="quiz_validation_error",
            detail=detail,
        )


class SavedLessonNotFoundError(AppError):
    """Raised when a requested saved lesson bookmark ID does not exist."""

    def __init__(self, saved_id: str) -> None:
        super().__init__(
            status_code=404,
            code="saved_lesson_not_found",
            detail=f"Saved lesson bookmark '{saved_id}' was not found.",
        )


class LessonNoteNotFoundError(AppError):
    """Raised when a requested personal lesson note ID does not exist."""

    def __init__(self, note_id: str) -> None:
        super().__init__(
            status_code=404,
            code="lesson_note_not_found",
            detail=f"Lesson note '{note_id}' was not found.",
        )


class AuthenticationRequiredError(AppError):
    """Raised when an endpoint requires a valid user session or bearer token."""

    def __init__(self, detail: str = "Authentication required. Please sign in to continue.") -> None:
        super().__init__(
            status_code=401,
            code="authentication_required",
            detail=detail,
        )


class InvalidCredentialsError(AppError):
    """Raised when email/password sign-in fails verification."""

    def __init__(self, detail: str = "Invalid email or password.") -> None:
        super().__init__(
            status_code=401,
            code="invalid_credentials",
            detail=detail,
        )


class AccountExistsError(AppError):
    """Raised when attempting to register an already used email address."""

    def __init__(self, email: str) -> None:
        super().__init__(
            status_code=409,
            code="account_already_exists",
            detail=f"An account for '{email}' is already registered.",
        )


class ResourceForbiddenError(AppError):
    """Raised when an authenticated user attempts to access another user's private resource."""

    def __init__(self, detail: str = "You do not have permission to access this resource.") -> None:
        super().__init__(
            status_code=403,
            code="resource_forbidden",
            detail=detail,
        )


class RateLimitExceededError(AppError):
    """Raised when a client exceeds configured rate limits for expensive operations."""

    def __init__(self, retry_after_seconds: int) -> None:
        self.retry_after_seconds = max(1, int(retry_after_seconds))
        super().__init__(
            status_code=429,
            code="rate_limit_exceeded",
            detail=f"Too many requests. Please retry in {self.retry_after_seconds} seconds.",
        )


class ClassroomRunNotFoundError(AppError):
    """Raised when a requested classroom generation run ID does not exist."""

    def __init__(self, run_id: str) -> None:
        super().__init__(
            status_code=404,
            code="classroom_run_not_found",
            detail=f"Classroom generation run '{run_id}' was not found.",
        )


class ClassroomDeckNotFoundError(AppError):
    """Raised when a requested classroom deck ID does not exist."""

    def __init__(self, deck_id: str) -> None:
        super().__init__(
            status_code=404,
            code="classroom_deck_not_found",
            detail=f"Classroom deck '{deck_id}' was not found.",
        )


class InvalidRunTransitionError(AppError):
    """Raised when an operation attempts an illegal classroom run state transition."""

    def __init__(self, current_status: str, target_status: str, detail: str = "") -> None:
        msg = detail or f"Cannot transition classroom run from '{current_status}' to '{target_status}'."
        super().__init__(
            status_code=409,
            code="invalid_run_transition",
            detail=msg,
        )


class ClassroomOutlineNotReadyError(AppError):
    """Raised when confirming or regenerating an outline that is empty or invalid."""

    def __init__(self, detail: str = "Classroom teaching outline is not ready or contains no valid items.") -> None:
        super().__init__(
            status_code=422,
            code="classroom_outline_invalid",
            detail=detail,
        )


async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
    """Serialize domain errors cleanly while keeping standard `detail` compatibility."""
    headers = (
        {"Retry-After": str(exc.retry_after_seconds)}
        if isinstance(exc, RateLimitExceededError)
        else None
    )
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "code": exc.code},
        headers=headers,
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Log unexpected server errors safely without leaking internals to HTTP callers."""
    _logger.exception(
        "Unhandled server exception",
        extra={
            "event": "unhandled_exception",
            "method": request.method,
            "path": request.url.path,
        },
        exc_info=exc,
    )
    return JSONResponse(
        status_code=500,
        content={
            "detail": "An unexpected internal error occurred. Check server logs for details.",
            "code": "internal_server_error",
        },
    )
