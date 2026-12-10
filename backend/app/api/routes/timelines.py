"""FastAPI routes for Day 15 Audio & Whiteboard Synchronization."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.dependencies import enforce_request_ownership, get_sync_timeline_service
from app.models.timeline import (
    LectureTimelineBundleResponse,
    SyncProgressState,
    SyncProgressUpdateRequest,
    TeachingTimeline,
    TimelineGenerateRequest,
)
from app.services.sync_timeline_service import SyncTimelineService

router = APIRouter(tags=["timelines"], dependencies=[Depends(enforce_request_ownership)])


@router.post(
    "/lectures/{lecture_id}/segments/{segment_id}/timeline/generate",
    response_model=TeachingTimeline,
)
async def generate_segment_timeline(
    lecture_id: str,
    segment_id: str,
    payload: TimelineGenerateRequest | None = None,
    sync_service: SyncTimelineService = Depends(get_sync_timeline_service),
) -> TeachingTimeline:
    """Build or return idempotent synchronized timeline cues for a lecture segment."""
    return sync_service.generate_segment_timeline(
        lecture_id=lecture_id,
        segment_id=segment_id,
        request=payload,
    )


@router.get(
    "/lectures/{lecture_id}/segments/{segment_id}/timeline",
    response_model=TeachingTimeline,
)
async def get_segment_timeline(
    lecture_id: str,
    segment_id: str,
    sync_service: SyncTimelineService = Depends(get_sync_timeline_service),
) -> TeachingTimeline:
    """Fetch stored (or lazily generated) synchronized timeline for one segment."""
    return sync_service.get_segment_timeline(
        lecture_id=lecture_id,
        segment_id=segment_id,
    )


@router.get(
    "/lectures/{lecture_id}/timeline",
    response_model=LectureTimelineBundleResponse,
)
async def get_lecture_timeline(
    lecture_id: str,
    sync_service: SyncTimelineService = Depends(get_sync_timeline_service),
) -> LectureTimelineBundleResponse:
    """Return all segment timelines and persistent synchronization progress for a lecture."""
    return sync_service.get_lecture_timeline_bundle(lecture_id)


@router.patch(
    "/lectures/{lecture_id}/sync-progress",
    response_model=SyncProgressState,
)
async def patch_sync_progress(
    lecture_id: str,
    payload: SyncProgressUpdateRequest,
    sync_service: SyncTimelineService = Depends(get_sync_timeline_service),
) -> SyncProgressState:
    """Persist current segment, playback position, active cue, and classroom sync mode."""
    return sync_service.update_sync_progress(
        lecture_id=lecture_id,
        update=payload,
    )


@router.post(
    "/lectures/{lecture_id}/timeline/regenerate",
    response_model=LectureTimelineBundleResponse,
)
async def regenerate_lecture_timelines(
    lecture_id: str,
    payload: TimelineGenerateRequest | None = None,
    sync_service: SyncTimelineService = Depends(get_sync_timeline_service),
) -> LectureTimelineBundleResponse:
    """Regenerate synchronized timelines across every segment of a lecture."""
    req = payload or TimelineGenerateRequest(force_regenerate=True)
    if not req.force_regenerate:
        req = req.model_copy(update={"force_regenerate": True})
    return sync_service.generate_lecture_timelines(
        lecture_id=lecture_id,
        request=req,
    )
