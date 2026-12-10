"""FastAPI dependency providers."""

from fastapi import Request

from app.core.config import Settings
from app.db.audio_repository import AudioRepository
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
from app.services.audio_service import AudioService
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
