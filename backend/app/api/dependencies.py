"""FastAPI dependency providers."""

from fastapi import Request

from app.core.config import Settings
from app.db.document_repository import DocumentRepository
from app.services.document_service import DocumentService


def get_app_settings(request: Request) -> Settings:
    """Return active application settings attached to FastAPI state."""
    return request.app.state.settings


def get_document_repository(request: Request) -> DocumentRepository:
    """Return the document SQLite repository."""
    return request.app.state.document_repository


def get_document_service(request: Request) -> DocumentService:
    """Return the document ingestion & query service."""
    return request.app.state.document_service
