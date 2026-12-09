"""Domain exceptions and consistent HTTP error handling."""

from fastapi import Request
from fastapi.responses import JSONResponse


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


async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
    """Serialize domain errors cleanly while keeping standard `detail` compatibility."""
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "code": exc.code},
    )
