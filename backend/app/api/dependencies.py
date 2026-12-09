"""FastAPI dependency providers."""

from fastapi import Request

from app.core.config import Settings
from app.db.document_repository import DocumentRepository
from app.db.lesson_repository import LessonRepository
from app.services.document_service import DocumentService
from app.services.grounded_qa import GroundedQAService
from app.services.lesson_planner import LessonPlannerService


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
