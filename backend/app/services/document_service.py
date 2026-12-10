"""Orchestration service for uploading, storing, querying, and deleting PDF documents."""

from datetime import datetime, timezone
import hashlib
import logging
from pathlib import Path
import re
from uuid import uuid4

_logger = logging.getLogger("ai_learning_studio.documents")

from fastapi import UploadFile

from app.core.config import Settings
from app.core.exceptions import (
    DocumentNotFoundError,
    DocumentTooLargeError,
    InvalidDocumentError,
    PageNotFoundError,
)
from app.db.document_repository import DocumentRepository
from app.models.document import (
    DocumentDeleteResponse,
    DocumentDetail,
    DocumentExtractionInfo,
    DocumentOutlineResponse,
    DocumentPage,
    DocumentPagesResponse,
    DocumentSummary,
)
from app.services.pdf_extractor import CURRENT_EXTRACTOR_VERSION, extract_pdf_content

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

    async def ingest_upload(
        self, file: UploadFile, *, owner_id: str = "local"
    ) -> DocumentDetail:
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
                text_page_count=extraction.text_page_count,
                empty_page_count=extraction.empty_page_count,
                ocr_needed_page_count=extraction.ocr_needed_page_count,
                has_selectable_text=extraction.has_selectable_text,
                heading_source=extraction.heading_source,
                extraction_status="completed",
                extractor_version=extraction.extractor_version,
                extracted_at=created_at,
                created_at=created_at,
                pages=extraction.pages,
                sections=extraction.sections,
                owner_id=owner_id,
            )
            _logger.info(
                "Uploaded and indexed PDF %s (%d pages)",
                document_id,
                extraction.page_count,
                extra={"event": "document_uploaded"},
            )
        except Exception as exc:
            _logger.warning(
                "PDF upload rejected or failed (%s): %s",
                type(exc).__name__,
                str(exc),
                extra={"event": "document_upload_failed"},
            )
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

    def list_documents(self, *, owner_id: str | None = None) -> list[DocumentSummary]:
        """Return persisted documents ordered by upload recency (optionally owner-scoped)."""
        return self.repository.list_documents(owner_id=owner_id)

    def get_document(self, document_id: str) -> DocumentDetail:
        """Return full extracted details for a single document."""
        document = self.repository.get_document(document_id)
        if document is None:
            raise DocumentNotFoundError(document_id)
        return document

    def get_extraction_info(self, document_id: str) -> DocumentExtractionInfo:
        """Return extraction status, metadata, and page statistics for a stored PDF."""
        info = self.repository.get_extraction_info(
            document_id, CURRENT_EXTRACTOR_VERSION, reused_cached=True
        )
        if info is None:
            raise DocumentNotFoundError(document_id)
        return info

    def list_pages(
        self, document_id: str, *, offset: int = 0, limit: int = 50
    ) -> DocumentPagesResponse:
        """Return paginated 1-based pages for a stored PDF."""
        result = self.repository.list_pages(document_id, offset=offset, limit=limit)
        if result is None:
            raise DocumentNotFoundError(document_id)
        total_pages, pages = result
        return DocumentPagesResponse(
            document_id=document_id,
            total_pages=total_pages,
            offset=offset,
            limit=limit,
            pages=pages,
        )

    def get_page(self, document_id: str, page_number: int) -> DocumentPage:
        """Return a single extracted 1-based page or raise PageNotFoundError."""
        result = self.repository.get_page(document_id, page_number)
        if result is None:
            raise DocumentNotFoundError(document_id)
        total_pages, page = result
        if page is None:
            raise PageNotFoundError(document_id, page_number, total_pages)
        return page

    def get_outline(self, document_id: str) -> DocumentOutlineResponse:
        """Return structured chapter/section headings with page references."""
        outline = self.repository.get_outline(document_id)
        if outline is None:
            raise DocumentNotFoundError(document_id)
        return outline

    def extract_document(self, document_id: str, *, force: bool = False) -> DocumentExtractionInfo:
        """Extract or re-extract a stored PDF if needed, persisting failure status on error."""
        existing = self.repository.get_extraction_info(
            document_id, CURRENT_EXTRACTOR_VERSION, reused_cached=True
        )
        if existing is None:
            raise DocumentNotFoundError(document_id)

        if not force and not existing.needs_reextraction:
            return existing

        stored_rel = self.repository.get_stored_path(document_id)
        storage_root = self.settings.resolve_storage_dir().resolve()
        blob_path = (storage_root / str(stored_rel or "")).resolve()
        now = datetime.now(timezone.utc).isoformat()

        if not stored_rel or not blob_path.is_relative_to(self.uploads_dir) or not blob_path.is_file():
            error_msg = "Stored PDF file could not be located on disk for extraction."
            self.repository.update_extraction_status(
                document_id,
                extraction_status="failed",
                extractor_version=CURRENT_EXTRACTOR_VERSION,
                extracted_at=now,
                extraction_error=error_msg,
            )
            raise InvalidDocumentError(error_msg, status_code=404, code="document_file_missing")

        self.repository.update_extraction_status(
            document_id,
            extraction_status="processing",
            extractor_version=CURRENT_EXTRACTOR_VERSION,
            extracted_at=now,
            extraction_error="",
        )

        try:
            extraction = extract_pdf_content(blob_path.read_bytes(), document_id=document_id)
            self.repository.replace_extraction(
                document_id=document_id,
                metadata=extraction.metadata,
                page_count=extraction.page_count,
                extracted_characters=extraction.extracted_characters,
                text_page_count=extraction.text_page_count,
                empty_page_count=extraction.empty_page_count,
                ocr_needed_page_count=extraction.ocr_needed_page_count,
                has_selectable_text=extraction.has_selectable_text,
                heading_source=extraction.heading_source,
                extractor_version=extraction.extractor_version,
                extracted_at=datetime.now(timezone.utc).isoformat(),
                pages=extraction.pages,
                sections=extraction.sections,
            )
        except InvalidDocumentError as exc:
            self.repository.update_extraction_status(
                document_id,
                extraction_status="failed",
                extractor_version=CURRENT_EXTRACTOR_VERSION,
                extracted_at=datetime.now(timezone.utc).isoformat(),
                extraction_error=exc.detail,
            )
            raise
        except Exception as exc:
            error_msg = f"Unexpected failure while extracting PDF: {exc}"
            self.repository.update_extraction_status(
                document_id,
                extraction_status="failed",
                extractor_version=CURRENT_EXTRACTOR_VERSION,
                extracted_at=datetime.now(timezone.utc).isoformat(),
                extraction_error=error_msg,
            )
            raise InvalidDocumentError(error_msg, status_code=422, code="extraction_failed") from exc

        updated = self.repository.get_extraction_info(
            document_id, CURRENT_EXTRACTOR_VERSION, reused_cached=False
        )
        if updated is None:
            raise DocumentNotFoundError(document_id)
        return updated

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
