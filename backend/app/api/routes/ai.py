"""AI provider health, document-grounded question answering, and context diagnostic routes."""

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import (
    enforce_request_ownership,
    get_access_service,
    get_current_owner_id,
    get_grounded_qa_service,
    limit_generation_requests,
)
from app.services.access_service import AccessControlService
from app.models.qa import (
    AIProviderStatusResponse,
    ContextPreviewResponse,
    GroundedAnswerRequest,
    GroundedAnswerResponse,
)
from app.services.grounded_qa import GroundedQAService

router = APIRouter(prefix="/ai", tags=["ai"], dependencies=[Depends(enforce_request_ownership)])


@router.get("/status", response_model=AIProviderStatusResponse)
def get_ai_provider_status(
    service: GroundedQAService = Depends(get_grounded_qa_service),
) -> AIProviderStatusResponse:
    """Return active AI provider availability and configuration status without secrets."""
    return service.get_provider_status()


@router.get("/context", response_model=ContextPreviewResponse)
def preview_grounded_context(
    document_id: str = Query(..., min_length=1),
    q: str = Query(..., min_length=2, max_length=1200),
    pages: str | None = Query(default=None),
    service: GroundedQAService = Depends(get_grounded_qa_service),
) -> ContextPreviewResponse:
    """Inspect retrieved PDF pages and relevance diagnostics for a query."""
    page_constraints: list[int] | None = None
    if pages:
        parsed_pages: list[int] = []
        for token in pages.split(","):
            token = token.strip()
            if token.isdigit():
                parsed_pages.append(int(token))
        if parsed_pages:
            page_constraints = parsed_pages

    return service.preview_context(
        document_id=document_id,
        question=q,
        page_constraints=page_constraints,
    )


@router.post(
    "/ask",
    response_model=GroundedAnswerResponse,
    dependencies=[Depends(limit_generation_requests)],
)
async def ask_grounded_question(
    payload: GroundedAnswerRequest,
    owner_id: str = Depends(get_current_owner_id),
    access: AccessControlService = Depends(get_access_service),
    service: GroundedQAService = Depends(get_grounded_qa_service),
) -> GroundedAnswerResponse:
    """Answer a student question grounded strictly in extracted SQLite PDF pages."""
    access.require_document_owner(payload.document_id, owner_id)
    return await service.answer_question(payload)
