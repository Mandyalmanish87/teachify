"""Day 13 source-grounded, checkpointed AI Lecture Generation Engine."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from datetime import datetime, timezone
import re
import time
from typing import Literal

from pydantic import BaseModel, Field

from app.core.exceptions import (
    AIInvalidResponseError,
    AppError,
    DocumentNotFoundError,
    DocumentUnprocessableForLessonError,
    LectureNotFoundError,
    TopicNotFoundError,
)
from app.db.curriculum_repository import CurriculumRepository
from app.db.document_repository import DocumentRepository
from app.db.evidence_repository import EvidenceRepository
from app.db.knowledge_repository import KnowledgeRepository
from app.db.lecture_repository import LectureRepository
from app.db.lesson_repository import LessonRepository
from app.db.whiteboard_repository import WhiteboardRepository
from app.models.document import DocumentDetail
from app.models.evidence import DocumentEvidenceUnit
from app.models.knowledge import (
    DocumentKnowledgeResponse,
    KnowledgeVariable,
    KnowledgeConcept,
    KnowledgeEquation,
    KnowledgeTopic,
)
from app.models.lecture import (
    Lecture,
    LectureCheckpointData,
    LectureCheckpointPromptType,
    LectureDerivationStep,
    LectureEquationBlock,
    LectureEvidenceExcerpt,
    LectureGenerateRequest,
    LectureGenerationStatusResponse,
    LectureGroundingStatus,
    LectureProgress,
    LectureProgressUpdateRequest,
    LectureRegenerateRequest,
    LectureSection,
    LectureSegment,
    LectureSegmentType,
    LectureSummary,
    LectureVisualDemonstration,
    LectureWorkedExample,
    compute_lecture_request_signature,
    stable_lecture_id,
    validate_lecture_references,
)
from app.models.lesson import SourceReference, assert_safe_latex, assert_safe_strings, assert_safe_text
from app.models.visuals import (
    ConceptMapEdge,
    ConceptMapNode,
    ConceptMapPayload,
    VisualComponentSpec,
)
from app.providers.base import AIProvider
from app.services.document_context import DocumentContextBuilder, QuestionContext, normalize_for_search
from app.services.visual_builders import build_bjt_voltage_divider_rich_visuals

_EVIDENCE_EXCERPT_LIMIT = 300


# ------------------------------------------------------------------
# Lightweight AI Draft Schemas (Gemini structured grammar compatible)
# ------------------------------------------------------------------


class _DraftPlannedSection(BaseModel):
    title: str
    description: str
    learning_objective_refs: list[str] = Field(default_factory=list)
    focus_segment_types: list[str] = Field(default_factory=list)
    target_pages: list[int] = Field(default_factory=list)
    target_visual_ids: list[str] = Field(default_factory=list)
    target_concept_ids: list[str] = Field(default_factory=list)
    target_equation_ids: list[str] = Field(default_factory=list)


class _DraftLectureOutline(BaseModel):
    title: str
    description: str
    subject: str
    learning_objectives: list[str] = Field(default_factory=list)
    prerequisites: list[str] = Field(default_factory=list)
    sections: list[_DraftPlannedSection] = Field(default_factory=list)
    key_takeaways: list[str] = Field(default_factory=list)
    suggested_follow_ups: list[str] = Field(default_factory=list)


class _DraftDerivationStep(BaseModel):
    step_number: int = 1
    title: str
    latex: str | None = None
    explanation: str
    transformation_or_assumption: str = ""
    evidence_ids: list[str] = Field(default_factory=list)
    page_numbers: list[int] = Field(default_factory=list)


class _DraftEquationVariable(BaseModel):
    symbol: str
    name: str
    meaning: str
    unit: str | None = None


class _DraftEquationBlock(BaseModel):
    equation_id: str | None = None
    number: str = ""
    label: str
    latex: str
    assumptions: list[str] = Field(default_factory=list)
    variables: list[_DraftEquationVariable] = Field(default_factory=list)
    interpretation: str = ""
    evidence_ids: list[str] = Field(default_factory=list)
    page_numbers: list[int] = Field(default_factory=list)


class _DraftWorkedExample(BaseModel):
    title: str
    problem_statement: str
    is_illustrative: bool = False
    solution_steps: list[str] = Field(default_factory=list)
    final_result: str = ""
    takeaway: str = ""
    evidence_ids: list[str] = Field(default_factory=list)
    page_numbers: list[int] = Field(default_factory=list)


class _DraftVisualDemo(BaseModel):
    visual_id: str
    what_to_observe: str
    key_points: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    page_numbers: list[int] = Field(default_factory=list)


class _DraftCheckpoint(BaseModel):
    prompt_type: LectureCheckpointPromptType = "conceptual"
    question: str
    choices: list[str] = Field(default_factory=list)
    expected_answer: str
    explanation: str
    hint: str = ""
    evidence_ids: list[str] = Field(default_factory=list)
    page_numbers: list[int] = Field(default_factory=list)


class _DraftLectureSegment(BaseModel):
    segment_type: LectureSegmentType
    heading: str
    body: str
    grounding_status: LectureGroundingStatus = "directly_supported"
    grounding_note: str = ""
    estimated_duration_seconds: int = 90
    key_points: list[str] = Field(default_factory=list)
    common_misunderstandings: list[str] = Field(default_factory=list)
    derivation_steps: list[_DraftDerivationStep] = Field(default_factory=list)
    equations: list[_DraftEquationBlock] = Field(default_factory=list)
    worked_example: _DraftWorkedExample | None = None
    visual_demonstration: _DraftVisualDemo | None = None
    checkpoint: _DraftCheckpoint | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    page_numbers: list[int] = Field(default_factory=list)
    related_concept_ids: list[str] = Field(default_factory=list)
    related_equation_ids: list[str] = Field(default_factory=list)


class _DraftLectureSectionContent(BaseModel):
    section_summary: str = ""
    segments: list[_DraftLectureSegment] = Field(default_factory=list)


_OUTLINE_SYSTEM_PROMPT = """You are AI Learning Studio's Master Curriculum Lecturer.
Design a cohesive, multi-section university lecture outline tailored strictly to the extracted PDF evidence, Day 6 Knowledge Graph concepts/equations, and curriculum prerequisites.

CRITICAL RULES:
1. Build 4 to 6 logical sections forming a true teaching narrative:
   - Opening section: Motivation, concept intuition, and prerequisite recap
   - Core theory & relationships (circuits/principles/equations)
   - Mathematical derivations & visual demonstrations (assign ONLY exact visual_ids from AVAILABLE_VISUALS)
   - Worked example grounded in PDF values (or explicitly marked illustrative if PDF lacks a full problem)
   - Consolidation: key comparisons, common misunderstandings, checkpoint, and synthesis recap
2. NEVER invent `visual_id`, `equation_id`, `concept_id`, or `page_number` outside the provided lists.
3. Return valid plain-text structured JSON (no HTML, `<script>`, or executable code)."""


_SECTION_SYSTEM_PROMPT = """You are AI Learning Studio's Classroom Professor delivering one focused lecture chapter at a time.
The uploaded PDF is the strict source of truth. Teach with depth, physical intuition, precise terminology, units, signs, and mathematical rigor rather than shallow summaries.

CRITICAL GROUNDING & PEDAGOGY RULES:
1. Cite ONLY exact `evidence_id` values present in PROVIDED_EVIDENCE and `page_number` values listed in AVAILABLE_PAGES.
2. Distinguish source provenance honestly per segment via `grounding_status`:
   - `"directly_supported"`: explicitly stated or worked inside cited PDF evidence passages.
   - `"derived"`: algebraic/logical derivation cleanly following PDF equations.
   - `"supplementary"`: intuitive analogy, physical picture, or design context NOT explicitly stated in the PDF (keep `evidence_ids=[]` when purely supplementary).
   - `"insufficient_source"`: PDF lacks evidence for a specific requested detail.
3. WORKED EXAMPLES RULE: NEVER invent resistor values, transistor beta, voltages, or numerical answers and pretend they came from the PDF. Use exact problem numbers present in PROVIDED_EVIDENCE (`is_illustrative: false`), or set `is_illustrative: true` cleanly if creating a conceptual illustration.
4. MATHEMATICS RULE: Use `$...$` inline math and LaTeX strings (`\\frac{}{}`, `\\beta`, `V_{TH}`, etc.) inside prose and structured `equations[]` / `derivation_steps[]`. Represent derivations as ordered `derivation_steps` rather than one blob.
5. VISUAL DEMONSTRATIONS RULE: For `visual_demonstration` segments, cite ONLY an exact `visual_id` from ASSIGNED_VISUALS and explain clearly what the student should observe.
6. CHECKPOINT RULE: For `checkpoint` segments, populate `checkpoint` with a crisp conceptual, equation interpretation, or predict-the-result question, optional choices, `expected_answer`, and `explanation`.
7. NEVER output HTML tags, `<script>`, `<svg>`, or JavaScript."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _trim_excerpt(text: str, limit: int = _EVIDENCE_EXCERPT_LIMIT) -> str:
    compact = re.sub(r"\s+", " ", text).strip()
    if len(compact) <= limit:
        return compact
    return compact[: limit - 3].rstrip() + "..."


def _unit_to_citation(unit: DocumentEvidenceUnit) -> LectureEvidenceExcerpt:
    return LectureEvidenceExcerpt(
        evidence_id=unit.evidence_id,
        document_id=unit.document_id,
        page_number=unit.page_number,
        paragraph_index=unit.paragraph_index,
        section_id=unit.section_id,
        start_offset=unit.start_offset,
        end_offset=unit.end_offset,
        excerpt=_trim_excerpt(unit.text),
    )


def _unit_to_source_ref(unit: DocumentEvidenceUnit) -> SourceReference:
    return SourceReference(
        document_id=unit.document_id,
        page_number=unit.page_number,
        section_id=unit.section_id,
        quote_snippet=_trim_excerpt(unit.text, 220),
        evidence_id=unit.evidence_id,
        paragraph_index=unit.paragraph_index,
        start_offset=unit.start_offset,
        end_offset=unit.end_offset,
    )


class _TopicScopeContext:
    """Resolved target scope combining Knowledge Graph, Curriculum Lesson, Evidence, and Visuals."""

    def __init__(
        self,
        *,
        document: DocumentDetail,
        knowledge: DocumentKnowledgeResponse | None,
        topic: KnowledgeTopic | None,
        topic_title: str,
        subject: str,
        curriculum_id: str | None,
        lesson_id: str | None,
        lesson_title: str,
        prerequisites: list[str],
        learning_objectives: list[str],
        related_topics: list[KnowledgeTopic],
        concepts_by_id: dict[str, KnowledgeConcept],
        equations_by_id: dict[str, KnowledgeEquation],
        priority_pages: list[int],
        evidence_units: list[DocumentEvidenceUnit],
        evidence_by_id: dict[str, DocumentEvidenceUnit],
        visuals_by_id: dict[str, tuple[VisualComponentSpec, str | None]],
    ) -> None:
        self.document = document
        self.knowledge = knowledge
        self.topic = topic
        self.topic_title = topic_title
        self.subject = subject
        self.curriculum_id = curriculum_id
        self.lesson_id = lesson_id
        self.lesson_title = lesson_title
        self.prerequisites = prerequisites
        self.learning_objectives = learning_objectives
        self.related_topics = related_topics
        self.concepts_by_id = concepts_by_id
        self.equations_by_id = equations_by_id
        self.priority_pages = priority_pages
        self.evidence_units = evidence_units
        self.evidence_by_id = evidence_by_id
        self.visuals_by_id = visuals_by_id


class LectureGeneratorService:
    """Builds, checkpoints, validates, hydrates, and persists Day 13 structured AI Lectures."""

    def __init__(
        self,
        *,
        ai_provider: AIProvider,
        context_builder: DocumentContextBuilder,
        document_repository: DocumentRepository,
        lecture_repository: LectureRepository,
        evidence_repository: EvidenceRepository,
        knowledge_repository: KnowledgeRepository | None = None,
        curriculum_repository: CurriculumRepository | None = None,
        whiteboard_repository: WhiteboardRepository | None = None,
        lesson_repository: LessonRepository | None = None,
    ) -> None:
        self.ai_provider = ai_provider
        self.context_builder = context_builder
        self.document_repository = document_repository
        self.lecture_repository = lecture_repository
        self.evidence_repository = evidence_repository
        self.knowledge_repository = knowledge_repository
        self.curriculum_repository = curriculum_repository
        self.whiteboard_repository = whiteboard_repository
        self.lesson_repository = lesson_repository
        self._locks: dict[str, asyncio.Lock] = {}

    def _get_lock(self, lock_key: str) -> asyncio.Lock:
        lock = self._locks.get(lock_key)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[lock_key] = lock
        return lock

    # ------------------------------------------------------------------
    # Queries & progress updates
    # ------------------------------------------------------------------

    def list_document_lectures(self, document_id: str) -> list[LectureSummary]:
        if self.document_repository.get_document(document_id) is None:
            raise DocumentNotFoundError(document_id)
        return self.lecture_repository.list_for_document(document_id)

    def get_lecture_status(self, lecture_id: str) -> LectureGenerationStatusResponse:
        status = self.lecture_repository.get_status(lecture_id)
        if status is None:
            raise LectureNotFoundError(lecture_id)
        return status

    def get_lecture(self, lecture_id: str, *, reused_cached: bool = False) -> Lecture:
        lecture = self.lecture_repository.get_lecture(lecture_id, reused_cached=reused_cached)
        if lecture is None:
            raise LectureNotFoundError(lecture_id)
        return self._hydrate_lecture_runtime_assets(lecture)

    def list_sections(self, lecture_id: str) -> list[LectureSection]:
        return self.get_lecture(lecture_id).sections

    def list_segments(self, lecture_id: str) -> list[LectureSegment]:
        out: list[LectureSegment] = []
        for sec in self.get_lecture(lecture_id).sections:
            out.extend(sec.segments)
        return out

    def update_progress(
        self,
        lecture_id: str,
        payload: LectureProgressUpdateRequest,
    ) -> LectureProgress:
        updated = self.lecture_repository.update_progress(lecture_id, payload)
        if updated is None:
            raise LectureNotFoundError(lecture_id)
        return updated

    # ------------------------------------------------------------------
    # Generation & regeneration entrypoints
    # ------------------------------------------------------------------

    async def generate_lecture(self, request: LectureGenerateRequest) -> Lecture:
        sig = compute_lecture_request_signature(
            document_id=request.document_id,
            curriculum_id=request.curriculum_id,
            lesson_id=request.lesson_id,
            topic_id=request.topic_id,
            focus_prompt=request.focus_prompt,
        )
        lock = self._get_lock(f"{request.document_id}:{sig}")
        async with lock:
            return await self._generate_locked(
                request=request,
                request_signature=sig,
                replace_lecture_id=None,
            )

    async def regenerate_lecture(
        self,
        lecture_id: str,
        payload: LectureRegenerateRequest | None = None,
    ) -> Lecture:
        ctx_row = self.lecture_repository.get_lecture_request_context(lecture_id)
        if ctx_row is None:
            raise LectureNotFoundError(lecture_id)

        focus_prompt = payload.focus_prompt if (payload and payload.focus_prompt is not None) else ""
        replace_version = bool(payload.replace_version) if payload else False

        req = LectureGenerateRequest(
            document_id=str(ctx_row["document_id"]),
            curriculum_id=ctx_row["curriculum_id"],
            lesson_id=ctx_row["lesson_id"],
            topic_id=ctx_row["topic_id"],
            topic_title=str(ctx_row["topic_title"] or ""),
            focus_prompt=focus_prompt,
            resume=False,
            force_regenerate=True,
        )
        sig = (
            str(ctx_row["request_signature"])
            if not focus_prompt
            else compute_lecture_request_signature(
                document_id=req.document_id,
                curriculum_id=req.curriculum_id,
                lesson_id=req.lesson_id,
                topic_id=req.topic_id,
                focus_prompt=focus_prompt,
            )
        )
        lock = self._get_lock(f"{req.document_id}:{sig}")
        async with lock:
            return await self._generate_locked(
                request=req,
                request_signature=sig,
                replace_lecture_id=lecture_id if replace_version else None,
            )

    async def _generate_locked(
        self,
        *,
        request: LectureGenerateRequest,
        request_signature: str,
        replace_lecture_id: str | None,
    ) -> Lecture:
        t0 = time.perf_counter()
        document = self.document_repository.get_document(request.document_id)
        if document is None:
            raise DocumentNotFoundError(request.document_id)
        if not document.has_selectable_text or not any(
            p.has_meaningful_text and p.text.strip() for p in document.pages
        ):
            raise DocumentUnprocessableForLessonError(
                "This PDF does not have extracted selectable text yet for lecture generation."
            )

        scope = await self._resolve_scope_context(document=document, request=request)

        # Return cached completed lecture immediately unless regeneration requested
        existing_row = self.lecture_repository.find_latest_by_signature(
            document_id=request.document_id,
            request_signature=request_signature,
        )
        if (
            not request.force_regenerate
            and replace_lecture_id is None
            and existing_row is not None
            and str(existing_row["status"]) == "completed"
        ):
            cached = self.get_lecture(str(existing_row["id"]), reused_cached=True)
            return cached

        # Decide lecture ID & version cleanly (supporting resume or version retention)
        resumed_from_partial = False
        existing_outline: dict | None = None
        completed_section_map: dict[int, LectureSection] = {}

        if replace_lecture_id is not None:
            lecture_id = replace_lecture_id
            existing_info = self.lecture_repository.get_lecture_request_context(replace_lecture_id)
            version_number = int(existing_info["version_number"]) if existing_info else 1
            self.lecture_repository.reset_for_replace(lecture_id)
        elif (
            not request.force_regenerate
            and request.resume
            and existing_row is not None
            and str(existing_row["status"]) in {"partially_completed", "failed", "generating"}
        ):
            lecture_id = str(existing_row["id"])
            version_number = int(existing_row["version_number"] or 1)
            existing_outline = self.lecture_repository.get_outline_checkpoint(lecture_id)
            prior_lecture = self.lecture_repository.get_lecture(lecture_id)
            if prior_lecture is not None and existing_outline is not None:
                for sec in prior_lecture.sections:
                    completed_section_map[sec.order_index] = sec
                resumed_from_partial = len(completed_section_map) > 0
        else:
            prev_max = self.lecture_repository.get_max_version(
                document_id=request.document_id,
                request_signature=request_signature,
            )
            version_number = prev_max + 1
            lecture_id = stable_lecture_id(
                "lec",
                f"{request.document_id}:{request_signature}",
                f"v{version_number}",
            )

        self.lecture_repository.init_lecture_job(
            lecture_id=lecture_id,
            document_id=request.document_id,
            curriculum_id=scope.curriculum_id,
            lesson_id=scope.lesson_id,
            topic_id=scope.topic.id if scope.topic else request.topic_id,
            request_signature=request_signature,
            version_number=version_number,
            topic_title=scope.topic_title,
            title=f"{scope.topic_title} · Lecture",
            description=f"Structured lecture for {scope.topic_title}",
            subject=scope.subject,
            provider=self.ai_provider.provider_name,
            model=self.ai_provider.model_name,
            resumed_from_partial=resumed_from_partial,
            deactivate_prior=(replace_lecture_id is None),
        )

        last_model = self.ai_provider.model_name
        any_fallback = False

        try:
            # Stage 1: Lecture Outline Plan (or restore saved checkpoint)
            if existing_outline is not None:
                outline_draft = _DraftLectureOutline.model_validate(existing_outline)
            else:
                outline_draft, last_model, fb = await self._plan_outline(
                    scope=scope, focus_prompt=request.focus_prompt
                )
                any_fallback = any_fallback or fb
                self.lecture_repository.save_outline_checkpoint(
                    lecture_id=lecture_id,
                    title=outline_draft.title.strip(),
                    description=outline_draft.description.strip(),
                    subject=outline_draft.subject.strip() or scope.subject,
                    learning_objectives=(
                        outline_draft.learning_objectives or scope.learning_objectives
                    ),
                    prerequisites=outline_draft.prerequisites or scope.prerequisites,
                    outline=outline_draft.model_dump(),
                    total_sections=len(outline_draft.sections),
                    model=last_model,
                    fallback_used=any_fallback,
                )

            total_sections = len(outline_draft.sections)
            all_sections: list[LectureSection] = []

            # Stage 2: Section-by-Section Structured Generation with Per-Section Checkpoints
            for s_idx, planned_section in enumerate(outline_draft.sections):
                if s_idx in completed_section_map:
                    all_sections.append(completed_section_map[s_idx])
                    continue

                section, sec_model, sec_fb = await self._generate_section_with_validation(
                    lecture_id=lecture_id,
                    section_index=s_idx,
                    total_sections=total_sections,
                    planned_section=planned_section,
                    previous_section=all_sections[-1] if all_sections else None,
                    covered_headings=[
                        g.heading for sec in all_sections for g in sec.segments
                    ],
                    outline=outline_draft,
                    scope=scope,
                    focus_prompt=request.focus_prompt,
                )
                last_model = sec_model or last_model
                any_fallback = any_fallback or sec_fb
                all_sections.append(section)

                self.lecture_repository.save_section_with_segments(
                    section=section,
                    completed_sections=len(all_sections),
                    model=last_model,
                    fallback_used=any_fallback,
                )

            # Final structural & reference audit before marking completed
            total_duration_s = sum(sec.estimated_duration_seconds for sec in all_sections)
            total_duration_m = max(1, round(total_duration_s / 60))
            final_lecture = Lecture(
                id=lecture_id,
                document_id=document.document_id,
                document_title=document.metadata.title or document.filename,
                curriculum_id=scope.curriculum_id,
                lesson_id=scope.lesson_id,
                topic_id=scope.topic.id if scope.topic else request.topic_id,
                topic_title=scope.topic_title,
                title=outline_draft.title.strip(),
                description=outline_draft.description.strip(),
                subject=outline_draft.subject.strip() or scope.subject,
                version_number=version_number,
                is_active=True,
                learning_objectives=outline_draft.learning_objectives or scope.learning_objectives,
                prerequisites=outline_draft.prerequisites or scope.prerequisites,
                estimated_duration_minutes=total_duration_m,
                estimated_duration_seconds=max(60, total_duration_s),
                status="completed",
                key_takeaways=outline_draft.key_takeaways[:10],
                suggested_follow_ups=outline_draft.suggested_follow_ups[:6],
                sections=all_sections,
            )
            validate_lecture_references(
                final_lecture,
                page_count=document.page_count,
                valid_concept_ids=set(scope.concepts_by_id.keys()) if scope.concepts_by_id else None,
                valid_equation_ids=set(scope.equations_by_id.keys()) if scope.equations_by_id else None,
                valid_visual_ids=set(scope.visuals_by_id.keys()) if scope.visuals_by_id else None,
            )

            latency_ms = int((time.perf_counter() - t0) * 1000)
            self.lecture_repository.mark_lecture_completed(
                lecture_id=lecture_id,
                key_takeaways=final_lecture.key_takeaways,
                suggested_follow_ups=final_lecture.suggested_follow_ups,
                estimated_duration_seconds=final_lecture.estimated_duration_seconds,
                completed_sections=len(all_sections),
                total_sections=total_sections,
                model=last_model,
                fallback_used=any_fallback,
                latency_ms=latency_ms,
            )
            return self.get_lecture(lecture_id, reused_cached=False)

        except AppError as exc:
            self.lecture_repository.mark_lecture_failed(
                lecture_id=lecture_id,
                error_code=exc.code,
                error_detail=exc.detail,
            )
            raise
        except Exception as exc:
            self.lecture_repository.mark_lecture_failed(
                lecture_id=lecture_id,
                error_code="lecture_generation_error",
                error_detail=str(exc) or "Unexpected lecture generation error.",
            )
            raise

    # ------------------------------------------------------------------
    # Scope, Knowledge, Evidence, and Visual Resolution
    # ------------------------------------------------------------------

    async def _resolve_scope_context(
        self,
        *,
        document: DocumentDetail,
        request: LectureGenerateRequest,
    ) -> _TopicScopeContext:
        doc_id = document.document_id
        knowledge = (
            self.knowledge_repository.get_knowledge(doc_id, reused_cached=True)
            if self.knowledge_repository is not None
            else None
        )

        topics_by_id: dict[str, KnowledgeTopic] = {}
        concepts_by_id: dict[str, KnowledgeConcept] = {}
        equations_by_id: dict[str, KnowledgeEquation] = {}
        if knowledge is not None:
            for ch in knowledge.chapters:
                for t in ch.topics:
                    topics_by_id[t.id] = t
                    for c in t.key_concepts:
                        concepts_by_id[c.id] = c
                    for eq in t.equations:
                        equations_by_id[eq.id] = eq

        # Also support topic matching (e.g. if Curriculum Lesson ID contains multiple related topics
        # like Voltage-divider Bias problems pp.17-20 + worked solutions pp.50-54)
        requested_raw_tid = request.topic_id.split(":topic:")[-1] if request.topic_id else None
        selected_topic: KnowledgeTopic | None = (
            topics_by_id.get(requested_raw_tid) if requested_raw_tid else None
        )
        if request.topic_id and selected_topic is None and topics_by_id:
            # Allow matching if topic_id is from a Day 1/5 LessonPlan instead of KnowledgeGraph; only raise if unresolvable when curriculum topics exist
            if requested_raw_tid and requested_raw_tid.startswith("top_"):
                raise TopicNotFoundError(requested_raw_tid)

        # Resolve Curriculum Lesson context when present
        lesson_title = ""
        lesson_topics: list[KnowledgeTopic] = []
        prerequisites: list[str] = []
        learning_objectives: list[str] = []
        priority_pages: list[int] = []

        if request.curriculum_id and request.lesson_id and self.curriculum_repository is not None:
            detail = self.curriculum_repository.get_lesson_detail(
                curriculum_id=request.curriculum_id, lesson_id=request.lesson_id
            )
            if detail and detail.document_id == doc_id:
                les = detail.lesson
                lesson_title = les.title
                learning_objectives.extend(les.learning_objectives)
                priority_pages.extend(les.source_pages)
                for tid in les.topic_ids:
                    if tid in topics_by_id:
                        lesson_topics.append(topics_by_id[tid])
                for edge in les.prerequisites:
                    p_top = topics_by_id.get(edge.prerequisite_topic_id)
                    prerequisites.append(p_top.title if p_top else edge.prerequisite_topic_id)

        # Identify directly related sibling topics (e.g., VDB problems + VDB worked solutions in the same document!)
        related_topics: list[KnowledgeTopic] = []
        if selected_topic is not None:
            related_topics.append(selected_topic)
            norm_selected = re.sub(r"[^a-z0-9]+", " ", selected_topic.title.lower()).strip()
            for cand in topics_by_id.values():
                if cand.id == selected_topic.id:
                    continue
                norm_cand = re.sub(r"[^a-z0-9]+", " ", cand.title.lower()).strip()
                if norm_cand == norm_selected or (
                    len(norm_selected) >= 8 and (norm_selected in norm_cand or norm_cand in norm_selected)
                ):
                    related_topics.append(cand)
            if not prerequisites and knowledge is not None:
                for edge in knowledge.prerequisites:
                    if edge.source_topic_id == selected_topic.id and edge.prerequisite_topic_id in topics_by_id:
                        prerequisites.append(topics_by_id[edge.prerequisite_topic_id].title)
            if not learning_objectives:
                learning_objectives.extend(selected_topic.learning_objectives)
        elif lesson_topics:
            related_topics.extend(lesson_topics)
        else:
            related_topics.extend(list(topics_by_id.values())[:5])

        # Fallback Day 1/5 LessonPlan lookup when Day 6/7 isn't used
        fallback_topic_title = ""
        if request.lesson_id and self.lesson_repository is not None and not lesson_title:
            lp = self.lesson_repository.get_lesson(request.lesson_id)
            if lp and lp.document_id == doc_id:
                lesson_title = lp.subject
                if request.topic_id:
                    found_lt = next((t for t in lp.topics if t.id == request.topic_id), None)
                    if found_lt is not None:
                        fallback_topic_title = found_lt.title
                        priority_pages.extend(r.page_number for r in found_lt.source_refs)
                        learning_objectives.extend(o.description for o in found_lt.learning_objectives)
                        prerequisites.extend(found_lt.prerequisites)

        for rt in related_topics:
            priority_pages.extend(rt.source_pages)
            priority_pages.extend(range(rt.start_page, min(document.page_count, rt.end_page) + 1))

        # Deduplicate preserving order
        seen_pages: set[int] = set()
        dedup_priority_pages: list[int] = []
        for pg in priority_pages:
            if 1 <= pg <= document.page_count and pg not in seen_pages:
                seen_pages.add(pg)
                dedup_priority_pages.append(pg)

        resolved_topic_title = (
            request.topic_title.strip()
            or (selected_topic.title if selected_topic else "")
            or fallback_topic_title
            or lesson_title
            or document.metadata.title
            or document.filename
        )
        resolved_subject = (
            (knowledge.overview.subject if knowledge else "")
            or document.metadata.subject
            or lesson_title
            or "Technical Study"
        )

        # Ensure bounded relevant evidence via QuestionContext + priority topic pages
        retrieval_query = " ".join(
            p
            for p in [
                resolved_topic_title,
                request.focus_prompt,
                " ".join(rt.description for rt in related_topics[:3]),
                " ".join(c.name for rt in related_topics[:3] for c in rt.key_concepts[:4]),
            ]
            if p
        )
        q_ctx: QuestionContext = self.context_builder.build_question_context(
            document_id=doc_id,
            question=retrieval_query or resolved_topic_title,
            priority_pages=dedup_priority_pages,
            max_chars=20000,
            max_pages=10,
        )

        # Pull direct topic-page evidence units cleanly across ALL priority pages (pp. 4-5, 17-20, 50-54, etc.)
        ev_by_id: dict[str, DocumentEvidenceUnit] = {
            item.unit.evidence_id: item.unit for item in q_ctx.evidence_items
        }
        target_pages_set = set(dedup_priority_pages[:14]) | {s.page_number for s in q_ctx.pages_included}
        target_pages_for_ev = sorted(target_pages_set)
        all_doc_units = self.evidence_repository.list_evidence(doc_id, limit=5000)

        # Pick up to 6 richest units per priority page so no page gets starved behind earlier pages
        by_page: dict[int, list[DocumentEvidenceUnit]] = {}
        for u in all_doc_units:
            if u.page_number in target_pages_set:
                by_page.setdefault(u.page_number, []).append(u)
        for pg, pg_units in by_page.items():
            ranked_pg = sorted(pg_units, key=lambda x: (-min(len(x.text), 500), x.paragraph_index))
            for u in ranked_pg[:6]:
                ev_by_id.setdefault(u.evidence_id, u)

        # Keep balanced sorted list across priority pages
        evidence_units = sorted(
            ev_by_id.values(),
            key=lambda u: (0 if u.page_number in seen_pages else 1, u.page_number, u.paragraph_index),
        )[:84]
        bounded_ev_by_id = {u.evidence_id: u for u in evidence_units}
        # Also allow lookup against ALL persisted units of this doc for strict page/ID verification
        full_ev_by_id = {u.evidence_id: u for u in all_doc_units} if all_doc_units else bounded_ev_by_id

        # Resolve Day 12 visual components deterministically from persisted scenes, BJT schematic builder, or Day 6 knowledge
        visuals_by_id = self._resolve_available_visuals(
            document=document,
            knowledge=knowledge,
            topic=selected_topic,
            topic_title=resolved_topic_title,
        )

        return _TopicScopeContext(
            document=document,
            knowledge=knowledge,
            topic=selected_topic,
            topic_title=resolved_topic_title,
            subject=resolved_subject,
            curriculum_id=request.curriculum_id,
            lesson_id=request.lesson_id,
            lesson_title=lesson_title,
            prerequisites=list(dict.fromkeys(prerequisites))[:10],
            learning_objectives=list(dict.fromkeys(learning_objectives))[:10],
            related_topics=related_topics,
            concepts_by_id=concepts_by_id,
            equations_by_id=equations_by_id,
            priority_pages=target_pages_for_ev or [p.page_number for p in document.pages[:4]],
            evidence_units=evidence_units,
            evidence_by_id=full_ev_by_id,
            visuals_by_id=visuals_by_id,
        )

    def _resolve_available_visuals(
        self,
        *,
        document: DocumentDetail,
        knowledge: DocumentKnowledgeResponse | None,
        topic: KnowledgeTopic | None,
        topic_title: str,
    ) -> dict[str, tuple[VisualComponentSpec, str | None]]:
        """Discover persisted Day 12 visuals without triggering extra LLM calls."""
        visuals: dict[str, tuple[VisualComponentSpec, str | None]] = {}
        document_id = document.document_id
        preferred_scene_id: str | None = None

        if self.whiteboard_repository is not None:
            scenes = self.whiteboard_repository.list_for_document(document_id)
            for sc in scenes:
                if sc.topic_id and topic and (sc.topic_id == topic.id or sc.topic_id.endswith(f":{topic.id}")):
                    preferred_scene_id = preferred_scene_id or sc.id
                if sc.rich_visuals:
                    for rv in sc.rich_visuals:
                        visuals.setdefault(rv.id, (rv, sc.id))

        # Deterministic BJT Voltage-Divider schematic + stability plot + flowchart when document is BJT
        haystack = normalize_for_search(
            f"{topic_title} {document.metadata.title} {document.filename}"
        ).lower()
        is_bjt_vdb = (
            "bjt" in haystack or "transistor" in haystack or "voltage-divider" in haystack or "voltage divider" in haystack
        )
        if is_bjt_vdb and "vis_bjt_vdb_circuit" not in visuals and document.page_count >= 17:
            p5_units = self.evidence_repository.list_evidence(document_id, page_number=5, limit=50)
            p17_units = self.evidence_repository.list_evidence(document_id, page_number=17, limit=50)
            refs_p5 = [_unit_to_source_ref(u) for u in p5_units[:2]] or [SourceReference(document_id=document_id, page_number=5)]
            refs_p17 = [_unit_to_source_ref(u) for u in p17_units[:2]] or [SourceReference(document_id=document_id, page_number=17)]
            for spec in build_bjt_voltage_divider_rich_visuals(
                document_id=document_id, refs_p5=refs_p5, refs_p17=refs_p17
            ):
                visuals.setdefault(spec.id, (spec, preferred_scene_id))

        # Deterministic Day 6 Concept Map fallback visual when Knowledge Graph exists
        if knowledge is not None and knowledge.chapters and "vis_kg_concept_map" not in visuals:
            topics_flat = [t for ch in knowledge.chapters for t in ch.topics]
            chosen_topics = topics_flat[:10]
            if len(chosen_topics) >= 2:
                nodes = [
                    ConceptMapNode(
                        id=t.id,
                        label=t.title,
                        group="topic",
                        topic_id=t.id,
                        source_pages=t.source_pages[:4],
                        equation_latex=t.equations[0].latex if t.equations else "",
                        highlighted=bool(topic and t.id == topic.id),
                    )
                    for t in chosen_topics
                ]
                chosen_ids = {n.id for n in nodes}
                edges = [
                    ConceptMapEdge(
                        id=f"edge_{idx}",
                        from_id=e.prerequisite_topic_id,
                        to_id=e.source_topic_id,
                        label="prerequisite for",
                        directed=True,
                    )
                    for idx, e in enumerate(knowledge.prerequisites)
                    if e.prerequisite_topic_id in chosen_ids and e.source_topic_id in chosen_ids
                ]
                if not edges and len(nodes) >= 2:
                    edges = [
                        ConceptMapEdge(
                            id=f"seq_{idx}",
                            from_id=nodes[idx].id,
                            to_id=nodes[idx + 1].id,
                            label="leads to",
                            directed=True,
                        )
                        for idx in range(len(nodes) - 1)
                    ]
                cmap_spec = VisualComponentSpec(
                    id="vis_kg_concept_map",
                    visual_type="concept_map",
                    title=f"{topic_title} · Concept Relationships",
                    description="Interactive concept relationship map built from persisted Day 6 Knowledge Graph entities.",
                    grounding_mode="source_derived",
                    accessible_description=f"Concept map covering {len(nodes)} document topics.",
                    source_refs=[
                        SourceReference(document_id=document_id, page_number=p)
                        for t in chosen_topics[:3]
                        for p in t.source_pages[:1]
                        if 1 <= p <= document.page_count
                    ]
                    or [SourceReference(document_id=document_id, page_number=1)],
                    payload=ConceptMapPayload(
                        kind="concept_map",
                        layout="hierarchical",
                        nodes=nodes,
                        edges=edges,
                    ),
                )
                visuals.setdefault(cmap_spec.id, (cmap_spec, preferred_scene_id))

        return visuals

    def _hydrate_lecture_runtime_assets(self, lecture: Lecture) -> Lecture:
        """Attach validated visual_spec + full evidence excerpts onto persisted lecture segments."""
        doc = self.document_repository.get_document(lecture.document_id)
        doc_units = self.evidence_repository.list_evidence(lecture.document_id, limit=5000)
        ev_by_id = {u.evidence_id: u for u in doc_units}

        visuals: dict[str, tuple[VisualComponentSpec, str | None]] = {}
        needs_visual_lookup = any(
            seg.visual_demonstration is not None and seg.visual_demonstration.visual_spec is None
            for sec in lecture.sections
            for seg in sec.segments
        )
        if needs_visual_lookup and doc is not None:
            knowledge = (
                self.knowledge_repository.get_knowledge(lecture.document_id, reused_cached=True)
                if self.knowledge_repository is not None
                else None
            )
            visuals = self._resolve_available_visuals(
                document=doc,
                knowledge=knowledge,
                topic=None,
                topic_title=lecture.topic_title,
            )

        for sec in lecture.sections:
            for seg in sec.segments:
                # Hydrate verbatim PDF evidence excerpts for clickable source inspection
                excerpts: list[LectureEvidenceExcerpt] = []
                seen_eid: set[str] = set()
                all_refs = [*seg.source_refs]
                if seg.worked_example:
                    all_refs.extend(seg.worked_example.source_refs)
                for eq in seg.equations:
                    all_refs.extend(eq.source_refs)
                for ds in seg.derivation_steps:
                    all_refs.extend(ds.source_refs)
                if seg.checkpoint:
                    all_refs.extend(seg.checkpoint.source_refs)
                for ref in all_refs:
                    if ref.evidence_id and ref.evidence_id not in seen_eid and ref.evidence_id in ev_by_id:
                        seen_eid.add(ref.evidence_id)
                        excerpts.append(_unit_to_citation(ev_by_id[ref.evidence_id]))
                seg.evidence_excerpts = excerpts

                if seg.visual_demonstration is not None:
                    vid = seg.visual_demonstration.visual_id
                    if seg.visual_demonstration.visual_spec is None and vid in visuals:
                        spec, scene_id = visuals[vid]
                        seg.visual_demonstration.visual_spec = spec
                        if not seg.visual_demonstration.whiteboard_scene_id:
                            seg.visual_demonstration.whiteboard_scene_id = scene_id

        if doc is not None and not lecture.document_title:
            lecture.document_title = doc.metadata.title or doc.filename
        return lecture

    # ------------------------------------------------------------------
    # Stage 1: Lecture Outline
    # ------------------------------------------------------------------

    async def _plan_outline(
        self,
        *,
        scope: _TopicScopeContext,
        focus_prompt: str,
    ) -> tuple[_DraftLectureOutline, str, bool]:
        base_prompt = self._build_outline_prompt(scope=scope, focus_prompt=focus_prompt)
        last_err = ""
        last_model = self.ai_provider.model_name
        any_fallback = False

        for attempt in range(2):
            prompt = (
                base_prompt
                if attempt == 0
                else (
                    f"{base_prompt}\n\nVALIDATION CORRECTION REQUIRED:\n"
                    f"Your previous outline failed validation: {last_err}\n"
                    "Produce 3 to 6 non-empty sections, use ONLY IDs from AVAILABLE_VISUALS / AVAILABLE_CONCEPTS / "
                    "AVAILABLE_EQUATIONS, and keep page numbers within range."
                )
            )
            res = await self.ai_provider.generate_structured(
                system_prompt=_OUTLINE_SYSTEM_PROMPT,
                user_prompt=prompt,
                response_model=_DraftLectureOutline,
                temperature=0.2,
                max_output_tokens=8192,
            )
            last_model = res.usage.model or last_model
            any_fallback = any_fallback or res.usage.fallback_used
            try:
                self._validate_outline(res.parsed, scope=scope)
                return res.parsed, last_model, any_fallback
            except AIInvalidResponseError as exc:
                last_err = exc.detail
                if attempt == 1:
                    raise

        raise AIInvalidResponseError(last_err or "Failed to plan valid lecture outline.")

    @staticmethod
    def _validate_outline(draft: _DraftLectureOutline, *, scope: _TopicScopeContext) -> None:
        if not draft.title.strip() or not draft.description.strip():
            raise AIInvalidResponseError("Lecture outline is missing title or description.")
        assert_safe_text(draft.title, "outline.title")
        assert_safe_text(draft.description, "outline.description")
        assert_safe_text(draft.subject, "outline.subject")
        assert_safe_strings(draft.learning_objectives, "outline.learning_objectives")
        assert_safe_strings(draft.prerequisites, "outline.prerequisites")
        assert_safe_strings(draft.key_takeaways, "outline.key_takeaways")
        assert_safe_strings(draft.suggested_follow_ups, "outline.suggested_follow_ups")

        if not draft.sections or len(draft.sections) > 8:
            raise AIInvalidResponseError(
                f"Lecture outline must contain between 1 and 8 sections (got {len(draft.sections)})."
            )

        for idx, sec in enumerate(draft.sections):
            if not sec.title.strip():
                raise AIInvalidResponseError(f"Planned lecture section {idx + 1} has empty title.")
            assert_safe_text(sec.title, f"outline.sections[{idx}].title")
            assert_safe_text(sec.description, f"outline.sections[{idx}].description")
            for pg in sec.target_pages:
                if pg < 1 or pg > scope.document.page_count:
                    raise AIInvalidResponseError(
                        f"Planned section '{sec.title}' referenced out-of-range page {pg}."
                    )
            for vid in sec.target_visual_ids:
                if vid not in scope.visuals_by_id:
                    raise AIInvalidResponseError(
                        f"Planned section '{sec.title}' referenced unknown visual_id '{vid}'."
                    )

    @staticmethod
    def _build_outline_prompt(*, scope: _TopicScopeContext, focus_prompt: str) -> str:
        topics_desc = "\n".join(
            f"- {t.id}: {t.title} (pp. {t.start_page}-{t.end_page}) — {t.description}"
            for t in scope.related_topics[:6]
        )
        concepts_desc = "\n".join(
            f"- {c.id}: {c.name} — {c.definition[:140]}"
            for t in scope.related_topics[:6]
            for c in t.key_concepts[:6]
        )
        eqs_desc = "\n".join(
            f"- {eq.id}: {eq.name} | LaTeX: {eq.latex} (pp. {eq.source_pages})"
            for t in scope.related_topics[:6]
            for eq in t.equations[:6]
        )
        examples_desc = "\n".join(
            f"- {ex} (from {t.title}, pp. {t.start_page}-{t.end_page})"
            for t in scope.related_topics[:6]
            for ex in t.worked_examples[:4]
        )
        visuals_desc = (
            "\n".join(
                f"- {vid} ({spec.visual_type}): {spec.title}"
                for vid, (spec, _) in scope.visuals_by_id.items()
            )
            or "- None"
        )
        # Balanced per-page evidence sampling so later solution pages (e.g. pp.17, 51, 52) appear cleanly
        per_page_picks: list[DocumentEvidenceUnit] = []
        seen_pg_counts: dict[int, int] = {}
        for u in sorted(scope.evidence_units, key=lambda x: (-len(x.text), x.page_number)):
            cnt = seen_pg_counts.get(u.page_number, 0)
            if cnt < 2:
                per_page_picks.append(u)
                seen_pg_counts[u.page_number] = cnt + 1
            if len(per_page_picks) >= 24:
                break
        per_page_picks.sort(key=lambda u: (u.page_number, u.paragraph_index))
        ev_preview = "\n".join(
            f"- {u.evidence_id} (p.{u.page_number}): {_trim_excerpt(u.text, 180)}"
            for u in per_page_picks
        )
        visual_instruction = (
            "Assign at least one visual_id from AVAILABLE_VISUALS into section.target_visual_ids "
            "where a schematic, plot, flowchart, or concept map helps understanding."
            if scope.visuals_by_id
            else ""
        )
        return (
            f"DOCUMENT: {scope.document.metadata.title or scope.document.filename} ({scope.document.page_count} pages)\n"
            f"SUBJECT: {scope.subject}\n"
            f"LECTURE TOPIC: {scope.topic_title}\n"
            f"LEARNER FOCUS: {focus_prompt or 'Comprehensive university-grade teaching session'}\n"
            f"PREREQUISITES: {', '.join(scope.prerequisites) or 'None specified'}\n\n"
            f"KNOWLEDGE TOPICS:\n{topics_desc or '- General document coverage'}\n\n"
            f"AVAILABLE_CONCEPTS:\n{concepts_desc or '- None listed'}\n\n"
            f"AVAILABLE_EQUATIONS:\n{eqs_desc or '- None listed'}\n\n"
            f"WORKED_EXAMPLES_CATALOG:\n{examples_desc or '- See KEY_EVIDENCE_PREVIEW'}\n\n"
            f"AVAILABLE_VISUALS:\n{visuals_desc}\n\n"
            f"KEY_EVIDENCE_PREVIEW:\n{ev_preview}\n\n"
            f"{visual_instruction}\n"
            "Return JSON matching `_DraftLectureOutline`."
        )

    # ------------------------------------------------------------------
    # Stage 2: Batched Section Generation + Citation/Equation/Visual Verification
    # ------------------------------------------------------------------

    async def _generate_section_with_validation(
        self,
        *,
        lecture_id: str,
        section_index: int,
        total_sections: int,
        planned_section: _DraftPlannedSection,
        previous_section: LectureSection | None,
        covered_headings: Sequence[str] = (),
        outline: _DraftLectureOutline,
        scope: _TopicScopeContext,
        focus_prompt: str,
    ) -> tuple[LectureSection, str, bool]:
        section_id = stable_lecture_id("lsec", lecture_id, f"s{section_index}")
        base_prompt = self._build_section_prompt(
            section_index=section_index,
            total_sections=total_sections,
            planned_section=planned_section,
            previous_section=previous_section,
            covered_headings=covered_headings,
            outline=outline,
            scope=scope,
            focus_prompt=focus_prompt,
        )

        last_err = ""
        last_model = self.ai_provider.model_name
        any_fallback = False

        for attempt in range(2):
            prompt = (
                base_prompt
                if attempt == 0
                else (
                    f"{base_prompt}\n\nVALIDATION CORRECTION REQUIRED:\n"
                    f"Previous draft failed strict verification: {last_err}\n"
                    "Fix the exact error: cite ONLY valid `evidence_id` values from PROVIDED_EVIDENCE, "
                    "keep page_numbers inside [1..page_count], provide valid payload fields for "
                    "`worked_example` / `checkpoint` / `derivation_steps` / `visual_demonstration`, "
                    "and reference ONLY `visual_id` values from ASSIGNED_VISUALS."
                )
            )
            res = await self.ai_provider.generate_structured(
                system_prompt=_SECTION_SYSTEM_PROMPT,
                user_prompt=prompt,
                response_model=_DraftLectureSectionContent,
                temperature=0.2,
                max_output_tokens=12288,
            )
            last_model = res.usage.model or last_model
            any_fallback = any_fallback or res.usage.fallback_used
            try:
                section = self._validate_and_hydrate_section(
                    lecture_id=lecture_id,
                    section_id=section_id,
                    section_index=section_index,
                    planned_section=planned_section,
                    draft=res.parsed,
                    scope=scope,
                )
                return section, last_model, any_fallback
            except AIInvalidResponseError as exc:
                last_err = exc.detail
                if attempt == 1:
                    raise

        raise AIInvalidResponseError(last_err or "Failed to generate valid lecture section.")

    def _build_section_prompt(
        self,
        *,
        section_index: int,
        total_sections: int,
        planned_section: _DraftPlannedSection,
        previous_section: LectureSection | None,
        covered_headings: Sequence[str],
        outline: _DraftLectureOutline,
        scope: _TopicScopeContext,
        focus_prompt: str,
    ) -> str:
        section_pages = set(planned_section.target_pages or scope.priority_pages)
        prioritized_units = [u for u in scope.evidence_units if u.page_number in section_pages]
        if len(prioritized_units) < 10:
            extras = [u for u in scope.evidence_units if u.page_number not in section_pages]
            prioritized_units.extend(extras[: max(0, 18 - len(prioritized_units))])
        prioritized_units = prioritized_units[:28]

        ev_block = "\n".join(
            f"[EVIDENCE id={u.evidence_id} page={u.page_number}]: {u.text}"
            for u in prioritized_units
        )
        avail_pages = sorted({u.page_number for u in prioritized_units} | (section_pages & set(range(1, scope.document.page_count + 1))))

        assigned_visuals = [
            f"- {vid} ({scope.visuals_by_id[vid][0].visual_type}): {scope.visuals_by_id[vid][0].title}"
            for vid in planned_section.target_visual_ids
            if vid in scope.visuals_by_id
        ]
        if not assigned_visuals:
            assigned_visuals = [
                f"- {vid} ({spec.visual_type}): {spec.title}"
                for vid, (spec, _) in list(scope.visuals_by_id.items())[:3]
            ]

        eq_lines = []
        for eq in scope.equations_by_id.values():
            vars_str = ", ".join(
                f"{v.symbol} ({v.name}{f', {v.unit}' if v.unit else ''})"
                for v in eq.variables
            )
            eq_lines.append(
                f"- {eq.id}: {eq.name} | LaTeX: `{eq.latex}` | pp.{eq.source_pages}"
                + (f" | Vars: {vars_str}" if vars_str else "")
            )

        concept_lines = [
            f"- {c.id}: {c.name} — {c.definition[:160]}"
            for c in list(scope.concepts_by_id.values())[:20]
        ]

        prev_summary = (
            f"PREVIOUS SECTION ({previous_section.order_index}/{total_sections}): {previous_section.title} "
            f"(last segment: {previous_section.segments[-1].heading if previous_section.segments else ''})"
            if previous_section
            else "OPENING SECTION: First chapter of the lecture."
        )
        avoid_dup = (
            f"DO NOT REPEAT PREVIOUS HEADINGS: {', '.join(list(covered_headings)[-12:])}"
            if covered_headings
            else ""
        )
        visual_req = (
            "IMPORTANT: This section has ASSIGNED_VISUALS — include a `visual_demonstration` segment using one of those exact visual_id values."
            if planned_section.target_visual_ids
            else ""
        )

        return (
            f"LECTURE: {outline.title} ({scope.subject})\n"
            f"SECTION {section_index + 1} OF {total_sections}: {planned_section.title}\n"
            f"GOAL: {planned_section.description}\n"
            f"SUGGESTED SEGMENT TYPES: {', '.join(planned_section.focus_segment_types) or 'explanation, equation, checkpoint'}\n"
            f"FOCUS: {focus_prompt or 'Rigorous classroom explanation grounded in PDF evidence'}\n"
            f"{prev_summary}\n"
            f"{avoid_dup}\n"
            f"{visual_req}\n\n"
            f"AVAILABLE_PAGES: {avail_pages}\n"
            f"ASSIGNED_VISUALS:\n{chr(10).join(assigned_visuals) or '- None'}\n\n"
            f"CATALOG_EQUATIONS:\n{chr(10).join(eq_lines[:15]) or '- None'}\n\n"
            f"CATALOG_CONCEPTS:\n{chr(10).join(concept_lines) or '- None'}\n\n"
            f"PROVIDED_EVIDENCE:\n{ev_block}\n\n"
            "Generate 2 to 4 pedagogically distinct `segments` inside `_DraftLectureSectionContent`."
        )

    def _validate_and_hydrate_section(
        self,
        *,
        lecture_id: str,
        section_id: str,
        section_index: int,
        planned_section: _DraftPlannedSection,
        draft: _DraftLectureSectionContent,
        scope: _TopicScopeContext,
    ) -> LectureSection:
        if not draft.segments:
            raise AIInvalidResponseError(
                f"Generated lecture section '{planned_section.title}' returned zero teaching segments."
            )

        hydrated_segments: list[LectureSegment] = []
        section_refs_map: dict[tuple[int, str], SourceReference] = {}

        def resolve_refs(
            *,
            evidence_ids: Sequence[str],
            page_numbers: Sequence[int],
            field_ctx: str,
        ) -> list[SourceReference]:
            refs: list[SourceReference] = []
            seen_keys: set[tuple[int, str]] = set()
            for eid in evidence_ids:
                unit = scope.evidence_by_id.get(eid)
                if unit is None or unit.document_id != scope.document.document_id:
                    raise AIInvalidResponseError(
                        f"{field_ctx} cited unknown or cross-document evidence_id '{eid}'."
                    )
                key = (unit.page_number, unit.evidence_id)
                if key not in seen_keys:
                    seen_keys.add(key)
                    ref = _unit_to_source_ref(unit)
                    refs.append(ref)
                    section_refs_map.setdefault(key, ref)

            covered_pages = {r.page_number for r in refs}
            for pg in page_numbers:
                if pg < 1 or pg > scope.document.page_count:
                    raise AIInvalidResponseError(
                        f"{field_ctx} cited invalid page_number={pg} (document has {scope.document.page_count} pages)."
                    )
                if pg not in covered_pages:
                    key = (pg, "")
                    if key not in seen_keys:
                        seen_keys.add(key)
                        ref = SourceReference(document_id=scope.document.document_id, page_number=pg)
                        refs.append(ref)
                        section_refs_map.setdefault(key, ref)
            return refs

        for seg_idx, raw_seg in enumerate(draft.segments):
            seg_id = stable_lecture_id("seg", section_id, f"g{seg_idx}")
            if not raw_seg.heading.strip() or not raw_seg.body.strip():
                raise AIInvalidResponseError(
                    f"Segment {seg_idx + 1} in '{planned_section.title}' is missing heading or body."
                )

            seg_refs = resolve_refs(
                evidence_ids=raw_seg.evidence_ids,
                page_numbers=raw_seg.page_numbers,
                field_ctx=f"segment '{raw_seg.heading}'",
            )

            # Verify related concept/equation IDs against Day 6 catalog
            valid_cids = [cid for cid in raw_seg.related_concept_ids if cid in scope.concepts_by_id]
            for cid in raw_seg.related_concept_ids:
                if scope.concepts_by_id and cid not in scope.concepts_by_id:
                    raise AIInvalidResponseError(
                        f"Segment '{raw_seg.heading}' referenced unknown concept_id '{cid}'."
                    )
            valid_eqids = [eid for eid in raw_seg.related_equation_ids if eid in scope.equations_by_id]
            for eid in raw_seg.related_equation_ids:
                if scope.equations_by_id and eid not in scope.equations_by_id:
                    raise AIInvalidResponseError(
                        f"Segment '{raw_seg.heading}' referenced unknown equation_id '{eid}'."
                    )

            # Verify & hydrate equations
            eq_blocks: list[LectureEquationBlock] = []
            for eq_idx, raw_eq in enumerate(raw_seg.equations):
                assert_safe_latex(raw_eq.latex, f"segment[{seg_idx}].equations[{eq_idx}].latex")
                eq_refs = resolve_refs(
                    evidence_ids=raw_eq.evidence_ids,
                    page_numbers=raw_eq.page_numbers,
                    field_ctx=f"equation '{raw_eq.label}'",
                )
                matched_kg_eq = scope.equations_by_id.get(raw_eq.equation_id or "") if raw_eq.equation_id else None
                if raw_eq.equation_id and scope.equations_by_id and matched_kg_eq is None:
                    raise AIInvalidResponseError(
                        f"Equation '{raw_eq.label}' referenced unknown equation_id '{raw_eq.equation_id}'."
                    )
                vars_list = (
                    [
                        KnowledgeVariable(
                            symbol=v.symbol,
                            name=v.name,
                            meaning=v.meaning,
                            unit=v.unit,
                        )
                        for v in raw_eq.variables
                    ]
                    if raw_eq.variables
                    else (list(matched_kg_eq.variables) if matched_kg_eq else [])
                )
                if matched_kg_eq is not None and matched_kg_eq.id not in valid_eqids:
                    valid_eqids.append(matched_kg_eq.id)
                if not eq_refs and matched_kg_eq is not None:
                    eq_refs = [
                        SourceReference(document_id=scope.document.document_id, page_number=p)
                        for p in matched_kg_eq.source_pages
                        if 1 <= p <= scope.document.page_count
                    ]
                eq_blocks.append(
                    LectureEquationBlock(
                        equation_id=matched_kg_eq.id if matched_kg_eq else None,
                        number=raw_eq.number or f"({len(eq_blocks) + 1})",
                        label=raw_eq.label.strip(),
                        latex=raw_eq.latex.strip(),
                        assumptions=raw_eq.assumptions,
                        variables=vars_list,
                        interpretation=raw_eq.interpretation.strip(),
                        source_refs=eq_refs or seg_refs,
                    )
                )

            # Verify & hydrate ordered derivation steps
            deriv_steps: list[LectureDerivationStep] = []
            for d_idx, raw_ds in enumerate(raw_seg.derivation_steps):
                if raw_ds.latex:
                    assert_safe_latex(raw_ds.latex, f"derivation[{d_idx}].latex")
                ds_refs = resolve_refs(
                    evidence_ids=raw_ds.evidence_ids,
                    page_numbers=raw_ds.page_numbers,
                    field_ctx=f"derivation step '{raw_ds.title}'",
                )
                deriv_steps.append(
                    LectureDerivationStep(
                        step_number=d_idx + 1,
                        title=raw_ds.title.strip(),
                        latex=raw_ds.latex.strip() if raw_ds.latex else None,
                        explanation=raw_ds.explanation.strip(),
                        transformation_or_assumption=raw_ds.transformation_or_assumption.strip(),
                        source_refs=ds_refs or seg_refs,
                    )
                )

            # Verify worked example
            worked_ex: LectureWorkedExample | None = None
            if raw_seg.worked_example is not None:
                we = raw_seg.worked_example
                we_refs = resolve_refs(
                    evidence_ids=we.evidence_ids,
                    page_numbers=we.page_numbers,
                    field_ctx=f"worked example '{we.title}'",
                )
                if not we.solution_steps:
                    raise AIInvalidResponseError(
                        f"Worked example '{we.title}' must contain non-empty solution_steps."
                    )
                if not we.is_illustrative and not we_refs and not seg_refs:
                    we.is_illustrative = True
                worked_ex = LectureWorkedExample(
                    title=we.title.strip(),
                    problem_statement=we.problem_statement.strip(),
                    is_illustrative=bool(we.is_illustrative),
                    solution_steps=[s.strip() for s in we.solution_steps if s.strip()],
                    final_result=we.final_result.strip(),
                    takeaway=we.takeaway.strip(),
                    source_refs=we_refs or (seg_refs if not we.is_illustrative else []),
                )
            elif raw_seg.segment_type == "worked_example":
                raise AIInvalidResponseError(
                    f"Segment '{raw_seg.heading}' has segment_type='worked_example' without worked_example payload."
                )

            # Verify Day 12 visual demonstration link
            visual_demo: LectureVisualDemonstration | None = None
            resolved_visual_id: str | None = None
            if raw_seg.visual_demonstration is not None:
                vd = raw_seg.visual_demonstration
                if vd.visual_id not in scope.visuals_by_id:
                    raise AIInvalidResponseError(
                        f"Visual demonstration in '{raw_seg.heading}' referenced unknown visual_id '{vd.visual_id}'."
                    )
                spec, scene_id = scope.visuals_by_id[vd.visual_id]
                vd_refs = resolve_refs(
                    evidence_ids=vd.evidence_ids,
                    page_numbers=vd.page_numbers,
                    field_ctx=f"visual demo '{vd.visual_id}'",
                )
                resolved_visual_id = spec.id
                visual_demo = LectureVisualDemonstration(
                    visual_id=spec.id,
                    visual_type=spec.visual_type,
                    title=spec.title,
                    what_to_observe=vd.what_to_observe.strip(),
                    key_points=[k.strip() for k in vd.key_points if k.strip()],
                    whiteboard_scene_id=scene_id,
                    visual_spec=spec,
                    source_refs=vd_refs or list(spec.source_refs) or seg_refs,
                )
            elif raw_seg.segment_type == "visual_demonstration":
                raise AIInvalidResponseError(
                    f"Segment '{raw_seg.heading}' has segment_type='visual_demonstration' without visual_demonstration payload."
                )

            # Verify teaching checkpoint
            checkpoint_data: LectureCheckpointData | None = None
            if raw_seg.checkpoint is not None:
                cp = raw_seg.checkpoint
                cp_refs = resolve_refs(
                    evidence_ids=cp.evidence_ids,
                    page_numbers=cp.page_numbers,
                    field_ctx=f"checkpoint '{raw_seg.heading}'",
                )
                checkpoint_data = LectureCheckpointData(
                    checkpoint_id=stable_lecture_id("lcp", seg_id, "cp"),
                    prompt_type=cp.prompt_type,
                    question=cp.question.strip(),
                    choices=[c.strip() for c in cp.choices if c.strip()],
                    expected_answer=cp.expected_answer.strip(),
                    explanation=cp.explanation.strip(),
                    hint=cp.hint.strip(),
                    source_refs=cp_refs or seg_refs,
                )
            elif raw_seg.segment_type == "checkpoint":
                raise AIInvalidResponseError(
                    f"Segment '{raw_seg.heading}' has segment_type='checkpoint' without checkpoint payload."
                )

            if raw_seg.segment_type == "derivation" and not deriv_steps and not eq_blocks:
                raise AIInvalidResponseError(
                    f"Derivation segment '{raw_seg.heading}' must include ordered derivation_steps or equations."
                )
            if raw_seg.segment_type == "equation" and not eq_blocks:
                raise AIInvalidResponseError(
                    f"Equation segment '{raw_seg.heading}' must populate at least one structured entry in `equations`."
                )

            # Aggregate segment-level verified refs & excerpts
            combined_refs_by_key: dict[tuple[int, str], SourceReference] = {}
            for ref in [
                *seg_refs,
                *(r for eq in eq_blocks for r in eq.source_refs),
                *(r for ds in deriv_steps for r in ds.source_refs),
                *(worked_ex.source_refs if worked_ex and not worked_ex.is_illustrative else []),
                *(visual_demo.source_refs if visual_demo else []),
                *(checkpoint_data.source_refs if checkpoint_data else []),
            ]:
                combined_refs_by_key.setdefault((ref.page_number, ref.evidence_id or ""), ref)
            final_seg_refs = list(combined_refs_by_key.values())

            final_grounding: LectureGroundingStatus = raw_seg.grounding_status
            grounding_note = raw_seg.grounding_note.strip()
            if final_grounding in {"directly_supported", "derived"} and not final_seg_refs:
                final_grounding = "supplementary"
                grounding_note = (
                    grounding_note
                    or "No verified PDF citation backed this explanation; labeled as supplementary explanation."
                )

            excerpts: list[LectureEvidenceExcerpt] = []
            seen_ev_ids: set[str] = set()
            for r in final_seg_refs:
                if r.evidence_id and r.evidence_id not in seen_ev_ids and r.evidence_id in scope.evidence_by_id:
                    seen_ev_ids.add(r.evidence_id)
                    excerpts.append(_unit_to_citation(scope.evidence_by_id[r.evidence_id]))

            dur_s = max(20, min(1800, int(raw_seg.estimated_duration_seconds or 90)))
            hydrated_segments.append(
                LectureSegment(
                    id=seg_id,
                    section_id=section_id,
                    lecture_id=lecture_id,
                    order_index=seg_idx,
                    segment_type=raw_seg.segment_type,
                    heading=raw_seg.heading.strip(),
                    body=raw_seg.body.strip(),
                    key_points=[k.strip() for k in raw_seg.key_points if k.strip()],
                    common_misunderstandings=[m.strip() for m in raw_seg.common_misunderstandings if m.strip()],
                    derivation_steps=deriv_steps,
                    equations=eq_blocks,
                    worked_example=worked_ex,
                    visual_demonstration=visual_demo,
                    checkpoint=checkpoint_data,
                    grounding_status=final_grounding,
                    grounding_note=grounding_note,
                    estimated_duration_seconds=dur_s,
                    source_refs=final_seg_refs,
                    evidence_excerpts=excerpts,
                    related_concept_ids=valid_cids,
                    related_equation_ids=valid_eqids,
                    visual_id=resolved_visual_id,
                )
            )

        # Guarantee assigned Day 12 visual demonstrations are present in the section when outlined
        used_visual_ids = {s.visual_id for s in hydrated_segments if s.visual_id}
        for target_vid in planned_section.target_visual_ids:
            if target_vid in scope.visuals_by_id and target_vid not in used_visual_ids:
                spec, scene_id = scope.visuals_by_id[target_vid]
                v_idx = len(hydrated_segments)
                v_seg_id = stable_lecture_id("seg", section_id, f"g{v_idx}")
                v_refs = [
                    r
                    for r in spec.source_refs
                    if r.document_id == scope.document.document_id
                    and 1 <= r.page_number <= scope.document.page_count
                ]
                v_excerpts: list[LectureEvidenceExcerpt] = []
                for vr in v_refs:
                    if vr.evidence_id and vr.evidence_id in scope.evidence_by_id:
                        v_excerpts.append(_unit_to_citation(scope.evidence_by_id[vr.evidence_id]))
                hydrated_segments.append(
                    LectureSegment(
                        id=v_seg_id,
                        section_id=section_id,
                        lecture_id=lecture_id,
                        order_index=v_idx,
                        segment_type="visual_demonstration",
                        heading=spec.title,
                        body=spec.description or f"Inspect {spec.title} directly on the interactive teaching diagram.",
                        key_points=[spec.accessible_description] if spec.accessible_description else [],
                        visual_demonstration=LectureVisualDemonstration(
                            visual_id=spec.id,
                            visual_type=spec.visual_type,
                            title=spec.title,
                            what_to_observe=spec.description or f"Inspect how components and relationships interact in {spec.title}.",
                            key_points=[spec.accessible_description] if spec.accessible_description else [],
                            whiteboard_scene_id=scene_id,
                            visual_spec=spec,
                            source_refs=v_refs,
                        ),
                        grounding_status="directly_supported" if v_refs else "supplementary",
                        estimated_duration_seconds=90,
                        source_refs=v_refs,
                        evidence_excerpts=v_excerpts,
                        visual_id=spec.id,
                    )
                )
                used_visual_ids.add(target_vid)

        sec_duration_s = sum(s.estimated_duration_seconds for s in hydrated_segments)
        return LectureSection(
            id=section_id,
            lecture_id=lecture_id,
            order_index=section_index,
            title=planned_section.title.strip(),
            description=draft.section_summary.strip() or planned_section.description.strip(),
            learning_objective_refs=planned_section.learning_objective_refs,
            estimated_duration_seconds=max(30, sec_duration_s),
            source_refs=list(section_refs_map.values()),
            segments=hydrated_segments,
        )
