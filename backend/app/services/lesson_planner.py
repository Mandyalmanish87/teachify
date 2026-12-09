"""Staged AI Lesson Planner with SQLite checkpoint recovery and strict citation auditing."""

import asyncio
from datetime import datetime, timezone
import hashlib
import json
import sqlite3
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field, ValidationError

from app.core.exceptions import (
    AIInvalidResponseError,
    AppError,
    DocumentNotFoundError,
    LessonNotFoundError,
)
from app.db.document_repository import DocumentRepository
from app.db.lesson_repository import LessonJobRecord, LessonRepository
from app.models.document import DocumentDetail
from app.models.lesson import (
    Example,
    Equation,
    GenerationMetadata,
    KeyConcept,
    LearningObjective,
    LessonGenerateRequest,
    LessonGenerationStatus,
    LessonPlan,
    LessonPreferences,
    LessonSummary,
    LessonTopic,
    QuizQuestion,
    SourceReference,
    TeachingStrategy,
    VisualSuggestion,
    assert_safe_strings,
    assert_safe_text,
    validate_lesson_source_references,
    validate_topic_source_references,
)
from app.providers.base import AIProvider
from app.services.document_context import DocumentContextBuilder


class _DraftSourceRef(BaseModel):
    page_number: int = Field(ge=1)
    section_id: str | None = None
    quote_snippet: str = Field(default="", max_length=240)


class _DraftTopicOutline(BaseModel):
    order_index: int = Field(ge=0)
    title: str = Field(min_length=1)
    focus_summary: str = Field(min_length=1)
    target_pages: list[int] = Field(min_length=1)
    target_section_ids: list[str] = Field(default_factory=list)
    prerequisites: list[str] = Field(default_factory=list)
    estimated_minutes: int = Field(default=15, ge=1, le=240)


class _DraftLessonOutline(BaseModel):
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
    topic_outlines: list[_DraftTopicOutline] = Field(min_length=1, max_length=6)
    source_refs: list[_DraftSourceRef] = Field(min_length=1)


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


class _DraftSingleTopic(BaseModel):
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


_OUTLINE_SYSTEM_PROMPT = """You are an expert AI curriculum architect for AI Learning Studio.
Analyze the uploaded educational PDF and design a logical, prerequisite-ordered teaching outline (Stage 1 of 2).

Strict rules:
1. Adapt to the actual document type (textbook, research paper, programming guide, presentation slides, manual, or lecture notes).
2. Create 1 to 6 well-scoped topics matched to the material breadth (1-3 topics for a single section, 4-6 for a multi-chapter document).
3. Order `topic_outlines` logically from prerequisites to advanced concepts.
4. For every `target_pages` and `source_refs` entry:
   - Cite ONLY `page_number` values listed in `AVAILABLE_SOURCE_PAGES_FOR_CITATION`.
   - Only include `section_id`s from `DETECTED_DOCUMENT_SECTIONS` whose `pages=start-end` range includes that page.
   - Never invent pages or fabricate content.
5. Return plain text only—never return raw HTML, `<script>`, or executable code markup.
"""

_TOPIC_SYSTEM_PROMPT = """You are an expert AI teacher for AI Learning Studio.
Expand ONE topic from the approved lesson outline using ONLY the provided page-scoped source content (Stage 2 of 2).

Strict rules:
1. Ground every concept, definition, equation, example, and checkpoint in the provided `TOPIC_SOURCE_PAGE_CONTENT`.
2. Preserve pedagogical clarity: include measurable learning objectives, step-by-step worked examples, important equations in LaTeX, visual explanation ideas, and conceptual quiz checkpoints.
3. Clearly separate source-grounded facts from supplementary AI teaching guidance:
   - Put document-backed definitions in `source_definition` and added intuition in `teacher_explanation` / `supplementary_guidance`.
   - Set `is_supplementary_ai_example=true` whenever an example extends beyond verbatim examples in the PDF.
4. For every `source_refs` entry:
   - Use ONLY `page_number` values listed in `AVAILABLE_SOURCE_PAGES_FOR_CITATION`.
   - Only set `section_id` to an exact `section_id` from `RELEVANT_DOCUMENT_SECTIONS` whose `pages=start-end` covers that `page_number` (or set null).
   - Never invent page numbers.
5. Return plain text/LaTeX math strings only—never return raw HTML or `<script>` tags.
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


def _validate_outline_grounding(outline: _DraftLessonOutline, document: DocumentDetail) -> None:
    """Validate Stage 1 outline pages, section IDs, and safety before advancing to Stage 2."""
    assert_safe_text(outline.subject, "outline.subject")
    assert_safe_text(outline.overview, "outline.overview")
    assert_safe_text(outline.teaching_sequence_rationale, "outline.teaching_sequence_rationale")

    valid_pages = {page.page_number for page in document.pages if page.char_count > 0}
    sections_by_id = {sec.id: sec for sec in document.sections}

    for idx, ref in enumerate(outline.source_refs):
        if ref.page_number < 1 or ref.page_number > document.page_count or ref.page_number not in valid_pages:
            raise AIInvalidResponseError(
                f"Outline citation source_refs[{idx}] references non-existent page {ref.page_number}."
            )
        if ref.section_id is not None:
            sec = sections_by_id.get(ref.section_id)
            if sec is None:
                raise AIInvalidResponseError(
                    f"Outline citation source_refs[{idx}] references unknown section_id '{ref.section_id}'."
                )
            if not (sec.page_start <= ref.page_number <= sec.page_end):
                raise AIInvalidResponseError(
                    f"Outline citation source_refs[{idx}] pairs page {ref.page_number} with section "
                    f"'{sec.title}' (pages {sec.page_start}-{sec.page_end})."
                )

    for t_idx, topic_outline in enumerate(outline.topic_outlines):
        assert_safe_text(topic_outline.title, f"topic_outline[{t_idx}].title")
        assert_safe_text(topic_outline.focus_summary, f"topic_outline[{t_idx}].focus_summary")
        assert_safe_strings(topic_outline.prerequisites, f"topic_outline[{t_idx}].prerequisites")
        for p in topic_outline.target_pages:
            if p < 1 or p > document.page_count or p not in valid_pages:
                raise AIInvalidResponseError(
                    f"Topic outline[{t_idx}] '{topic_outline.title}' references non-existent page {p}."
                )
        for sec_id in topic_outline.target_section_ids:
            if sec_id not in sections_by_id:
                raise AIInvalidResponseError(
                    f"Topic outline[{t_idx}] '{topic_outline.title}' references unknown section_id '{sec_id}'."
                )


class LessonPlannerService:
    """Orchestrates staged lesson planning, SQLite partial checkpointing, and citation verification."""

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
        """Run staged lesson generation with idempotency and partial checkpoint recovery."""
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

            # Validate document & build initial bounded context before modifying job rows.
            doc_context = self.context_builder.build_context(
                document_id=request.document_id,
                selected_section_id=request.selected_section_id,
                query_text=" ".join(part for part in query_parts if part),
            )

            existing_job: LessonJobRecord | None = None
            if not request.force_regenerate:
                candidate = self.lesson_repository.get_job_by_signature(
                    document_id=request.document_id,
                    request_signature=signature,
                )
                if candidate and candidate.status == "partial_failed" and candidate.outline_json:
                    existing_job = candidate

            resumed = existing_job is not None
            if existing_job is not None:
                job = existing_job
                outline = _DraftLessonOutline.model_validate_json(job.outline_json or "{}")
                completed_topics = list(job.completed_topics)
                pages_used = job.pages_used or doc_context.page_numbers
                context_strategy = job.context_strategy or doc_context.strategy
                context_truncated = job.context_truncated
                total_input_tokens = job.total_input_tokens
                total_output_tokens = job.total_output_tokens
                total_latency_ms = job.total_latency_ms
                fallback_used = job.fallback_used
                last_model = job.active_model or self.ai_provider.model_name
                self.lesson_repository.update_job_stage(
                    job_id=job.id,
                    status="running",
                    stage="generating_topics",
                    message=(
                        f"Resuming saved progress ({len(completed_topics)} of "
                        f"{len(outline.topic_outlines)} topics ready)…"
                    ),
                    active_model=last_model,
                    resumed_from_partial=True,
                )
            else:
                job = self.lesson_repository.create_or_reset_job(
                    job_id=str(uuid4()),
                    document_id=request.document_id,
                    request_signature=signature,
                    selected_section_id=request.selected_section_id,
                    stage="generating_outline",
                    message="Stage 1 of 2: Analyzing PDF structure and building pedagogical outline…",
                )
                outline = None
                completed_topics = []
                pages_used = doc_context.page_numbers
                context_strategy = doc_context.strategy
                context_truncated = doc_context.truncated
                total_input_tokens = 0
                total_output_tokens = 0
                total_latency_ms = 0
                fallback_used = False
                last_model = self.ai_provider.model_name

            lesson_id = str(uuid4())

            try:
                # Stage 1: Generate and validate lightweight pedagogical outline
                if outline is None:
                    outline_prompt = self._build_outline_prompt(context=doc_context, prefs=prefs)
                    outline_result = await self.ai_provider.generate_structured(
                        system_prompt=_OUTLINE_SYSTEM_PROMPT,
                        user_prompt=outline_prompt,
                        response_model=_DraftLessonOutline,
                        max_output_tokens=6144,
                    )
                    outline = outline_result.parsed
                    try:
                        _DraftLessonOutline.model_validate(outline.model_dump())
                        _validate_outline_grounding(outline, doc_context.document)
                        for ref in _to_source_refs(doc_context.document.document_id, outline.source_refs):
                            _ = ref
                    except (ValidationError, ValueError) as exc:
                        raise AIInvalidResponseError(
                            f"Lesson outline failed validation: {exc}"
                        ) from exc

                    ordered_outlines = sorted(outline.topic_outlines, key=lambda item: item.order_index)
                    outline = outline.model_copy(update={"topic_outlines": ordered_outlines})

                    total_input_tokens += outline_result.usage.input_tokens or 0
                    total_output_tokens += outline_result.usage.output_tokens or 0
                    total_latency_ms += outline_result.usage.latency_ms
                    fallback_used = fallback_used or outline_result.usage.fallback_used
                    last_model = outline_result.usage.model

                    self.lesson_repository.checkpoint_outline(
                        job_id=job.id,
                        context_strategy=context_strategy,
                        pages_used=pages_used,
                        context_truncated=context_truncated,
                        outline_json=outline.model_dump_json(),
                        total_topics=len(outline.topic_outlines),
                        active_model=last_model,
                        input_tokens=total_input_tokens,
                        output_tokens=total_output_tokens,
                        latency_ms=total_latency_ms,
                        fallback_used=fallback_used,
                    )

                # Stage 2 & 3: Expand each remaining topic with page-scoped context + immediate validation
                total_topics = len(outline.topic_outlines)
                for t_idx in range(len(completed_topics), total_topics):
                    topic_outline = outline.topic_outlines[t_idx]
                    self.lesson_repository.update_job_stage(
                        job_id=job.id,
                        status="running",
                        stage="generating_topics",
                        message=f"Stage 2 of 2: Generating topic {t_idx + 1} of {total_topics} — {topic_outline.title}",
                        current_topic_title=topic_outline.title,
                        active_model=last_model,
                    )

                    topic_ctx = self.context_builder.build_topic_context(
                        document=doc_context.document,
                        target_pages=topic_outline.target_pages,
                        target_section_ids=topic_outline.target_section_ids,
                        fallback_pages=pages_used,
                    )
                    topic_prompt = self._build_topic_prompt(
                        outline=outline,
                        topic_outline=topic_outline,
                        topic_index=t_idx,
                        total_topics=total_topics,
                        topic_context_text=topic_ctx.rendered_context,
                        prefs=prefs,
                    )

                    topic_result = await self.ai_provider.generate_structured(
                        system_prompt=_TOPIC_SYSTEM_PROMPT,
                        user_prompt=topic_prompt,
                        response_model=_DraftSingleTopic,
                        max_output_tokens=8192,
                    )

                    try:
                        topic_obj = self._assemble_single_topic(
                            lesson_id=lesson_id,
                            document_id=doc_context.document.document_id,
                            topic_index=t_idx,
                            draft=topic_result.parsed,
                        )
                    except ValidationError as exc:
                        raise AIInvalidResponseError(
                            f"Topic '{topic_outline.title}' failed schema validation: {exc.error_count()} error(s)."
                        ) from exc

                    validate_topic_source_references(
                        topic_obj,
                        doc_context.document,
                        topic_index=t_idx,
                    )

                    completed_topics.append(topic_obj)
                    add_in = topic_result.usage.input_tokens or 0
                    add_out = topic_result.usage.output_tokens or 0
                    total_input_tokens += add_in
                    total_output_tokens += add_out
                    total_latency_ms += topic_result.usage.latency_ms
                    fallback_used = fallback_used or topic_result.usage.fallback_used
                    last_model = topic_result.usage.model

                    self.lesson_repository.checkpoint_topic(
                        job_id=job.id,
                        completed_topics=completed_topics,
                        total_topics=total_topics,
                        active_model=last_model,
                        add_input_tokens=add_in,
                        add_output_tokens=add_out,
                        add_latency_ms=topic_result.usage.latency_ms,
                        fallback_used=topic_result.usage.fallback_used,
                    )

                # Stage 4 & 5: Assemble final LessonPlan, audit all references, and persist atomically
                self.lesson_repository.update_job_stage(
                    job_id=job.id,
                    status="running",
                    stage="validating_citations",
                    message="Verifying all lesson citations and saving to SQLite…",
                    active_model=last_model,
                )

                # Normalize IDs consistently across resumed topics
                normalized_topics = [
                    self._rekey_topic_ids(lesson_id=lesson_id, topic=topic, topic_index=idx)
                    for idx, topic in enumerate(completed_topics)
                ]
                all_cited_pages = sorted(
                    set(pages_used)
                    | {
                        ref.page_number
                        for topic in normalized_topics
                        for ref in topic.source_refs
                    }
                )

                try:
                    plan = LessonPlan(
                        lesson_id=lesson_id,
                        document_id=doc_context.document.document_id,
                        document_title=doc_context.document.metadata.title or doc_context.document.filename,
                        document_type=outline.document_type,
                        subject=outline.subject,
                        overview=outline.overview,
                        teaching_sequence_rationale=outline.teaching_sequence_rationale,
                        topics=normalized_topics,
                        source_refs=_to_source_refs(doc_context.document.document_id, outline.source_refs),
                        generation_metadata=GenerationMetadata(
                            provider=self.ai_provider.provider_name,
                            model=last_model,
                            latency_ms=total_latency_ms,
                            context_strategy=context_strategy,  # type: ignore[arg-type]
                            pages_used=all_cited_pages,
                            context_truncated=context_truncated,
                            selected_section_id=request.selected_section_id,
                            input_tokens=total_input_tokens or None,
                            output_tokens=total_output_tokens or None,
                            reused_cached=False,
                            fallback_used=fallback_used,
                            staged_generation=True,
                        ),
                        created_at=datetime.now(timezone.utc).isoformat(),
                    )
                except ValidationError as exc:
                    raise AIInvalidResponseError(
                        f"Final lesson plan failed schema validation: {exc.error_count()} error(s)."
                    ) from exc

                validate_lesson_source_references(plan, doc_context.document)

                try:
                    saved = self.lesson_repository.save_lesson_plan(
                        plan=plan,
                        request_signature=signature,
                        replace_existing=request.force_regenerate,
                    )
                except sqlite3.IntegrityError:
                    existing = self.lesson_repository.get_by_request_signature(
                        document_id=request.document_id,
                        request_signature=signature,
                    )
                    if existing is not None:
                        self.lesson_repository.mark_job_completed(
                            job_id=job.id,
                            lesson_id=existing.lesson_id,
                            active_model=last_model,
                        )
                        cached_meta = existing.generation_metadata.model_copy(
                            update={"reused_cached": True}
                        )
                        return existing.model_copy(update={"generation_metadata": cached_meta})
                    raise

                self.lesson_repository.mark_job_completed(
                    job_id=job.id,
                    lesson_id=saved.lesson_id,
                    active_model=last_model,
                )
                return saved

            except AppError as exc:
                self.lesson_repository.mark_job_failed(
                    job_id=job.id,
                    has_partial_progress=bool(outline is not None and completed_topics),
                    error_code=exc.code,
                    error_detail=exc.detail,
                )
                raise
            except Exception as exc:
                self.lesson_repository.mark_job_failed(
                    job_id=job.id,
                    has_partial_progress=bool(outline is not None and completed_topics),
                    error_code="lesson_generation_error",
                    error_detail=str(exc) or "Unexpected lesson generation error.",
                )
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
            raise DocumentNotFoundError(document_id)
        return self.lesson_repository.list_lessons_for_document(document_id)

    def get_generation_status(self, document_id: str) -> LessonGenerationStatus:
        """Return latest SQLite-persisted stage/partial progress status for a document."""
        if self.document_repository.get_document(document_id) is None:
            raise DocumentNotFoundError(document_id)
        return self.lesson_repository.get_latest_job_status(document_id)

    @staticmethod
    def _build_outline_prompt(*, context, prefs: LessonPreferences) -> str:
        focus_section = (
            f"{context.selected_section.title} (pages {context.selected_section.page_start}-"
            f"{context.selected_section.page_end})"
            if context.selected_section
            else "Entire document"
        )
        return (
            "Create a pedagogical lesson outline (Stage 1) for the following PDF.\n\n"
            "LEARNER PREFERENCES:\n"
            f"- Scope focus: {focus_section}\n"
            f"- Target level: {prefs.target_level}\n"
            f"- Pacing: {prefs.pacing}\n"
            f"- Learning goal: {prefs.learning_goal.strip() or 'Build solid conceptual mastery'}\n"
            f"- Extra notes: {prefs.focus_notes.strip() or 'None'}\n\n"
            f"{context.rendered_context}"
        )

    @staticmethod
    def _build_topic_prompt(
        *,
        outline: _DraftLessonOutline,
        topic_outline: _DraftTopicOutline,
        topic_index: int,
        total_topics: int,
        topic_context_text: str,
        prefs: LessonPreferences,
    ) -> str:
        return (
            f"Expand Topic {topic_index + 1} of {total_topics} from the lesson plan below.\n\n"
            f"COURSE SUBJECT: {outline.subject} ({outline.document_type})\n"
            f"TOPIC TITLE: {topic_outline.title}\n"
            f"FOCUS SUMMARY: {topic_outline.focus_summary}\n"
            f"PREREQUISITES: {', '.join(topic_outline.prerequisites) or 'None'}\n"
            f"ESTIMATED MINUTES: {topic_outline.estimated_minutes}\n"
            f"LEARNER LEVEL / PACING: {prefs.target_level} / {prefs.pacing}\n"
            f"LEARNING GOAL: {prefs.learning_goal.strip() or 'Build solid conceptual mastery'}\n\n"
            f"{topic_context_text}"
        )

    @staticmethod
    def _assemble_single_topic(
        *,
        lesson_id: str,
        document_id: str,
        topic_index: int,
        draft: _DraftSingleTopic,
    ) -> LessonTopic:
        return LessonTopic(
            id=f"{lesson_id}:topic:{topic_index}",
            order_index=topic_index,
            title=draft.title,
            summary=draft.summary,
            supplementary_guidance=draft.supplementary_guidance,
            subtopics=draft.subtopics,
            prerequisites=draft.prerequisites,
            estimated_minutes=draft.estimated_minutes,
            teaching_strategy=draft.teaching_strategy,
            learning_objectives=[
                LearningObjective(
                    id=f"{lesson_id}:topic:{topic_index}:obj:{o_idx}",
                    description=obj.description,
                    bloom_level=obj.bloom_level,
                    source_refs=_to_source_refs(document_id, obj.source_refs),
                )
                for o_idx, obj in enumerate(draft.learning_objectives)
            ],
            key_concepts=[
                KeyConcept(
                    term=kc.term,
                    source_definition=kc.source_definition,
                    teacher_explanation=kc.teacher_explanation,
                    source_refs=_to_source_refs(document_id, kc.source_refs),
                )
                for kc in draft.key_concepts
            ],
            equations=[
                Equation(
                    label=eq.label,
                    latex=eq.latex,
                    meaning=eq.meaning,
                    source_refs=_to_source_refs(document_id, eq.source_refs),
                )
                for eq in draft.equations
            ],
            visual_suggestions=[
                VisualSuggestion(
                    visual_type=vis.visual_type,
                    title=vis.title,
                    description=vis.description,
                    key_elements=vis.key_elements,
                    source_refs=_to_source_refs(document_id, vis.source_refs),
                )
                for vis in draft.visual_suggestions
            ],
            examples=[
                Example(
                    title=ex.title,
                    walkthrough=ex.walkthrough,
                    is_supplementary_ai_example=ex.is_supplementary_ai_example,
                    source_refs=_to_source_refs(document_id, ex.source_refs),
                )
                for ex in draft.examples
            ],
            quiz_questions=[
                QuizQuestion(
                    id=f"{lesson_id}:topic:{topic_index}:q:{q_idx}",
                    question_type=q.question_type,
                    prompt=q.prompt,
                    options=q.options,
                    expected_answer=q.expected_answer,
                    hint=q.hint,
                    explanation=q.explanation,
                    source_refs=_to_source_refs(document_id, q.source_refs),
                )
                for q_idx, q in enumerate(draft.quiz_questions)
            ],
            source_refs=_to_source_refs(document_id, draft.source_refs),
        )

    @staticmethod
    def _rekey_topic_ids(*, lesson_id: str, topic: LessonTopic, topic_index: int) -> LessonTopic:
        return topic.model_copy(
            update={
                "id": f"{lesson_id}:topic:{topic_index}",
                "order_index": topic_index,
                "learning_objectives": [
                    obj.model_copy(update={"id": f"{lesson_id}:topic:{topic_index}:obj:{o_idx}"})
                    for o_idx, obj in enumerate(topic.learning_objectives)
                ],
                "quiz_questions": [
                    q.model_copy(update={"id": f"{lesson_id}:topic:{topic_index}:q:{q_idx}"})
                    for q_idx, q in enumerate(topic.quiz_questions)
                ],
            }
        )
