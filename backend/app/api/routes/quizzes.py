"""HTTP routes for Day 16 Quiz Generation, Attempts, Grading, Results & Analytics."""

from fastapi import APIRouter, Depends

from app.api.dependencies import (
    enforce_request_ownership,
    get_access_service,
    get_current_owner_id,
    get_quiz_service,
    limit_generation_requests,
)
from app.services.access_service import AccessControlService
from app.models.quiz import (
    DocumentQuizAnalyticsResponse,
    QuizAttemptDetailResponse,
    QuizAttemptStartRequest,
    QuizAttemptSubmitRequest,
    QuizDetailResponse,
    QuizGenerateRequest,
    QuizResultSummary,
    QuizRetryRequest,
    QuizSummary,
    SaveAnswerRequest,
    SavedAnswerState,
)
from app.services.quiz_service import QuizService

router = APIRouter(tags=["quizzes"], dependencies=[Depends(enforce_request_ownership)])


@router.post(
    "/quizzes/generate",
    response_model=QuizDetailResponse,
    dependencies=[Depends(limit_generation_requests)],
)
async def generate_quiz(
    payload: QuizGenerateRequest,
    owner_id: str = Depends(get_current_owner_id),
    access: AccessControlService = Depends(get_access_service),
    service: QuizService = Depends(get_quiz_service),
) -> QuizDetailResponse:
    """Generate (or reuse cached) source-grounded quiz using bounded retrieval."""
    access.require_document_owner(payload.document_id, owner_id)
    return await service.generate_quiz(payload)


@router.get("/documents/{document_id}/quizzes", response_model=list[QuizSummary])
def list_document_quizzes(
    document_id: str,
    service: QuizService = Depends(get_quiz_service),
) -> list[QuizSummary]:
    """List generated quizzes for an uploaded document."""
    return service.list_quizzes_for_document(document_id)


@router.get("/quizzes/{quiz_id}", response_model=QuizDetailResponse)
def get_quiz(
    quiz_id: str,
    service: QuizService = Depends(get_quiz_service),
) -> QuizDetailResponse:
    """Fetch sanitized quiz details without exposing answer keys."""
    return service.get_quiz(quiz_id)


@router.delete("/quizzes/{quiz_id}")
def delete_quiz(
    quiz_id: str,
    service: QuizService = Depends(get_quiz_service),
) -> dict:
    """Delete a quiz and its cascaded questions, attempts, and answers."""
    return service.delete_quiz(quiz_id)


@router.post("/quizzes/{quiz_id}/attempts", response_model=QuizAttemptDetailResponse)
def start_quiz_attempt(
    quiz_id: str,
    payload: QuizAttemptStartRequest | None = None,
    service: QuizService = Depends(get_quiz_service),
) -> QuizAttemptDetailResponse:
    """Start a Practice or Timed Assessment quiz attempt with server-authoritative clock."""
    return service.start_attempt(quiz_id, payload or QuizAttemptStartRequest())


@router.get("/quiz-attempts/{attempt_id}", response_model=QuizAttemptDetailResponse)
def get_quiz_attempt(
    attempt_id: str,
    service: QuizService = Depends(get_quiz_service),
) -> QuizAttemptDetailResponse:
    """Retrieve active or finalized attempt while enforcing timer expiration & answer confidentiality."""
    return service.get_attempt(attempt_id)


@router.patch("/quiz-attempts/{attempt_id}/answers/{question_id}", response_model=SavedAnswerState)
async def save_quiz_answer(
    attempt_id: str,
    question_id: str,
    payload: SaveAnswerRequest,
    service: QuizService = Depends(get_quiz_service),
) -> SavedAnswerState:
    """Persist student response draft, review flag, and optional Practice Mode instant check."""
    return await service.save_answer(
        attempt_id=attempt_id,
        question_id=question_id,
        request=payload,
    )


@router.post("/quiz-attempts/{attempt_id}/submit", response_model=QuizResultSummary)
async def submit_quiz_attempt(
    attempt_id: str,
    payload: QuizAttemptSubmitRequest | None = None,
    service: QuizService = Depends(get_quiz_service),
) -> QuizResultSummary:
    """Finalize attempt and compute authoritative server-side grades and explanations."""
    req = payload or QuizAttemptSubmitRequest()
    return await service.submit_attempt(
        attempt_id=attempt_id,
        use_ai_grading=req.use_ai_grading,
    )


@router.get("/quiz-attempts/{attempt_id}/results", response_model=QuizResultSummary)
def get_quiz_attempt_results(
    attempt_id: str,
    service: QuizService = Depends(get_quiz_service),
) -> QuizResultSummary:
    """Fetch complete post-submission grading breakdown and verified PDF review references."""
    return service.get_attempt_results(attempt_id)


@router.post("/quiz-attempts/{attempt_id}/retry", response_model=QuizAttemptDetailResponse)
def retry_quiz_attempt(
    attempt_id: str,
    payload: QuizRetryRequest | None = None,
    service: QuizService = Depends(get_quiz_service),
) -> QuizAttemptDetailResponse:
    """Create a fresh retry attempt targeting wrong, flagged, or all questions."""
    return service.retry_attempt(attempt_id, payload or QuizRetryRequest())


@router.get("/documents/{document_id}/quiz-analytics", response_model=DocumentQuizAnalyticsResponse)
def get_document_quiz_analytics(
    document_id: str,
    service: QuizService = Depends(get_quiz_service),
) -> DocumentQuizAnalyticsResponse:
    """Compute authentic mastery analytics across finalized document quiz attempts."""
    return service.get_document_analytics(document_id)
