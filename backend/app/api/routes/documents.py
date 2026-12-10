"""Document upload, retrieval, extraction, page reading, and library endpoints."""

from fastapi import APIRouter, Body, Depends, File, Query, UploadFile, status

from app.api.dependencies import (
    enforce_request_ownership,
    get_current_owner_id,
    get_document_service,
    get_evidence_repository,
    limit_generation_requests,
)
from app.db.evidence_repository import EvidenceRepository
from app.models.document import (
    DocumentDeleteResponse,
    DocumentDetail,
    DocumentExtractionInfo,
    DocumentExtractRequest,
    DocumentOutlineResponse,
    DocumentPage,
    DocumentPagesResponse,
    DocumentSummary,
)
from app.models.evidence import DocumentEvidenceIndexInfo, DocumentEvidenceResponse
from app.services.document_service import DocumentService

router = APIRouter(
    prefix="/documents",
    tags=["documents"],
    dependencies=[Depends(enforce_request_ownership)],
)


@router.post(
    "/upload",
    response_model=DocumentDetail,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit_generation_requests)],
)
async def upload_document(
    file: UploadFile = File(...),
    owner_id: str = Depends(get_current_owner_id),
    service: DocumentService = Depends(get_document_service),
) -> DocumentDetail:
    """Upload a PDF, extract pages and headings, and persist to SQLite."""
    return await service.ingest_upload(file, owner_id=owner_id)


@router.get("", response_model=list[DocumentSummary])
def list_documents(
    owner_id: str = Depends(get_current_owner_id),
    service: DocumentService = Depends(get_document_service),
) -> list[DocumentSummary]:
    """List uploaded documents without returning full extracted page bodies."""
    return service.list_documents(owner_id=owner_id)


@router.get("/{document_id}", response_model=DocumentDetail)
def get_document(
    document_id: str,
    service: DocumentService = Depends(get_document_service),
) -> DocumentDetail:
    """Fetch extracted text, metadata, and sections for a stored document."""
    return service.get_document(document_id)


@router.get("/{document_id}/extraction", response_model=DocumentExtractionInfo)
def get_document_extraction(
    document_id: str,
    service: DocumentService = Depends(get_document_service),
) -> DocumentExtractionInfo:
    """Fetch document-level extraction status, metadata, and statistics."""
    return service.get_extraction_info(document_id)


@router.post(
    "/{document_id}/extract",
    response_model=DocumentExtractionInfo,
    dependencies=[Depends(limit_generation_requests)],
)
def extract_document(
    document_id: str,
    payload: DocumentExtractRequest | None = Body(default=None),
    force: bool = Query(default=False),
    service: DocumentService = Depends(get_document_service),
) -> DocumentExtractionInfo:
    """Run or retry persistent page/outline extraction for a stored document."""
    effective_force = force or (payload.force if payload else False)
    return service.extract_document(document_id, force=effective_force)


@router.get("/{document_id}/pages", response_model=DocumentPagesResponse)
def list_document_pages(
    document_id: str,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    service: DocumentService = Depends(get_document_service),
) -> DocumentPagesResponse:
    """Fetch paginated 1-based extracted pages in preserved PDF order."""
    return service.list_pages(document_id, offset=offset, limit=limit)


@router.get("/{document_id}/pages/{page_number}", response_model=DocumentPage)
def get_document_page(
    document_id: str,
    page_number: int,
    service: DocumentService = Depends(get_document_service),
) -> DocumentPage:
    """Fetch a single 1-based extracted page by original PDF page number."""
    return service.get_page(document_id, page_number)


@router.get("/{document_id}/outline", response_model=DocumentOutlineResponse)
def get_document_outline(
    document_id: str,
    service: DocumentService = Depends(get_document_service),
) -> DocumentOutlineResponse:
    """Fetch detected chapters and sections with verified vs heuristic provenance."""
    return service.get_outline(document_id)


@router.get("/{document_id}/evidence", response_model=DocumentEvidenceResponse)
def list_document_evidence(
    document_id: str,
    page_number: int | None = Query(default=None, ge=1),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=200, ge=1, le=500),
    doc_service: DocumentService = Depends(get_document_service),
    evidence_repo: EvidenceRepository = Depends(get_evidence_repository),
) -> DocumentEvidenceResponse:
    """Fetch persisted paragraph-level evidence passages (indexing deterministically if needed)."""
    doc = doc_service.get_document(document_id)
    all_units, info = evidence_repo.ensure_indexed(doc)
    filtered = (
        [u for u in all_units if u.page_number == page_number]
        if page_number is not None
        else all_units
    )
    sliced = filtered[offset : offset + limit]
    return DocumentEvidenceResponse(
        document_id=document_id,
        page_number=page_number,
        total_units=len(filtered),
        extraction_version=info.extraction_version,
        evidence_index_version=info.evidence_index_version,
        units=sliced,
    )


@router.post("/{document_id}/evidence/reindex", response_model=DocumentEvidenceIndexInfo)
def reindex_document_evidence(
    document_id: str,
    force: bool = Query(default=True),
    doc_service: DocumentService = Depends(get_document_service),
    evidence_repo: EvidenceRepository = Depends(get_evidence_repository),
) -> DocumentEvidenceIndexInfo:
    """Deterministically rebuild or verify the paragraph evidence index for a document."""
    doc = doc_service.get_document(document_id)
    _, info = evidence_repo.ensure_indexed(doc, force=force)
    return info


@router.delete("/{document_id}", response_model=DocumentDeleteResponse)
def delete_document(
    document_id: str,
    service: DocumentService = Depends(get_document_service),
) -> DocumentDeleteResponse:
    """Delete a stored document, its extracted rows, and its uploaded file."""
    return service.delete_document(document_id)
