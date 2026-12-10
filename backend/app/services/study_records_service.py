"""Business service for Day 17 Saved Lessons, Personal Lesson Notes, and Lesson History."""

from __future__ import annotations

from app.core.exceptions import (
    LessonNotFoundError,
    LessonNoteNotFoundError,
    SavedLessonNotFoundError,
)
from app.db.study_records_repository import StudyRecordsRepository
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


class StudyRecordsService:
    """Validates lesson/document ownership and manages bookmarks, notes, and history."""

    def __init__(self, repository: StudyRecordsRepository) -> None:
        self.repository = repository

    # ------------------------------------------------------------------
    # Saved Lessons
    # ------------------------------------------------------------------

    def save_lesson(self, request: SaveLessonRequest) -> SavedLessonRecord:
        meta = self.repository.resolve_lesson(
            request.lesson_id,
            expected_document_id=request.document_id,
        )
        if meta is None:
            raise LessonNotFoundError(request.lesson_id)
        return self.repository.save_lesson(meta)

    def list_saved_lessons(
        self,
        *,
        search: str = "",
        sort: SavedLessonSort = "newest",
        document_id: str | None = None,
        owner_id: str | None = None,
    ) -> list[SavedLessonRecord]:
        return self.repository.list_saved_lessons(
            search=search,
            sort=sort,
            document_id=document_id,
            owner_id=owner_id,
        )

    def remove_saved_lesson(self, saved_id: str) -> dict:
        deleted = self.repository.delete_saved_lesson(saved_id)
        if not deleted:
            raise SavedLessonNotFoundError(saved_id)
        return {"deleted": True, "id": saved_id}

    # ------------------------------------------------------------------
    # Personal Lesson Notes
    # ------------------------------------------------------------------

    def create_note(
        self, lesson_id: str, request: LessonNoteCreateRequest
    ) -> LessonNoteRecord:
        meta = self.repository.resolve_lesson(lesson_id)
        if meta is None:
            raise LessonNotFoundError(lesson_id)
        return self.repository.create_note(
            meta=meta,
            title=request.title,
            body=request.body,
            topic_id=request.topic_id,
        )

    def list_notes_for_lesson(
        self, lesson_id: str, *, search: str = ""
    ) -> list[LessonNoteRecord]:
        meta = self.repository.resolve_lesson(lesson_id)
        if meta is None:
            raise LessonNotFoundError(lesson_id)
        return self.repository.list_notes_for_lesson(lesson_id, search=search)

    def list_all_notes(
        self,
        *,
        search: str = "",
        lesson_id: str | None = None,
        document_id: str | None = None,
        owner_id: str | None = None,
    ) -> list[LessonNoteRecord]:
        return self.repository.list_notes(
            search=search,
            lesson_id=lesson_id,
            document_id=document_id,
            owner_id=owner_id,
        )

    def update_note(
        self, note_id: str, request: LessonNoteUpdateRequest
    ) -> LessonNoteRecord:
        updated = self.repository.update_note(
            note_id,
            title=request.title,
            body=request.body,
            topic_id=request.topic_id,
        )
        if updated is None:
            raise LessonNoteNotFoundError(note_id)
        return updated

    def delete_note(self, note_id: str) -> dict:
        deleted = self.repository.delete_note(note_id)
        if not deleted:
            raise LessonNoteNotFoundError(note_id)
        return {"deleted": True, "id": note_id}

    # ------------------------------------------------------------------
    # Lesson History
    # ------------------------------------------------------------------

    def record_history(self, request: RecordLessonHistoryRequest) -> LessonHistoryRecord:
        meta = self.repository.resolve_lesson(
            request.lesson_id,
            expected_document_id=request.document_id,
        )
        if meta is None:
            raise LessonNotFoundError(request.lesson_id)
        return self.repository.record_history(
            meta=meta,
            topic_id=request.topic_id,
            topic_title=request.topic_title,
            sub_tab=request.sub_tab,
        )

    def list_history(
        self,
        *,
        document_id: str | None = None,
        limit: int = 30,
        owner_id: str | None = None,
    ) -> list[LessonHistoryRecord]:
        return self.repository.list_history(
            document_id=document_id, limit=limit, owner_id=owner_id
        )

    def clear_history(
        self, *, document_id: str | None = None, owner_id: str | None = None
    ) -> dict:
        removed = self.repository.clear_history(
            document_id=document_id, owner_id=owner_id
        )
        return {"cleared": True, "deleted_count": removed}
