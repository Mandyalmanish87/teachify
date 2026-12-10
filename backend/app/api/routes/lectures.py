"""FastAPI routes for Day 13 AI Lecture Generation, playback progress, and versioning."""

from fastapi import APIRouter, Body, Depends, Response, status

from app.api.dependencies import (
    enforce_request_ownership,
    get_access_service,
    get_current_owner_id,
    get_lecture_generator_service,
    limit_generation_requests,
)
from app.services.access_service import AccessControlService
from app.models.lecture import (
    Lecture,
    LectureGenerateRequest,
    LectureGenerationStatusResponse,
    LectureProgress,
    LectureProgressUpdateRequest,
    LectureRegenerateRequest,
    LectureSection,
    LectureSegment,
    LectureSummary,
)
from app.services.lecture_generator import LectureGeneratorService

router = APIRouter(tags=["lectures"], dependencies=[Depends(enforce_request_ownership)])


@router.post(
    "/lectures/generate",
    response_model=Lecture,
    dependencies=[Depends(limit_generation_requests)],
)
async def generate_lecture(
    payload: LectureGenerateRequest,
    response: Response,
    owner_id: str = Depends(get_current_owner_id),
    access: AccessControlService = Depends(get_access_service),
    service: LectureGeneratorService = Depends(get_lecture_generator_service),
) -> Lecture:
    """Generate (or return cached / resume partial) structured source-grounded topic lecture."""
    access.require_document_owner(payload.document_id, owner_id)
    lecture = await service.generate_lecture(payload)
    response.status_code = (
        status.HTTP_200_OK if lecture.generation_metadata.reused_cached else status.HTTP_201_CREATED
    )
    return lecture


@router.get("/documents/{document_id}/lectures", response_model=list[LectureSummary])
def list_document_lectures(
    document_id: str,
    service: LectureGeneratorService = Depends(get_lecture_generator_service),
) -> list[LectureSummary]:
    """List persisted lectures and playback progress summaries for a document."""
    return service.list_document_lectures(document_id)


@router.get("/lectures/{lecture_id}", response_model=Lecture)
def get_lecture(
    lecture_id: str,
    service: LectureGeneratorService = Depends(get_lecture_generator_service),
) -> Lecture:
    """Fetch complete persisted lecture sections, segments, visuals, and progress."""
    return service.get_lecture(lecture_id)


@router.get("/lectures/{lecture_id}/status", response_model=LectureGenerationStatusResponse)
def get_lecture_status(
    lecture_id: str,
    service: LectureGeneratorService = Depends(get_lecture_generator_service),
) -> LectureGenerationStatusResponse:
    """Inspect real checkpoint progress and status for a lecture build."""
    return service.get_lecture_status(lecture_id)


@router.get("/lectures/{lecture_id}/sections", response_model=list[LectureSection])
def list_lecture_sections(
    lecture_id: str,
    service: LectureGeneratorService = Depends(get_lecture_generator_service),
) -> list[LectureSection]:
    """Fetch ordered sections of a persisted lecture."""
    return service.list_sections(lecture_id)


@router.get("/lectures/{lecture_id}/segments", response_model=list[LectureSegment])
def list_lecture_segments(
    lecture_id: str,
    service: LectureGeneratorService = Depends(get_lecture_generator_service),
) -> list[LectureSegment]:
    """Fetch ordered segments across all sections of a persisted lecture."""
    return service.list_segments(lecture_id)


@router.patch("/lectures/{lecture_id}/progress", response_model=LectureProgress)
def update_lecture_progress(
    lecture_id: str,
    payload: LectureProgressUpdateRequest,
    service: LectureGeneratorService = Depends(get_lecture_generator_service),
) -> LectureProgress:
    """Idempotently persist current reading position and completed segments."""
    return service.update_progress(lecture_id, payload)


@router.post(
    "/lectures/{lecture_id}/regenerate",
    response_model=Lecture,
    dependencies=[Depends(limit_generation_requests)],
)
async def regenerate_lecture(
    lecture_id: str,
    response: Response,
    payload: LectureRegenerateRequest | None = Body(default=None),
    service: LectureGeneratorService = Depends(get_lecture_generator_service),
) -> Lecture:
    """Regenerate a lecture (creating a new version by default while preserving prior records)."""
    lecture = await service.regenerate_lecture(lecture_id, payload)
    response.status_code = status.HTTP_201_CREATED
    return lecture
