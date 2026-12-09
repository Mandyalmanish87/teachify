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

_UPLOAD_CHUNK_SIZE = 256 * 1024
_ALLOWED_PDF_MIME_TYPES = {
    "",
    "application/pdf",
    "application/x-pdf",
    "application/acrobat",
    "applications/vnd.pdf",
    "text/pdf",
    "text/x-pdf",
    "application/octet-stream",
}


def sanitize_display_filename(name: str) -> str:
    """Strip directory traversal and control characters while keeping a readable PDF name."""
    normalized = str(name or "").replace("\\", "/")
    base = Path(normalized).name
    cleaned = re.sub(r"[\x00-\x1f\x7f]+", "", base).strip()
    if not cleaned or cleaned in {".", ".."}:
        return "document.pdf"
    return cleaned[:180]


def sanitize_filename(name: str) -> str:
    """Normalize uploaded filename to safe server storage characters."""
    display = sanitize_display_filename(name)
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", display).strip("._")
    if not cleaned:
        return "document.pdf"
    if not cleaned.lower().endswith(".pdf"):
        cleaned = f"{cleaned[:95]}.pdf"
    return cleaned[:100]


class DocumentService:
    """Coordinates file storage, PDF extraction, and SQLite persistence."""

    def __init__(self, settings: Settings, repository: DocumentRepository) -> None:
        self.settings = settings
        self.repository = repository
        self.uploads_dir = settings.resolve_uploads_dir().resolve()
        self.uploads_dir.mkdir(parents=True, exist_ok=True)

    async def ingest_upload(self, file: UploadFile) -> DocumentDetail:
        """Stream, validate, store, extract, and persist an uploaded PDF file."""
        display_filename = sanitize_display_filename(file.filename or "")
        if not file.filename or not display_filename.lower().endswith(".pdf"):
            raise InvalidDocumentError(
                "Please upload a PDF file (.pdf).",
                status_code=400,
                code="invalid_file_type",
            )

        content_type = (file.content_type or "").split(";")[0].strip().lower()
        if content_type not in _ALLOWED_PDF_MIME_TYPES:
            raise InvalidDocumentError(
                f"Unsupported file content type '{content_type}'. Please upload a PDF file.",
                status_code=400,
                code="invalid_mime_type",
            )

        document_id = str(uuid4())
        safe_name = sanitize_filename(display_filename)
        stored_name = f"{document_id}_{safe_name}"

        staging_path = (self.uploads_dir / f".staging_{document_id}.part").resolve()
        destination = (self.uploads_dir / stored_name).resolve()
        if not destination.is_relative_to(self.uploads_dir) or not staging_path.is_relative_to(
            self.uploads_dir
        ):
            raise InvalidDocumentError(
                "Invalid upload destination path.",
                status_code=400,
                code="invalid_filename",
            )

        total_bytes = 0
        hasher = hashlib.sha256()
        header_buf = bytearray()
        header_checked = False

        try:
            with staging_path.open("wb") as handle:
                while True:
                    chunk = await file.read(_UPLOAD_CHUNK_SIZE)
                    if not chunk:
                        break
                    total_bytes += len(chunk)
                    if total_bytes > self.settings.max_upload_bytes:
                        raise DocumentTooLargeError(self.settings.max_upload_mb)

                    if not header_checked:
                        needed = 1024 - len(header_buf)
                        header_buf.extend(chunk[:needed])
                        if len(header_buf) >= 1024:
                            if b"%PDF-" not in header_buf:
                                raise InvalidDocumentError(
                                    "File does not appear to be a valid PDF (missing %PDF header).",
                                    status_code=422,
                                    code="invalid_pdf_header",
                                )
                            header_checked = True

                    hasher.update(chunk)
                    handle.write(chunk)

            if total_bytes == 0:
                raise InvalidDocumentError(
                    "The uploaded file is empty.",
                    status_code=400,
                    code="empty_file",
                )

            if not header_checked and b"%PDF-" not in header_buf:
                raise InvalidDocumentError(
                    "File does not appear to be a valid PDF (missing %PDF header).",
                    status_code=422,
                    code="invalid_pdf_header",
                )

            # Extract from bounded bytes (<= max_upload_bytes) so MuPDF never holds OS file locks on Windows.
            extraction = extract_pdf_content(staging_path.read_bytes(), document_id=document_id)
            staging_path.replace(destination)

            sha256 = hasher.hexdigest()
            created_at = datetime.now(timezone.utc).isoformat()
            relative_path = str(Path("uploads") / stored_name)

            self.repository.create_document(
                document_id=document_id,
                filename=display_filename,
                stored_path=relative_path,
                file_size_bytes=total_bytes,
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
            staging_path.unlink(missing_ok=True)
            destination.unlink(missing_ok=True)
            raise
        finally:
            await file.close()

        document = self.repository.get_document(document_id)
        if document is None:
            destination.unlink(missing_ok=True)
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
        """Delete a document from SQLite and safely remove its stored PDF blob."""
        stored_rel = self.repository.get_stored_path(document_id)
        if stored_rel is None:
            raise DocumentNotFoundError(document_id)

        deleted = self.repository.delete_document(document_id)
        if not deleted:
            raise DocumentNotFoundError(document_id)

        storage_root = self.settings.resolve_storage_dir().resolve()
        blob_path = (storage_root / stored_rel).resolve()
        if blob_path.is_relative_to(self.uploads_dir):
            blob_path.unlink(missing_ok=True)
        return DocumentDeleteResponse(document_id=document_id, deleted=True)
