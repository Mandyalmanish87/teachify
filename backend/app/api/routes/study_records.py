"""HTTP routes for Day 17 Saved Lessons, Personal Lesson Notes, and Lesson History."""

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import (
    enforce_request_ownership,
    get_access_service,
    get_current_owner_id,
    get_study_records_service,
)
from app.services.access_service import AccessControlService
from app.models.study_records import (
    LessonHistoryRecord,
    LessonNoteCreateRequest,
    LessonNoteRecord,
    LessonNoteUpdateRequest,
    RecordLessonHistoryRequest,
    SavedLessonRecord,
    SavedLessonSort,
    SaveLessonRequest,
)
from app.services.study_records_service import StudyRecordsService

router = APIRouter(tags=["study-records"], dependencies=[Depends(enforce_request_ownership)])


@router.post("/saved-lessons", response_model=SavedLessonRecord)
def save_lesson(
    payload: SaveLessonRequest,
    owner_id: str = Depends(get_current_owner_id),
    access: AccessControlService = Depends(get_access_service),
    service: StudyRecordsService = Depends(get_study_records_service),
) -> SavedLessonRecord:
    """Save/bookmark a lesson without creating duplicates."""
    if payload.document_id:
        access.require_document_owner(payload.document_id, owner_id)
    access.require_any_lesson_owner(payload.lesson_id, owner_id)
    return service.save_lesson(payload)


@router.get("/saved-lessons", response_model=list[SavedLessonRecord])
def list_saved_lessons(
    search: str = Query(default=""),
    sort: SavedLessonSort = Query(default="newest"),
    document_id: str | None = Query(default=None),
    owner_id: str = Depends(get_current_owner_id),
    service: StudyRecordsService = Depends(get_study_records_service),
) -> list[SavedLessonRecord]:
    """List saved lessons with optional search and sorting."""
    return service.list_saved_lessons(
        search=search,
        sort=sort,
        document_id=document_id,
        owner_id=owner_id,
    )


@router.delete("/saved-lessons/{saved_id}")
def remove_saved_lesson(
    saved_id: str,
    service: StudyRecordsService = Depends(get_study_records_service),
) -> dict:
    """Remove a lesson from saved lessons."""
    return service.remove_saved_lesson(saved_id)


@router.post("/lessons/{lesson_id}/notes", response_model=LessonNoteRecord)
def create_lesson_note(
    lesson_id: str,
    payload: LessonNoteCreateRequest,
    service: StudyRecordsService = Depends(get_study_records_service),
) -> LessonNoteRecord:
    """Create a personal study note attached to a lesson."""
    return service.create_note(lesson_id, payload)


@router.get("/lessons/{lesson_id}/notes", response_model=list[LessonNoteRecord])
def list_lesson_notes(
    lesson_id: str,
    search: str = Query(default=""),
    service: StudyRecordsService = Depends(get_study_records_service),
) -> list[LessonNoteRecord]:
    """List personal notes for a specific lesson."""
    return service.list_notes_for_lesson(lesson_id, search=search)


@router.get("/notes", response_model=list[LessonNoteRecord])
def search_all_notes(
    search: str = Query(default=""),
    lesson_id: str | None = Query(default=None),
    document_id: str | None = Query(default=None),
    owner_id: str = Depends(get_current_owner_id),
    service: StudyRecordsService = Depends(get_study_records_service),
) -> list[LessonNoteRecord]:
    """Search personal notes across all lessons and documents."""
    return service.list_all_notes(
        search=search,
        lesson_id=lesson_id,
        document_id=document_id,
        owner_id=owner_id,
    )


@router.patch("/notes/{note_id}", response_model=LessonNoteRecord)
def update_note(
    note_id: str,
    payload: LessonNoteUpdateRequest,
    service: StudyRecordsService = Depends(get_study_records_service),
) -> LessonNoteRecord:
    """Update note title or body cleanly with updated modification timestamp."""
    return service.update_note(note_id, payload)


@router.delete("/notes/{note_id}")
def delete_note(
    note_id: str,
    service: StudyRecordsService = Depends(get_study_records_service),
) -> dict:
    """Delete a personal lesson note."""
    return service.delete_note(note_id)


@router.get("/lesson-history", response_model=list[LessonHistoryRecord])
def list_lesson_history(
    document_id: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    owner_id: str = Depends(get_current_owner_id),
    service: StudyRecordsService = Depends(get_study_records_service),
) -> list[LessonHistoryRecord]:
    """List recently opened lessons ordered by most recent access."""
    return service.list_history(document_id=document_id, limit=limit, owner_id=owner_id)


@router.post("/lesson-history", response_model=LessonHistoryRecord)
def record_lesson_history(
    payload: RecordLessonHistoryRequest,
    owner_id: str = Depends(get_current_owner_id),
    access: AccessControlService = Depends(get_access_service),
    service: StudyRecordsService = Depends(get_study_records_service),
) -> LessonHistoryRecord:
    """Record or refresh recent lesson access without creating duplicate history spam."""
    if payload.document_id:
        access.require_document_owner(payload.document_id, owner_id)
    access.require_any_lesson_owner(payload.lesson_id, owner_id)
    return service.record_history(payload)


@router.delete("/lesson-history")
def clear_lesson_history(
    document_id: str | None = Query(default=None),
    owner_id: str = Depends(get_current_owner_id),
    service: StudyRecordsService = Depends(get_study_records_service),
) -> dict:
    """Clear stored lesson history entries."""
    return service.clear_history(document_id=document_id, owner_id=owner_id)
