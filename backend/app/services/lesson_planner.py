"""AI Lesson Planner orchestrating context retrieval, generation, citation auditing, and SQLite caching."""

import asyncio
from datetime import datetime, timezone
import hashlib
import json
import sqlite3
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field, ValidationError

from app.core.exceptions import AIInvalidResponseError, LessonNotFoundError
from app.db.document_repository import DocumentRepository
from app.db.lesson_repository import LessonRepository
from app.models.lesson import (
    Example,
    Equation,
    GenerationMetadata,
    KeyConcept,
    LearningObjective,
    LessonGenerateRequest,
    LessonPlan,
    LessonPreferences,
    LessonSummary,
    LessonTopic,
    QuizQuestion,
    SourceReference,
    TeachingStrategy,
    VisualSuggestion,
    validate_lesson_source_references,
)
from app.providers.base import AIProvider
from app.services.document_context import DocumentContext, DocumentContextBuilder


class _DraftSourceRef(BaseModel):
    page_number: int = Field(ge=1)
    section_id: str | None = None
    quote_snippet: str = Field(default="", max_length=240)


class _DraftObjective(BaseModel):
    description: str = Field(min_length=1)
    bloom_level: Literal["remember", "understand", "apply", "analyze", "evaluate", "create"] = (
        "understand"
    )
    source_refs: list[_DraftSourceRef] = Field(min_length=1)


class _DraftKeyConcept(BaseModel):
    term: str = Field(min_length=1)
    source_definition: str = Field(min_length=1)
    teacher_explanation: str = ""
    source_refs: list[_DraftSourceRef] = Field(min_length=1)


class _DraftEquation(BaseModel):
    label: str = Field(min_length=1)
    latex: str = Field(min_length=1)
    meaning: str = Field(min_length=1)
    source_refs: list[_DraftSourceRef] = Field(min_length=1)


class _DraftVisualSuggestion(BaseModel):
    visual_type: Literal[
        "diagram",
        "graph",
        "equation_derivation",
        "timeline",
        "comparison_table",
        "code_trace",
    ]
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    key_elements: list[str] = Field(default_factory=list)
    source_refs: list[_DraftSourceRef] = Field(min_length=1)


class _DraftExample(BaseModel):
    title: str = Field(min_length=1)
    walkthrough: str = Field(min_length=1)
    is_supplementary_ai_example: bool = False
    source_refs: list[_DraftSourceRef] = Field(min_length=1)


class _DraftQuizQuestion(BaseModel):
    question_type: Literal["conceptual", "multiple_choice", "short_answer"] = "conceptual"
    prompt: str = Field(min_length=1)
    options: list[str] = Field(default_factory=list)
    expected_answer: str = Field(min_length=1)
    hint: str = ""
    explanation: str = Field(min_length=1)
    source_refs: list[_DraftSourceRef] = Field(min_length=1)


class _DraftLessonTopic(BaseModel):
    order_index: int = Field(ge=0)
    title: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    supplementary_guidance: str = ""
    subtopics: list[str] = Field(default_factory=list)
    prerequisites: list[str] = Field(default_factory=list)
    estimated_minutes: int = Field(default=15, ge=1, le=240)
    teaching_strategy: TeachingStrategy
    learning_objectives: list[_DraftObjective] = Field(min_length=1)
    key_concepts: list[_DraftKeyConcept] = Field(default_factory=list)
    equations: list[_DraftEquation] = Field(default_factory=list)
    visual_suggestions: list[_DraftVisualSuggestion] = Field(default_factory=list)
    examples: list[_DraftExample] = Field(default_factory=list)
    quiz_questions: list[_DraftQuizQuestion] = Field(min_length=1)
    source_refs: list[_DraftSourceRef] = Field(min_length=1)


class _DraftLessonPlan(BaseModel):
    document_type: Literal[
        "textbook",
        "research_paper",
        "programming_guide",
        "presentation",
        "manual",
        "lecture_notes",
        "other",
    ]
    subject: str = Field(min_length=1)
    overview: str = Field(min_length=1)
    teaching_sequence_rationale: str = Field(min_length=1)
    topics: list[_DraftLessonTopic] = Field(min_length=1)
    source_refs: list[_DraftSourceRef] = Field(min_length=1)


_SYSTEM_PROMPT = """You are an expert AI curriculum architect and teacher for AI Learning Studio.
Your job is to transform extracted source document pages and section outlines into a structured, pedagogically ordered learning path.

Strict rules:
1. Ground every claim, definition, equation, example, and question in the provided PDF source text.
2. Adapt to the actual document type (textbook, research paper, programming guide, presentation slides, technical manual, or lecture notes).
3. Organize topics in logical teaching order from foundational prerequisites to advanced concepts.
4. Separate source-grounded content from supplementary AI teacher guidance:
   - Put document-backed definitions in `source_definition` and your added intuition in `teacher_explanation` / `supplementary_guidance`.
   - Set `is_supplementary_ai_example=true` whenever an example goes beyond examples stated verbatim in the PDF.
5. For every `source_refs` entry:
   - Use ONLY `page_number` values listed in `AVAILABLE_SOURCE_PAGES_FOR_CITATION`.
   - Only set `section_id` to an exact `section_id` from `DETECTED_DOCUMENT_SECTIONS` whose `pages=start-end` range includes that `page_number` (or set `section_id` to null).
   - Never invent page numbers or fabricate unavailable content.
6. Return plain text/LaTeX math strings only—never return raw HTML, `<script>`, or executable code markup.
"""


def compute_request_signature(request: LessonGenerateRequest) -> str:
    """Create a canonical hash for deduplicating retried lesson generation requests."""
    prefs = request.learning_preferences or LessonPreferences()
    canonical = {
        "document_id": request.document_id,
        "selected_section_id": request.selected_section_id or "",
        "learning_goal": prefs.learning_goal.strip(),
        "target_level": prefs.target_level,
        "pacing": prefs.pacing,
        "focus_notes": prefs.focus_notes.strip(),
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _to_source_refs(document_id: str, drafts: list[_DraftSourceRef]) -> list[SourceReference]:
    return [
        SourceReference(
            document_id=document_id,
            page_number=item.page_number,
            section_id=item.section_id,
            quote_snippet=item.quote_snippet,
        )
        for item in drafts
    ]


class LessonPlannerService:
    """Orchestrates document context retrieval, AI generation, citation validation, and SQLite storage."""

    def __init__(
        self,
        *,
        ai_provider: AIProvider,
        context_builder: DocumentContextBuilder,
        document_repository: DocumentRepository,
        lesson_repository: LessonRepository,
    ) -> None:
        self.ai_provider = ai_provider
        self.context_builder = context_builder
        self.document_repository = document_repository
        self.lesson_repository = lesson_repository
        self._inflight_locks: dict[tuple[str, str], asyncio.Lock] = {}

    def _get_lock(self, key: tuple[str, str]) -> asyncio.Lock:
        lock = self._inflight_locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            self._inflight_locks[key] = lock
        return lock

    async def generate_lesson(self, request: LessonGenerateRequest) -> LessonPlan:
        """Generate (or reuse on retry) a validated, source-grounded lesson plan."""
        signature = compute_request_signature(request)
        lock = self._get_lock((request.document_id, signature))

        async with lock:
            if not request.force_regenerate:
                existing = self.lesson_repository.get_by_request_signature(
                    document_id=request.document_id,
                    request_signature=signature,
                )
                if existing is not None:
                    cached_meta = existing.generation_metadata.model_copy(
                        update={"reused_cached": True}
                    )
                    return existing.model_copy(update={"generation_metadata": cached_meta})

            prefs = request.learning_preferences or LessonPreferences()
            query_parts = [prefs.learning_goal.strip(), prefs.focus_notes.strip()]
            context = self.context_builder.build_context(
                document_id=request.document_id,
                selected_section_id=request.selected_section_id,
                query_text=" ".join(part for part in query_parts if part),
            )

            user_prompt = self._build_user_prompt(context=context, prefs=prefs)
            ai_result = await self.ai_provider.generate_structured(
                system_prompt=_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                response_model=_DraftLessonPlan,
            )

            lesson_id = str(uuid4())
            try:
                plan = self._assemble_lesson_plan(
                    lesson_id=lesson_id,
                    draft=ai_result.parsed,
                    context=context,
                    generation_metadata=GenerationMetadata(
                        provider=ai_result.usage.provider,
                        model=ai_result.usage.model,
                        latency_ms=ai_result.usage.latency_ms,
                        context_strategy=context.strategy,
                        pages_used=context.page_numbers,
                        context_truncated=context.truncated,
                        selected_section_id=request.selected_section_id,
                        input_tokens=ai_result.usage.input_tokens,
                        output_tokens=ai_result.usage.output_tokens,
                        reused_cached=False,
                    ),
                )
            except ValidationError as exc:
                raise AIInvalidResponseError(
                    f"AI response failed structured lesson validation: {exc.error_count()} error(s)."
                ) from exc
            validate_lesson_source_references(plan, context.document)

            try:
                return self.lesson_repository.save_lesson_plan(
                    plan=plan,
                    request_signature=signature,
                    replace_existing=request.force_regenerate,
                )
            except sqlite3.IntegrityError:
                # Defensive fallback if another process inserted the same signature concurrently.
                existing = self.lesson_repository.get_by_request_signature(
                    document_id=request.document_id,
                    request_signature=signature,
                )
                if existing is not None:
                    cached_meta = existing.generation_metadata.model_copy(
                        update={"reused_cached": True}
                    )
                    return existing.model_copy(update={"generation_metadata": cached_meta})
                raise

    def get_lesson(self, lesson_id: str) -> LessonPlan:
        """Fetch a persisted lesson plan by ID."""
        plan = self.lesson_repository.get_lesson(lesson_id)
        if plan is None:
            raise LessonNotFoundError(lesson_id)
        return plan

    def list_lessons_for_document(self, document_id: str) -> list[LessonSummary]:
        """List all persisted lessons for an uploaded document."""
        if self.document_repository.get_document(document_id) is None:
            from app.core.exceptions import DocumentNotFoundError

            raise DocumentNotFoundError(document_id)
        return self.lesson_repository.list_lessons_for_document(document_id)

    @staticmethod
    def _build_user_prompt(*, context: DocumentContext, prefs: LessonPreferences) -> str:
        focus_section = (
            f"{context.selected_section.title} (pages {context.selected_section.page_start}-"
            f"{context.selected_section.page_end})"
            if context.selected_section
            else "Entire document"
        )
        return (
            "Generate a structured educational learning path for the following uploaded PDF.\n\n"
            "LEARNER PREFERENCES:\n"
            f"- Scope focus: {focus_section}\n"
            f"- Target level: {prefs.target_level}\n"
            f"- Pacing: {prefs.pacing}\n"
            f"- Learning goal: {prefs.learning_goal.strip() or 'Build solid conceptual mastery'}\n"
            f"- Extra notes: {prefs.focus_notes.strip() or 'None'}\n\n"
            f"{context.rendered_context}"
        )

    @staticmethod
    def _assemble_lesson_plan(
        *,
        lesson_id: str,
        draft: _DraftLessonPlan,
        context: DocumentContext,
        generation_metadata: GenerationMetadata,
    ) -> LessonPlan:
        doc_id = context.document.document_id
        doc_title = context.document.metadata.title or context.document.filename
        sorted_topics = sorted(draft.topics, key=lambda item: item.order_index)

        topics: list[LessonTopic] = []
        for t_idx, topic_draft in enumerate(sorted_topics):
            topics.append(
                LessonTopic(
                    id=f"{lesson_id}:topic:{t_idx}",
                    order_index=t_idx,
                    title=topic_draft.title,
                    summary=topic_draft.summary,
                    supplementary_guidance=topic_draft.supplementary_guidance,
                    subtopics=topic_draft.subtopics,
                    prerequisites=topic_draft.prerequisites,
                    estimated_minutes=topic_draft.estimated_minutes,
                    teaching_strategy=topic_draft.teaching_strategy,
                    learning_objectives=[
                        LearningObjective(
                            id=f"{lesson_id}:topic:{t_idx}:obj:{o_idx}",
                            description=obj.description,
                            bloom_level=obj.bloom_level,
                            source_refs=_to_source_refs(doc_id, obj.source_refs),
                        )
                        for o_idx, obj in enumerate(topic_draft.learning_objectives)
                    ],
                    key_concepts=[
                        KeyConcept(
                            term=kc.term,
                            source_definition=kc.source_definition,
                            teacher_explanation=kc.teacher_explanation,
                            source_refs=_to_source_refs(doc_id, kc.source_refs),
                        )
                        for kc in topic_draft.key_concepts
                    ],
                    equations=[
                        Equation(
                            label=eq.label,
                            latex=eq.latex,
                            meaning=eq.meaning,
                            source_refs=_to_source_refs(doc_id, eq.source_refs),
                        )
                        for eq in topic_draft.equations
                    ],
                    visual_suggestions=[
                        VisualSuggestion(
                            visual_type=vis.visual_type,
                            title=vis.title,
                            description=vis.description,
                            key_elements=vis.key_elements,
                            source_refs=_to_source_refs(doc_id, vis.source_refs),
                        )
                        for vis in topic_draft.visual_suggestions
                    ],
                    examples=[
                        Example(
                            title=ex.title,
                            walkthrough=ex.walkthrough,
                            is_supplementary_ai_example=ex.is_supplementary_ai_example,
                            source_refs=_to_source_refs(doc_id, ex.source_refs),
                        )
                        for ex in topic_draft.examples
                    ],
                    quiz_questions=[
                        QuizQuestion(
                            id=f"{lesson_id}:topic:{t_idx}:q:{q_idx}",
                            question_type=q.question_type,
                            prompt=q.prompt,
                            options=q.options,
                            expected_answer=q.expected_answer,
                            hint=q.hint,
                            explanation=q.explanation,
                            source_refs=_to_source_refs(doc_id, q.source_refs),
                        )
                        for q_idx, q in enumerate(topic_draft.quiz_questions)
                    ],
                    source_refs=_to_source_refs(doc_id, topic_draft.source_refs),
                )
            )

        return LessonPlan(
            lesson_id=lesson_id,
            document_id=doc_id,
            document_title=doc_title,
            document_type=draft.document_type,
            subject=draft.subject,
            overview=draft.overview,
            teaching_sequence_rationale=draft.teaching_sequence_rationale,
            topics=topics,
            source_refs=_to_source_refs(doc_id, draft.source_refs),
            generation_metadata=generation_metadata,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
