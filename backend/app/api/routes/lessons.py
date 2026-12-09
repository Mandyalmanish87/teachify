"""Lesson planning generation and retrieval endpoints."""

from fastapi import APIRouter, Depends, Response, status

from app.api.dependencies import get_lesson_planner_service
from app.models.lesson import (
    LessonGenerateRequest,
    LessonPlan,
    LessonSummary,
)
from app.services.lesson_planner import LessonPlannerService

router = APIRouter(tags=["lessons"])


@router.post("/lessons/generate", response_model=LessonPlan)
async def generate_lesson(
    payload: LessonGenerateRequest,
    response: Response,
    service: LessonPlannerService = Depends(get_lesson_planner_service),
) -> LessonPlan:
    """Generate and persist a source-grounded AI lesson plan for an uploaded document."""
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
