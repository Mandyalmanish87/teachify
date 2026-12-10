"""Pydantic schemas for Day 17 Saved Lessons, Personal Lesson Notes, and Lesson History."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.models.lesson import assert_safe_text

LessonSourceType = Literal["lesson_plan", "curriculum_lesson"]
SavedLessonSort = Literal["newest", "oldest", "title"]


class SaveLessonRequest(BaseModel):
    """Request payload to bookmark an existing lesson or curriculum lesson."""

    lesson_id: str = Field(min_length=1, max_length=120)
    document_id: str | None = Field(default=None, max_length=120)


class SavedLessonRecord(BaseModel):
    """Persisted lesson bookmark with original document & source provenance."""

    id: str
    document_id: str
    lesson_id: str
    lesson_source: LessonSourceType = "lesson_plan"
    curriculum_id: str | None = None
    lesson_title: str
    document_title: str
    subject: str = ""
    topic_count: int = 0
    saved_at: str
    already_saved: bool = False


class LessonNoteCreateRequest(BaseModel):
    """Request payload to create a personal note linked to a lesson."""

    title: str = Field(default="Untitled note", max_length=200)
    body: str = Field(default="", max_length=20000)
    topic_id: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def validate_safety(self) -> "LessonNoteCreateRequest":
        assert_safe_text(self.title, "note.title")
        assert_safe_text(self.body, "note.body")
        return self


class LessonNoteUpdateRequest(BaseModel):
    """Request payload to update a personal note's title and/or body."""

    title: str | None = Field(default=None, max_length=200)
    body: str | None = Field(default=None, max_length=20000)
    topic_id: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def validate_safety(self) -> "LessonNoteUpdateRequest":
        if self.title is not None:
            assert_safe_text(self.title, "note.title")
        if self.body is not None:
            assert_safe_text(self.body, "note.body")
        return self


class LessonNoteRecord(BaseModel):
    """Persisted personal note linked to a specific lesson and document."""

    id: str
    document_id: str
    lesson_id: str
    lesson_source: LessonSourceType = "lesson_plan"
    lesson_title: str
    document_title: str
    topic_id: str | None = None
    title: str
    body: str
    created_at: str
    updated_at: str


class RecordLessonHistoryRequest(BaseModel):
    """Request payload when a learner opens or resumes a lesson."""

    lesson_id: str = Field(min_length=1, max_length=120)
    document_id: str | None = Field(default=None, max_length=120)
    topic_id: str | None = Field(default=None, max_length=120)
    topic_title: str = Field(default="", max_length=240)
    sub_tab: str = Field(default="whiteboard", max_length=40)

    @model_validator(mode="after")
    def validate_safety(self) -> "RecordLessonHistoryRequest":
        assert_safe_text(self.topic_title, "history.topic_title")
        assert_safe_text(self.sub_tab, "history.sub_tab")
        return self


class LessonHistoryRecord(BaseModel):
    """Deduplicated lesson view/resume history record."""

    id: str
    document_id: str
    lesson_id: str
    lesson_source: LessonSourceType = "lesson_plan"
    curriculum_id: str | None = None
    lesson_title: str
    document_title: str
    subject: str = ""
    topic_id: str | None = None
    topic_title: str = ""
    sub_tab: str = "whiteboard"
    open_count: int = 1
    first_accessed_at: str
    last_accessed_at: str
