"""Orchestration service for uploading, storing, querying, and deleting PDF documents."""

from datetime import datetime, timezone
import hashlib
from pathlib import Path
import re
from uuid import uuid4

from fastapi import UploadFile

from app.core.config import Settings
from app.core.exceptions import (
    DocumentNotFoundError,
    DocumentTooLargeError,
    InvalidDocumentError,
)
from app.db.document_repository import DocumentRepository
from app.models.document import (
    DocumentDeleteResponse,
    DocumentDetail,
    DocumentSummary,
)
from app.services.pdf_extractor import extract_pdf_content


def sanitize_filename(name: str) -> str:
    """Normalize uploaded filename to safe filesystem characters."""
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(name).name)
    return cleaned[:100] or "document.pdf"


class DocumentService:
    """Coordinates file storage, PDF extraction, and SQLite persistence."""

    def __init__(self, settings: Settings, repository: DocumentRepository) -> None:
        self.settings = settings
        self.repository = repository
        self.uploads_dir = settings.resolve_uploads_dir()
        self.uploads_dir.mkdir(parents=True, exist_ok=True)

    async def ingest_upload(self, file: UploadFile) -> DocumentDetail:
        """Validate, store, extract, and persist an uploaded PDF file."""
        if not file.filename or not file.filename.lower().endswith(".pdf"):
            raise InvalidDocumentError(
                "Please upload a PDF file (.pdf).",
                status_code=400,
                code="invalid_file_type",
            )

        content = await file.read()
        if not content:
            raise InvalidDocumentError(
                "The uploaded file is empty.",
                status_code=400,
                code="empty_file",
            )
        if len(content) > self.settings.max_upload_bytes:
            raise DocumentTooLargeError(self.settings.max_upload_mb)

        document_id = str(uuid4())
        safe_name = sanitize_filename(file.filename)
        stored_name = f"{document_id}_{safe_name}"
        destination = self.uploads_dir / stored_name
        destination.write_bytes(content)

        try:
            extraction = extract_pdf_content(content, document_id=document_id)
            sha256 = hashlib.sha256(content).hexdigest()
            created_at = datetime.now(timezone.utc).isoformat()
            relative_path = str(Path("uploads") / stored_name)

            self.repository.create_document(
                document_id=document_id,
                filename=file.filename,
                stored_path=relative_path,
                file_size_bytes=len(content),
                sha256=sha256,
                metadata=extraction.metadata,
                page_count=extraction.page_count,
                extracted_characters=extraction.extracted_characters,
                has_selectable_text=extraction.has_selectable_text,
                heading_source=extraction.heading_source,
                created_at=created_at,
                pages=extraction.pages,
                sections=extraction.sections,
            )
        except Exception:
            destination.unlink(missing_ok=True)
            raise

        document = self.repository.get_document(document_id)
        if document is None:
            raise RuntimeError("Uploaded document could not be loaded after persistence.")
        return document

    def list_documents(self) -> list[DocumentSummary]:
        """Return all persisted documents ordered by upload recency."""
        return self.repository.list_documents()

    def get_document(self, document_id: str) -> DocumentDetail:
        """Return full extracted details for a single document."""
        document = self.repository.get_document(document_id)
        if document is None:
            raise DocumentNotFoundError(document_id)
        return document

    def delete_document(self, document_id: str) -> DocumentDeleteResponse:
        """Delete a document from SQLite and remove its stored PDF blob."""
        stored_rel = self.repository.get_stored_path(document_id)
        if stored_rel is None:
            raise DocumentNotFoundError(document_id)

        deleted = self.repository.delete_document(document_id)
        if not deleted:
            raise DocumentNotFoundError(document_id)

        blob_path = self.settings.resolve_storage_dir() / stored_rel
        blob_path.unlink(missing_ok=True)
        return DocumentDeleteResponse(document_id=document_id, deleted=True)
