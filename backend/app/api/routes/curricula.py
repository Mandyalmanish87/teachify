"""FastAPI routes for Day 7 dependency-aware Curriculum Planning and Lesson retrieval."""

from fastapi import APIRouter, Body, Depends, Query, Response, status

from app.api.dependencies import (
    enforce_request_ownership,
    get_curriculum_planner_service,
    limit_generation_requests,
)
from app.models.curriculum import (
    Curriculum,
    CurriculumGenerateRequest,
    CurriculumGenerationStatus,
    CurriculumLesson,
    CurriculumLessonDetailResponse,
    CurriculumPreferences,
)
from app.services.curriculum_planner import CurriculumPlannerService

router = APIRouter(tags=["curricula"], dependencies=[Depends(enforce_request_ownership)])


@router.post(
    "/documents/{document_id}/curriculum",
    response_model=Curriculum,
    dependencies=[Depends(limit_generation_requests)],
)
async def generate_document_curriculum(
    document_id: str,
    response: Response,
    payload: CurriculumGenerateRequest | None = Body(default=None),
    force: bool = Query(default=False),
    resume: bool = Query(default=True),
    service: CurriculumPlannerService = Depends(get_curriculum_planner_service),
) -> Curriculum:
    """Generate (or return cached) dependency-ordered curriculum from Day 6 knowledge."""
    effective_force = force or (payload.force if payload else False)
    effective_resume = resume if payload is None else payload.resume
    prefs = payload.preferences if payload else None
    curriculum = await service.generate_curriculum(
        document_id=document_id,
        preferences=prefs,
        force=effective_force,
        resume=effective_resume,
    )
    response.status_code = (
        status.HTTP_200_OK if curriculum.reused_cached else status.HTTP_201_CREATED
    )
    return curriculum


@router.get("/documents/{document_id}/curriculum", response_model=Curriculum)
def get_document_curriculum(
    document_id: str,
    service: CurriculumPlannerService = Depends(get_curriculum_planner_service),
) -> Curriculum:
    """Return latest ready curriculum persisted for an understood document."""
    return service.get_latest_for_document(document_id)


@router.get(
    "/documents/{document_id}/curriculum-status",
    response_model=CurriculumGenerationStatus,
)
def get_document_curriculum_status(
    document_id: str,
    service: CurriculumPlannerService = Depends(get_curriculum_planner_service),
) -> CurriculumGenerationStatus:
    """Inspect real SQLite stage and checkpoint resume status for curriculum planning."""
    return service.get_generation_status(document_id)


@router.get("/curricula/{curriculum_id}", response_model=Curriculum)
def get_curriculum(
    curriculum_id: str,
    service: CurriculumPlannerService = Depends(get_curriculum_planner_service),
) -> Curriculum:
    """Fetch a persisted curriculum with ordered lessons and checkpoints."""
    return service.get_curriculum(curriculum_id)


@router.get("/curricula/{curriculum_id}/lessons", response_model=list[CurriculumLesson])
def list_curriculum_lessons(
    curriculum_id: str,
    service: CurriculumPlannerService = Depends(get_curriculum_planner_service),
) -> list[CurriculumLesson]:
    """List lessons belonging to a curriculum in pedagogical order."""
    return service.list_lessons(curriculum_id)


@router.get(
    "/curricula/{curriculum_id}/lessons/{lesson_id}",
    response_model=CurriculumLessonDetailResponse,
)
def get_curriculum_lesson(
    curriculum_id: str,
    lesson_id: str,
    service: CurriculumPlannerService = Depends(get_curriculum_planner_service),
) -> CurriculumLessonDetailResponse:
    """Return complete metadata, topics, equations, and checkpoints for one curriculum lesson."""
    return service.get_lesson_detail(curriculum_id=curriculum_id, lesson_id=lesson_id)


@router.post(
    "/curricula/{curriculum_id}/regenerate",
    response_model=Curriculum,
    dependencies=[Depends(limit_generation_requests)],
)
async def regenerate_curriculum(
    curriculum_id: str,
    preferences: CurriculumPreferences | None = Body(default=None),
    service: CurriculumPlannerService = Depends(get_curriculum_planner_service),
) -> Curriculum:
    """Safely regenerate a curriculum while keeping prior valid records on failure."""
    return await service.regenerate_curriculum(curriculum_id, preferences=preferences)
