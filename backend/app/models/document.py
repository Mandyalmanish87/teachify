"""Pydantic schemas for uploaded documents, extracted pages, and headings."""

from typing import Literal
from pydantic import BaseModel, Field, model_validator


class DocumentMetadata(BaseModel):
    """Embedded PDF document metadata fields."""

    title: str = ""
    author: str = ""
    subject: str = ""
    creator: str = ""


class DocumentPage(BaseModel):
    """Extracted text content for a single 1-indexed PDF page."""

    page_number: int = Field(ge=1)
    text: str
    char_count: int = Field(ge=0)
    word_count: int = Field(ge=0)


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
    metadata: DocumentMetadata
    created_at: str


class DocumentDetail(DocumentSummary):
    """Full extracted document payload with page texts and detected outline."""

    pages: list[DocumentPage]
    sections: list[DocumentSection]
    note: str | None = None


class DocumentDeleteResponse(BaseModel):
    """Confirmation payload after deleting a document."""

    document_id: str
    deleted: bool


class HealthResponse(BaseModel):
    """Service health check payload."""

    status: Literal["ok"]
    app: str
    version: str
    database: Literal["ok"]
    max_upload_mb: int = Field(default=30, ge=1)
