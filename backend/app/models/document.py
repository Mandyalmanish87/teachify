"""Pydantic schemas for uploaded documents, extracted pages, headings, and extraction state."""

from typing import Literal
from pydantic import BaseModel, Field, model_validator


class DocumentMetadata(BaseModel):
    """Embedded PDF document metadata fields."""

    title: str = ""
    author: str = ""
    subject: str = ""
    creator: str = ""
    producer: str = ""
    creation_date: str = ""
    mod_date: str = ""


class DocumentPage(BaseModel):
    """Extracted text content for a single 1-indexed PDF page."""

    page_number: int = Field(ge=1)
    text: str
    char_count: int = Field(ge=0)
    word_count: int = Field(ge=0)
    has_meaningful_text: bool = True
    needs_ocr: bool = False


class DocumentSection(BaseModel):
    """Detected heading/section anchored to exact 1-indexed PDF page bounds."""

    id: str
    order_index: int = Field(ge=0)
    title: str = Field(min_length=1)
    level: int = Field(ge=1, le=6)
    page_start: int = Field(ge=1)
    page_end: int = Field(ge=1)
    source: Literal["toc", "typography"]
    excerpt: str = ""

    @model_validator(mode="after")
    def validate_page_range(self) -> "DocumentSection":
        if self.page_end < self.page_start:
            raise ValueError("page_end cannot be smaller than page_start")
        return self


class DocumentSummary(BaseModel):
    """Summary item for the persistent document library."""

    document_id: str
    filename: str
    file_size_bytes: int = Field(ge=1)
    page_count: int = Field(ge=1)
    extracted_characters: int = Field(ge=0)
    section_count: int = Field(ge=0)
    has_selectable_text: bool
    heading_source: Literal["toc", "typography", "none"]
    text_page_count: int = Field(default=0, ge=0)
    empty_page_count: int = Field(default=0, ge=0)
    ocr_needed_page_count: int = Field(default=0, ge=0)
    extraction_status: Literal["pending", "processing", "completed", "failed"] = "completed"
    extractor_version: str = "2.0"
    extracted_at: str = ""
    extraction_error: str = ""
    metadata: DocumentMetadata
    created_at: str


class DocumentDetail(DocumentSummary):
    """Full extracted document payload with page texts and detected outline."""

    pages: list[DocumentPage]
    sections: list[DocumentSection]
    note: str | None = None


class DocumentExtractionInfo(BaseModel):
    """Document-level extraction statistics, version, and retry status."""

    document_id: str
    filename: str
    metadata: DocumentMetadata
    total_pages: int = Field(ge=1)
    text_page_count: int = Field(ge=0)
    empty_page_count: int = Field(ge=0)
    ocr_needed_page_count: int = Field(ge=0)
    extracted_characters: int = Field(ge=0)
    has_selectable_text: bool
    heading_source: Literal["toc", "typography", "none"]
    section_count: int = Field(ge=0)
    extraction_status: Literal["pending", "processing", "completed", "failed"]
    extractor_version: str
    extracted_at: str
    extraction_error: str = ""
    needs_reextraction: bool = False
    reused_cached: bool = False


class DocumentPagesResponse(BaseModel):
    """Paginated collection of extracted PDF pages."""

    document_id: str
    total_pages: int = Field(ge=1)
    offset: int = Field(ge=0)
    limit: int = Field(ge=1)
    pages: list[DocumentPage]


class DocumentOutlineResponse(BaseModel):
    """Detected chapter/section outline with source provenance counts."""

    document_id: str
    heading_source: Literal["toc", "typography", "none"]
    total_sections: int = Field(ge=0)
    verified_outline_count: int = Field(ge=0)
    heuristic_heading_count: int = Field(ge=0)
    sections: list[DocumentSection]


class DocumentExtractRequest(BaseModel):
    """Optional parameters when requesting extraction or re-extraction."""

    force: bool = False


class DocumentDeleteResponse(BaseModel):
    """Confirmation payload after deleting a document."""

    document_id: str
    deleted: bool


class HealthResponse(BaseModel):
    """Service liveness check payload."""

    status: Literal["ok"]
    app: str
    version: str
    database: Literal["ok"]
    max_upload_mb: int = Field(default=30, ge=1)


class ReadinessDependencyStatus(BaseModel):
    """Availability status of an individual core or external dependency."""

    status: Literal["ok", "degraded", "unavailable"]
    detail: str


class ReadinessResponse(BaseModel):
    """Operational readiness telemetry distinguishing core API readiness from external providers."""

    status: Literal["ready", "degraded", "unavailable"]
    app: str
    version: str
    environment: str
    auth_required: bool
    database: ReadinessDependencyStatus
    storage: ReadinessDependencyStatus
    ai_provider: ReadinessDependencyStatus
    tts_provider: ReadinessDependencyStatus
