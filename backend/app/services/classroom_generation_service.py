"""Checkpointed, bounded-execution AI Classroom Generation Engine (Days 2–3)."""

from __future__ import annotations

import asyncio
import logging
from typing import Any
from uuid import uuid4

from pydantic import ValidationError

from app.core.exceptions import (
    AIInvalidResponseError,
    AppError,
    ClassroomOutlineNotReadyError,
    DocumentNotFoundError,
    DocumentUnprocessableForLessonError,
)
from app.db.classroom_run_repository import ClassroomRunRepository
from app.db.curriculum_repository import CurriculumRepository
from app.db.document_repository import DocumentRepository
from app.db.knowledge_repository import KnowledgeRepository
from app.models.classroom_run import (
    ClassroomDeckDetailResponse,
    ClassroomDeckScenesResponse,
    ClassroomOutlineItem,
    ClassroomRunCreateRequest,
    ClassroomRunEventsResponse,
    ClassroomRunResponse,
    OutlineConfirmRequest,
    RESUMABLE_RUN_STATUSES,
    TERMINAL_RUN_STATUSES,
    TeacherPreparationPlan,
    assert_valid_run_transition,
)
from app.models.classroom_scene import (
    CLASSROOM_SCENE_SCHEMA_VERSION,
    ClassroomParticipant,
    ClassroomScene,
    DerivationSceneContent,
    DerivationStepBlock,
    DiagramSceneContent,
    DiscussionSceneContent,
    DiscussionTurn,
    InteractionControl,
    InteractiveSimulationContent,
    NarrationBeat,
    NarrationScriptSpec,
    ProjectActivitySceneContent,
    ProjectMilestoneItem,
    QuizSceneContent,
    SceneEquationBlock,
    SceneGroundingClaim,
    SimulationCurveSpec,
    SimulationMetricSpec,
    SimulationParameter,
    SimulationPreset,
    SlideCalloutBlock,
    SlideSceneContent,
    SpotlightFocusCue,
    WhiteboardExplanationContent,
    WorkedExampleSceneContent,
    WorkedExampleStep,
)
from app.models.document import DocumentDetail
from app.models.evidence import DocumentEvidenceUnit
from app.models.lesson import SourceReference
from app.models.quiz import QuizOption
from app.models.whiteboard import (
    EquationObject,
    RectObject,
    TextObject,
    WhiteboardEvent,
    WhiteboardFrame,
    WhiteboardSceneSequence,
)
from app.providers.base import AIProvider
from app.services.classroom_pedagogy import (
    OUTLINE_FROM_PLAN_SYSTEM_PROMPT,
    SCENE_TYPE_SYSTEM_INSTRUCTIONS,
    TEACHER_PREP_SYSTEM_PROMPT,
    _DraftClassroomOutline,
    _DraftClassroomScenePayload,
    _DraftDiscussionMessage,
    _DraftOutlineItem,
    _DraftProjectMilestone,
    _DraftQuizOptionItem,
    _DraftQuoteRef,
    _DraftSceneEquation,
    _DraftSceneStep,
    _DraftTeacherPlan,
    build_scene_generation_prompt,
    build_teacher_prep_prompt,
    build_visual_spec_from_draft,
    is_bjt_biasing_context,
)
from app.services.classroom_slim_schemas import (
    build_bjt_operating_point_simulation_compact as build_bjt_operating_point_simulation,
    draft_model_for_scene_type,
)
from app.services.classroom_quality_validator import (
    validate_deck_coherence,
    validate_scene_quality,
)
from app.services.document_context import DocumentContextBuilder

_logger = logging.getLogger("ai_learning_studio.classroom_runs")


class ClassroomGenerationService:
    """Orchestrates teacher preparation, checkpointed scene generation, SSE signaling, and recovery."""

    def __init__(
        self,
        *,
        ai_provider: AIProvider,
        context_builder: DocumentContextBuilder,
        document_repository: DocumentRepository,
        run_repository: ClassroomRunRepository,
        knowledge_repository: KnowledgeRepository | None = None,
        curriculum_repository: CurriculumRepository | None = None,
    ) -> None:
        self.ai_provider = ai_provider
        self.context_builder = context_builder
        self.document_repository = document_repository
        self.repository = run_repository
        self.knowledge_repository = knowledge_repository
        self.curriculum_repository = curriculum_repository

        self._worker_semaphore = asyncio.Semaphore(1)
        self._active_tasks: dict[str, asyncio.Task[None]] = {}
        self._run_signals: dict[str, list[asyncio.Event]] = {}
        self._shutting_down = False

    # ------------------------------------------------------------------
    # Startup Recovery & Clean Shutdown
    # ------------------------------------------------------------------

    def recover_on_startup(self) -> list[ClassroomRunResponse]:
        """Convert any runs left mid-flight from a prior process crash into paused recoverable state."""
        return self.repository.recover_interrupted_runs()

    async def shutdown(self) -> None:
        """Gracefully cancel bounded background worker tasks on FastAPI shutdown."""
        self._shutting_down = True
        tasks = list(self._active_tasks.values())
        for task in tasks:
            if not task.done():
                task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._active_tasks.clear()

    # ------------------------------------------------------------------
    # SSE Notification Bus
    # ------------------------------------------------------------------

    def _notify_run_listeners(self, run_id: str) -> None:
        for ev in self._run_signals.get(run_id, []):
            ev.set()

    def register_listener(self, run_id: str) -> asyncio.Event:
        ev = asyncio.Event()
        self._run_signals.setdefault(run_id, []).append(ev)
        return ev

    def unregister_listener(self, run_id: str, ev: asyncio.Event) -> None:
        listeners = self._run_signals.get(run_id)
        if not listeners:
            return
        try:
            listeners.remove(ev)
        except ValueError:
            pass
        if not listeners:
            self._run_signals.pop(run_id, None)

    # ------------------------------------------------------------------
    # Public Control Operations
    # ------------------------------------------------------------------

    def start_run(
        self,
        *,
        owner_id: str,
        request: ClassroomRunCreateRequest,
        schedule_background: bool = True,
    ) -> ClassroomRunResponse:
        doc = self.document_repository.get_document(request.document_id)
        if doc is None:
            raise DocumentNotFoundError(request.document_id)
        if not doc.has_selectable_text or not any(p.char_count > 0 and p.text.strip() for p in doc.pages):
            raise DocumentUnprocessableForLessonError(
                "This document contains no selectable text. Cannot generate an interactive classroom without extracted text."
            )

        doc_title = doc.metadata.title or doc.filename
        run, created = self.repository.create_or_reuse_run(
            owner_id=owner_id,
            document_id=doc.document_id,
            document_title=doc_title,
            request=request,
        )
        if created and schedule_background:
            self._schedule_worker(run.id)
        self._notify_run_listeners(run.id)
        return run

    def get_run(self, run_id: str) -> ClassroomRunResponse:
        return self.repository.get_run(run_id)

    def list_runs(
        self,
        *,
        owner_id: str,
        document_id: str | None = None,
    ) -> list[ClassroomRunResponse]:
        return self.repository.list_runs(owner_id=owner_id, document_id=document_id)

    def list_events(self, run_id: str, *, after_seq: int = 0) -> ClassroomRunEventsResponse:
        run = self.repository.get_run(run_id)
        events = self.repository.list_events(run_id, after_seq=after_seq)
        last_seq = events[-1].sequence_number if events else after_seq
        return ClassroomRunEventsResponse(
            run_id=run.id,
            status=run.status,
            last_sequence_number=last_seq,
            events=events,
        )

    def confirm_outline(
        self,
        run_id: str,
        *,
        owner_id: str,
        payload: OutlineConfirmRequest,
        schedule_background: bool = True,
    ) -> ClassroomRunResponse:
        run = self.repository.get_run(run_id)
        if run.status not in {"awaiting_outline_confirmation", "paused"}:
            assert_valid_run_transition(run.status, "generating")
        if run.status == "paused" and run.resume_stage != "awaiting_outline_confirmation":
            assert_valid_run_transition(run.status, "generating")

        doc = self.document_repository.get_document(run.document_id)
        if doc is None:
            raise DocumentNotFoundError(run.document_id)

        validated_outline: list[ClassroomOutlineItem] = []
        for idx, item in enumerate(payload.outline):
            bad_pages = [p for p in item.source_pages if p < 1 or p > doc.page_count]
            if bad_pages:
                raise ClassroomOutlineNotReadyError(
                    f"Outline item '{item.title}' references invalid source pages {bad_pages} for a {doc.page_count}-page document."
                )
            validated_outline.append(item.model_copy(update={"position": idx}))

        self.repository.seed_pending_scenes(
            deck_id=run.deck_id,
            owner_id=owner_id,
            outline=validated_outline,
        )
        updated = self.repository.transition_run(
            run_id,
            target_status="generating",
            current_stage="generating",
            resume_stage="generating",
            progress=35,
            total_scenes=len(validated_outline),
            failed_scenes=0,
            outline=validated_outline,
            deck_status="generating",
            deck_title=payload.title,
            deck_description=payload.description,
            error_code="",
            error_message="",
            event_type="outline_confirmed",
            event_message=f"Outline confirmed ({len(validated_outline)} scenes). Generating classroom scenes.",
        )
        self._notify_run_listeners(run_id)
        if schedule_background:
            self._schedule_worker(run_id)
        return updated

    def pause_run(self, run_id: str) -> ClassroomRunResponse:
        run = self.repository.get_run(run_id)
        resume_stage = "analyzing" if run.status == "queued" else run.status
        updated = self.repository.transition_run(
            run_id,
            target_status="paused",
            current_stage="paused",
            resume_stage=resume_stage,
            deck_status="partial" if run.completed_scenes > 0 and resume_stage == "generating" else "paused",
            event_type="run_paused",
            event_message=f"Paused safely at '{resume_stage}' checkpoint ({run.completed_scenes}/{run.total_scenes} scenes saved).",
        )
        task = self._active_tasks.get(run_id)
        if task and not task.done():
            task.cancel()
        self._notify_run_listeners(run_id)
        return updated

    def resume_run(self, run_id: str, *, schedule_background: bool = True) -> ClassroomRunResponse:
        run = self.repository.get_run(run_id)
        if run.status not in RESUMABLE_RUN_STATUSES:
            assert_valid_run_transition(run.status, "generating")

        target_stage = run.resume_stage or "analyzing"
        if target_stage not in {"analyzing", "outlining", "awaiting_outline_confirmation", "generating"}:
            target_stage = "analyzing"

        updated = self.repository.transition_run(
            run_id,
            target_status=target_stage,
            current_stage=target_stage,
            resume_stage=target_stage,
            deck_status=target_stage if target_stage != "analyzing" else "outlining",
            error_code="",
            error_message="",
            increment_retry=True,
            event_type="run_resumed",
            event_message=(
                f"Resuming from checkpoint '{target_stage}' "
                f"({run.completed_scenes}/{run.total_scenes} completed scenes preserved)."
            ),
        )
        self._notify_run_listeners(run_id)
        if schedule_background and target_stage != "awaiting_outline_confirmation":
            self._schedule_worker(run_id)
        return updated

    def cancel_run(self, run_id: str) -> ClassroomRunResponse:
        run = self.repository.get_run(run_id)
        updated = self.repository.transition_run(
            run_id,
            target_status="cancelled",
            current_stage="cancelled",
            deck_status="cancelled",
            event_type="run_cancelled",
            event_message="Classroom generation cancelled by user.",
        )
        task = self._active_tasks.get(run_id)
        if task and not task.done():
            task.cancel()
        self._notify_run_listeners(run_id)
        return updated

    def get_deck(self, deck_id: str) -> ClassroomDeckDetailResponse:
        return self.repository.get_deck(deck_id)

    def get_deck_scenes(self, deck_id: str) -> ClassroomDeckScenesResponse:
        return self.repository.get_deck_scenes(deck_id)

    # ------------------------------------------------------------------
    # Bounded Background Execution
    # ------------------------------------------------------------------

    def _schedule_worker(self, run_id: str) -> None:
        if self._shutting_down:
            return
        existing = self._active_tasks.get(run_id)
        if existing is not None and not existing.done():
            return

        async def _runner() -> None:
            try:
                await self.execute_run_to_pause_or_completion(run_id)
            finally:
                self._active_tasks.pop(run_id, None)

        self._active_tasks[run_id] = asyncio.create_task(_runner(), name=f"classroom-run-{run_id}")

    async def execute_run_to_pause_or_completion(self, run_id: str) -> ClassroomRunResponse:
        """Execute analyzing + teacher preparation + outlining -> pause for confirmation -> scenes."""
        async with self._worker_semaphore:
            try:
                run = self.repository.get_run(run_id)
                if run.status in TERMINAL_RUN_STATUSES or run.status in {"paused", "awaiting_outline_confirmation"}:
                    return run

                if run.status in {"queued", "analyzing", "outlining"}:
                    if run.status == "queued":
                        run = self.repository.transition_run(
                            run_id,
                            target_status="analyzing",
                            current_stage="analyzing",
                            resume_stage="analyzing",
                            progress=10,
                            deck_status="outlining",
                            event_type="stage_changed",
                            event_message="Loading extracted pages, evidence passages, and knowledge graph.",
                        )
                        self._notify_run_listeners(run_id)

                    if run.status == "analyzing":
                        await asyncio.sleep(0)
                        latest = self.repository.get_run(run_id)
                        if latest.status in {"paused", "cancelled"}:
                            return latest

                        doc, knowledge_summary, ctx = self._analyze_document_context(latest)
                        teacher_plan = await self._prepare_teacher_plan(
                            run=latest,
                            doc=doc,
                            knowledge_summary=knowledge_summary,
                            context_rendered=ctx.rendered_context,
                        )
                        latest_after_prep = self.repository.get_run(run_id)
                        if latest_after_prep.status in {"paused", "cancelled"}:
                            return latest_after_prep

                        run = self.repository.transition_run(
                            run_id,
                            target_status="outlining",
                            current_stage="outlining",
                            resume_stage="outlining",
                            progress=22,
                            teacher_plan=teacher_plan,
                            event_type="stage_changed",
                            event_message=(
                                f"Teacher preparation complete ({len(teacher_plan.learning_objectives)} objectives). "
                                f"Designing up to {latest.preferences.max_scenes} cohesive scenes."
                            ),
                        )
                        self._notify_run_listeners(run_id)
                    else:
                        doc, knowledge_summary, ctx = self._analyze_document_context(run)

                    if run.status == "outlining":
                        await asyncio.sleep(0)
                        latest = self.repository.get_run(run_id)
                        if latest.status in {"paused", "cancelled"}:
                            return latest

                        outline_items, deck_title, deck_desc, deck_subject = await self._generate_outline(
                            run=latest,
                            doc=doc,
                            teacher_plan=latest.teacher_plan,
                            knowledge_summary=knowledge_summary,
                            context_rendered=ctx.rendered_context,
                            fallback_pages=ctx.page_numbers,
                        )
                        latest_after = self.repository.get_run(run_id)
                        if latest_after.status in {"paused", "cancelled"}:
                            return latest_after

                        run = self.repository.transition_run(
                            run_id,
                            target_status="awaiting_outline_confirmation",
                            current_stage="awaiting_outline_confirmation",
                            resume_stage="awaiting_outline_confirmation",
                            progress=30,
                            total_scenes=len(outline_items),
                            outline=outline_items,
                            deck_status="awaiting_outline_confirmation",
                            deck_title=deck_title,
                            deck_description=deck_desc,
                            deck_subject=deck_subject,
                            event_type="outline_ready",
                            event_message=f"Proposed {len(outline_items)}-scene outline ready for review and confirmation.",
                        )
                        self._notify_run_listeners(run_id)
                        return run

                run = self.repository.get_run(run_id)
                if run.status == "generating":
                    await self._generate_confirmed_scenes(run)

                return self.repository.get_run(run_id)

            except asyncio.CancelledError:
                current = self.repository.get_run(run_id)
                if current.status not in TERMINAL_RUN_STATUSES and current.status not in {
                    "paused",
                    "failed",
                    "awaiting_outline_confirmation",
                }:
                    resume_target = "analyzing" if current.status == "queued" else current.status
                    self.repository.transition_run(
                        run_id,
                        target_status="paused",
                        current_stage="paused",
                        resume_stage=resume_target,
                        deck_status="partial" if current.completed_scenes > 0 and resume_target == "generating" else "paused",
                        error_code="interrupted_by_shutdown",
                        error_message="Generation paused cleanly at checkpoint.",
                        event_type="run_interrupted",
                        event_message="Worker stopped cleanly at checkpoint.",
                    )
                    self._notify_run_listeners(run_id)
                return self.repository.get_run(run_id)

            except Exception as exc:
                current = self.repository.get_run(run_id)
                if current.status in TERMINAL_RUN_STATUSES or current.status in {"paused", "failed"}:
                    return current
                code = exc.code if isinstance(exc, AppError) else "classroom_generation_failed"
                detail = exc.detail if isinstance(exc, AppError) else str(exc) or "Generation failed."
                _logger.exception("Classroom generation run %s failed: %s", run_id, detail)
                resume_target = "analyzing" if current.status == "queued" else current.status
                self.repository.transition_run(
                    run_id,
                    target_status="failed",
                    current_stage="failed",
                    resume_stage=resume_target,
                    deck_status="partial" if current.completed_scenes > 0 else "failed",
                    error_code=code,
                    error_message=detail[:500],
                    event_type="run_failed",
                    event_message=f"Generation failed during {resume_target}: {detail[:300]}",
                )
                self._notify_run_listeners(run_id)
                return self.repository.get_run(run_id)

    # ------------------------------------------------------------------
    # Pipeline Helpers: Analysis, Teacher Prep, Outline & Checkpointed Scenes
    # ------------------------------------------------------------------

    def _analyze_document_context(
        self, run: ClassroomRunResponse
    ) -> tuple[DocumentDetail, str, Any]:
        doc = self.document_repository.get_document(run.document_id)
        if doc is None:
            raise DocumentNotFoundError(run.document_id)
        ctx = self.context_builder.build_context(
            document_id=doc.document_id,
            query_text=run.preferences.learning_goal or run.deck_title or "",
            max_chars=9500,
            max_pages=8,
        )
        knowledge_summary = self._build_knowledge_summary_hint(doc.document_id)
        return doc, knowledge_summary, ctx

    def _build_knowledge_summary_hint(self, document_id: str) -> str:
        lines: list[str] = []
        if self.knowledge_repository is not None:
            knowledge = self.knowledge_repository.get_knowledge(document_id)
            if knowledge is not None:
                lines.append(
                    f"Knowledge Overview: subject='{knowledge.overview.subject}', "
                    f"chapters={knowledge.overview.chapter_count}, topics={knowledge.overview.topic_count}"
                )
                all_topics = [topic for ch in knowledge.chapters for topic in ch.topics]
                topic_titles = {topic.id: topic.title for topic in all_topics}
                for topic in all_topics[:12]:
                    pages_str = ",".join(str(p) for p in topic.source_pages[:4])
                    lines.append(f"- Topic '{topic.title}' (pages [{pages_str}]): {topic.description[:140]}")
                for edge in knowledge.prerequisites[:8]:
                    prereq_lbl = topic_titles.get(edge.prerequisite_topic_id, edge.prerequisite_topic_id)
                    target_lbl = topic_titles.get(edge.source_topic_id, edge.source_topic_id)
                    lines.append(f"- Prereq: '{prereq_lbl}' -> '{target_lbl}' ({edge.relationship_reason[:100]})")
                all_equations = [eq for topic in all_topics for eq in topic.equations]
                for eq in all_equations[:8]:
                    lines.append(f"- Equation '{eq.name}': {eq.latex}")
        if not lines and self.curriculum_repository is not None:
            try:
                cur = self.curriculum_repository.get_latest_for_document(document_id)
                if cur is not None:
                    lines.append(f"Curriculum '{cur.title}': {cur.description[:200]}")
            except Exception:
                pass
        return "\n".join(lines)

    async def _prepare_teacher_plan(
        self,
        *,
        run: ClassroomRunResponse,
        doc: DocumentDetail,
        knowledge_summary: str,
        context_rendered: str,
    ) -> TeacherPreparationPlan:
        """Build structured TeacherPreparationPlan before generating outline or scenes."""
        doc_title = doc.metadata.title or doc.filename
        try:
            res = await self.ai_provider.generate_structured(
                system_prompt=TEACHER_PREP_SYSTEM_PROMPT,
                user_prompt=build_teacher_prep_prompt(
                    doc_title=doc_title,
                    total_pages=doc.page_count,
                    learning_goal=run.preferences.learning_goal,
                    target_depth=run.preferences.target_depth,
                    knowledge_summary=knowledge_summary,
                    context_rendered=context_rendered,
                ),
                response_model=_DraftTeacherPlan,
                temperature=0.2,
                max_output_tokens=1600,
            )
            d = res.parsed
            return TeacherPreparationPlan(
                subject=d.subject.strip(),
                learning_objectives=d.learning_objectives,
                prerequisites=d.prerequisites,
                concept_dependencies=d.concept_dependencies,
                teaching_order=d.teaching_order,
                difficult_concepts=d.difficult_concepts,
                likely_misconceptions=d.likely_misconceptions,
                worked_examples_plan=d.worked_examples_plan,
                required_diagrams=d.required_diagrams,
                interactive_opportunities=d.interactive_opportunities,
                assessment_objectives=d.assessment_objectives,
                source_limitations=d.source_limitations,
            )
        except NotImplementedError:
            # Preserve compatibility for deterministic unit-test AI mocks implementing outline + scene schemas only
            sec_titles = [sec.title for sec in doc.sections[:6]] or [doc_title]
            return TeacherPreparationPlan(
                subject=doc.metadata.subject or "Document Study",
                learning_objectives=[
                    f"Master core concepts and analytical methods covered in {t}" for t in sec_titles[:4]
                ],
                prerequisites=["Foundational algebraic manipulation"],
                teaching_order=sec_titles,
                worked_examples_plan=[f"Worked application from {sec_titles[0]}"],
                assessment_objectives=[f"Verify conceptual understanding of {sec_titles[0]}"],
            )

    async def _generate_outline(
        self,
        *,
        run: ClassroomRunResponse,
        doc: DocumentDetail,
        teacher_plan: TeacherPreparationPlan | None,
        knowledge_summary: str,
        context_rendered: str,
        fallback_pages: list[int],
    ) -> tuple[list[ClassroomOutlineItem], str, str, str]:
        prefs = run.preferences
        allowed_types = [
            "lecture_slide",
            "whiteboard_explanation",
            "derivation",
            "diagram",
            "worked_example",
            "quiz",
            "project_activity",
        ]
        if prefs.include_simulations:
            allowed_types.append("interactive_simulation")
        if prefs.include_discussions:
            allowed_types.append("discussion")

        plan_text = ""
        if teacher_plan is not None:
            plan_text = (
                "TEACHER_PREPARATION_PLAN:\n"
                f"- Subject: {teacher_plan.subject}\n"
                f"- Learning Objectives: {'; '.join(teacher_plan.learning_objectives)}\n"
                f"- Recommended Order: {' -> '.join(teacher_plan.teaching_order)}\n"
                f"- Difficult Concepts: {'; '.join(teacher_plan.difficult_concepts)}\n"
                f"- Likely Misconceptions: {'; '.join(teacher_plan.likely_misconceptions)}\n"
                f"- Interactive Opportunities: {'; '.join(teacher_plan.interactive_opportunities)}\n"
                f"- Required Diagrams: {'; '.join(teacher_plan.required_diagrams)}\n\n"
            )

        user_prompt = (
            f"DOCUMENT_TITLE: {doc.metadata.title or doc.filename}\n"
            f"TOTAL_PAGES: {doc.page_count}\n"
            f"TARGET_DEPTH: {prefs.target_depth}\n"
            f"LEARNING_GOAL: {prefs.learning_goal or 'Master core concepts with visual explanations, derivations, and worked examples'}\n"
            f"MAX_SCENES: {prefs.max_scenes}\n"
            f"ALLOWED_SCENE_TYPES: {', '.join(allowed_types)}\n\n"
            f"{plan_text}"
            f"{f'PRIOR_KNOWLEDGE_GRAPH:{chr(10)}{knowledge_summary}{chr(10)}{chr(10)}' if knowledge_summary else ''}"
            f"RETRIEVED_SOURCE_CONTEXT:\n{context_rendered}"
        )

        result = await self.ai_provider.generate_structured(
            system_prompt=OUTLINE_FROM_PLAN_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=_DraftClassroomOutline,
            temperature=0.2,
            max_output_tokens=2200,
        )
        draft = result.parsed
        valid_default_page = fallback_pages[0] if fallback_pages else 1

        outline_items: list[ClassroomOutlineItem] = []
        for idx, raw in enumerate(draft.items[: prefs.max_scenes]):
            valid_pages = [p for p in raw.source_pages if 1 <= p <= doc.page_count]
            if not valid_pages:
                valid_pages = [valid_default_page]
            scene_type = raw.scene_type
            if scene_type == "interactive_simulation" and not prefs.include_simulations:
                scene_type = "lecture_slide"
            if scene_type == "discussion" and not prefs.include_discussions:
                scene_type = "lecture_slide"

            outline_items.append(
                ClassroomOutlineItem(
                    outline_id=f"out_{idx + 1}_{uuid4().hex[:6]}",
                    position=idx,
                    title=raw.title.strip(),
                    scene_type=scene_type,
                    learning_objective=raw.learning_objective.strip(),
                    key_concepts=[c.strip() for c in raw.key_concepts if c.strip()][:8],
                    source_pages=valid_pages,
                    estimated_duration_seconds=raw.estimated_duration_seconds,
                    teacher_guidance=raw.teacher_guidance.strip(),
                )
            )
        if not outline_items:
            raise AIInvalidResponseError("AI provider produced an empty classroom outline.")

        return (
            outline_items,
            draft.title.strip() or run.deck_title,
            draft.description.strip(),
            draft.subject.strip() or (teacher_plan.subject if teacher_plan else "") or (doc.metadata.subject or "Document Study"),
        )

    async def _generate_confirmed_scenes(self, run: ClassroomRunResponse) -> None:
        outline = run.outline
        if not outline:
            raise ClassroomOutlineNotReadyError("Cannot generate scenes without a confirmed outline.")

        doc = self.document_repository.get_document(run.document_id)
        if doc is None:
            raise DocumentNotFoundError(run.document_id)

        full_ctx = self.context_builder.build_context(
            document_id=doc.document_id,
            query_text=run.preferences.learning_goal or run.deck_title,
            max_chars=9000,
            max_pages=6,
        )
        fallback_pages = full_ctx.page_numbers or [1]
        completed_positions = self.repository.get_completed_scene_positions(run.deck_id)

        # Hydrate continuity context from already persisted completed scenes (crucial for resume!)
        taught_concepts_so_far: list[str] = []
        introduced_equations_so_far: list[str] = []
        prior_scene_summaries: list[str] = []
        if completed_positions:
            existing_payload = self.repository.get_deck_scenes(run.deck_id)
            for s in existing_payload.scenes:
                self._record_scene_continuity(
                    s, taught_concepts_so_far, introduced_equations_so_far, prior_scene_summaries
                )

        for item in sorted(outline, key=lambda o: o.position):
            await asyncio.sleep(0)
            latest = self.repository.get_run(run.id)
            if latest.status in {"paused", "cancelled", "failed", "completed"}:
                return

            if item.position in completed_positions:
                continue

            topic_ctx = self.context_builder.build_topic_context(
                document=doc,
                target_pages=item.source_pages or fallback_pages,
                target_section_ids=[],
                fallback_pages=fallback_pages,
                max_chars=6500,
                max_pages=4,
            )
            q_ctx = self.context_builder.build_question_context(
                document_id=doc.document_id,
                question=f"{item.title} {item.learning_objective} {' '.join(item.key_concepts)}",
                priority_pages=item.source_pages or fallback_pages,
                max_chars=5000,
                max_pages=4,
                max_evidence_units=8,
            )
            evidence_units = list(q_ctx.evidence_units)

            try:
                scene_system = SCENE_TYPE_SYSTEM_INSTRUCTIONS.get(
                    item.scene_type,
                    SCENE_TYPE_SYSTEM_INSTRUCTIONS["lecture_slide"],
                )
                repair_feedback = ""
                generated_scene: ClassroomScene | None = None

                for attempt in range(2):
                    draft_prompt = build_scene_generation_prompt(
                        item=item,
                        total_scenes=len(outline),
                        teacher_plan=run.teacher_plan,
                        taught_concepts_so_far=taught_concepts_so_far,
                        introduced_equations_so_far=introduced_equations_so_far,
                        prior_scene_summaries=prior_scene_summaries,
                        evidence_units=evidence_units,
                        allowed_pages=topic_ctx.page_numbers or fallback_pages,
                        topic_context_rendered=topic_ctx.rendered_context,
                        repair_feedback=repair_feedback,
                    )
                    slim_model = draft_model_for_scene_type(item.scene_type)
                    if not getattr(self, "_use_unified_draft_fallback", False):
                        try:
                            ai_res = await self.ai_provider.generate_structured(
                                system_prompt=scene_system,
                                user_prompt=draft_prompt,
                                response_model=slim_model,
                                temperature=0.2 if attempt == 0 else 0.1,
                                max_output_tokens=3000,
                            )
                            unified_draft = ai_res.parsed.to_unified_draft()
                        except NotImplementedError:
                            self._use_unified_draft_fallback = True
                            ai_res = await self.ai_provider.generate_structured(
                                system_prompt=scene_system,
                                user_prompt=draft_prompt,
                                response_model=_DraftClassroomScenePayload,
                                temperature=0.2 if attempt == 0 else 0.1,
                                max_output_tokens=3000,
                            )
                            unified_draft = ai_res.parsed
                    else:
                        ai_res = await self.ai_provider.generate_structured(
                            system_prompt=scene_system,
                            user_prompt=draft_prompt,
                            response_model=_DraftClassroomScenePayload,
                            temperature=0.2 if attempt == 0 else 0.1,
                            max_output_tokens=3000,
                        )
                        unified_draft = ai_res.parsed
                    latest_before_save = self.repository.get_run(run.id)
                    if latest_before_save.status == "cancelled":
                        return

                    # Enforce strict Day 1 Pydantic schema & unsafe HTML/LaTeX guards (never retry safety violations!)
                    candidate = self._assemble_and_validate_scene(
                        document=doc,
                        item=item,
                        draft=unified_draft,
                        allowed_pages=topic_ctx.page_numbers or fallback_pages,
                        evidence_units=evidence_units,
                    )

                    quality = validate_scene_quality(
                        candidate,
                        document=doc,
                        taught_concepts_so_far=taught_concepts_so_far,
                    )
                    if quality.passed:
                        generated_scene = candidate
                        break

                    if attempt == 0:
                        repair_feedback = "; ".join(quality.errors)
                        _logger.info(
                            "Scene %s (%s) failed Day 3 quality check, retrying once: %s",
                            item.position,
                            item.title,
                            repair_feedback,
                        )
                    else:
                        raise AIInvalidResponseError(
                            f"Scene '{item.title}' failed quality checks: {'; '.join(quality.errors)}"
                        )

                assert generated_scene is not None
                self.repository.save_generated_scene(
                    run_id=run.id,
                    deck_id=run.deck_id,
                    owner_id="local",  # overridden atomically inside repo tx from deck owner_id
                    position=item.position,
                    scene=generated_scene,
                    total_scenes=len(outline),
                )
                self._record_scene_continuity(
                    generated_scene,
                    taught_concepts_so_far,
                    introduced_equations_so_far,
                    prior_scene_summaries,
                    outline_item=item,
                )
                self._notify_run_listeners(run.id)
                completed_positions.add(item.position)
            except asyncio.CancelledError:
                raise
            except (ValidationError, Exception) as exc:
                self.repository.record_scene_failure(
                    run_id=run.id,
                    deck_id=run.deck_id,
                    owner_id="local",
                    position=item.position,
                    scene_type=item.scene_type,
                    error_message=str(exc),
                )
                self._notify_run_listeners(run.id)
                return

        latest_end = self.repository.get_run(run.id)
        if latest_end.status in {"paused", "cancelled", "failed", "completed"}:
            return

        done_after = self.repository.get_completed_scene_positions(run.deck_id)
        if len(done_after) != len(outline):
            raise ClassroomOutlineNotReadyError(
                f"Only {len(done_after)}/{len(outline)} scenes completed validation; deck cannot be marked complete."
            )

        final_deck_scenes = self.repository.get_deck_scenes(run.deck_id).scenes
        coherence = validate_deck_coherence(final_deck_scenes, run.teacher_plan)
        coherence_note = "; ".join(coherence.warnings) if coherence.warnings else ""

        self.repository.transition_run(
            run.id,
            target_status="completed",
            current_stage="completed",
            resume_stage="completed",
            progress=100,
            completed_scenes=len(done_after),
            failed_scenes=0,
            deck_status="completed",
            error_code="",
            error_message="",
            event_type="run_completed",
            event_message=f"All {len(done_after)} classroom scenes generated and quality-verified cleanly.",
            extra_event_payload={"coherence_warnings": coherence.warnings} if coherence_note else None,
        )
        self._notify_run_listeners(run.id)

    def _record_scene_continuity(
        self,
        scene: ClassroomScene,
        taught_concepts: list[str],
        introduced_equations: list[str],
        summaries: list[str],
        outline_item: ClassroomOutlineItem | None = None,
    ) -> None:
        for concept in [scene.title, *(scene.taught_concepts or []), *(outline_item.key_concepts if outline_item else [])]:
            c = concept.strip()
            if c and c not in taught_concepts:
                taught_concepts.append(c)

        summaries.append(f"{scene.scene_type}: {scene.title}")
        content = scene.content
        if hasattr(content, "key_equations"):
            for eq in content.key_equations or []:
                introduced_equations.append(f"{eq.label}: {eq.latex}")

    def _assemble_and_validate_scene(
        self,
        *,
        document: DocumentDetail,
        item: ClassroomOutlineItem,
        draft: _DraftClassroomScenePayload,
        allowed_pages: list[int],
        evidence_units: list[DocumentEvidenceUnit] | None = None,
    ) -> ClassroomScene:
        """Convert flat AI draft into typed Day 1 ClassroomScene and enforce strict Pydantic validation."""
        scene_id = f"scene_{item.position + 1}_{item.outline_id[:16]}"
        safe_pages = set(range(1, document.page_count + 1))
        default_page = next((p for p in allowed_pages if p in safe_pages), 1)
        ev_by_id = {u.evidence_id: u for u in (evidence_units or [])}
        ev_by_page: dict[int, list[DocumentEvidenceUnit]] = {}
        for u in evidence_units or []:
            ev_by_page.setdefault(u.page_number, []).append(u)

        source_refs: list[SourceReference] = []
        for q in draft.source_quotes:
            if q.page_number in safe_pages:
                matched_ev = ev_by_id.get(q.evidence_id or "") if q.evidence_id else None
                if matched_ev is None and ev_by_page.get(q.page_number):
                    matched_ev = ev_by_page[q.page_number][0]
                source_refs.append(
                    SourceReference(
                        document_id=document.document_id,
                        page_number=q.page_number,
                        section_id=matched_ev.section_id if matched_ev else None,
                        quote_snippet=(q.quote_snippet or (matched_ev.text[:160] if matched_ev else ""))[:220],
                        evidence_id=matched_ev.evidence_id if matched_ev else None,
                        paragraph_index=matched_ev.paragraph_index if matched_ev else None,
                    )
                )
        if not source_refs:
            fallback_ev = ev_by_page.get(default_page, [None])[0]
            source_refs.append(
                SourceReference(
                    document_id=document.document_id,
                    page_number=default_page,
                    section_id=fallback_ev.section_id if fallback_ev else None,
                    quote_snippet=fallback_ev.text[:160] if fallback_ev else "",
                    evidence_id=fallback_ev.evidence_id if fallback_ev else None,
                    paragraph_index=fallback_ev.paragraph_index if fallback_ev else None,
                )
            )

        narration = NarrationScriptSpec(
            spoken_text=draft.spoken_text,
            teacher_notes=draft.teacher_notes,
            misconception_watch=draft.misconception_watch,
            beats=[
                NarrationBeat(
                    beat_id=f"beat_{item.position + 1}_1",
                    order_index=0,
                    spoken_text=draft.spoken_text[:1150],
                    estimated_duration_ms=max(1500, min(60_000, item.estimated_duration_seconds * 500)),
                )
            ],
        )

        discussion_turns: list[DiscussionTurn] = [
            DiscussionTurn(
                turn_id=f"turn_{item.position + 1}_{idx + 1}",
                role=t.role,
                speaker_name=t.speaker_name,
                message=t.message,
            )
            for idx, t in enumerate(draft.discussion_turns[:4])
        ]

        controls = [
            InteractionControl(
                control_id=f"ctrl_int_{item.position + 1}",
                control_type="interrupt_tutor",
                label="Ask Tutor About This Scene",
            ),
            InteractionControl(
                control_id=f"ctrl_src_{item.position + 1}",
                control_type="inspect_source",
                label=f"Inspect Source p. {source_refs[0].page_number}",
            ),
        ]

        grounding_claims = [
            SceneGroundingClaim(
                claim=c.claim,
                basis=c.basis,
                source_pages=[p for p in c.source_pages if p in safe_pages] or [source_refs[0].page_number],
            )
            for c in draft.grounding_claims[:6]
        ]

        content = self._build_typed_content(
            document=document,
            item=item,
            draft=draft,
            source_refs=source_refs,
            scene_index=item.position,
        )

        taught = [c.strip() for c in draft.taught_concepts if c.strip()] or item.key_concepts
        prereqs = [c.strip() for c in draft.prerequisite_concepts if c.strip()]

        return ClassroomScene.model_validate(
            {
                "scene_id": scene_id,
                "schema_version": CLASSROOM_SCENE_SCHEMA_VERSION,
                "scene_type": item.scene_type,
                "order_index": item.position,
                "title": draft.title or item.title,
                "learning_objective": draft.learning_objective or item.learning_objective,
                "explanation": draft.explanation,
                "estimated_duration_seconds": item.estimated_duration_seconds,
                "prerequisite_concepts": prereqs[:8],
                "taught_concepts": taught[:8],
                "grounding_note": draft.grounding_note,
                "grounding_claims": [g.model_dump() for g in grounding_claims],
                "source_refs": [r.model_dump() for r in source_refs],
                "narration": narration.model_dump(),
                "discussion_turns": [t.model_dump() for t in discussion_turns],
                "interaction_controls": [c.model_dump() for c in controls],
                "content": content.model_dump(),
            }
        )

    def _build_typed_content(
        self,
        *,
        document: DocumentDetail,
        item: ClassroomOutlineItem,
        draft: _DraftClassroomScenePayload,
        source_refs: list[SourceReference],
        scene_index: int,
    ) -> Any:
        st = item.scene_type
        bullets = [b.strip()[:380] for b in draft.summary_bullets if b.strip()][:8] or [draft.explanation[:350]]
        equations = [
            SceneEquationBlock(
                id=f"eq_{scene_index + 1}_{idx + 1}",
                label=eq.label[:95],
                latex=eq.latex[:480],
                meaning=eq.meaning[:380],
            )
            for idx, eq in enumerate(draft.equations[:4])
        ]

        if st == "lecture_slide":
            callouts = []
            if draft.callout_label.strip() and draft.callout_body.strip():
                callouts.append(
                    SlideCalloutBlock(
                        id=f"callout_{scene_index + 1}_1",
                        label=draft.callout_label.strip()[:75],
                        body=draft.callout_body.strip()[:580],
                        tone="key_insight",
                    )
                )
            return SlideSceneContent(
                subtitle=(draft.subtitle or item.learning_objective)[:190],
                summary_bullets=bullets,
                callout_blocks=callouts,
                key_equations=equations,
            )

        if st == "whiteboard_explanation":
            eq_obj = (
                EquationObject(
                    id=f"wb_eq_{scene_index + 1}_1",
                    x=60,
                    y=190,
                    label=equations[0].label,
                    latex=equations[0].latex,
                    description=equations[0].meaning,
                )
                if equations
                else None
            )
            frames: list[WhiteboardFrame] = []
            focus_cues: list[SpotlightFocusCue] = []

            raw_wb_steps = draft.steps or [
                _DraftSceneStep(
                    title=draft.title[:100],
                    explanation=draft.explanation[:500],
                    latex=equations[0].latex if equations else None,
                )
            ]

            for s_idx, step in enumerate(raw_wb_steps[:5]):
                step_num = s_idx + 1
                events: list[WhiteboardEvent] = []
                focus_id = ""
                if s_idx == 0:
                    rect_id = f"wb_rect_{scene_index + 1}_1"
                    txt_id = f"wb_text_{scene_index + 1}_1"
                    events.append(
                        WhiteboardEvent(
                            event_type="add_object",
                            object=RectObject(
                                id=rect_id,
                                x=40,
                                y=34,
                                width=330,
                                height=110,
                                fill="paper",
                                stroke="pine",
                                label=step.title[:90],
                            ),
                        )
                    )
                    events.append(
                        WhiteboardEvent(
                            event_type="show_label",
                            object=TextObject(
                                id=txt_id,
                                x=395,
                                y=44,
                                width=350,
                                text=step.explanation[:350],
                            ),
                        )
                    )
                    focus_id = rect_id
                else:
                    if step.latex:
                        eq_id = f"wb_eq_{scene_index + 1}_{step_num}"
                        events.append(
                            WhiteboardEvent(
                                event_type="reveal_equation",
                                object=EquationObject(
                                    id=eq_id,
                                    x=60,
                                    y=min(360, 140 + (s_idx * 75)),
                                    label=step.title,
                                    latex=step.latex,
                                    description=step.explanation[:220],
                                ),
                            )
                        )
                        focus_id = eq_id
                    elif eq_obj is not None and s_idx == 1:
                        events.append(WhiteboardEvent(event_type="reveal_equation", object=eq_obj))
                        focus_id = eq_obj.id
                    else:
                        txt_id = f"wb_text_{scene_index + 1}_{step_num}"
                        events.append(
                            WhiteboardEvent(
                                event_type="show_label",
                                object=TextObject(
                                    id=txt_id,
                                    x=60,
                                    y=min(360, 140 + (s_idx * 70)),
                                    width=680,
                                    text=step.explanation[:350],
                                ),
                            )
                        )
                        focus_id = txt_id

                frames.append(
                    WhiteboardFrame(
                        id=f"wb_f_{scene_index + 1}_{step_num}",
                        step_number=step_num,
                        title=step.title[:140],
                        explanation=step.explanation[:580],
                        events=events,
                        evidence_refs=source_refs[:2],
                    )
                )
                focus_cues.append(
                    SpotlightFocusCue(
                        id=f"cue_{scene_index + 1}_{step_num}",
                        step_number=step_num,
                        target_object_id=focus_id,
                        cue_kind="spotlight" if s_idx == 0 else "laser",
                        caption=step.title[:160],
                    )
                )

            wb_seq = WhiteboardSceneSequence(
                id=f"wb_seq_{scene_index + 1}_{uuid4().hex[:6]}",
                document_id=document.document_id,
                title=draft.title[:160],
                subject=document.metadata.subject or "Study Module",
                frames=frames,
                source_pages=[r.page_number for r in source_refs],
            )
            return WhiteboardExplanationContent(
                board_summary=draft.explanation[:380],
                whiteboard_scene=wb_seq,
                focus_cues=focus_cues,
            )

        if st == "derivation":
            raw_steps = draft.steps or [
                _DraftSceneStep(
                    title=equations[0].label if equations else "Core Relation",
                    explanation=draft.explanation[:450],
                    latex=equations[0].latex if equations else r"y = f(x)",
                )
            ]
            steps = [
                DerivationStepBlock(
                    step_number=idx + 1,
                    id=f"deriv_{scene_index + 1}_{idx + 1}",
                    title=s.title[:115],
                    latex=(s.latex or (equations[idx].latex if idx < len(equations) else r"a = b"))[:580],
                    justification=s.explanation[:490],
                    source_refs=source_refs[:2],
                )
                for idx, s in enumerate(raw_steps[:8])
            ]
            return DerivationSceneContent(
                goal_statement=(draft.learning_objective or draft.explanation)[:310],
                steps=steps,
            )

        if st == "diagram":
            spec = build_visual_spec_from_draft(
                document_id=document.document_id,
                scene_index=scene_index,
                title=draft.title or item.title,
                description=draft.diagram_note or draft.explanation,
                objective=draft.learning_objective or item.learning_objective,
                source_refs=source_refs,
                draft=draft,
                fallback_concepts=item.key_concepts,
            )
            node_callouts = [
                f"{n.label}: {n.description}".strip(": ")[:270]
                for n in draft.diagram_nodes[:4]
                if n.label.strip()
            ]
            diagram_callouts = [c[:270] for c in (node_callouts or bullets)[:4] if c.strip()]
            return DiagramSceneContent(visual_component=spec, inspection_callouts=diagram_callouts)

        if st == "interactive_simulation":
            bjt_ctx = is_bjt_biasing_context(
                document.filename,
                document.metadata.title,
                item.title,
                item.learning_objective,
                " ".join(item.key_concepts),
            )
            uses_bjt_model = bjt_ctx and (
                draft.simulation_kind == "circuit_operating_point"
                or (not draft.simulation_params and draft.simulation_expression.strip() == "k * x")
                or any(tok in item.title.lower() for tok in ("q-point", "voltage-divider", "vdb", "load line"))
            )
            if uses_bjt_model:
                sim_content = build_bjt_operating_point_simulation(
                    document_id=document.document_id,
                    source_refs=source_refs,
                )
                if draft.simulation_prediction_prompt.strip():
                    sim_content = sim_content.model_copy(
                        update={"prediction_prompt": draft.simulation_prediction_prompt.strip()[:310]}
                    )
                return sim_content

            if draft.simulation_params:
                params = [
                    SimulationParameter(
                        id=p.id[:20],
                        label=p.label[:75],
                        unit=p.unit[:20],
                        min_value=float(p.min_value),
                        max_value=float(p.max_value),
                        step=float(p.step) if p.step > 0 else round(max(0.1, (p.max_value - p.min_value) / 20.0), 2),
                        default_value=min(max(float(p.default_value), float(p.min_value)), float(p.max_value)),
                    )
                    for p in draft.simulation_params[:6]
                ]
            else:
                p_min = float(draft.simulation_min)
                p_max = float(draft.simulation_max) if draft.simulation_max > draft.simulation_min else p_min + 5.0
                p_def = min(max(float(draft.simulation_default), p_min), p_max)
                param_id = (draft.simulation_param_id or "k")[:20]
                params = [
                    SimulationParameter(
                        id=param_id,
                        label=(draft.simulation_param_label or "Parameter k")[:75],
                        unit=draft.simulation_param_unit[:20],
                        min_value=p_min,
                        max_value=p_max,
                        step=round(max(0.1, (p_max - p_min) / 20.0), 2),
                        default_value=p_def,
                    )
                ]

            primary = params[0]
            metrics = (
                [
                    SimulationMetricSpec(
                        id=f"metric_{scene_index + 1}_{idx + 1}",
                        label=m.label[:75],
                        expression=m.expression[:155],
                        unit=m.unit[:20],
                        format_precision=2,
                    )
                    for idx, m in enumerate(draft.simulation_metrics[:5])
                ]
                if draft.simulation_metrics
                else [
                    SimulationMetricSpec(
                        id=f"metric_{scene_index + 1}_1",
                        label="Model Output",
                        expression=(draft.simulation_metric_expression or f"{primary.id} * 2")[:155],
                        unit=draft.simulation_y_unit[:20],
                        format_precision=2,
                    )
                ]
            )
            x_lo = float(draft.simulation_x_min)
            x_hi = float(draft.simulation_x_max) if draft.simulation_x_max > x_lo else x_lo + 10.0
            y_lo = float(draft.simulation_y_min)
            y_hi = float(draft.simulation_y_max) if draft.simulation_y_max > y_lo else max(20.0, abs(primary.max_value * 10.0))

            assumptions = [a.strip()[:260] for a in draft.simulation_assumptions if a.strip()][:6] or [
                "Illustrative parametric model grounded in the active lesson relationships; verify domain constants against problem specifications."
            ]
            return InteractiveSimulationContent(
                simulation_kind=draft.simulation_kind,
                prediction_prompt=(
                    draft.simulation_prediction_prompt
                    or f"Predict how varying {primary.label} changes {draft.simulation_y_label}."
                )[:310],
                parameters=params,
                presets=[
                    SimulationPreset(
                        id=f"preset_low_{scene_index + 1}",
                        label="Low Bound",
                        values={primary.id: primary.min_value},
                    ),
                    SimulationPreset(
                        id=f"preset_high_{scene_index + 1}",
                        label="High Bound",
                        values={primary.id: primary.max_value},
                    ),
                ],
                x_axis_label=(draft.simulation_x_label or "Input x")[:75],
                y_axis_label=(draft.simulation_y_label or "Response y")[:75],
                x_unit=draft.simulation_x_unit[:20],
                y_unit=draft.simulation_y_unit[:20],
                x_range=(x_lo, x_hi),
                y_range=(y_lo, y_hi),
                curves=[
                    SimulationCurveSpec(
                        id=f"curve_{scene_index + 1}_1",
                        label=f"{draft.simulation_y_label} vs {draft.simulation_x_label}"[:75],
                        expression=(draft.simulation_expression or f"{primary.id} * x")[:155],
                        color="pine",
                    )
                ],
                metrics=metrics,
                model_assumptions=assumptions,
                insight_rules=[b[:270] for b in bullets[:3]],
            )

        if st == "worked_example":
            raw_steps = draft.steps or [
                _DraftSceneStep(
                    title="Apply governing formula",
                    explanation=draft.explanation[:450],
                    latex=equations[0].latex if equations else None,
                )
            ]
            return WorkedExampleSceneContent(
                problem_statement=draft.explanation[:750],
                approach=draft.approach[:390],
                given_values=[g[:120] for g in draft.given_values if g.strip()][:10] or [c[:120] for c in item.key_concepts[:6]],
                solution_steps=[
                    WorkedExampleStep(
                        step_number=idx + 1,
                        title=s.title[:115],
                        explanation=s.explanation[:490],
                        equation_latex=s.latex[:580] if s.latex else None,
                    )
                    for idx, s in enumerate(raw_steps[:8])
                ],
                final_answer=(draft.final_answer or raw_steps[-1].explanation)[:310],
                common_mistakes=[m[:220] for m in draft.common_mistakes if m.strip()][:5] or [m[:220] for m in draft.misconception_watch[:3]],
            )

        if st == "discussion":
            turns = [
                DiscussionTurn(
                    turn_id=f"disc_{scene_index + 1}_{idx + 1}",
                    role=t.role,
                    speaker_name=t.speaker_name[:55],
                    message=t.message[:1400],
                )
                for idx, t in enumerate(draft.discussion_turns)
            ] or [
                DiscussionTurn(
                    turn_id=f"disc_{scene_index + 1}_1",
                    role="classmate_curious",
                    speaker_name="Maya",
                    message=draft.explanation[:400],
                )
            ]
            return DiscussionSceneContent(
                prompt_question=(draft.quiz_prompt or item.learning_objective)[:490],
                participant_roles=[
                    ClassroomParticipant(id="p_teacher", role="teacher", display_name="Instructor"),
                    ClassroomParticipant(id="p_peer", role="classmate_curious", display_name="Maya"),
                ],
                turns=turns,
                student_prompt_hint="Think through the trade-off before revealing the resolution.",
                hint_before_reveal=draft.discussion_hint_before_reveal[:390],
                resolution_summary=draft.discussion_resolution_summary[:590],
            )

        if st == "quiz":
            raw_opts = draft.quiz_options[:6]
            id_map: dict[str, str] = {}
            opts: list[QuizOption] = []
            for idx, o in enumerate(raw_opts):
                orig = o.id.strip()
                norm_id = orig if len(orig) >= 2 else f"opt_{orig or idx + 1}"
                norm_id = norm_id[:32]
                id_map[orig] = norm_id
                opts.append(QuizOption(id=norm_id, text=o.text[:390]))
            raw_correct = draft.correct_option_id.strip()
            mapped_correct = id_map.get(raw_correct) or (opts[0].id if len(opts) >= 2 else None)
            return QuizSceneContent(
                question_id=f"q_scene_{scene_index + 1}_{uuid4().hex[:6]}",
                question_type="single_choice",
                prompt=(draft.quiz_prompt or item.learning_objective)[:950],
                options=opts,
                correct_option_id=mapped_correct,
                hint=draft.quiz_hint[:390],
                explanation=(draft.quiz_explanation or draft.explanation)[:1150],
                common_misconception=draft.common_misconception[:590],
            )

        # project_activity cleanly built as ProjectActivitySceneContent (fixed Day 2 gap!)
        milestones = [
            ProjectMilestoneItem(
                id=f"ms_{scene_index + 1}_{idx + 1}",
                title=m.title[:115],
                deliverable=m.deliverable[:390],
                guidance=m.guidance[:490],
            )
            for idx, m in enumerate(draft.project_milestones[:6])
        ]
        if len(milestones) < 2:
            raw_steps = draft.steps or [
                _DraftSceneStep(title="Design & Model Setup", explanation=draft.learning_objective[:300]),
                _DraftSceneStep(title="Verification & Trade-off Check", explanation=draft.explanation[:300]),
            ]
            milestones = [
                ProjectMilestoneItem(
                    id=f"ms_{scene_index + 1}_{idx + 1}",
                    title=s.title[:115],
                    deliverable=s.explanation[:350],
                    guidance=item.teacher_guidance[:300],
                )
                for idx, s in enumerate(raw_steps[:4])
            ]
            if len(milestones) == 1:
                milestones.append(
                    ProjectMilestoneItem(
                        id=f"ms_{scene_index + 1}_verify",
                        title="Verify Assumptions & Units",
                        deliverable=f"Confirm physical constraints for {draft.title[:80]}",
                    )
                )

        return ProjectActivitySceneContent(
            scenario_title=draft.title[:150],
            brief=draft.explanation[:950],
            objectives=[o[:220] for o in draft.project_objectives if o.strip()][:5] or [draft.learning_objective[:220]],
            constraints=[c[:220] for c in draft.project_constraints if c.strip()][:5],
            expected_output=(draft.project_expected_output or "Annotated design calculations and verified operating-region check.")[:390],
            milestones=milestones,
            evaluation_rubric=[r[:220] for r in draft.project_rubric if r.strip()][:6]
            or ["Correct governing equations with units", "Verified design margin against assumptions"],
        )


__all__ = [
    "ClassroomGenerationService",
    "_DraftClassroomOutline",
    "_DraftClassroomScenePayload",
    "_DraftDiscussionMessage",
    "_DraftOutlineItem",
    "_DraftProjectMilestone",
    "_DraftQuizOptionItem",
    "_DraftQuoteRef",
    "_DraftSceneEquation",
    "_DraftSceneStep",
    "_DraftTeacherPlan",
]
