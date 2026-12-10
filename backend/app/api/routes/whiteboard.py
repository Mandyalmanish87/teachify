"""FastAPI routes for Day 10 Interactive Whiteboard progressive scene generation and retrieval."""

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import (
    enforce_request_ownership,
    get_access_service,
    get_current_owner_id,
    get_whiteboard_service,
    limit_generation_requests,
)
from app.services.access_service import AccessControlService
from app.models.whiteboard import WhiteboardGenerateRequest, WhiteboardSceneSequence
from app.services.whiteboard_service import WhiteboardService

router = APIRouter(tags=["whiteboard"], dependencies=[Depends(enforce_request_ownership)])


@router.post(
    "/whiteboard/generate",
    response_model=WhiteboardSceneSequence,
    dependencies=[Depends(limit_generation_requests)],
)
async def generate_whiteboard_scene(
    payload: WhiteboardGenerateRequest,
    owner_id: str = Depends(get_current_owner_id),
    access: AccessControlService = Depends(get_access_service),
    service: WhiteboardService = Depends(get_whiteboard_service),
) -> WhiteboardSceneSequence:
    """Retrieve cached or generate a validated progressive teaching whiteboard scene."""
    access.require_document_owner(payload.document_id, owner_id)
    return await service.generate_scene(payload)


@router.post(
    "/whiteboard/scenes/explain",
    response_model=WhiteboardSceneSequence,
    dependencies=[Depends(limit_generation_requests)],
)
async def explain_with_whiteboard_scene(
    payload: WhiteboardGenerateRequest,
    owner_id: str = Depends(get_current_owner_id),
    access: AccessControlService = Depends(get_access_service),
    service: WhiteboardService = Depends(get_whiteboard_service),
) -> WhiteboardSceneSequence:
    """Generate a visual teaching board sequence focused on a custom student prompt."""
    access.require_document_owner(payload.document_id, owner_id)
    return await service.generate_scene(payload)


@router.post(
    "/visuals/generate",
    response_model=WhiteboardSceneSequence,
    dependencies=[Depends(limit_generation_requests)],
)
async def generate_domain_visual_scene(
    payload: WhiteboardGenerateRequest,
    owner_id: str = Depends(get_current_owner_id),
    access: AccessControlService = Depends(get_access_service),
    service: WhiteboardService = Depends(get_whiteboard_service),
) -> WhiteboardSceneSequence:
    """Generate a validated Day 12 domain visual scene (math plot, circuit schematic, flowchart, concept map)."""
    access.require_document_owner(payload.document_id, owner_id)
    return await service.generate_scene(payload)


@router.get(
    "/documents/{document_id}/whiteboard",
    response_model=list[WhiteboardSceneSequence],
)
def list_document_whiteboard_scenes(
    document_id: str,
    lesson_id: str | None = Query(default=None),
    topic_id: str | None = Query(default=None),
    service: WhiteboardService = Depends(get_whiteboard_service),
) -> list[WhiteboardSceneSequence]:
    """List persisted whiteboard scenes for a document (optionally filtered by lesson/topic)."""
    scenes = service.list_document_scenes(document_id)
    if lesson_id is not None:
        scenes = [s for s in scenes if s.lesson_id == lesson_id]
    if topic_id is not None:
        scenes = [s for s in scenes if s.topic_id == topic_id]
    return scenes
