"""FastAPI routes for Day 6 Document Understanding, knowledge structures, and DAG queries."""

from fastapi import APIRouter, Body, Depends, Query

from app.api.dependencies import (
    enforce_request_ownership,
    get_document_understanding_service,
    limit_generation_requests,
)
from app.models.knowledge import (
    DocumentKnowledgeResponse,
    KnowledgeChapter,
    KnowledgeGraphResponse,
    KnowledgeTopicDetailResponse,
    KnowledgeTopicsPageResponse,
    UnderstandDocumentRequest,
    UnderstandingJobStatus,
)
from app.services.document_understanding import DocumentUnderstandingService

router = APIRouter(tags=["knowledge"], dependencies=[Depends(enforce_request_ownership)])


@router.post(
    "/documents/{document_id}/understand",
    response_model=DocumentKnowledgeResponse,
    dependencies=[Depends(limit_generation_requests)],
)
async def understand_document(
    document_id: str,
    payload: UnderstandDocumentRequest | None = Body(default=None),
    force: bool = Query(default=False),
    resume: bool = Query(default=True),
    service: DocumentUnderstandingService = Depends(get_document_understanding_service),
) -> DocumentKnowledgeResponse:
    """Analyze a PDF in bounded batches and persist structured knowledge + prerequisite DAG."""
    effective_force = force or (payload.force if payload else False)
    effective_resume = resume if payload is None else payload.resume
    return await service.understand_document(
        document_id,
        force=effective_force,
        resume=effective_resume,
    )


@router.post(
    "/documents/{document_id}/understanding/retry",
    response_model=DocumentKnowledgeResponse,
    dependencies=[Depends(limit_generation_requests)],
)
async def retry_document_understanding(
    document_id: str,
    force: bool = Query(default=False),
    service: DocumentUnderstandingService = Depends(get_document_understanding_service),
) -> DocumentKnowledgeResponse:
    """Resume document understanding from persisted batch checkpoints (or restart if forced)."""
    return await service.understand_document(
        document_id,
        force=force,
        resume=not force,
    )


@router.get(
    "/documents/{document_id}/understanding",
    response_model=UnderstandingJobStatus,
)
def get_document_understanding_status(
    document_id: str,
    service: DocumentUnderstandingService = Depends(get_document_understanding_service),
) -> UnderstandingJobStatus:
    """Fetch checkpointed understanding job progress, errors, and reprocessing status."""
    return service.get_understanding_status(document_id)


@router.get(
    "/documents/{document_id}/knowledge",
    response_model=DocumentKnowledgeResponse,
)
def get_document_knowledge(
    document_id: str,
    service: DocumentUnderstandingService = Depends(get_document_understanding_service),
) -> DocumentKnowledgeResponse:
    """Return the persisted document overview, chapters, topics, concepts, equations, and DAG."""
    return service.get_knowledge(document_id)


@router.get(
    "/documents/{document_id}/chapters",
    response_model=list[KnowledgeChapter],
)
def list_document_chapters(
    document_id: str,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    service: DocumentUnderstandingService = Depends(get_document_understanding_service),
) -> list[KnowledgeChapter]:
    """List extracted/understood chapters with embedded topics."""
    chapters = service.list_chapters(document_id)
    return chapters[offset : offset + limit]


@router.get(
    "/documents/{document_id}/topics",
    response_model=KnowledgeTopicsPageResponse,
)
def list_document_topics(
    document_id: str,
    chapter_id: str | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    service: DocumentUnderstandingService = Depends(get_document_understanding_service),
) -> KnowledgeTopicsPageResponse:
    """List topics across a document with optional chapter filtering and pagination."""
    return service.list_topics(
        document_id,
        chapter_id=chapter_id,
        offset=offset,
        limit=limit,
    )


@router.get(
    "/topics/{topic_id}",
    response_model=KnowledgeTopicDetailResponse,
)
def get_knowledge_topic(
    topic_id: str,
    service: DocumentUnderstandingService = Depends(get_document_understanding_service),
) -> KnowledgeTopicDetailResponse:
    """Fetch full structured knowledge for one topic including prerequisites and dependents."""
    return service.get_topic_detail(topic_id)


@router.get(
    "/documents/{document_id}/knowledge-graph",
    response_model=KnowledgeGraphResponse,
)
def get_document_knowledge_graph(
    document_id: str,
    service: DocumentUnderstandingService = Depends(get_document_understanding_service),
) -> KnowledgeGraphResponse:
    """Return the validated prerequisite DAG nodes, directed edges, and topological order."""
    return service.get_knowledge_graph(document_id)
