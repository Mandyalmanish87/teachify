"""FastAPI application factory and entrypoint."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import documents, health
from app.core.config import Settings, get_settings
from app.core.exceptions import AppError, app_error_handler
from app.db.database import init_db
from app.db.document_repository import DocumentRepository
from app.services.document_service import DocumentService


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build and configure the FastAPI application instance."""
    resolved_settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        storage_dir = resolved_settings.resolve_storage_dir()
        storage_dir.mkdir(parents=True, exist_ok=True)
        db_path = resolved_settings.resolve_database_path()
        init_db(db_path)

        repository = DocumentRepository(db_path=db_path)
        service = DocumentService(settings=resolved_settings, repository=repository)

        application.state.settings = resolved_settings
        application.state.document_repository = repository
        application.state.document_service = service
        yield

    application = FastAPI(
        title=f"{resolved_settings.app_name} API",
        version=resolved_settings.app_version,
        description="Local-first PDF-to-interactive-learning API",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.add_exception_handler(AppError, app_error_handler)
    application.include_router(health.router, prefix="/api")
    application.include_router(documents.router, prefix="/api")
    return application


app = create_app()
