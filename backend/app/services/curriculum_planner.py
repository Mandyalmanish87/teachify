"""Day 7 Prerequisite-Aware Curriculum Planning & Lesson Sequencing Engine."""

from datetime import datetime, timezone
import math
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field

from app.core.exceptions import (
    AIInvalidResponseError,
    AppError,
    CurriculumLessonNotFoundError,
    CurriculumNotFoundError,
    DocumentNotFoundError,
    KnowledgeRequiredError,
)
from app.db.curriculum_repository import CurriculumRepository
from app.db.document_repository import DocumentRepository
from app.db.knowledge_repository import KnowledgeRepository
from app.models.curriculum import (
    CURRENT_PLANNER_VERSION,
    Curriculum,
    CurriculumDifficulty,
    CurriculumGenerationStatus,
    CurriculumLesson,
    CurriculumLessonDetailResponse,
    CurriculumPreferences,
    CurriculumTeachingStrategy,
    LessonCheckpoint,
    compute_curriculum_signature,
    stable_curriculum_id,
    validate_curriculum_structure,
)
from app.models.knowledge import (
    DocumentKnowledgeResponse,
    KnowledgeTopic,
    PrerequisiteEdge,
    validate_prerequisite_dag,
)
from app.models.lesson import assert_safe_strings, assert_safe_text
from app.providers.base import AIProvider

_LESSONS_PER_ENRICH_BATCH = 4


# ------------------------------------------------------------------
# Lightweight AI Draft Schemas (unconstrained nested lengths for Gemini grammar compatibility)
# ------------------------------------------------------------------


class _DraftLessonSlot(BaseModel):
    title: str
    short_description: str
    difficulty: Literal["beginner", "intermediate", "advanced"] = "intermediate"
    topic_ids: list[str] = Field(default_factory=list)
    focus_note: str = ""


class _DraftCurriculumSequence(BaseModel):
    curriculum_title: str
    description: str
    sequence_rationale: str
    curriculum_learning_objectives: list[str] = Field(default_factory=list)
    lessons: list[_DraftLessonSlot] = Field(default_factory=list)


class _DraftCheckpoint(BaseModel):
    question: str
    expected_learning_outcome: str
    topic_ids: list[str] = Field(default_factory=list)
    difficulty: Literal["beginner", "intermediate", "advanced"] = "intermediate"


class _DraftEnrichedLesson(BaseModel):
    lesson_order_index: int
    detailed_description: str
    learning_objectives: list[str] = Field(default_factory=list)
    teaching_approach: str
    teaching_rationale: str
    checkpoints: list[_DraftCheckpoint] = Field(default_factory=list)


class _DraftLessonEnrichmentBatch(BaseModel):
    lessons: list[_DraftEnrichedLesson] = Field(default_factory=list)


_SEQUENCE_SYSTEM_PROMPT = """You are AI Learning Studio's Curriculum Architect.
Design a prerequisite-valid, pedagogically logical curriculum sequence from the structured Day 6 Knowledge Catalog.

CRITICAL RULES:
1. Respect `prereq_ids` and `topo_wave` strictly: a topic must NEVER appear before its prerequisites. If two related topics are in the same lesson, list the prerequisite topic_id BEFORE the dependent topic_id inside `topic_ids`.
2. Organize by conceptual flow (not blindly chapter page order): foundational concepts first, then core methods, worked problem mastery, and stability/comparison synthesis.
3. Group ONLY closely related topics (for instance, matching a concept section with its worked problem examples) rather than lumping unrelated topics together.
4. CRITICAL COVERAGE RULE: Every exact `topic_id` in `TOPIC_CATALOG` must appear in EXACTLY ONE lesson (zero omissions, zero duplicates).
5. Adapt grouping granularity and descriptions to `LEARNER_PREFERENCES` (`depth`, `focus`, `lesson_length`).
6. Return plain text only—never return HTML, `<script>`, or executable code."""


_ENRICH_SYSTEM_PROMPT = """You are AI Learning Studio's Pedagogical Designer.
Enrich each lesson slot in this batch with clear descriptions, measurable learning objectives, an instructional strategy, and grounded understanding checkpoints.

CRITICAL RULES:
1. Keep every checkpoint strictly grounded in that lesson's assigned `topic_ids`, concepts, equations, and examples.
2. Cite ONLY `topic_id` values assigned to that specific lesson inside `checkpoint.topic_ids`.
3. Tailor depth (`beginner_friendly`, `standard`, `detailed_mastery`) and focus (`balanced`, `concept_first`, `exam_oriented`) cleanly to `LEARNER_PREFERENCES`.
4. Never fabricate external topics or emit HTML/scripts."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _compute_topo_waves(
    knowledge: DocumentKnowledgeResponse,
) -> tuple[list[str], dict[str, int]]:
    """Verify DAG and return topological order + integer dependency wave depth (0, 1, 2...)."""
    topics_by_id = {t.id: t for ch in knowledge.chapters for t in ch.topics}
    topo_order = validate_prerequisite_dag(set(topics_by_id.keys()), knowledge.prerequisites)

    prereqs_of: dict[str, list[str]] = {tid: [] for tid in topics_by_id}
    for edge in knowledge.prerequisites:
        prereqs_of[edge.source_topic_id].append(edge.prerequisite_topic_id)

    waves: dict[str, int] = {}
    for tid in topo_order:
        if not prereqs_of[tid]:
            waves[tid] = 0
        else:
            waves[tid] = 1 + max(waves[p] for p in prereqs_of[tid])

    ordered = sorted(
        topo_order,
        key=lambda tid: (waves[tid], topics_by_id[tid].order_index),
    )
    return ordered, waves


def estimate_lesson_minutes(
    *,
    topics: list[KnowledgeTopic],
    difficulty: CurriculumDifficulty,
    prefs: CurriculumPreferences,
) -> int:
    """Deterministic educational effort estimator returning realistic 5-minute increments."""
    num_topics = len(topics)
    num_concepts = sum(len(t.key_concepts) for t in topics)
    num_equations = sum(len(t.equations) for t in topics)
    num_examples = sum(len(t.worked_examples) for t in topics)

    raw_minutes = (
        6.0
        + num_topics * 7.0
        + num_concepts * 2.5
        + num_equations * 4.5
        + num_examples * 3.0
    )

    if difficulty == "beginner" or prefs.depth == "beginner_friendly":
        raw_minutes *= 1.15
    elif difficulty == "advanced" or prefs.depth == "detailed_mastery":
        raw_minutes *= 1.2

    if prefs.focus == "exam_oriented":
        raw_minutes += 5.0 * num_topics
    if prefs.lesson_length == "short":
        raw_minutes *= 0.85
    elif prefs.lesson_length == "long":
        raw_minutes *= 1.15

    rounded = int(5 * math.ceil(raw_minutes / 5.0))
    return max(10, min(180, rounded))


class CurriculumPlannerService:
    """Builds, validates, checkpoints, and regenerates Day 7 curricula over Day 6 knowledge."""

    def __init__(
        self,
        *,
        ai_provider: AIProvider,
        document_repository: DocumentRepository,
        knowledge_repository: KnowledgeRepository,
        curriculum_repository: CurriculumRepository,
    ) -> None:
        self.ai_provider = ai_provider
        self.document_repository = document_repository
        self.knowledge_repository = knowledge_repository
        self.curriculum_repository = curriculum_repository

    def get_generation_status(self, document_id: str) -> CurriculumGenerationStatus:
        if self.document_repository.get_document(document_id) is None:
            raise DocumentNotFoundError(document_id)
        return self.curriculum_repository.get_job_status(document_id)

    def get_latest_for_document(self, document_id: str) -> Curriculum:
        if self.document_repository.get_document(document_id) is None:
            raise DocumentNotFoundError(document_id)
        curriculum = self.curriculum_repository.get_latest_for_document(document_id)
        if curriculum is None:
            raise CurriculumNotFoundError(document_id)
        return curriculum

    def get_curriculum(self, curriculum_id: str) -> Curriculum:
        curriculum = self.curriculum_repository.get_curriculum(curriculum_id, reused_cached=True)
        if curriculum is None:
            raise CurriculumNotFoundError(curriculum_id)
        return curriculum

    def list_lessons(self, curriculum_id: str) -> list[CurriculumLesson]:
        return self.get_curriculum(curriculum_id).lessons

    def get_lesson_detail(
        self, *, curriculum_id: str, lesson_id: str
    ) -> CurriculumLessonDetailResponse:
        detail = self.curriculum_repository.get_lesson_detail(
            curriculum_id=curriculum_id, lesson_id=lesson_id
        )
        if detail is None:
            if self.curriculum_repository.get_curriculum(curriculum_id) is None:
                raise CurriculumNotFoundError(curriculum_id)
            raise CurriculumLessonNotFoundError(curriculum_id, lesson_id)
        return detail

    async def regenerate_curriculum(
        self,
        curriculum_id: str,
        *,
        preferences: CurriculumPreferences | None = None,
    ) -> Curriculum:
        existing = self.get_curriculum(curriculum_id)
        effective_prefs = preferences or existing.preferences
        return await self.generate_curriculum(
            document_id=existing.document_id,
            preferences=effective_prefs,
            force=True,
            resume=False,
        )

    async def generate_curriculum(
        self,
        *,
        document_id: str,
        preferences: CurriculumPreferences | None = None,
        force: bool = False,
        resume: bool = True,
    ) -> Curriculum:
        document = self.document_repository.get_document(document_id)
        if document is None:
            raise DocumentNotFoundError(document_id)

        knowledge = self.knowledge_repository.get_knowledge(document_id, reused_cached=True)
        if (
            knowledge is None
            or knowledge.overview.understanding_status != "completed"
            or not knowledge.chapters
            or not any(ch.topics for ch in knowledge.chapters)
        ):
            raise KnowledgeRequiredError(document_id)

        prefs = preferences or CurriculumPreferences()
        signature = compute_curriculum_signature(document_id, prefs)

        if not force:
            cached = self.curriculum_repository.get_by_signature(
                document_id=document_id, request_signature=signature
            )
            if cached is not None:
                return cached

        topo_order, waves = _compute_topo_waves(knowledge)
        topics_by_id = {t.id: t for ch in knowledge.chapters for t in ch.topics}
        chapters_by_id = {ch.id: ch for ch in knowledge.chapters}

        # Check partial checkpoint resume compatibility
        sequence_dict: dict | None = None
        completed_enrich_batches: list[dict] = []
        resumed = False
        existing_job = self.curriculum_repository.get_job(document_id)
        if (
            not force
            and resume
            and existing_job is not None
            and existing_job.request_signature == signature
            and existing_job.planner_version == CURRENT_PLANNER_VERSION
            and existing_job.status in {"partially_completed", "failed"}
            and existing_job.sequence is not None
        ):
            sequence_dict = existing_job.sequence
            completed_enrich_batches = list(existing_job.completed_batches)
            resumed = True

        estimated_total_steps = (
            1
            + max(
                1,
                math.ceil(
                    len(sequence_dict["lessons"]) / _LESSONS_PER_ENRICH_BATCH
                )
                if sequence_dict
                else 2,
            )
        )
        self.curriculum_repository.init_or_reset_job(
            job_id=f"cjob_{uuid4().hex[:14]}",
            document_id=document_id,
            request_signature=signature,
            preferences=prefs,
            total_steps=estimated_total_steps,
            provider=self.ai_provider.provider_name,
            active_model=self.ai_provider.model_name,
            resumed_from_partial=resumed,
            sequence=sequence_dict,
            completed_batches=completed_enrich_batches,
        )

        last_model = self.ai_provider.model_name
        any_fallback = False

        # Stage 1: Dependency-valid pedagogical sequence blueprint
        try:
            if sequence_dict is None:
                seq_draft, last_model, any_fallback = await self._plan_validated_sequence(
                    knowledge=knowledge,
                    topo_order=topo_order,
                    waves=waves,
                    topics_by_id=topics_by_id,
                    chapters_by_id=chapters_by_id,
                    prefs=prefs,
                )
                sequence_dict = seq_draft.model_dump()
                num_enrich_batches = max(
                    1, math.ceil(len(seq_draft.lessons) / _LESSONS_PER_ENRICH_BATCH)
                )
                total_steps = 1 + num_enrich_batches
                self.curriculum_repository.save_sequence_checkpoint(
                    document_id=document_id,
                    sequence=sequence_dict,
                    total_steps=total_steps,
                    active_model=last_model,
                    fallback_used=any_fallback,
                )
            else:
                seq_draft = _DraftCurriculumSequence.model_validate(sequence_dict)
                self._validate_sequence_draft(
                    seq=seq_draft,
                    topics_by_id=topics_by_id,
                    prereqs=knowledge.prerequisites,
                )
                num_enrich_batches = max(
                    1, math.ceil(len(seq_draft.lessons) / _LESSONS_PER_ENRICH_BATCH)
                )
                total_steps = 1 + num_enrich_batches

            # Stage 2: Enrich lesson slots in bounded batches with checkpoints
            lesson_slots = seq_draft.lessons
            lesson_batches = [
                (b_idx, lesson_slots[start : start + _LESSONS_PER_ENRICH_BATCH], start)
                for b_idx, start in enumerate(range(0, len(lesson_slots), _LESSONS_PER_ENRICH_BATCH))
            ]

            for b_idx, batch_slots, start_offset in lesson_batches[len(completed_enrich_batches) :]:
                self.curriculum_repository.save_batch_checkpoint(
                    document_id=document_id,
                    completed_batches=completed_enrich_batches,
                    completed_steps=1 + len(completed_enrich_batches),
                    total_steps=total_steps,
                    message=f"Enriching curriculum lessons batch {b_idx + 1}/{num_enrich_batches}…",
                    active_model=last_model,
                    fallback_used=any_fallback,
                )

                enrich_prompt = self._build_enrich_prompt(
                    knowledge=knowledge,
                    prefs=prefs,
                    slots=batch_slots,
                    start_offset=start_offset,
                    topics_by_id=topics_by_id,
                )
                res = await self.ai_provider.generate_structured(
                    system_prompt=_ENRICH_SYSTEM_PROMPT,
                    user_prompt=enrich_prompt,
                    response_model=_DraftLessonEnrichmentBatch,
                    temperature=0.2,
                    max_output_tokens=6144,
                )
                enrich_draft: _DraftLessonEnrichmentBatch = res.parsed
                self._validate_enrichment_batch(
                    enrich=enrich_draft,
                    expected_slots=batch_slots,
                    start_offset=start_offset,
                )
                last_model = res.usage.model or last_model
                any_fallback = any_fallback or res.usage.fallback_used

                completed_enrich_batches.append(enrich_draft.model_dump())
                self.curriculum_repository.save_batch_checkpoint(
                    document_id=document_id,
                    completed_batches=completed_enrich_batches,
                    completed_steps=1 + len(completed_enrich_batches),
                    total_steps=total_steps,
                    message=f"Saved enriched batch {len(completed_enrich_batches)}/{num_enrich_batches}.",
                    active_model=last_model,
                    fallback_used=any_fallback,
                )

            # Stage 3: Deterministic hydration + final reference/DAG/duration validation + SQLite transaction
            curriculum = self._assemble_curriculum(
                document_id=document_id,
                signature=signature,
                knowledge=knowledge,
                seq=seq_draft,
                enrich_batches=[
                    _DraftLessonEnrichmentBatch.model_validate(b)
                    for b in completed_enrich_batches
                ],
                prefs=prefs,
                provider=self.ai_provider.provider_name,
                model=last_model,
            )
            validate_curriculum_structure(curriculum, knowledge, require_full_coverage=True)
            saved = self.curriculum_repository.save_curriculum(
                curriculum=curriculum, request_signature=signature
            )
            self.curriculum_repository.mark_job_completed(
                document_id=document_id,
                curriculum_id=saved.id,
                total_steps=total_steps,
                active_model=last_model,
                fallback_used=any_fallback,
            )
            return saved
        except AppError as exc:
            completed_steps = (1 if sequence_dict is not None else 0) + len(completed_enrich_batches)
            self.curriculum_repository.mark_job_failed(
                document_id=document_id,
                completed_steps=completed_steps,
                error_code=exc.code,
                error_detail=exc.detail,
            )
            raise
        except Exception as exc:
            completed_steps = (1 if sequence_dict is not None else 0) + len(completed_enrich_batches)
            self.curriculum_repository.mark_job_failed(
                document_id=document_id,
                completed_steps=completed_steps,
                error_code="curriculum_generation_error",
                error_detail=str(exc) or "Unexpected curriculum generation error.",
            )
            raise

    # ------------------------------------------------------------------
    # Stage 1 sequence planning & validation
    # ------------------------------------------------------------------

    async def _plan_validated_sequence(
        self,
        *,
        knowledge: DocumentKnowledgeResponse,
        topo_order: list[str],
        waves: dict[str, int],
        topics_by_id: dict[str, KnowledgeTopic],
        chapters_by_id: dict,
        prefs: CurriculumPreferences,
    ) -> tuple[_DraftCurriculumSequence, str, bool]:
        base_prompt = self._build_sequence_prompt(
            knowledge=knowledge,
            topo_order=topo_order,
            waves=waves,
            topics_by_id=topics_by_id,
            chapters_by_id=chapters_by_id,
            prefs=prefs,
        )
        last_error_msg = ""
        last_model = self.ai_provider.model_name
        any_fallback = False

        # Allow one targeted corrective feedback retry on structural/ordering mistakes
        for attempt in range(2):
            prompt = (
                base_prompt
                if attempt == 0
                else (
                    f"{base_prompt}\n\nVALIDATION CORRECTION REQUIRED:\n"
                    f"Your previous draft failed structural validation: {last_error_msg}\n"
                    f"Ensure EVERY topic_id ({len(topo_order)} total) appears EXACTLY ONCE, "
                    "no unknown topic_ids appear, and prerequisites precede dependents."
                )
            )
            res = await self.ai_provider.generate_structured(
                system_prompt=_SEQUENCE_SYSTEM_PROMPT,
                user_prompt=prompt,
                response_model=_DraftCurriculumSequence,
                temperature=0.15,
                max_output_tokens=6144,
            )
            last_model = res.usage.model or last_model
            any_fallback = any_fallback or res.usage.fallback_used
            try:
                self._validate_sequence_draft(
                    seq=res.parsed,
                    topics_by_id=topics_by_id,
                    prereqs=knowledge.prerequisites,
                )
                return res.parsed, last_model, any_fallback
            except AIInvalidResponseError as exc:
                last_error_msg = exc.detail
                if attempt == 1:
                    raise

        raise AIInvalidResponseError(last_error_msg or "Sequence validation failed.")

    @staticmethod
    def _validate_sequence_draft(
        *,
        seq: _DraftCurriculumSequence,
        topics_by_id: dict[str, KnowledgeTopic],
        prereqs: list[PrerequisiteEdge],
    ) -> None:
        if not seq.curriculum_title.strip() or not seq.description.strip() or not seq.sequence_rationale.strip():
            raise AIInvalidResponseError("Curriculum sequence is missing required overview text.")
        assert_safe_text(seq.curriculum_title, "sequence.curriculum_title")
        assert_safe_text(seq.description, "sequence.description")
        assert_safe_text(seq.sequence_rationale, "sequence.sequence_rationale")
        assert_safe_strings(seq.curriculum_learning_objectives, "sequence.objectives")

        if not seq.lessons:
            raise AIInvalidResponseError("Curriculum planner returned zero lessons.")

        seen_topics: dict[str, tuple[int, int]] = {}
        for l_idx, slot in enumerate(seq.lessons):
            if not slot.title.strip() or not slot.short_description.strip():
                raise AIInvalidResponseError(
                    f"Planned lesson {l_idx + 1} is missing a title or short description."
                )
            assert_safe_text(slot.title, f"lesson_slot[{l_idx}].title")
            assert_safe_text(slot.short_description, f"lesson_slot[{l_idx}].short_description")
            if not slot.topic_ids:
                raise AIInvalidResponseError(
                    f"Planned lesson '{slot.title}' has zero assigned topics."
                )
            for t_pos, tid in enumerate(slot.topic_ids):
                if tid not in topics_by_id:
                    raise AIInvalidResponseError(
                        f"Planned lesson '{slot.title}' references unknown topic_id '{tid}'."
                    )
                if tid in seen_topics:
                    raise AIInvalidResponseError(
                        f"Topic '{tid}' was assigned more than once across lessons."
                    )
                seen_topics[tid] = (l_idx, t_pos)

        missing = sorted(set(topics_by_id.keys()) - set(seen_topics.keys()))
        if missing:
            raise AIInvalidResponseError(
                f"Curriculum omitted {len(missing)} topic(s): {', '.join(missing[:6])}"
            )

        for edge in prereqs:
            pre_pos = seen_topics[edge.prerequisite_topic_id]
            src_pos = seen_topics[edge.source_topic_id]
            if pre_pos > src_pos:
                pre_title = topics_by_id[edge.prerequisite_topic_id].title
                src_title = topics_by_id[edge.source_topic_id].title
                raise AIInvalidResponseError(
                    f"Prerequisite '{pre_title}' ({edge.prerequisite_topic_id}) was scheduled after "
                    f"dependent topic '{src_title}' ({edge.source_topic_id})."
                )

    @staticmethod
    def _validate_enrichment_batch(
        *,
        enrich: _DraftLessonEnrichmentBatch,
        expected_slots: list[_DraftLessonSlot],
        start_offset: int,
    ) -> None:
        by_order = {item.lesson_order_index: item for item in enrich.lessons}
        for rel_idx, slot in enumerate(expected_slots):
            abs_idx = start_offset + rel_idx
            item = by_order.get(abs_idx)
            if item is None:
                raise AIInvalidResponseError(
                    f"Enrichment batch omitted lesson_order_index={abs_idx} ('{slot.title}')."
                )
            if not item.detailed_description.strip():
                raise AIInvalidResponseError(
                    f"Enriched lesson '{slot.title}' is missing detailed_description."
                )
            assert_safe_text(item.detailed_description, f"enriched[{abs_idx}].detailed_description")
            assert_safe_strings(item.learning_objectives, f"enriched[{abs_idx}].objectives")
            assert_safe_text(item.teaching_approach, f"enriched[{abs_idx}].teaching_approach")
            assert_safe_text(item.teaching_rationale, f"enriched[{abs_idx}].teaching_rationale")
            if not item.checkpoints:
                raise AIInvalidResponseError(
                    f"Enriched lesson '{slot.title}' must contain at least one grounded checkpoint."
                )
            allowed_topics = set(slot.topic_ids)
            for cp_idx, cp in enumerate(item.checkpoints):
                assert_safe_text(cp.question, f"checkpoint[{cp_idx}].question")
                assert_safe_text(
                    cp.expected_learning_outcome,
                    f"checkpoint[{cp_idx}].expected_learning_outcome",
                )
                for tid in cp.topic_ids:
                    if tid not in allowed_topics:
                        raise AIInvalidResponseError(
                            f"Checkpoint in lesson '{slot.title}' referenced topic_id '{tid}' "
                            "which does not belong to that lesson."
                        )

    @staticmethod
    def _build_sequence_prompt(
        *,
        knowledge: DocumentKnowledgeResponse,
        topo_order: list[str],
        waves: dict[str, int],
        topics_by_id: dict[str, KnowledgeTopic],
        chapters_by_id: dict,
        prefs: CurriculumPreferences,
    ) -> str:
        prereq_map: dict[str, list[str]] = {tid: [] for tid in topics_by_id}
        for edge in knowledge.prerequisites:
            prereq_map[edge.source_topic_id].append(edge.prerequisite_topic_id)

        ov = knowledge.overview
        lines = [
            f"DOCUMENT_TITLE: {ov.title}",
            f"SUBJECT: {ov.subject}",
            f"DOCUMENT_TYPE: {ov.document_type}",
            f"TOTAL_TOPICS_REQUIRED: {len(topo_order)}",
            "",
            "LEARNER_PREFERENCES:",
            f"- depth: {prefs.depth}",
            f"- focus: {prefs.focus}",
            f"- lesson_length: {prefs.lesson_length}",
            (
                f"- target_study_budget_minutes: {prefs.study_time_minutes}"
                if prefs.study_time_minutes
                else "- target_study_budget_minutes: auto"
            ),
            "",
            "TOPIC_CATALOG (assign ALL topic_id entries across lessons exactly once):",
        ]
        for tid in topo_order:
            t = topics_by_id[tid]
            ch_title = chapters_by_id[t.chapter_id].title
            pre_str = ",".join(prereq_map[tid]) if prereq_map[tid] else "none"
            eq_names = ", ".join(eq.name for eq in t.equations[:3]) or "none"
            lines.append(
                f"- topic_id={t.id} | wave={waves[tid]} | chapter={ch_title} | pages={t.start_page}-{t.end_page} "
                f"| prereq_ids=[{pre_str}] | concepts={len(t.key_concepts)} | equations={len(t.equations)} ({eq_names}) "
                f"| title={t.title} | summary={t.description[:140]}"
            )
        return "\n".join(lines)

    @staticmethod
    def _build_enrich_prompt(
        *,
        knowledge: DocumentKnowledgeResponse,
        prefs: CurriculumPreferences,
        slots: list[_DraftLessonSlot],
        start_offset: int,
        topics_by_id: dict[str, KnowledgeTopic],
    ) -> str:
        lines = [
            f"SUBJECT: {knowledge.overview.subject}",
            f"LEARNER_PREFERENCES: depth={prefs.depth}, focus={prefs.focus}, length={prefs.lesson_length}",
            "",
            "LESSONS_TO_ENRICH (return one entry per lesson_order_index):",
        ]
        for rel_idx, slot in enumerate(slots):
            abs_idx = start_offset + rel_idx
            lines.append(
                f"\n=== LESSON lesson_order_index={abs_idx} | title={slot.title} | difficulty={slot.difficulty} ==="
            )
            lines.append(f"short_description: {slot.short_description}")
            lines.append(f"assigned_topic_ids: {', '.join(slot.topic_ids)}")
            for tid in slot.topic_ids:
                t = topics_by_id[tid]
                concepts_str = "; ".join(f"{c.name}: {c.definition[:120]}" for c in t.key_concepts[:5])
                eqs_str = "; ".join(f"{eq.name} [{eq.latex}]" for eq in t.equations[:4])
                ex_str = "; ".join(t.worked_examples[:3])
                lines.append(
                    f"  - topic_id={t.id} ({t.title}, p.{t.start_page}-{t.end_page}): {t.description}"
                )
                if concepts_str:
                    lines.append(f"    concepts: {concepts_str}")
                if eqs_str:
                    lines.append(f"    equations: {eqs_str}")
                if ex_str:
                    lines.append(f"    examples: {ex_str}")
        return "\n".join(lines)

    @staticmethod
    def _assemble_curriculum(
        *,
        document_id: str,
        signature: str,
        knowledge: DocumentKnowledgeResponse,
        seq: _DraftCurriculumSequence,
        enrich_batches: list[_DraftLessonEnrichmentBatch],
        prefs: CurriculumPreferences,
        provider: str,
        model: str,
    ) -> Curriculum:
        topics_by_id = {t.id: t for ch in knowledge.chapters for t in ch.topics}
        enriched_by_idx = {
            item.lesson_order_index: item
            for batch in enrich_batches
            for item in batch.lessons
        }

        curriculum_id = stable_curriculum_id("cur", document_id, signature)
        assembled_lessons: list[CurriculumLesson] = []

        for l_idx, slot in enumerate(seq.lessons):
            enrich = enriched_by_idx[l_idx]
            lesson_topics = [topics_by_id[tid] for tid in slot.topic_ids]
            lesson_topic_set = set(slot.topic_ids)

            # Deterministic chapter, concept, equation, source_page, and prerequisite extraction
            chapter_ids: list[str] = []
            concept_ids: list[str] = []
            equation_ids: list[str] = []
            source_pages_set: set[int] = set()

            for topic in lesson_topics:
                if topic.chapter_id not in chapter_ids:
                    chapter_ids.append(topic.chapter_id)
                for c in topic.key_concepts:
                    if c.id not in concept_ids:
                        concept_ids.append(c.id)
                for eq in topic.equations:
                    if eq.id not in equation_ids:
                        equation_ids.append(eq.id)
                source_pages_set.update(topic.source_pages)

            lesson_prereqs = [
                edge
                for edge in knowledge.prerequisites
                if edge.source_topic_id in lesson_topic_set
                and edge.prerequisite_topic_id not in lesson_topic_set
            ]

            lesson_id = stable_curriculum_id(
                "les", document_id, curriculum_id, str(l_idx), *slot.topic_ids[:3]
            )
            minutes = estimate_lesson_minutes(
                topics=lesson_topics,
                difficulty=slot.difficulty,
                prefs=prefs,
            )

            objectives = [o.strip() for o in enrich.learning_objectives if o.strip()]
            if not objectives:
                objectives = [
                    obj for t in lesson_topics for obj in t.learning_objectives
                ][:4] or [f"Master {slot.title.strip()}"]

            checkpoints = [
                LessonCheckpoint(
                    id=stable_curriculum_id("cp", document_id, lesson_id, str(cp_idx)),
                    question=cp.question.strip(),
                    expected_learning_outcome=cp.expected_learning_outcome.strip(),
                    topic_ids=[tid for tid in cp.topic_ids if tid in lesson_topic_set]
                    or [slot.topic_ids[0]],
                    difficulty=cp.difficulty,
                )
                for cp_idx, cp in enumerate(enrich.checkpoints)
            ]

            assembled_lessons.append(
                CurriculumLesson(
                    id=lesson_id,
                    curriculum_id=curriculum_id,
                    title=slot.title.strip(),
                    short_description=slot.short_description.strip(),
                    detailed_description=enrich.detailed_description.strip(),
                    order_index=l_idx,
                    difficulty=slot.difficulty,
                    estimated_minutes=minutes,
                    chapter_ids=chapter_ids,
                    topic_ids=list(slot.topic_ids),
                    concept_ids=concept_ids,
                    equation_ids=equation_ids,
                    learning_objectives=objectives,
                    prerequisites=lesson_prereqs,
                    source_pages=sorted(source_pages_set),
                    checkpoints=checkpoints,
                    teaching_strategy=CurriculumTeachingStrategy(
                        approach=enrich.teaching_approach.strip(),
                        rationale=enrich.teaching_rationale.strip(),
                    ),
                )
            )

        curr_objectives = [o.strip() for o in seq.curriculum_learning_objectives if o.strip()]
        if not curr_objectives:
            curr_objectives = [lesson.learning_objectives[0] for lesson in assembled_lessons[:5]]

        total_minutes = sum(l.estimated_minutes for l in assembled_lessons)
        return Curriculum(
            id=curriculum_id,
            document_id=document_id,
            title=seq.curriculum_title.strip(),
            description=seq.description.strip(),
            subject=knowledge.overview.subject,
            learning_level=knowledge.overview.learning_level,
            total_lessons=len(assembled_lessons),
            estimated_total_minutes=total_minutes,
            learning_objectives=curr_objectives,
            sequence_rationale=seq.sequence_rationale.strip(),
            status="ready",
            preferences=prefs,
            lessons=assembled_lessons,
            planner_version=CURRENT_PLANNER_VERSION,
            knowledge_version=knowledge.overview.understanding_version,
            provider=provider,
            model=model,
            created_at=_utc_now(),
            updated_at=_utc_now(),
            reused_cached=False,
        )
