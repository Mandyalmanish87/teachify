"""Document upload, retrieval, and library endpoints."""

from fastapi import APIRouter, Depends, File, UploadFile, status

from app.api.dependencies import get_document_service
from app.models.document import (
    DocumentDeleteResponse,
    DocumentDetail,
    DocumentSummary,
)
from app.services.document_service import DocumentService

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("/upload", response_model=DocumentDetail, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    service: DocumentService = Depends(get_document_service),
) -> DocumentDetail:
    """Upload a PDF, extract pages and headings, and persist to SQLite."""
    return await service.ingest_upload(file)


@router.get("", response_model=list[DocumentSummary])
def list_documents(
    service: DocumentService = Depends(get_document_service),
) -> list[DocumentSummary]:
    """List uploaded documents in the local workspace library."""
    return service.list_documents()


@router.get("/{document_id}", response_model=DocumentDetail)
def get_document(
    document_id: str,
    service: DocumentService = Depends(get_document_service),
) -> DocumentDetail:
    """Fetch extracted text, metadata, and sections for a stored document."""
    return service.get_document(document_id)


@router.delete("/{document_id}", response_model=DocumentDeleteResponse)
def delete_document(
    document_id: str,
    service: DocumentService = Depends(get_document_service),
) -> DocumentDeleteResponse:
    """Delete a stored document, its extracted rows, and its uploaded file."""
    return service.delete_document(document_id)
