"""FastAPI application factory and entrypoint."""

from contextlib import asynccontextmanager
import logging
import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import ai, auth, audio, classroom_runs, conversations, curricula, documents, health, knowledge, lectures, lessons, quizzes, study_records, timelines, whiteboard
from app.core.config import Settings, get_settings
from app.core.exceptions import AppError, app_error_handler, unhandled_exception_handler
from app.core.logging import configure_logging
from app.core.security import InMemoryRateLimiter
from app.db.audio_repository import AudioRepository
from app.db.auth_repository import AuthRepository
from app.db.classroom_run_repository import ClassroomRunRepository
from app.db.conversation_repository import ConversationRepository
from app.db.timeline_repository import TimelineRepository
from app.db.curriculum_repository import CurriculumRepository
from app.db.database import init_db
from app.db.document_repository import DocumentRepository
from app.db.evidence_repository import EvidenceRepository
from app.db.knowledge_repository import KnowledgeRepository
from app.db.lecture_repository import LectureRepository
from app.db.lesson_repository import LessonRepository
from app.db.quiz_repository import QuizRepository
from app.db.study_records_repository import StudyRecordsRepository
from app.db.whiteboard_repository import WhiteboardRepository
from app.providers.base import AIProvider
from app.providers.registry import create_ai_provider
from app.providers.tts_base import TTSProvider
from app.providers.tts_registry import create_fallback_tts_provider, create_tts_provider
from app.services.access_service import AccessControlService
from app.services.audio_service import AudioService
from app.services.auth_service import AuthService
from app.services.classroom_generation_service import ClassroomGenerationService
from app.services.conversation_service import ConversationTutorService
from app.services.sync_timeline_service import SyncTimelineService
from app.services.curriculum_planner import CurriculumPlannerService
from app.services.document_context import DocumentContextBuilder
from app.services.document_service import DocumentService
from app.services.document_understanding import DocumentUnderstandingService
from app.services.grounded_qa import GroundedQAService
from app.services.lecture_generator import LectureGeneratorService
from app.services.lesson_planner import LessonPlannerService
from app.services.quiz_service import QuizService
from app.services.study_records_service import StudyRecordsService
from app.services.whiteboard_service import WhiteboardService


def create_app(
    settings: Settings | None = None,
    ai_provider: AIProvider | None = None,
    tts_provider: TTSProvider | None = None,
) -> FastAPI:
    """Build and configure the FastAPI application instance."""
    resolved_settings = settings or get_settings()
    configure_logging(
        level_name=resolved_settings.log_level,
        structured=resolved_settings.is_production,
    )
    app_logger = logging.getLogger("ai_learning_studio.app")

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        resolved_settings.validate_production_config()
        storage_dir = resolved_settings.resolve_storage_dir()
        storage_dir.mkdir(parents=True, exist_ok=True)
        audio_dir = resolved_settings.resolve_audio_dir()
        audio_dir.mkdir(parents=True, exist_ok=True)
        db_path = resolved_settings.resolve_database_path()
        init_db(db_path)
        app_logger.info(
            "AI Learning Studio started (%s environment)",
            resolved_settings.environment,
            extra={"event": "app_startup"},
        )

        doc_repository = DocumentRepository(db_path=db_path)
        evidence_repo = EvidenceRepository(db_path=db_path)
        knowledge_repo = KnowledgeRepository(db_path=db_path)
        doc_service = DocumentService(settings=resolved_settings, repository=doc_repository)

        lesson_repository = LessonRepository(db_path=db_path)
        context_builder = DocumentContextBuilder(
            repository=doc_repository,
            evidence_repository=evidence_repo,
            knowledge_repository=knowledge_repo,
            default_max_chars=resolved_settings.lesson_context_max_chars,
            default_max_pages=resolved_settings.lesson_context_max_pages,
        )
        resolved_provider = ai_provider or create_ai_provider(resolved_settings)
        lesson_planner = LessonPlannerService(
            ai_provider=resolved_provider,
            context_builder=context_builder,
            document_repository=doc_repository,
            lesson_repository=lesson_repository,
        )
        grounded_qa = GroundedQAService(
            ai_provider=resolved_provider,
            context_builder=context_builder,
            document_repository=doc_repository,
            lesson_repository=lesson_repository,
        )
        doc_understanding = DocumentUnderstandingService(
            ai_provider=resolved_provider,
            document_repository=doc_repository,
            knowledge_repository=knowledge_repo,
        )
        curriculum_repo = CurriculumRepository(db_path=db_path)
        curriculum_planner = CurriculumPlannerService(
            ai_provider=resolved_provider,
            document_repository=doc_repository,
            knowledge_repository=knowledge_repo,
            curriculum_repository=curriculum_repo,
        )
        conv_repo = ConversationRepository(db_path=db_path)
        conv_tutor = ConversationTutorService(
            document_repository=doc_repository,
            conversation_repository=conv_repo,
            grounded_qa_service=grounded_qa,
            curriculum_repository=curriculum_repo,
            knowledge_repository=knowledge_repo,
            lesson_repository=lesson_repository,
        )
        whiteboard_repo = WhiteboardRepository(db_path=db_path)
        whiteboard_service = WhiteboardService(
            ai_provider=resolved_provider,
            context_builder=context_builder,
            document_repository=doc_repository,
            evidence_repository=evidence_repo,
            whiteboard_repository=whiteboard_repo,
            knowledge_repository=knowledge_repo,
            curriculum_repository=curriculum_repo,
            lesson_repository=lesson_repository,
        )
        lecture_repo = LectureRepository(db_path=db_path)
        lecture_generator = LectureGeneratorService(
            ai_provider=resolved_provider,
            context_builder=context_builder,
            document_repository=doc_repository,
            lecture_repository=lecture_repo,
            evidence_repository=evidence_repo,
            knowledge_repository=knowledge_repo,
            curriculum_repository=curriculum_repo,
            whiteboard_repository=whiteboard_repo,
            lesson_repository=lesson_repository,
        )
        audio_repo = AudioRepository(db_path=db_path, audio_root=audio_dir)
        resolved_tts_provider = tts_provider or create_tts_provider(resolved_settings)
        fallback_tts_provider = (
            None if tts_provider is not None else create_fallback_tts_provider(resolved_settings)
        )
        audio_service = AudioService(
            settings=resolved_settings,
            tts_provider=resolved_tts_provider,
            fallback_tts_provider=fallback_tts_provider,
            lecture_repository=lecture_repo,
            audio_repository=audio_repo,
        )
        timeline_repo = TimelineRepository(db_path=db_path)
        sync_timeline_service = SyncTimelineService(
            settings=resolved_settings,
            lecture_repository=lecture_repo,
            audio_repository=audio_repo,
            whiteboard_repository=whiteboard_repo,
            timeline_repository=timeline_repo,
        )
        quiz_repo = QuizRepository(db_path=db_path)
        quiz_service = QuizService(
            ai_provider=resolved_provider,
            context_builder=context_builder,
            document_repository=doc_repository,
            quiz_repository=quiz_repo,
            evidence_repository=evidence_repo,
            knowledge_repository=knowledge_repo,
            curriculum_repository=curriculum_repo,
            lecture_repository=lecture_repo,
        )
        study_records_repo = StudyRecordsRepository(db_path=db_path)
        study_records_service = StudyRecordsService(repository=study_records_repo)
        auth_repo = AuthRepository(db_path=db_path)
        auth_service = AuthService(settings=resolved_settings, repository=auth_repo)
        classroom_run_repo = ClassroomRunRepository(db_path=db_path)
        classroom_generation_service = ClassroomGenerationService(
            ai_provider=resolved_provider,
            context_builder=context_builder,
            document_repository=doc_repository,
            run_repository=classroom_run_repo,
            knowledge_repository=knowledge_repo,
            curriculum_repository=curriculum_repo,
        )
        recovered_runs = classroom_generation_service.recover_on_startup()
        if recovered_runs:
            app_logger.warning(
                "Recovered %d interrupted classroom generation run(s) into paused checkpoint state.",
                len(recovered_runs),
                extra={"event": "classroom_run_recovery", "count": len(recovered_runs)},
            )
        access_service = AccessControlService(db_path=db_path)
        rate_limiter = InMemoryRateLimiter(window_seconds=60)

        application.state.settings = resolved_settings
        application.state.document_repository = doc_repository
        application.state.document_service = doc_service
        application.state.lesson_repository = lesson_repository
        application.state.lesson_planner_service = lesson_planner
        application.state.grounded_qa_service = grounded_qa
        application.state.knowledge_repository = knowledge_repo
        application.state.document_understanding_service = doc_understanding
        application.state.curriculum_repository = curriculum_repo
        application.state.curriculum_planner_service = curriculum_planner
        application.state.conversation_repository = conv_repo
        application.state.conversation_tutor_service = conv_tutor
        application.state.evidence_repository = evidence_repo
        application.state.whiteboard_repository = whiteboard_repo
        application.state.whiteboard_service = whiteboard_service
        application.state.lecture_repository = lecture_repo
        application.state.lecture_generator_service = lecture_generator
        application.state.audio_repository = audio_repo
        application.state.audio_service = audio_service
        application.state.timeline_repository = timeline_repo
        application.state.sync_timeline_service = sync_timeline_service
        application.state.quiz_repository = quiz_repo
        application.state.quiz_service = quiz_service
        application.state.study_records_repository = study_records_repo
        application.state.study_records_service = study_records_service
        application.state.auth_repository = auth_repo
        application.state.auth_service = auth_service
        application.state.classroom_run_repository = classroom_run_repo
        application.state.classroom_generation_service = classroom_generation_service
        application.state.access_control_service = access_service
        application.state.rate_limiter = rate_limiter
        try:
            yield
        finally:
            await classroom_generation_service.shutdown()
            await audio_service.shutdown()
            app_logger.info("AI Learning Studio shutdown complete", extra={"event": "app_shutdown"})

    application = FastAPI(
        title=f"{resolved_settings.app_name} API",
        version=resolved_settings.app_version,
        description="Local-first PDF-to-interactive-learning API",
        lifespan=lifespan,
    )

    @application.middleware("http")
    async def security_and_access_middleware(request: Request, call_next):
        content_type = (request.headers.get("content-type") or "").lower()
        content_length_raw = request.headers.get("content-length")
        if content_length_raw and not content_type.startswith("multipart/form-data"):
            try:
                content_length = int(content_length_raw)
            except ValueError:
                content_length = 0
            if content_length > resolved_settings.max_json_body_bytes:
                return JSONResponse(
                    status_code=413,
                    content={
                        "detail": f"Request payload exceeds {resolved_settings.max_json_body_mb} MB limit.",
                        "code": "request_too_large",
                    },
                )

        started = time.perf_counter()
        response = await call_next(request)
        latency_ms = int((time.perf_counter() - started) * 1000)

        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "geolocation=(), camera=()")
        if request.url.path.startswith("/api/auth"):
            response.headers["Cache-Control"] = "no-store"

        if response.status_code >= 500:
            app_logger.error(
                "%s %s -> %d (%dms)",
                request.method,
                request.url.path,
                response.status_code,
                latency_ms,
                extra={
                    "event": "http_request_error",
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "latency_ms": latency_ms,
                },
            )
        else:
            app_logger.info(
                "%s %s -> %d (%dms)",
                request.method,
                request.url.path,
                response.status_code,
                latency_ms,
                extra={
                    "event": "http_request",
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "latency_ms": latency_ms,
                },
            )
        return response

    application.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-Requested-With"],
    )

    application.add_exception_handler(AppError, app_error_handler)
    application.add_exception_handler(Exception, unhandled_exception_handler)
    application.include_router(health.router, prefix="/api")
    application.include_router(auth.router, prefix="/api")
    application.include_router(ai.router, prefix="/api")
    application.include_router(conversations.router, prefix="/api")
    application.include_router(documents.router, prefix="/api")
    application.include_router(knowledge.router, prefix="/api")
    application.include_router(curricula.router, prefix="/api")
    application.include_router(lessons.router, prefix="/api")
    application.include_router(whiteboard.router, prefix="/api")
    application.include_router(lectures.router, prefix="/api")
    application.include_router(audio.router, prefix="/api")
    application.include_router(timelines.router, prefix="/api")
    application.include_router(quizzes.router, prefix="/api")
    application.include_router(study_records.router, prefix="/api")
    application.include_router(classroom_runs.runs_router, prefix="/api")
    application.include_router(classroom_runs.decks_router, prefix="/api")
    return application


app = create_app()
