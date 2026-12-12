"""FastAPI dependency providers."""

from fastapi import Depends, Request

from app.core.config import Settings
from app.core.exceptions import AuthenticationRequiredError, RateLimitExceededError
from app.core.security import InMemoryRateLimiter
from app.db.auth_repository import AuthRepository
from app.db.audio_repository import AudioRepository
from app.db.classroom_run_repository import ClassroomRunRepository
from app.db.conversation_repository import ConversationRepository
from app.db.timeline_repository import TimelineRepository
from app.db.curriculum_repository import CurriculumRepository
from app.db.document_repository import DocumentRepository
from app.db.evidence_repository import EvidenceRepository
from app.db.knowledge_repository import KnowledgeRepository
from app.db.lecture_repository import LectureRepository
from app.db.lesson_repository import LessonRepository
from app.db.quiz_repository import QuizRepository
from app.db.study_records_repository import StudyRecordsRepository
from app.db.whiteboard_repository import WhiteboardRepository
from app.services.access_service import AccessControlService, LOCAL_OWNER_ID
from app.services.audio_service import AudioService
from app.services.auth_service import AuthService
from app.services.classroom_generation_service import ClassroomGenerationService
from app.services.conversation_service import ConversationTutorService
from app.services.sync_timeline_service import SyncTimelineService
from app.services.curriculum_planner import CurriculumPlannerService
from app.services.document_service import DocumentService
from app.services.document_understanding import DocumentUnderstandingService
from app.services.grounded_qa import GroundedQAService
from app.services.lecture_generator import LectureGeneratorService
from app.services.lesson_planner import LessonPlannerService
from app.services.quiz_service import QuizService
from app.services.study_records_service import StudyRecordsService
from app.services.whiteboard_service import WhiteboardService


def get_app_settings(request: Request) -> Settings:
    """Return active application settings attached to FastAPI state."""
    return request.app.state.settings


def get_document_repository(request: Request) -> DocumentRepository:
    """Return the document SQLite repository."""
    return request.app.state.document_repository


def get_document_service(request: Request) -> DocumentService:
    """Return the document ingestion & query service."""
    return request.app.state.document_service


def get_lesson_repository(request: Request) -> LessonRepository:
    """Return the lesson SQLite repository."""
    return request.app.state.lesson_repository


def get_lesson_planner_service(request: Request) -> LessonPlannerService:
    """Return the AI lesson planner orchestration service."""
    return request.app.state.lesson_planner_service


def get_grounded_qa_service(request: Request) -> GroundedQAService:
    """Return the document-grounded Tutor QA orchestration service."""
    return request.app.state.grounded_qa_service


def get_knowledge_repository(request: Request) -> KnowledgeRepository:
    """Return the Day 6 normalized knowledge SQLite repository."""
    return request.app.state.knowledge_repository


def get_document_understanding_service(
    request: Request,
) -> DocumentUnderstandingService:
    """Return the Day 6 Document Understanding service."""
    return request.app.state.document_understanding_service


def get_curriculum_repository(request: Request) -> CurriculumRepository:
    """Return the Day 7 normalized curriculum SQLite repository."""
    return request.app.state.curriculum_repository


def get_curriculum_planner_service(
    request: Request,
) -> CurriculumPlannerService:
    """Return the Day 7 intelligent curriculum planner service."""
    return request.app.state.curriculum_planner_service


def get_conversation_repository(request: Request) -> ConversationRepository:
    """Return the Day 8 persistent conversations SQLite repository."""
    return request.app.state.conversation_repository


def get_conversation_tutor_service(
    request: Request,
) -> ConversationTutorService:
    """Return the Day 8 multi-turn persistent tutor service."""
    return request.app.state.conversation_tutor_service


def get_evidence_repository(request: Request) -> EvidenceRepository:
    """Return the Day 9 persisted PDF evidence unit repository."""
    return request.app.state.evidence_repository


def get_whiteboard_repository(request: Request) -> WhiteboardRepository:
    """Return the Day 10 persisted whiteboard scenes SQLite repository."""
    return request.app.state.whiteboard_repository


def get_whiteboard_service(request: Request) -> WhiteboardService:
    """Return the Day 10 interactive whiteboard scene generation service."""
    return request.app.state.whiteboard_service


def get_lecture_repository(request: Request) -> LectureRepository:
    """Return the Day 13 normalized lectures SQLite repository."""
    return request.app.state.lecture_repository


def get_lecture_generator_service(request: Request) -> LectureGeneratorService:
    """Return the Day 13 AI lecture generation & playback progress service."""
    return request.app.state.lecture_generator_service


def get_audio_repository(request: Request) -> AudioRepository:
    """Return the Day 14 audio asset & batch job SQLite repository."""
    return request.app.state.audio_repository


def get_audio_service(request: Request) -> AudioService:
    """Return the Day 14 speech synthesis & audio streaming service."""
    return request.app.state.audio_service


def get_timeline_repository(request: Request) -> TimelineRepository:
    """Return the Day 15 synchronized timeline SQLite repository."""
    return request.app.state.timeline_repository


def get_sync_timeline_service(request: Request) -> SyncTimelineService:
    """Return the Day 15 audio & whiteboard synchronization service."""
    return request.app.state.sync_timeline_service


def get_quiz_repository(request: Request) -> QuizRepository:
    """Return the Day 16 quiz SQLite repository."""
    return request.app.state.quiz_repository


def get_quiz_service(request: Request) -> QuizService:
    """Return the Day 16 source-grounded quiz & assessment service."""
    return request.app.state.quiz_service


def get_study_records_repository(request: Request) -> StudyRecordsRepository:
    """Return the Day 17 saved lessons, notes, and history repository."""
    return request.app.state.study_records_repository


def get_study_records_service(request: Request) -> StudyRecordsService:
    """Return the Day 17 saved lessons, notes, and history service."""
    return request.app.state.study_records_service


def get_auth_repository(request: Request) -> AuthRepository:
    """Return the Day 19 users & sessions SQLite repository."""
    return request.app.state.auth_repository


def get_auth_service(request: Request) -> AuthService:
    """Return the Day 19 authentication & session service."""
    return request.app.state.auth_service


def get_classroom_run_repository(request: Request) -> ClassroomRunRepository:
    """Return the Day 2 classroom run SQLite repository."""
    return request.app.state.classroom_run_repository


def get_classroom_generation_service(request: Request) -> ClassroomGenerationService:
    """Return the Day 2 classroom generation orchestration service."""
    return request.app.state.classroom_generation_service


def get_access_service(request: Request) -> AccessControlService:
    """Return the Day 19 centralized resource ownership enforcement service."""
    return request.app.state.access_control_service


def get_rate_limiter(request: Request) -> InMemoryRateLimiter:
    """Return the shared sliding-window rate limiter."""
    return request.app.state.rate_limiter


def extract_raw_token(request: Request, settings: Settings) -> str | None:
    """Read opaque session token cleanly from Authorization Bearer header or HttpOnly cookie."""
    auth_header = (request.headers.get("authorization") or "").strip()
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        if token:
            return token
    cookie_token = (request.cookies.get(settings.session_cookie_name) or "").strip()
    return cookie_token or None


def get_current_owner_id(
    request: Request,
    settings: Settings = Depends(get_app_settings),
    auth_service: AuthService = Depends(get_auth_service),
) -> str:
    """Resolve authenticated user ID or safe local-dev workspace ID; enforce 401 on auth failure."""
    raw_token = extract_raw_token(request, settings)
    if raw_token is not None:
        user = auth_service.authenticate_token(raw_token)
        if user is None:
            raise AuthenticationRequiredError("Session expired or invalid. Please sign in again.")
        return user.id
    if settings.auth_required:
        raise AuthenticationRequiredError()
    return LOCAL_OWNER_ID


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").strip()
    if forwarded:
        return forwarded.split(",")[0].strip() or "unknown"
    return request.client.host if request.client else "unknown"


def limit_auth_requests(
    request: Request,
    settings: Settings = Depends(get_app_settings),
    limiter: InMemoryRateLimiter = Depends(get_rate_limiter),
) -> None:
    """Protect registration and sign-in routes from credential brute forcing."""
    if not settings.rate_limit_enabled:
        return
    decision = limiter.check_and_consume(
        f"auth:{_client_ip(request)}",
        settings.rate_limit_auth_per_minute,
    )
    if not decision.allowed:
        raise RateLimitExceededError(decision.retry_after_seconds)


def limit_generation_requests(
    request: Request,
    owner_id: str = Depends(get_current_owner_id),
    settings: Settings = Depends(get_app_settings),
    limiter: InMemoryRateLimiter = Depends(get_rate_limiter),
) -> None:
    """Rate-limit expensive AI generation, TTS synthesis, quiz generation, and PDF processing."""
    if not settings.rate_limit_enabled:
        return
    decision = limiter.check_and_consume(
        f"gen:{owner_id}:{_client_ip(request)}",
        settings.rate_limit_generation_per_minute,
    )
    if not decision.allowed:
        raise RateLimitExceededError(decision.retry_after_seconds)


def enforce_request_ownership(
    request: Request,
    owner_id: str = Depends(get_current_owner_id),
    access: AccessControlService = Depends(get_access_service),
) -> str:
    """Authenticate caller and verify ownership across path and query resource identifiers."""
    path_params = request.path_params
    query_params = request.query_params

    doc_id = path_params.get("document_id") or query_params.get("document_id")
    if isinstance(doc_id, str) and doc_id.strip():
        access.require_document_owner(doc_id.strip(), owner_id)

    curriculum_id = path_params.get("curriculum_id")
    if isinstance(curriculum_id, str) and curriculum_id.strip():
        access.require_curriculum_owner(curriculum_id.strip(), owner_id)

    lesson_id = path_params.get("lesson_id") or query_params.get("lesson_id")
    if isinstance(lesson_id, str) and lesson_id.strip():
        access.require_any_lesson_owner(lesson_id.strip(), owner_id)

    topic_id = path_params.get("topic_id")
    if isinstance(topic_id, str) and topic_id.strip():
        access.require_topic_owner(topic_id.strip(), owner_id)

    conversation_id = path_params.get("conversation_id")
    if isinstance(conversation_id, str) and conversation_id.strip():
        access.require_conversation_owner(conversation_id.strip(), owner_id)

    lecture_id = path_params.get("lecture_id")
    if isinstance(lecture_id, str) and lecture_id.strip():
        access.require_lecture_owner(lecture_id.strip(), owner_id)

    audio_id = path_params.get("audio_id")
    if isinstance(audio_id, str) and audio_id.strip():
        access.require_audio_owner(audio_id.strip(), owner_id)

    job_id = path_params.get("job_id")
    if isinstance(job_id, str) and job_id.strip():
        access.require_audio_job_owner(job_id.strip(), owner_id)

    quiz_id = path_params.get("quiz_id")
    if isinstance(quiz_id, str) and quiz_id.strip():
        access.require_quiz_owner(quiz_id.strip(), owner_id)

    attempt_id = path_params.get("attempt_id")
    if isinstance(attempt_id, str) and attempt_id.strip():
        access.require_attempt_owner(attempt_id.strip(), owner_id)

    saved_id = path_params.get("saved_id")
    if isinstance(saved_id, str) and saved_id.strip():
        access.require_saved_lesson_owner(saved_id.strip(), owner_id)

    note_id = path_params.get("note_id")
    if isinstance(note_id, str) and note_id.strip():
        access.require_note_owner(note_id.strip(), owner_id)

    run_id = path_params.get("run_id")
    if isinstance(run_id, str) and run_id.strip():
        access.require_classroom_run_owner(run_id.strip(), owner_id)

    deck_id = path_params.get("deck_id")
    if isinstance(deck_id, str) and deck_id.strip():
        access.require_classroom_deck_owner(deck_id.strip(), owner_id)

    return owner_id
