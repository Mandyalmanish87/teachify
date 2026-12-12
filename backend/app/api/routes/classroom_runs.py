"""FastAPI routes for Persistent Classroom Generation Runs, SSE Streaming, and Decks (Day 2)."""

from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Body, Depends, Header, Query, Request, status
from fastapi.responses import StreamingResponse

from app.api.dependencies import (
    enforce_request_ownership,
    get_access_service,
    get_classroom_generation_service,
    get_current_owner_id,
    limit_generation_requests,
)
from app.services.access_service import AccessControlService
from app.models.classroom_run import (
    ClassroomDeckDetailResponse,
    ClassroomDeckScenesResponse,
    ClassroomRunCreateRequest,
    ClassroomRunEventsResponse,
    ClassroomRunResponse,
    OutlineConfirmRequest,
    TERMINAL_RUN_STATUSES,
)
from app.services.classroom_generation_service import ClassroomGenerationService

runs_router = APIRouter(
    prefix="/classroom-runs",
    tags=["classroom-runs"],
    dependencies=[Depends(enforce_request_ownership)],
)

decks_router = APIRouter(
    prefix="/classroom-decks",
    tags=["classroom-decks"],
    dependencies=[Depends(enforce_request_ownership)],
)


def _format_sse(event_type: str, seq: int, payload: dict) -> str:
    data_str = json.dumps(payload, ensure_ascii=False)
    return f"id: {seq}\nevent: {event_type}\ndata: {data_str}\n\n"


@runs_router.post(
    "",
    response_model=ClassroomRunResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(limit_generation_requests)],
)
async def create_classroom_run(
    payload: ClassroomRunCreateRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    owner_id: str = Depends(get_current_owner_id),
    access: AccessControlService = Depends(get_access_service),
    service: ClassroomGenerationService = Depends(get_classroom_generation_service),
) -> ClassroomRunResponse:
    """Create (or deduplicate idempotently) a persistent classroom generation run."""
    access.require_document_owner(payload.document_id, owner_id)
    effective_key = payload.idempotency_key or (idempotency_key.strip() if idempotency_key else None)
    effective_request = (
        payload.model_copy(update={"idempotency_key": effective_key})
        if effective_key != payload.idempotency_key
        else payload
    )
    return service.start_run(owner_id=owner_id, request=effective_request)


@runs_router.get("", response_model=list[ClassroomRunResponse])
def list_classroom_runs(
    document_id: str | None = Query(default=None),
    owner_id: str = Depends(get_current_owner_id),
    service: ClassroomGenerationService = Depends(get_classroom_generation_service),
) -> list[ClassroomRunResponse]:
    """List classroom generation runs owned by the active caller."""
    return service.list_runs(owner_id=owner_id, document_id=document_id)


@runs_router.get("/{run_id}", response_model=ClassroomRunResponse)
def get_classroom_run(
    run_id: str,
    service: ClassroomGenerationService = Depends(get_classroom_generation_service),
) -> ClassroomRunResponse:
    """Retrieve persistent status, progress, and outline for a classroom run."""
    return service.get_run(run_id)


@runs_router.get("/{run_id}/events", response_model=ClassroomRunEventsResponse)
def get_classroom_run_events(
    run_id: str,
    after_seq: int = Query(default=0, ge=0),
    service: ClassroomGenerationService = Depends(get_classroom_generation_service),
) -> ClassroomRunEventsResponse:
    """Retrieve ordered, sanitized events since `after_seq`."""
    return service.list_events(run_id, after_seq=after_seq)


@runs_router.get("/{run_id}/stream")
async def stream_classroom_run_events(
    run_id: str,
    request: Request,
    after_seq: int = Query(default=0, ge=0),
    follow: bool = Query(default=True),
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    service: ClassroomGenerationService = Depends(get_classroom_generation_service),
) -> StreamingResponse:
    """Stream Server-Sent Events (SSE) with monotonic IDs and `Last-Event-ID` catch-up support."""
    cursor = after_seq
    if last_event_id and last_event_id.strip().isdigit():
        cursor = max(cursor, int(last_event_id.strip()))

    # Verify existence upfront before returning StreamingResponse so 404/403 map normally
    initial_events = service.list_events(run_id, after_seq=cursor)

    async def _event_stream():
        nonlocal cursor
        listener = service.register_listener(run_id)
        try:
            for ev in initial_events.events:
                cursor = max(cursor, ev.sequence_number)
                yield _format_sse(ev.event_type, ev.sequence_number, ev.payload)

            run_now = service.get_run(run_id)
            if not follow or run_now.status in TERMINAL_RUN_STATUSES:
                return

            while True:
                if await request.is_disconnected():
                    break
                listener.clear()
                try:
                    await asyncio.wait_for(listener.wait(), timeout=15.0)
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"

                batch = service.list_events(run_id, after_seq=cursor)
                for ev in batch.events:
                    cursor = max(cursor, ev.sequence_number)
                    yield _format_sse(ev.event_type, ev.sequence_number, ev.payload)

                if batch.status in TERMINAL_RUN_STATUSES:
                    break
        finally:
            service.unregister_listener(run_id, listener)

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@runs_router.post(
    "/{run_id}/outline/confirm",
    response_model=ClassroomRunResponse,
    dependencies=[Depends(limit_generation_requests)],
)
async def confirm_classroom_run_outline(
    run_id: str,
    payload: OutlineConfirmRequest = Body(...),
    owner_id: str = Depends(get_current_owner_id),
    service: ClassroomGenerationService = Depends(get_classroom_generation_service),
) -> ClassroomRunResponse:
    """Confirm or edit the generated outline and begin checkpointed scene synthesis."""
    return service.confirm_outline(run_id, owner_id=owner_id, payload=payload)


@runs_router.post("/{run_id}/pause", response_model=ClassroomRunResponse)
async def pause_classroom_run(
    run_id: str,
    service: ClassroomGenerationService = Depends(get_classroom_generation_service),
) -> ClassroomRunResponse:
    """Pause classroom generation safely at the next checkpoint."""
    return service.pause_run(run_id)


@runs_router.post(
    "/{run_id}/resume",
    response_model=ClassroomRunResponse,
    dependencies=[Depends(limit_generation_requests)],
)
async def resume_classroom_run(
    run_id: str,
    service: ClassroomGenerationService = Depends(get_classroom_generation_service),
) -> ClassroomRunResponse:
    """Resume a paused or failed run from its last saved checkpoint without losing earlier scenes."""
    return service.resume_run(run_id)


@runs_router.post("/{run_id}/cancel", response_model=ClassroomRunResponse)
async def cancel_classroom_run(
    run_id: str,
    service: ClassroomGenerationService = Depends(get_classroom_generation_service),
) -> ClassroomRunResponse:
    """Cancel an active or paused classroom generation run safely."""
    return service.cancel_run(run_id)


@decks_router.get("/{deck_id}", response_model=ClassroomDeckDetailResponse)
def get_classroom_deck(
    deck_id: str,
    service: ClassroomGenerationService = Depends(get_classroom_generation_service),
) -> ClassroomDeckDetailResponse:
    """Retrieve completed or partially generated classroom deck metadata and outline."""
    return service.get_deck(deck_id)


@decks_router.get("/{deck_id}/scenes", response_model=ClassroomDeckScenesResponse)
def get_classroom_deck_scenes(
    deck_id: str,
    service: ClassroomGenerationService = Depends(get_classroom_generation_service),
) -> ClassroomDeckScenesResponse:
    """Retrieve ordered, validated Day 1 ClassroomScene objects for a deck."""
    return service.get_deck_scenes(deck_id)
