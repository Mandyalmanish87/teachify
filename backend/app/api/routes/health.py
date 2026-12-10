"""Liveness and operational readiness endpoints."""

from fastapi import APIRouter, Depends, Response, status

from app.api.dependencies import (
    get_app_settings,
    get_audio_service,
    get_document_repository,
    get_grounded_qa_service,
)
from app.core.config import Settings
from app.db.backup import verify_sqlite_integrity
from app.db.document_repository import DocumentRepository
from app.models.document import (
    HealthResponse,
    ReadinessDependencyStatus,
    ReadinessResponse,
)
from app.services.audio_service import AudioService
from app.services.grounded_qa import GroundedQAService

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check(
    settings: Settings = Depends(get_app_settings),
    repository: DocumentRepository = Depends(get_document_repository),
) -> HealthResponse:
    """Verify API liveness and SQLite connectivity."""
    repository.ping()
    return HealthResponse(
        status="ok",
        app=settings.app_name,
        version=settings.app_version,
        database="ok",
        max_upload_mb=settings.max_upload_mb,
    )


@router.get("/ready", response_model=ReadinessResponse)
def readiness_check(
    response: Response,
    settings: Settings = Depends(get_app_settings),
    qa_service: GroundedQAService = Depends(get_grounded_qa_service),
    audio_service: AudioService = Depends(get_audio_service),
) -> ReadinessResponse:
    """Report core DB/storage readiness separately from external AI and TTS providers."""
    db_path = settings.resolve_database_path()
    try:
        verify_sqlite_integrity(db_path)
        db_status = ReadinessDependencyStatus(status="ok", detail="SQLite connected and healthy")
    except Exception as exc:
        db_status = ReadinessDependencyStatus(
            status="unavailable",
            detail=f"Database check failed: {type(exc).__name__}",
        )

    uploads_dir = settings.resolve_uploads_dir()
    audio_dir = settings.resolve_audio_dir()
    try:
        uploads_dir.mkdir(parents=True, exist_ok=True)
        audio_dir.mkdir(parents=True, exist_ok=True)
        probe = uploads_dir / ".ready_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        storage_status = ReadinessDependencyStatus(status="ok", detail="Storage paths writable")
    except Exception as exc:
        storage_status = ReadinessDependencyStatus(
            status="unavailable",
            detail=f"Storage unavailable: {type(exc).__name__}",
        )

    ai_info = qa_service.get_provider_status()
    if ai_info.available:
        ai_status = ReadinessDependencyStatus(
            status="ok",
            detail=f"{ai_info.provider} ({ai_info.primary_model}) configured",
        )
    else:
        ai_status = ReadinessDependencyStatus(
            status="degraded",
            detail=ai_info.status_message or f"{ai_info.provider} unavailable",
        )

    tts_caps = audio_service.get_capabilities()
    if tts_caps.available:
        tts_status = ReadinessDependencyStatus(
            status="ok",
            detail=f"{tts_caps.provider} ready ({tts_caps.default_voice})",
        )
    else:
        tts_status = ReadinessDependencyStatus(
            status="degraded",
            detail=tts_caps.status_message or "TTS provider unavailable",
        )

    core_ok = db_status.status == "ok" and storage_status.status == "ok"
    if not core_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        overall = "unavailable"
    elif ai_status.status != "ok" or tts_status.status != "ok":
        overall = "degraded"
    else:
        overall = "ready"

    return ReadinessResponse(
        status=overall,
        app=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        auth_required=settings.auth_required,
        database=db_status,
        storage=storage_status,
        ai_provider=ai_status,
        tts_provider=tts_status,
    )
