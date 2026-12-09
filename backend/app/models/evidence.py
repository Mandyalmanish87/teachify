"""Pydantic schemas for Day 9 paragraph-level PDF source evidence units and index status."""

from typing import Literal

from pydantic import BaseModel, Field, model_validator

CURRENT_EVIDENCE_INDEX_VERSION = "1.0"
EvidenceIndexStatus = Literal["pending", "completed", "failed"]


class DocumentEvidenceUnit(BaseModel):
    """Exact character-anchored passage unit extracted from a persisted PDF page."""

    evidence_id: str = Field(min_length=1)
    document_id: str = Field(min_length=1)
    page_number: int = Field(ge=1)
    paragraph_index: int = Field(ge=0)
    text: str = Field(min_length=1)
    start_offset: int = Field(ge=0)
    end_offset: int = Field(ge=1)
    section_id: str | None = None
    extraction_version: str = Field(min_length=1)
    evidence_index_version: str = Field(default=CURRENT_EVIDENCE_INDEX_VERSION)

    @model_validator(mode="after")
    def validate_offsets(self) -> "DocumentEvidenceUnit":
        if self.end_offset <= self.start_offset:
            raise ValueError("end_offset must be strictly greater than start_offset")
        return self


class DocumentEvidenceIndexInfo(BaseModel):
    """Persistence status and version metadata for a document's evidence index."""

    document_id: str
    extraction_version: str
    evidence_index_version: str
    unit_count: int = Field(default=0, ge=0)
    status: EvidenceIndexStatus = "completed"
    error_detail: str = ""
    updated_at: str = ""
    reused_cached: bool = True


class DocumentEvidenceResponse(BaseModel):
    """Collection of persisted evidence passages for a document or page."""

    document_id: str
    page_number: int | None = None
    total_units: int = Field(ge=0)
    extraction_version: str
    evidence_index_version: str
    units: list[DocumentEvidenceUnit] = Field(default_factory=list)
