"""Lesson planning generation, status polling, and retrieval endpoints."""

from fastapi import APIRouter, Depends, Response, status

from app.api.dependencies import (
    enforce_request_ownership,
    get_access_service,
    get_current_owner_id,
    get_lesson_planner_service,
    limit_generation_requests,
)
from app.services.access_service import AccessControlService
from app.models.lesson import (
    LessonGenerateRequest,
    LessonGenerationStatus,
    LessonPlan,
    LessonSummary,
)
from app.services.lesson_planner import LessonPlannerService

router = APIRouter(tags=["lessons"], dependencies=[Depends(enforce_request_ownership)])


@router.post(
    "/lessons/generate",
    response_model=LessonPlan,
    dependencies=[Depends(limit_generation_requests)],
)
async def generate_lesson(
    payload: LessonGenerateRequest,
    response: Response,
    owner_id: str = Depends(get_current_owner_id),
    access: AccessControlService = Depends(get_access_service),
    service: LessonPlannerService = Depends(get_lesson_planner_service),
) -> LessonPlan:
    """Generate and persist a source-grounded AI lesson plan for an uploaded document."""
    access.require_document_owner(payload.document_id, owner_id)
    plan = await service.generate_lesson(payload)
    response.status_code = (
        status.HTTP_200_OK if plan.generation_metadata.reused_cached else status.HTTP_201_CREATED
    )
    return plan


@router.get("/lessons/{lesson_id}", response_model=LessonPlan)
def get_lesson(
    lesson_id: str,
    service: LessonPlannerService = Depends(get_lesson_planner_service),
) -> LessonPlan:
    """Fetch a persisted AI lesson plan by ID."""
    return service.get_lesson(lesson_id)


@router.get("/documents/{document_id}/lessons", response_model=list[LessonSummary])
def list_document_lessons(
    document_id: str,
    service: LessonPlannerService = Depends(get_lesson_planner_service),
) -> list[LessonSummary]:
    """List persisted AI lesson plans generated for a specific document."""
    return service.list_lessons_for_document(document_id)


@router.get("/documents/{document_id}/lesson-status", response_model=LessonGenerationStatus)
def get_document_lesson_status(
    document_id: str,
    service: LessonPlannerService = Depends(get_lesson_planner_service),
) -> LessonGenerationStatus:
    """Inspect real SQLite stage and partial-recovery progress for lesson generation."""
    return service.get_generation_status(document_id)
