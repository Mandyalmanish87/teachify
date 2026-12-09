"""Health check endpoint."""

from fastapi import APIRouter, Depends

from app.api.dependencies import get_app_settings, get_document_repository
from app.core.config import Settings
from app.db.document_repository import DocumentRepository
from app.models.document import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check(
    settings: Settings = Depends(get_app_settings),
    repository: DocumentRepository = Depends(get_document_repository),
) -> HealthResponse:
    """Verify API readiness and SQLite connectivity."""
    repository.ping()
    return HealthResponse(
        status="ok",
        app=settings.app_name,
        version=settings.app_version,
        database="ok",
        max_upload_mb=settings.max_upload_mb,
    )
