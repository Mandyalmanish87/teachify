"""FastAPI routes for Day 8 persistent multi-turn tutoring conversations."""

from fastapi import APIRouter, Body, Depends, status

from app.api.dependencies import (
    enforce_request_ownership,
    get_access_service,
    get_conversation_tutor_service,
    get_current_owner_id,
    limit_generation_requests,
)
from app.services.access_service import AccessControlService
from app.models.conversation import (
    ConversationCreateRequest,
    ConversationDeleteResponse,
    ConversationDetail,
    ConversationMessageCreateRequest,
    ConversationSummary,
    ConversationTurnResponse,
    ConversationUpdateRequest,
)
from app.models.qa import TeachingMode
from app.services.conversation_service import ConversationTutorService

router = APIRouter(tags=["conversations"], dependencies=[Depends(enforce_request_ownership)])


@router.post(
    "/conversations",
    response_model=ConversationDetail,
    status_code=status.HTTP_201_CREATED,
)
def create_conversation(
    payload: ConversationCreateRequest,
    owner_id: str = Depends(get_current_owner_id),
    access: AccessControlService = Depends(get_access_service),
    service: ConversationTutorService = Depends(get_conversation_tutor_service),
) -> ConversationDetail:
    """Create a persistent tutoring conversation linked to a document and optional lesson/topic."""
    access.require_document_owner(payload.document_id, owner_id)
    return service.create_conversation(payload)


@router.get(
    "/documents/{document_id}/conversations",
    response_model=list[ConversationSummary],
)
def list_document_conversations(
    document_id: str,
    service: ConversationTutorService = Depends(get_conversation_tutor_service),
) -> list[ConversationSummary]:
    """List saved tutoring conversations for a document ordered newest updated first."""
    return service.list_document_conversations(document_id)


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def get_conversation(
    conversation_id: str,
    service: ConversationTutorService = Depends(get_conversation_tutor_service),
) -> ConversationDetail:
    """Fetch full conversation metadata and chronological messages."""
    return service.get_conversation(conversation_id)


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=ConversationTurnResponse,
    dependencies=[Depends(limit_generation_requests)],
)
async def send_conversation_message(
    conversation_id: str,
    payload: ConversationMessageCreateRequest,
    service: ConversationTutorService = Depends(get_conversation_tutor_service),
) -> ConversationTurnResponse:
    """Send a student prompt, retrieve grounded context, and persist user + tutor messages atomically."""
    return await service.send_message(conversation_id, payload)


@router.patch("/conversations/{conversation_id}", response_model=ConversationSummary)
def update_conversation(
    conversation_id: str,
    payload: ConversationUpdateRequest,
    service: ConversationTutorService = Depends(get_conversation_tutor_service),
) -> ConversationSummary:
    """Rename a conversation, update its teaching mode, or change archive state."""
    return service.update_conversation(conversation_id, payload)


@router.delete("/conversations/{conversation_id}", response_model=ConversationDeleteResponse)
def delete_conversation(
    conversation_id: str,
    service: ConversationTutorService = Depends(get_conversation_tutor_service),
) -> ConversationDeleteResponse:
    """Delete a conversation and all of its persisted messages."""
    return service.delete_conversation(conversation_id)


@router.post(
    "/conversations/{conversation_id}/regenerate",
    response_model=ConversationTurnResponse,
    dependencies=[Depends(limit_generation_requests)],
)
async def regenerate_last_conversation_response(
    conversation_id: str,
    teaching_mode: TeachingMode | None = Body(default=None, embed=True),
    service: ConversationTutorService = Depends(get_conversation_tutor_service),
) -> ConversationTurnResponse:
    """Regenerate the most recent tutor response cleanly without creating duplicate messages."""
    return await service.regenerate_last_response(
        conversation_id, teaching_mode=teaching_mode
    )
