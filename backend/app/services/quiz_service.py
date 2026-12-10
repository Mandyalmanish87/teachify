"""Source-grounded quiz generation, deterministic & unit-aware grading, timing, and analytics."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
import hashlib
import math
import random
import re
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field

from app.core.exceptions import (
    DocumentNotFoundError,
    DocumentUnprocessableForLessonError,
    QuizAttemptNotFoundError,
    QuizAttemptSubmittedError,
    QuizNotFoundError,
    QuizValidationError,
)
from app.db.curriculum_repository import CurriculumRepository
from app.db.document_repository import DocumentRepository
from app.db.evidence_repository import EvidenceRepository
from app.db.knowledge_repository import KnowledgeRepository
from app.db.lecture_repository import LectureRepository
from app.db.quiz_repository import QuizRepository, build_saved_answer_state, compute_remaining_seconds
from app.models.document import DocumentDetail
from app.models.evidence import DocumentEvidenceUnit
from app.models.lesson import SourceReference, assert_safe_latex, assert_safe_text
from app.models.quiz import (
    ALL_QUIZ_QUESTION_TYPES,
    PRESET_QUESTION_COUNTS,
    DifficultyBreakdownItem,
    DocumentQuizAnalyticsResponse,
    FillBlankSlot,
    PublicQuizQuestionView,
    QuestionDifficulty,
    QuestionExplanation,
    QuizAnswerKey,
    QuizAttemptDetailResponse,
    QuizAttemptStartRequest,
    QuizAttemptSummary,
    QuizDetailResponse,
    QuizGenerateRequest,
    QuizOption,
    QuizQuestionReviewItem,
    QuizQuestionType,
    QuizResultSummary,
    QuizRetryRequest,
    QuizSummary,
    SaveAnswerRequest,
    SavedAnswerState,
    StoredQuizQuestion,
    StudentAnswerResponse,
    TopicBreakdownItem,
)
from app.models.visuals import VisualComponentSpec
from app.providers.base import AIProvider


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _utc_now_iso() -> str:
    return _utc_now().isoformat()


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def _stable_hash(prefix: str, value: str, *, length: int = 14) -> str:
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:length]
    return f"{prefix}_{digest}"


def _normalize_prompt_hash(prompt: str) -> str:
    collapsed = re.sub(r"[^a-z0-9]+", " ", prompt.lower()).strip()
    return hashlib.sha256(collapsed.encode("utf-8")).hexdigest()[:16]


def _normalize_text_token(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


# Canonical SI & domain unit conversions -> (family, multiplier_to_base)
_UNIT_TABLE: dict[str, tuple[str, float]] = {
    "a": ("current", 1.0),
    "amp": ("current", 1.0),
    "amps": ("current", 1.0),
    "ampere": ("current", 1.0),
    "amperes": ("current", 1.0),
    "ma": ("current", 1e-3),
    "ua": ("current", 1e-6),
    "µa": ("current", 1e-6),
    "μa": ("current", 1e-6),
    "ka": ("current", 1e3),
    "v": ("voltage", 1.0),
    "volt": ("voltage", 1.0),
    "volts": ("voltage", 1.0),
    "mv": ("voltage", 1e-3),
    "uv": ("voltage", 1e-6),
    "kv": ("voltage", 1e3),
    "ω": ("resistance", 1.0),
    "ohm": ("resistance", 1.0),
    "ohms": ("resistance", 1.0),
    "kω": ("resistance", 1e3),
    "kohm": ("resistance", 1e3),
    "kohms": ("resistance", 1e3),
    "k": ("resistance", 1e3),
    "mω": ("resistance", 1e6),
    "mohm": ("resistance", 1e6),
    "mohms": ("resistance", 1e6),
    "w": ("power", 1.0),
    "watt": ("power", 1.0),
    "watts": ("power", 1.0),
    "mw": ("power", 1e-3),
    "uw": ("power", 1e-6),
    "µw": ("power", 1e-6),
    "kw": ("power", 1e3),
    "hz": ("frequency", 1.0),
    "khz": ("frequency", 1e3),
    "mhz": ("frequency", 1e6),
    "ghz": ("frequency", 1e9),
    "f": ("capacitance", 1.0),
    "mf": ("capacitance", 1e-3),
    "uf": ("capacitance", 1e-6),
    "µf": ("capacitance", 1e-6),
    "μf": ("capacitance", 1e-6),
    "nf": ("capacitance", 1e-9),
    "pf": ("capacitance", 1e-12),
    "h": ("inductance", 1.0),
    "mh": ("inductance", 1e-3),
    "uh": ("inductance", 1e-6),
    "µh": ("inductance", 1e-6),
    "s": ("time", 1.0),
    "sec": ("time", 1.0),
    "ms": ("time", 1e-3),
    "us": ("time", 1e-6),
    "µs": ("time", 1e-6),
    "%": ("percent", 1.0),
    "percent": ("percent", 1.0),
}


def _normalize_inline_prompt_math(text: str) -> str:
    """Convert short mid-sentence \\[...\\] delimiters into inline \\(...\\) math."""
    def _repl(match: re.Match[str]) -> str:
        inner = match.group(1).strip()
        return f"\\({inner}\\)" if len(inner) <= 64 and "\n" not in inner else match.group(0)

    return re.sub(r"(?<!\n)\s*\\\[([^\n\]]+)\\\]\s*(?!\n|$)", lambda m: f" {_repl(m)} ", text).replace("( \\(", "(\\(").replace("\\) )", "\\))").strip()


def _normalize_unit(unit_raw: str) -> str:
    cleaned = re.sub(r"\s+", "", unit_raw.strip())
    # Preserve case distinction ONLY for m (milli) vs M (mega) if ohms
    lower = cleaned.lower()
    if cleaned in ("MΩ", "Mohm", "Mohms"):
        return "mω"
    if cleaned in ("mW", "mV", "mA", "mH", "ms", "mF"):
        return lower
    return lower


def _parse_numeric_input(
    value: float | None,
    unit_raw: str,
    text_fallback: str,
) -> tuple[float | None, str]:
    if value is not None:
        return float(value), _normalize_unit(unit_raw)
    raw = text_fallback.strip()
    if not raw:
        return None, ""
    m = re.match(r"^\s*([+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)\s*([^\d\s].*)?$", raw)
    if not m:
        return None, ""
    num = float(m.group(1))
    unit = _normalize_unit(m.group(2) or unit_raw)
    return num, unit


def _grade_numerical(
    question: StoredQuizQuestion,
    response: StudentAnswerResponse,
) -> tuple[bool, bool, float, str, str]:
    """Grade numerical value with SI prefix scaling and strict unit family checks."""
    key = question.answer_key
    assert key.expected_value is not None
    expected_val = float(key.expected_value)
    tol = float(key.tolerance)
    exp_unit_raw = (key.expected_unit or "").strip()
    exp_unit_norm = _normalize_unit(exp_unit_raw)

    student_val, student_unit_norm = _parse_numeric_input(
        response.numeric_value,
        response.numeric_unit,
        response.text_answer,
    )
    if student_val is None or math.isnan(student_val) or math.isinf(student_val):
        return (
            False,
            False,
            0.0,
            "numerical_tolerance",
            "Please enter a valid numerical value.",
        )

    unit_note = ""
    unit_penalty = False
    comparable_student_val = student_val

    if exp_unit_norm:
        exp_info = _UNIT_TABLE.get(exp_unit_norm)
        accepted_norm = {_normalize_unit(u) for u in key.accepted_units if u.strip()}
        accepted_norm.add(exp_unit_norm)

        if not student_unit_norm:
            unit_penalty = True
            unit_note = f" Magnitude checked; missing required unit '{exp_unit_raw}'."
        elif student_unit_norm in accepted_norm and exp_info is not None:
            stu_info = _UNIT_TABLE.get(student_unit_norm)
            if stu_info and stu_info[0] == exp_info[0]:
                comparable_student_val = student_val * (stu_info[1] / exp_info[1])
        elif exp_info is not None and student_unit_norm in _UNIT_TABLE:
            stu_info = _UNIT_TABLE[student_unit_norm]
            if stu_info[0] != exp_info[0]:
                return (
                    False,
                    False,
                    0.0,
                    "numerical_tolerance",
                    f"Unit mismatch: got '{response.numeric_unit or student_unit_norm}', expected '{exp_unit_raw}'.",
                )
            comparable_student_val = student_val * (stu_info[1] / exp_info[1])
        elif student_unit_norm not in accepted_norm:
            return (
                False,
                False,
                0.0,
                "numerical_tolerance",
                f"Unit mismatch: got '{response.numeric_unit or student_unit_norm}', expected '{exp_unit_raw}'.",
            )

    if key.tolerance_type == "percent":
        allowed_diff = max(abs(expected_val) * (tol / 100.0), 1e-9)
    else:
        allowed_diff = max(tol, 1e-9)

    diff = abs(comparable_student_val - expected_val)
    within_tol = diff <= allowed_diff + 1e-12

    if within_tol and not unit_penalty:
        return (
            True,
            False,
            question.points,
            "numerical_tolerance",
            f"Correct ({expected_val:g} {exp_unit_raw}).".strip(),
        )
    if within_tol and unit_penalty:
        partial_pts = round(question.points * 0.5, 2)
        return (
            False,
            True,
            partial_pts,
            "numerical_tolerance",
            f"Value within tolerance ({expected_val:g}), but include the unit '{exp_unit_raw}'. (Partial credit: {partial_pts}/{question.points})",
        )
    return (
        False,
        False,
        0.0,
        "numerical_tolerance",
        f"Expected approximately {expected_val:g} {exp_unit_raw}".strip() + f" (±{tol:g}{'%' if key.tolerance_type == 'percent' else ''}).",
    )


def _evaluate_keyword_rubric(
    text: str,
    *,
    keywords: list[str],
    rubric_points: list[str],
    expected_answer: str,
    min_matches: int,
    max_points: float,
) -> tuple[bool, bool, float, str]:
    normalized = _normalize_text_token(text)
    if len(normalized) < 2:
        return False, False, 0.0, "Answer is empty."

    terms = list(dict.fromkeys([k.strip() for k in keywords if k.strip()]))
    if not terms and rubric_points:
        # Derive salient key phrases/words cleanly from rubric points
        for pt in rubric_points:
            words = [w.lower() for w in re.findall(r"[a-zA-Z0-9_+-]{4,}", pt)]
            terms.extend(words[:3])
        terms = list(dict.fromkeys(terms))[:6]

    if not terms and expected_answer.strip():
        words = [w.lower() for w in re.findall(r"[a-zA-Z0-9_+-]{4,}", expected_answer)]
        terms = list(dict.fromkeys(words))[:5]

    if _normalize_text_token(expected_answer) == normalized and normalized:
        return True, False, max_points, "Exact conceptual match."

    hits = [kw for kw in terms if _normalize_text_token(kw) in normalized]
    threshold = min(max(1, min_matches), max(1, len(terms)))
    if len(hits) >= threshold:
        return (
            True,
            False,
            max_points,
            f"Covered key concepts: {', '.join(hits[:4])}.",
        )
    if len(hits) >= 1 and len(terms) >= 2:
        partial_pts = round(max_points * min(0.75, len(hits) / max(1, threshold)), 2)
        return (
            False,
            True,
            partial_pts,
            f"Partial credit: matched {', '.join(hits)}; review expected reasoning points.",
        )
    return (
        False,
        False,
        0.0,
        "Did not cover the required core terms from the source derivation or definition.",
    )


# ---------------------------------------------------------------------------
# Draft AI schemas for structured Gemini batch quiz synthesis
# ---------------------------------------------------------------------------


class _DraftSourceRef(BaseModel):
    page_number: int
    quote_snippet: str = ""
    evidence_id: str | None = None


class _DraftOption(BaseModel):
    id: str
    text: str
    latex: str | None = None


class _DraftFillBlank(BaseModel):
    blank_id: str
    label: str
    unit: str | None = None
    accepted_values: list[str]


class _DraftQuestion(BaseModel):
    question_type: QuizQuestionType
    difficulty: QuestionDifficulty = "medium"
    points: float = 1.0
    prompt: str
    prompt_latex: str | None = None
    topic_id: str | None = None
    topic_title: str = ""
    concept_ids: list[str] = Field(default_factory=list)
    equation_ids: list[str] = Field(default_factory=list)
    options: list[_DraftOption] = Field(default_factory=list)
    correct_option_id: str | None = None
    correct_option_ids: list[str] = Field(default_factory=list)
    correct_bool: bool | None = None
    expected_answer: str = ""
    accepted_keywords: list[str] = Field(default_factory=list)
    min_keyword_matches: int = 2
    expected_value: float | None = None
    tolerance: float = 5.0
    tolerance_type: Literal["absolute", "percent"] = "percent"
    expected_unit: str = ""
    accepted_units: list[str] = Field(default_factory=list)
    blanks: list[_DraftFillBlank] = Field(default_factory=list)
    rubric_points: list[str] = Field(default_factory=list)
    correct_order_ids: list[str] = Field(default_factory=list)
    hint: str = ""
    explanation_summary: str
    reasoning_steps: list[str]
    common_misconception: str = ""
    key_takeaway: str = ""
    source_refs: list[_DraftSourceRef]
    attach_visual_id: str | None = None
    lecture_segment_id: str | None = None


class _DraftQuizBatch(BaseModel):
    quiz_title: str
    quiz_description: str = ""
    questions: list[_DraftQuestion]


class _DraftAIWrittenEvaluation(BaseModel):
    is_correct: bool
    is_partial: bool = False
    score_fraction: float
    feedback: str


class QuizService:
    """Orchestrates grounded quiz synthesis, confidentiality, timing, grading, and analytics."""

    def __init__(
        self,
        *,
        ai_provider: AIProvider,
        context_builder: Any,
        document_repository: DocumentRepository,
        quiz_repository: QuizRepository,
        evidence_repository: EvidenceRepository | None = None,
        knowledge_repository: KnowledgeRepository | None = None,
        curriculum_repository: CurriculumRepository | None = None,
        lecture_repository: LectureRepository | None = None,
    ) -> None:
        self.ai_provider = ai_provider
        self.context_builder = context_builder
        self.document_repository = document_repository
        self.quiz_repository = quiz_repository
        self.evidence_repository = evidence_repository
        self.knowledge_repository = knowledge_repository
        self.curriculum_repository = curriculum_repository
        self.lecture_repository = lecture_repository

    # ------------------------------------------------------------------
    # Quiz Generation
    # ------------------------------------------------------------------

    async def generate_quiz(self, request: QuizGenerateRequest) -> QuizDetailResponse:
        """Generate or return cached source-grounded quiz using bounded staged AI batches."""
        document = self.document_repository.get_document(request.document_id)
        if document is None:
            raise DocumentNotFoundError(request.document_id)
        if not document.has_selectable_text:
            raise DocumentUnprocessableForLessonError(
                "Document lacks selectable extracted text required for grounded quiz generation."
            )

        requested_count = request.question_count or PRESET_QUESTION_COUNTS.get(request.preset, 10)
        selected_types = (
            list(dict.fromkeys(request.question_types))
            if request.question_types
            else list(ALL_QUIZ_QUESTION_TYPES)
        )

        # Resolve curriculum / lecture / knowledge context
        scope_info = self._gather_scope_context(document=document, request=request)
        signature = self._build_config_signature(
            request=request,
            requested_count=requested_count,
            selected_types=selected_types,
            scope_pages=scope_info["priority_pages"],
        )

        if not request.force_regenerate:
            cached_id = self.quiz_repository.find_cached_quiz_by_signature(
                request.document_id, signature
            )
            if cached_id:
                existing = self.get_quiz(cached_id)
                if existing is not None:
                    return existing

        # Build bounded source context via Day 5/9 retriever
        retrieval_query = " ".join(
            part
            for part in (
                scope_info["topic_query"],
                request.focus_prompt,
                "equations calculations definitions circuit principles derivation examples",
            )
            if part
        ).strip()
        q_ctx = self.context_builder.build_question_context(
            document_id=document.document_id,
            question=retrieval_query,
            page_constraints=None,
            priority_pages=scope_info["priority_pages"],
            max_chars=14000,
            max_pages=min(10, document.page_count),
            max_evidence_units=18,
        )

        quiz_id = f"quiz_{uuid4().hex[:14]}"
        now_iso = _utc_now_iso()
        collected: list[StoredQuizQuestion] = []
        seen_hashes: set[str] = set()
        resolved_title = request.title.strip()
        resolved_desc = ""
        used_provider = self.ai_provider.provider_name
        used_model = self.ai_provider.model_name
        rejected_count = 0

        # Generate in resilient batches of <= 5 questions so Gemini stays responsive
        batch_sizes: list[int] = []
        remaining = requested_count
        while remaining > 0:
            size = min(5, remaining)
            batch_sizes.append(size)
            remaining -= size

        max_attempts = len(batch_sizes) + 1
        attempt_idx = 0
        while len(collected) < requested_count and attempt_idx < max_attempts:
            needed = min(5, requested_count - len(collected))
            # Distribute question types & difficulties across this batch evenly
            start_slot = len(collected)
            target_types = [
                selected_types[(start_slot + i) % len(selected_types)] for i in range(needed)
            ]
            target_diffs = self._target_difficulties(request.difficulty, start_slot, needed)

            system_prompt, user_prompt = self._build_batch_prompts(
                document=document,
                q_ctx=q_ctx,
                scope_info=scope_info,
                request=request,
                target_types=target_types,
                target_diffs=target_diffs,
                existing_prompts=[q.prompt for q in collected],
                batch_number=attempt_idx + 1,
                total_batches=len(batch_sizes),
            )

            ai_result = await self.ai_provider.generate_structured(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                response_model=_DraftQuizBatch,
                temperature=0.25,
                max_output_tokens=8192,
            )
            used_provider = ai_result.usage.provider
            used_model = ai_result.usage.model
            draft = ai_result.parsed

            if not resolved_title:
                resolved_title = draft.quiz_title.strip()
            if not resolved_desc:
                resolved_desc = draft.quiz_description.strip()

            for draft_q in draft.questions:
                if len(collected) >= requested_count:
                    break
                validated = self._convert_and_validate_draft_question(
                    draft_q=draft_q,
                    quiz_id=quiz_id,
                    order_index=len(collected),
                    document=document,
                    evidence_units=list(q_ctx.evidence_units),
                    visual_map=scope_info["visual_map"],
                    default_topic_id=scope_info["default_topic_id"],
                    default_topic_title=scope_info["default_topic_title"],
                    lecture_id=scope_info["lecture_id"],
                    negative_enabled=request.negative_marking_enabled,
                    negative_fraction=request.negative_marking_fraction,
                    now_iso=now_iso,
                )
                if validated is None:
                    rejected_count += 1
                    continue
                if validated.question_hash in seen_hashes:
                    rejected_count += 1
                    continue
                seen_hashes.add(validated.question_hash)
                collected.append(validated)

            attempt_idx += 1

        if not collected:
            raise QuizValidationError(
                "Could not validate any source-grounded quiz questions from the retrieved PDF pages. Check citations and retry."
            )

        if not resolved_title:
            base_label = scope_info["default_topic_title"] or document.metadata.title or document.filename
            resolved_title = f"{base_label} · Quiz"

        actual_types = list(dict.fromkeys(q.question_type for q in collected))
        note = ""
        if len(collected) < requested_count:
            note = (
                f"Generated {len(collected)} of {requested_count} validated unique questions "
                f"({rejected_count} draft items excluded due to deduplication or citation validation)."
            )

        summary = QuizSummary(
            id=quiz_id,
            document_id=document.document_id,
            curriculum_id=scope_info["curriculum_id"],
            lesson_id=scope_info["lesson_id"],
            lecture_id=scope_info["lecture_id"],
            topic_ids=scope_info["topic_ids"],
            title=resolved_title,
            description=resolved_desc or f"Source-grounded {request.scope} assessment for {document.filename}.",
            preset=request.preset,
            scope=request.scope,
            difficulty=request.difficulty,
            default_mode=request.mode,
            question_count=len(collected),
            total_points=round(sum(q.points for q in collected), 2),
            time_limit_seconds=request.time_limit_seconds,
            negative_marking_enabled=request.negative_marking_enabled,
            negative_marking_fraction=request.negative_marking_fraction,
            randomize_question_order=request.randomize_question_order,
            randomize_option_order=request.randomize_option_order,
            question_types=actual_types,
            focus_prompt=request.focus_prompt,
            status="ready",
            provider=used_provider,
            model=used_model,
            generation_note=note,
            created_at=now_iso,
            updated_at=now_iso,
        )
        saved_summary = self.quiz_repository.save_quiz(
            quiz=summary,
            questions=collected,
            source_signature=signature,
        )
        return QuizDetailResponse(
            quiz=saved_summary,
            questions=[q.to_public_view() for q in collected],
            attempts=[],
        )

    def _gather_scope_context(
        self,
        *,
        document: DocumentDetail,
        request: QuizGenerateRequest,
    ) -> dict[str, Any]:
        topic_titles: list[str] = []
        priority_pages: list[int] = []
        topic_ids = list(request.topic_ids)
        curriculum_id = request.curriculum_id
        lesson_id = request.lesson_id
        lecture_id = request.lecture_id
        default_topic_id: str | None = topic_ids[0] if topic_ids else None
        default_topic_title = ""
        knowledge_notes: list[str] = []
        visual_map: dict[str, VisualComponentSpec] = {}

        kg = self.knowledge_repository.get_knowledge(document.document_id) if self.knowledge_repository else None
        all_topics = []
        if kg:
            for ch in kg.chapters:
                all_topics.extend(ch.topics)
            by_topic_id = {t.id: t for t in all_topics}
            if topic_ids:
                for tid in topic_ids:
                    t = by_topic_id.get(tid)
                    if t:
                        topic_titles.append(t.title)
                        priority_pages.extend(t.source_pages or list(range(t.start_page, t.end_page + 1)))
                        eq_names = ", ".join(f"{e.name}: {e.latex}" for e in t.equations[:4])
                        knowledge_notes.append(f"Topic '{t.title}' (pp. {t.start_page}-{t.end_page}): {t.description}. Equations: {eq_names}")

        if lesson_id and self.curriculum_repository:
            cur = self.curriculum_repository.get_latest_for_document(document.document_id)
            if cur:
                curriculum_id = curriculum_id or cur.id
                les = next((l for l in cur.lessons if l.id == lesson_id), None)
                if les:
                    topic_titles.append(les.title)
                    priority_pages.extend(les.source_pages)
                    if not topic_ids:
                        topic_ids = list(les.topic_ids)
                    default_topic_id = default_topic_id or (les.topic_ids[0] if les.topic_ids else les.id)
                    default_topic_title = default_topic_title or les.title
                    knowledge_notes.append(f"Lesson '{les.title}': {les.short_description}")

        if lecture_id and self.lecture_repository:
            lec = self.lecture_repository.get_lecture(lecture_id)
            if lec and lec.document_id == document.document_id:
                curriculum_id = curriculum_id or lec.curriculum_id
                lesson_id = lesson_id or lec.lesson_id
                if lec.topic_id and lec.topic_id not in topic_ids:
                    topic_ids.append(lec.topic_id)
                default_topic_id = default_topic_id or lec.topic_id
                default_topic_title = default_topic_title or lec.topic_title or lec.title
                topic_titles.append(lec.title)
                for sec in lec.sections:
                    for sr in sec.source_refs:
                        priority_pages.append(sr.page_number)
                    for seg in sec.segments:
                        for sr in seg.source_refs:
                            priority_pages.append(sr.page_number)
                        if seg.visual_demonstration and seg.visual_demonstration.visual_spec:
                            vis = seg.visual_demonstration.visual_spec
                            visual_map[vis.id] = vis
                            if seg.visual_demonstration.visual_id:
                                visual_map[seg.visual_demonstration.visual_id] = vis

        if not default_topic_title and topic_titles:
            default_topic_title = topic_titles[0]

        dedup_pages: list[int] = []
        for p in priority_pages:
            if 1 <= p <= document.page_count and p not in dedup_pages:
                dedup_pages.append(p)

        return {
            "curriculum_id": curriculum_id,
            "lesson_id": lesson_id,
            "lecture_id": lecture_id,
            "topic_ids": topic_ids,
            "default_topic_id": default_topic_id,
            "default_topic_title": default_topic_title,
            "topic_query": " ".join(dict.fromkeys(topic_titles)),
            "priority_pages": dedup_pages[:12],
            "knowledge_notes": knowledge_notes[:8],
            "visual_map": visual_map,
        }

    def _build_config_signature(
        self,
        *,
        request: QuizGenerateRequest,
        requested_count: int,
        selected_types: list[QuizQuestionType],
        scope_pages: list[int],
    ) -> str:
        raw = "|".join(
            [
                request.document_id,
                request.scope,
                request.preset,
                str(requested_count),
                request.difficulty,
                request.mode,
                ",".join(sorted(selected_types)),
                ",".join(sorted(request.topic_ids)),
                request.lesson_id or "",
                request.lecture_id or "",
                request.focus_prompt.strip().lower(),
                ",".join(map(str, scope_pages)),
                f"neg:{int(request.negative_marking_enabled)}:{request.negative_marking_fraction}",
            ]
        )
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]

    def _target_difficulties(
        self, requested: str, offset: int, count: int
    ) -> list[QuestionDifficulty]:
        if requested in ("easy", "medium", "hard"):
            return [requested] * count  # type: ignore[list-item]
        cycle: tuple[QuestionDifficulty, ...] = ("easy", "medium", "medium", "hard", "medium")
        return [cycle[(offset + i) % len(cycle)] for i in range(count)]

    def _build_batch_prompts(
        self,
        *,
        document: DocumentDetail,
        q_ctx: Any,
        scope_info: dict[str, Any],
        request: QuizGenerateRequest,
        target_types: list[QuizQuestionType],
        target_diffs: list[QuestionDifficulty],
        existing_prompts: list[str],
        batch_number: int,
        total_batches: int,
    ) -> tuple[str, str]:
        system_prompt = (
            "You are a rigorous university professor and assessment designer for AI Learning Studio.\n"
            "Generate ONLY source-grounded questions strictly derived from the provided PDF evidence passages and document context.\n"
            "CRITICAL RULES:\n"
            "1. Every question MUST cite at least one valid page_number present in SOURCE_CONTEXT.\n"
            "2. Never cite page numbers outside the retrieved pages. Preserve exact mathematical symbols, equations, signs, and units.\n"
            "3. Never generate duplicate questions or trivial variations of existing prompts.\n"
            "4. For single_choice and equation_interpretation with options: provide 4 distinct options (opt_a..opt_d) and set correct_option_id to exact 1 ID.\n"
            "5. For multiple_choice: provide 4 options (opt_a..opt_d) and set correct_option_ids (1 to 3 IDs).\n"
            "6. For true_false: set correct_bool (true/false) cleanly.\n"
            "7. For numerical: set expected_value (float), tolerance (e.g. 5.0 percent), tolerance_type ('percent' or 'absolute'), and exact expected_unit (e.g. 'mA', 'V', 'kΩ', or ''). Provide step-by-step calculation in reasoning_steps.\n"
            "8. For fill_blank: populate `blanks` with blank_id ('b1', ...), label, optional unit, and 1-3 accepted_values.\n"
            "9. For short_answer and conceptual_reasoning: provide expected_answer, 2-5 accepted_keywords, min_keyword_matches, and 2-3 rubric_points.\n"
            "10. For sequence_ordering: provide 3-5 shuffled-ready steps in `options` (opt_1..opt_4) and specify the exact solution sequence in `correct_order_ids`.\n"
            "11. Include thorough explanation_summary, reasoning_steps, common_misconception, and key_takeaway for every question.\n"
            "12. Wrap inline LaTeX in \\(...\\) inside sentences (NEVER put \\[...\\] display delimiters mid-sentence).\n"
            "13. NEVER leak the answer inside prompt_latex: leave prompt_latex null/empty when the question asks for a formula or expression (only use prompt_latex for Given circuit equations or known quantities needed to solve a numerical or equation_interpretation problem)."
        )

        slot_spec = "\n".join(
            f"- Question {i + 1}: question_type='{t}', difficulty='{d}'"
            for i, (t, d) in enumerate(zip(target_types, target_diffs))
        )
        visual_hint = ""
        if scope_info["visual_map"]:
            vis_list = [f"{vid} ({v.visual_type}: {v.title})" for vid, v in scope_info["visual_map"].items()]
            visual_hint = f"\nAVAILABLE_VISUAL_IDS (attach only if directly relevant): {', '.join(vis_list[:6])}"

        dedup_hint = ""
        if existing_prompts:
            dedup_hint = "\nALREADY_GENERATED_PROMPTS (DO NOT REPEAT):\n" + "\n".join(
                f"- {p[:140]}" for p in existing_prompts[-12:]
            )

        kg_block = "\n".join(scope_info["knowledge_notes"]) if scope_info["knowledge_notes"] else "None provided."
        user_prompt = (
            f"DOCUMENT: {document.filename} (total_pages={document.page_count})\n"
            f"SCOPE: {request.scope} | FOCUS: {scope_info['default_topic_title'] or request.focus_prompt or 'General document mastery'}\n"
            f"BATCH {batch_number}/{total_batches}\n"
            f"REQUIRED_QUESTION_SLOTS:\n{slot_spec}\n"
            f"\nKNOWLEDGE_NOTES:\n{kg_block}"
            f"{visual_hint}"
            f"{dedup_hint}\n\n"
            f"SOURCE_CONTEXT:\n{q_ctx.rendered_context}"
        )
        return system_prompt, user_prompt

    def _convert_and_validate_draft_question(
        self,
        *,
        draft_q: _DraftQuestion,
        quiz_id: str,
        order_index: int,
        document: DocumentDetail,
        evidence_units: list[DocumentEvidenceUnit],
        visual_map: dict[str, VisualComponentSpec],
        default_topic_id: str | None,
        default_topic_title: str,
        lecture_id: str | None,
        negative_enabled: bool,
        negative_fraction: float,
        now_iso: str,
    ) -> StoredQuizQuestion | None:
        """Convert AI draft item -> strictly validated StoredQuizQuestion (returns None if invalid)."""
        valid_refs: list[SourceReference] = []
        ev_by_id = {ev.evidence_id: ev for ev in evidence_units}
        sec_by_page = {sec.page_start: sec.id for sec in document.sections}

        for ref in draft_q.source_refs:
            if not (1 <= ref.page_number <= document.page_count):
                # Invalid hallucinated page number -> reject strictly!
                return None
            matched_ev = ev_by_id.get(ref.evidence_id) if ref.evidence_id else None
            if matched_ev is None:
                matched_ev = next(
                    (ev for ev in evidence_units if ev.page_number == ref.page_number), None
                )
            section_id = (
                matched_ev.section_id
                if matched_ev and matched_ev.section_id
                else sec_by_page.get(ref.page_number)
            )
            snippet = (
                ref.quote_snippet.strip()
                or (matched_ev.text[:180].strip() if matched_ev else "")
            )
            valid_refs.append(
                SourceReference(
                    document_id=document.document_id,
                    page_number=ref.page_number,
                    section_id=section_id,
                    quote_snippet=snippet[:240],
                    evidence_id=matched_ev.evidence_id if matched_ev else ref.evidence_id,
                    paragraph_index=matched_ev.paragraph_index if matched_ev else None,
                    start_offset=matched_ev.start_offset if matched_ev else None,
                    end_offset=matched_ev.end_offset if matched_ev else None,
                )
            )

        if not valid_refs:
            return None

        try:
            options = [
                QuizOption(
                    id=o.id.strip()[:64] or f"opt_{i}",
                    text=o.text.strip()[:800],
                    latex=o.latex.strip()[:1500] if o.latex and o.latex.strip() else None,
                )
                for i, o in enumerate(draft_q.options)
                if o.text and o.text.strip()
            ]
            blanks = [
                FillBlankSlot(
                    blank_id=b.blank_id.strip()[:40],
                    label=b.label.strip()[:160],
                    unit=b.unit.strip()[:32] if b.unit else None,
                )
                for b in draft_q.blanks
                if b.label and b.label.strip()
            ]
            blank_answers = {b.blank_id.strip()[:40]: b.accepted_values for b in draft_q.blanks}

            answer_key = QuizAnswerKey(
                correct_option_id=draft_q.correct_option_id,
                correct_option_ids=draft_q.correct_option_ids,
                correct_bool=draft_q.correct_bool,
                expected_answer=draft_q.expected_answer.strip()[:1800],
                accepted_keywords=[k.strip() for k in draft_q.accepted_keywords if k.strip()][:10],
                min_keyword_matches=max(1, min(12, int(draft_q.min_keyword_matches or 2))),
                expected_value=draft_q.expected_value,
                tolerance=max(0.0, float(draft_q.tolerance)),
                tolerance_type=draft_q.tolerance_type,
                expected_unit=draft_q.expected_unit.strip()[:32],
                accepted_units=[u.strip() for u in draft_q.accepted_units if u.strip()][:8],
                blank_answers=blank_answers,
                rubric_points=[p.strip() for p in draft_q.rubric_points if p.strip()][:8],
                correct_order_ids=draft_q.correct_order_ids,
            )
            steps = [s.strip() for s in draft_q.reasoning_steps if s and s.strip()][:8]
            if not steps and draft_q.explanation_summary.strip():
                steps = [draft_q.explanation_summary.strip()[:500]]
            explanation = QuestionExplanation(
                summary=draft_q.explanation_summary.strip()[:1400],
                reasoning_steps=steps,
                common_misconception=draft_q.common_misconception.strip()[:700],
                key_takeaway=draft_q.key_takeaway.strip()[:500],
            )

            prompt_hash = _normalize_prompt_hash(draft_q.prompt)
            q_id = f"qq_{uuid4().hex[:12]}"
            pts = round(min(20.0, max(0.5, float(draft_q.points))), 2)
            neg_pts = round(pts * negative_fraction, 2) if negative_enabled else 0.0
            vis = visual_map.get(draft_q.attach_visual_id) if draft_q.attach_visual_id else None

            cleaned_prompt = _normalize_inline_prompt_math(draft_q.prompt.strip())[:1800]
            clean_prompt_latex = (
                draft_q.prompt_latex.strip()[:1500]
                if draft_q.prompt_latex and draft_q.prompt_latex.strip()
                else None
            )
            if clean_prompt_latex and draft_q.question_type in ("single_choice", "multiple_choice", "true_false"):
                correct_texts = [
                    o.text + " " + (o.latex or "")
                    for o in options
                    if o.id == answer_key.correct_option_id or o.id in answer_key.correct_option_ids
                ]
                norm_pl = re.sub(r"\\text\{([^}]*)\}|[^a-z0-9]", "", clean_prompt_latex.lower())
                rhs_part = clean_prompt_latex.split("=", 1)[1] if "=" in clean_prompt_latex else ""
                norm_rhs = re.sub(r"\\text\{([^}]*)\}|[^a-z0-9]", "", rhs_part.lower())
                asks_for_formula = "=" in clean_prompt_latex and any(
                    tok in cleaned_prompt.lower()
                    for tok in ("how is", "what is the expression", "what is the formula", "which formula", "which equation", "formula for", "expression for")
                )
                if asks_for_formula or any(
                    (norm_pl and len(norm_pl) >= 6 and norm_pl in re.sub(r"\\text\{([^}]*)\}|[^a-z0-9]", "", ct.lower()))
                    or (norm_rhs and len(norm_rhs) >= 4 and norm_rhs in re.sub(r"\\text\{([^}]*)\}|[^a-z0-9]", "", ct.lower()))
                    for ct in correct_texts
                ):
                    clean_prompt_latex = None

            return StoredQuizQuestion(
                id=q_id,
                quiz_id=quiz_id,
                order_index=order_index,
                question_type=draft_q.question_type,
                difficulty=draft_q.difficulty,
                points=pts,
                negative_points=neg_pts,
                prompt=cleaned_prompt,
                prompt_latex=clean_prompt_latex,
                visual_component=vis,
                topic_id=draft_q.topic_id or default_topic_id,
                topic_title=(draft_q.topic_title or default_topic_title).strip()[:240],
                concept_ids=draft_q.concept_ids,
                equation_ids=draft_q.equation_ids,
                options=options,
                blanks=blanks,
                hint=draft_q.hint.strip()[:500],
                answer_key=answer_key,
                explanation=explanation,
                source_refs=valid_refs,
                lecture_id=lecture_id,
                lecture_segment_id=draft_q.lecture_segment_id,
                question_hash=prompt_hash,
                created_at=now_iso,
            )
        except Exception:
            return None

    # ------------------------------------------------------------------
    # Read / List / Delete Quizzes
    # ------------------------------------------------------------------

    def list_quizzes_for_document(self, document_id: str) -> list[QuizSummary]:
        if self.document_repository.get_document(document_id) is None:
            raise DocumentNotFoundError(document_id)
        return self.quiz_repository.list_quizzes_for_document(document_id)

    def get_quiz(self, quiz_id: str) -> QuizDetailResponse:
        loaded = self.quiz_repository.get_quiz_with_questions(quiz_id)
        if loaded is None:
            raise QuizNotFoundError(quiz_id)
        summary, questions, attempts = loaded
        return QuizDetailResponse(
            quiz=summary,
            questions=[q.to_public_view() for q in questions],
            attempts=attempts,
        )

    def delete_quiz(self, quiz_id: str) -> dict[str, Any]:
        deleted = self.quiz_repository.delete_quiz(quiz_id)
        if not deleted:
            raise QuizNotFoundError(quiz_id)
        return {"deleted": True, "quiz_id": quiz_id}

    # ------------------------------------------------------------------
    # Attempt Lifecycle & Confidentiality Enforcement
    # ------------------------------------------------------------------

    def start_attempt(
        self, quiz_id: str, request: QuizAttemptStartRequest
    ) -> QuizAttemptDetailResponse:
        loaded = self.quiz_repository.get_quiz_with_questions(quiz_id)
        if loaded is None:
            raise QuizNotFoundError(quiz_id)
        quiz_summary, all_questions, _ = loaded
        if not all_questions:
            raise QuizValidationError("Cannot start an attempt for a quiz with zero questions.")

        mode = request.mode or quiz_summary.default_mode
        selected_questions = list(all_questions)

        if request.retry_filter != "all":
            if not request.parent_attempt_id:
                raise QuizValidationError(
                    "parent_attempt_id is required when retrying wrong or flagged questions."
                )
            parent_bundle = self.quiz_repository.get_attempt_bundle(request.parent_attempt_id)
            if parent_bundle is None or parent_bundle[0].id != quiz_id:
                raise QuizAttemptNotFoundError(request.parent_attempt_id)
            _, parent_att, _, _, parent_answers = parent_bundle
            if parent_att.status == "in_progress":
                raise QuizValidationError(
                    "Submit the parent attempt before retrying missed or flagged questions."
                )
            filtered: list[StoredQuizQuestion] = []
            parent_q_ids = set(parent_att.question_ids or [q.id for q in all_questions])
            for q in all_questions:
                if q.id not in parent_q_ids:
                    continue
                row = parent_answers.get(q.id)
                if request.retry_filter == "wrong_only":
                    if row is None or not bool(row.get("is_correct")):
                        filtered.append(q)
                elif request.retry_filter == "flagged_only":
                    if row is not None and bool(row.get("flagged_for_review")):
                        filtered.append(q)
            if not filtered:
                raise QuizValidationError(
                    f"No questions matched retry filter '{request.retry_filter}'."
                )
            selected_questions = filtered

        randomize_q = (
            request.randomize_question_order
            if request.randomize_question_order is not None
            else quiz_summary.randomize_question_order
        )
        randomize_o = (
            request.randomize_option_order
            if request.randomize_option_order is not None
            else quiz_summary.randomize_option_order
        )

        question_order = [q.id for q in selected_questions]
        if randomize_q and len(question_order) > 1:
            random.shuffle(question_order)

        option_orders: dict[str, list[str]] = {}
        for q in selected_questions:
            if not q.options or q.question_type == "true_false":
                continue
            opt_ids = [o.id for o in q.options]
            if q.question_type == "sequence_ordering":
                # Always shuffle ordering steps relative to solution order so solution isn't given away
                shuffled = list(q.answer_key.correct_order_ids or opt_ids)
                if len(shuffled) > 1:
                    random.shuffle(shuffled)
                    if shuffled == (q.answer_key.correct_order_ids or opt_ids):
                        shuffled = shuffled[1:] + shuffled[:1]
                option_orders[q.id] = shuffled
            elif randomize_o and len(opt_ids) > 1:
                shuffled = list(opt_ids)
                random.shuffle(shuffled)
                option_orders[q.id] = shuffled

        time_limit = (
            request.time_limit_seconds
            if request.time_limit_seconds is not None
            else quiz_summary.time_limit_seconds
        )
        now_dt = _utc_now()
        started_at = now_dt.isoformat()
        expires_at = (
            (now_dt + timedelta(seconds=time_limit)).isoformat() if time_limit else None
        )
        max_score = round(sum(q.points for q in selected_questions), 2)
        attempt_id = f"qa_{uuid4().hex[:14]}"

        self.quiz_repository.create_attempt(
            attempt_id=attempt_id,
            quiz_id=quiz_id,
            document_id=quiz_summary.document_id,
            mode=mode,
            question_order=question_order,
            option_orders=option_orders,
            time_limit_seconds=time_limit,
            started_at=started_at,
            expires_at=expires_at,
            max_score=max_score,
            parent_attempt_id=request.parent_attempt_id,
            retry_filter=request.retry_filter,
        )
        return self.get_attempt(attempt_id)

    def _expire_if_needed(self, attempt_id: str) -> bool:
        """Auto-finalize an in-progress attempt cleanly once server UTC expires_at passes."""
        bundle = self.quiz_repository.get_attempt_bundle(attempt_id)
        if bundle is None:
            raise QuizAttemptNotFoundError(attempt_id)
        _, attempt, _, _, _ = bundle
        if attempt.status != "in_progress" or not attempt.expires_at:
            return False
        exp_dt = _parse_iso(attempt.expires_at)
        if exp_dt is not None and _utc_now() >= exp_dt:
            self._finalize_attempt_internal(
                attempt_id=attempt_id,
                target_status="expired",
                auto_submitted=True,
                use_ai_grading=False,
            )
            return True
        return False

    def get_attempt(self, attempt_id: str) -> QuizAttemptDetailResponse:
        """Return active or finalized attempt respecting timer expiry and strict confidentiality."""
        self._expire_if_needed(attempt_id)
        bundle = self.quiz_repository.get_attempt_bundle(attempt_id)
        if bundle is None:
            raise QuizAttemptNotFoundError(attempt_id)
        quiz_summary, attempt, questions, option_orders, saved_answers = bundle

        # Keep hints disabled during strict timed assessment mode if desired, enabled in practice/after submit
        expose_hint = attempt.mode == "practice" or attempt.status in ("submitted", "expired")
        public_questions = [
            q.to_public_view(
                order_override=idx,
                option_order=option_orders.get(q.id),
                expose_hint=expose_hint,
            )
            for idx, q in enumerate(questions)
        ]
        answer_states = [
            build_saved_answer_state(
                raw_row=saved_answers.get(q.id),
                question=q,
                mode=attempt.mode,
                attempt_status=attempt.status,
            )
            for q in questions
        ]
        return QuizAttemptDetailResponse(
            quiz=quiz_summary,
            attempt=attempt,
            questions=public_questions,
            answers=answer_states,
        )

    async def save_answer(
        self,
        *,
        attempt_id: str,
        question_id: str,
        request: SaveAnswerRequest,
    ) -> SavedAnswerState:
        """Persist draft answer / review flag; reveal feedback ONLY if Practice + check_answer=True."""
        if self._expire_if_needed(attempt_id):
            raise QuizAttemptSubmittedError(
                "Time limit expired; your attempt has been finalized and answers are locked."
            )

        bundle = self.quiz_repository.get_attempt_bundle(attempt_id)
        if bundle is None:
            raise QuizAttemptNotFoundError(attempt_id)
        quiz_summary, attempt, questions, _, saved_answers = bundle

        if attempt.status in ("submitted", "expired"):
            raise QuizAttemptSubmittedError()

        question = next((q for q in questions if q.id == question_id), None)
        if question is None:
            raise QuizValidationError(
                f"Question '{question_id}' does not belong to attempt '{attempt_id}'."
            )

        existing_row = saved_answers.get(question_id)
        prev_resp = (
            StudentAnswerResponse.model_validate_json(existing_row["response_json"] or "{}")
            if existing_row
            else StudentAnswerResponse()
        )
        new_resp = request.response if request.response is not None else prev_resp
        flagged = (
            request.flagged_for_review
            if request.flagged_for_review is not None
            else (bool(existing_row["flagged_for_review"]) if existing_row else False)
        )
        time_spent = (
            request.time_spent_seconds
            if request.time_spent_seconds is not None
            else (int(existing_row["time_spent_seconds"]) if existing_row else 0)
        )
        answered_at = _utc_now_iso() if new_resp.has_content() else (
            existing_row["answered_at"] if existing_row else None
        )

        # Practice immediate check (strictly forbidden during Assessment mode!)
        is_practice_check = bool(request.check_answer and attempt.mode == "practice")
        checked_flag = bool(existing_row["checked_in_practice"]) if existing_row else False
        is_correct: bool | None = (
            None
            if not existing_row or existing_row["is_correct"] is None
            else bool(existing_row["is_correct"])
        )
        is_partial = bool(existing_row["is_partial"]) if existing_row else False
        earned_points: float | None = existing_row["earned_points"] if existing_row else None
        grading_method = existing_row["grading_method"] if existing_row else "pending"
        grading_feedback = existing_row["grading_feedback"] if existing_row else ""

        if is_practice_check and new_resp.has_content():
            checked_flag = True
            is_correct, is_partial, earned_points, grading_method, grading_feedback = (
                await self._grade_question(
                    question=question,
                    response=new_resp,
                    negative_marking=False,  # Practice Check shows genuine knowledge feedback without exam penalty
                    use_ai_grading=request.use_ai_grading,
                )
            )
        elif request.response is not None and not is_practice_check:
            # Clear stale Practice check state if learner edits an answer before re-checking
            if attempt.mode == "practice" and not checked_flag:
                is_correct = None
                earned_points = None
                grading_method = "pending"
                grading_feedback = ""

        ans_id = str(existing_row["id"]) if existing_row else f"qans_{uuid4().hex[:12]}"
        saved_row = self.quiz_repository.upsert_answer(
            answer_id=ans_id,
            attempt_id=attempt_id,
            question_id=question_id,
            response=new_resp,
            flagged_for_review=flagged,
            checked_in_practice=checked_flag,
            is_correct=is_correct,
            is_partial=is_partial,
            earned_points=earned_points,
            grading_method=grading_method,
            grading_feedback=grading_feedback,
            time_spent_seconds=time_spent,
            answered_at=answered_at,
        )
        return build_saved_answer_state(
            raw_row=saved_row,
            question=question,
            mode=attempt.mode,
            attempt_status=attempt.status,
        )

    async def submit_attempt(
        self, attempt_id: str, *, use_ai_grading: bool = False
    ) -> QuizResultSummary:
        """Finalize and deterministically grade an attempt on the backend (rejects double submit)."""
        bundle = self.quiz_repository.get_attempt_bundle(attempt_id)
        if bundle is None:
            raise QuizAttemptNotFoundError(attempt_id)
        _, attempt, _, _, _ = bundle
        if attempt.status in ("submitted", "expired"):
            raise QuizAttemptSubmittedError(
                "This quiz attempt has already been submitted and cannot be submitted again."
            )

        # Check server deadline cleanly on final submit
        is_expired = False
        if attempt.expires_at:
            exp_dt = _parse_iso(attempt.expires_at)
            if exp_dt is not None and _utc_now() > exp_dt + timedelta(seconds=2):
                is_expired = True

        await self._finalize_attempt_async(
            attempt_id=attempt_id,
            target_status="expired" if is_expired else "submitted",
            auto_submitted=is_expired,
            use_ai_grading=use_ai_grading,
        )
        return self.get_attempt_results(attempt_id)

    def _finalize_attempt_internal(
        self,
        *,
        attempt_id: str,
        target_status: str,
        auto_submitted: bool,
        use_ai_grading: bool,
    ) -> None:
        """Synchronous deterministic finalization used during lazy read-expiry checks."""
        bundle = self.quiz_repository.get_attempt_bundle(attempt_id)
        if bundle is None:
            return
        quiz_summary, attempt, questions, _, saved_answers = bundle
        if attempt.status != "in_progress":
            return

        now_dt = _utc_now()
        started_dt = _parse_iso(attempt.started_at) or now_dt
        elapsed = max(0, int((now_dt - started_dt).total_seconds()))
        if attempt.time_limit_seconds is not None:
            elapsed = min(elapsed, attempt.time_limit_seconds)

        graded_rows, totals = self._grade_all_sync(
            quiz_summary=quiz_summary,
            questions=questions,
            saved_answers=saved_answers,
        )
        self.quiz_repository.finalize_attempt_with_grades(
            attempt_id=attempt_id,
            status=target_status,
            submitted_at=now_dt.isoformat(),
            elapsed_seconds=elapsed,
            auto_submitted=auto_submitted,
            graded_answers=graded_rows,
            **totals,
        )

    async def _finalize_attempt_async(
        self,
        *,
        attempt_id: str,
        target_status: str,
        auto_submitted: bool,
        use_ai_grading: bool,
    ) -> None:
        bundle = self.quiz_repository.get_attempt_bundle(attempt_id)
        if bundle is None:
            raise QuizAttemptNotFoundError(attempt_id)
        quiz_summary, attempt, questions, _, saved_answers = bundle

        now_dt = _utc_now()
        started_dt = _parse_iso(attempt.started_at) or now_dt
        elapsed = max(0, int((now_dt - started_dt).total_seconds()))
        if attempt.time_limit_seconds is not None:
            elapsed = min(elapsed, attempt.time_limit_seconds)

        graded_rows: list[dict[str, Any]] = []
        total_score = 0.0
        max_score = 0.0
        correct_count = 0
        partial_count = 0
        wrong_count = 0
        unanswered_count = 0
        negative_deductions = 0.0

        for q in questions:
            max_score += q.points
            existing = saved_answers.get(q.id)
            resp = (
                StudentAnswerResponse.model_validate_json(existing["response_json"] or "{}")
                if existing
                else StudentAnswerResponse()
            )
            if not resp.has_content():
                unanswered_count += 1
                is_c, is_p, earned, method, fb = (
                    False,
                    False,
                    0.0,
                    "unanswered",
                    "Not answered before submission.",
                )
            else:
                is_c, is_p, earned, method, fb = await self._grade_question(
                    question=q,
                    response=resp,
                    negative_marking=quiz_summary.negative_marking_enabled,
                    use_ai_grading=use_ai_grading,
                )
                if is_c:
                    correct_count += 1
                elif is_p:
                    partial_count += 1
                else:
                    wrong_count += 1
                if earned < 0:
                    negative_deductions += abs(earned)
            total_score += earned
            graded_rows.append(
                {
                    "answer_id": str(existing["id"]) if existing else f"qans_{uuid4().hex[:12]}",
                    "question_id": q.id,
                    "response_json": resp.model_dump_json(),
                    "flagged_for_review": bool(existing["flagged_for_review"]) if existing else False,
                    "checked_in_practice": bool(existing["checked_in_practice"]) if existing else False,
                    "is_correct": is_c,
                    "is_partial": is_p,
                    "earned_points": round(earned, 2),
                    "grading_method": method,
                    "grading_feedback": fb,
                    "time_spent_seconds": int(existing["time_spent_seconds"]) if existing else 0,
                    "answered_at": existing["answered_at"] if existing else None,
                }
            )

        accuracy = (
            round(max(0.0, total_score) / max_score * 100.0, 1) if max_score > 0 else 0.0
        )
        self.quiz_repository.finalize_attempt_with_grades(
            attempt_id=attempt_id,
            status=target_status,
            submitted_at=now_dt.isoformat(),
            elapsed_seconds=elapsed,
            score=round(total_score, 2),
            max_score=round(max_score, 2),
            accuracy_percent=accuracy,
            correct_count=correct_count,
            partial_count=partial_count,
            wrong_count=wrong_count,
            unanswered_count=unanswered_count,
            negative_deductions=round(negative_deductions, 2),
            auto_submitted=auto_submitted,
            graded_answers=graded_rows,
        )

    def _grade_all_sync(
        self,
        *,
        quiz_summary: QuizSummary,
        questions: list[StoredQuizQuestion],
        saved_answers: dict[str, dict[str, Any]],
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        graded_rows: list[dict[str, Any]] = []
        total_score = 0.0
        max_score = 0.0
        correct_count = 0
        partial_count = 0
        wrong_count = 0
        unanswered_count = 0
        negative_deductions = 0.0

        for q in questions:
            max_score += q.points
            existing = saved_answers.get(q.id)
            resp = (
                StudentAnswerResponse.model_validate_json(existing["response_json"] or "{}")
                if existing
                else StudentAnswerResponse()
            )
            if not resp.has_content():
                unanswered_count += 1
                is_c, is_p, earned, method, fb = (
                    False,
                    False,
                    0.0,
                    "unanswered",
                    "Not answered before timer expired.",
                )
            else:
                is_c, is_p, earned, method, fb = self._grade_question_deterministic(
                    question=q,
                    response=resp,
                    negative_marking=quiz_summary.negative_marking_enabled,
                )
                if is_c:
                    correct_count += 1
                elif is_p:
                    partial_count += 1
                else:
                    wrong_count += 1
                if earned < 0:
                    negative_deductions += abs(earned)
            total_score += earned
            graded_rows.append(
                {
                    "answer_id": str(existing["id"]) if existing else f"qans_{uuid4().hex[:12]}",
                    "question_id": q.id,
                    "response_json": resp.model_dump_json(),
                    "flagged_for_review": bool(existing["flagged_for_review"]) if existing else False,
                    "checked_in_practice": bool(existing["checked_in_practice"]) if existing else False,
                    "is_correct": is_c,
                    "is_partial": is_p,
                    "earned_points": round(earned, 2),
                    "grading_method": method,
                    "grading_feedback": fb,
                    "time_spent_seconds": int(existing["time_spent_seconds"]) if existing else 0,
                    "answered_at": existing["answered_at"] if existing else None,
                }
            )

        accuracy = (
            round(max(0.0, total_score) / max_score * 100.0, 1) if max_score > 0 else 0.0
        )
        return graded_rows, {
            "score": round(total_score, 2),
            "max_score": round(max_score, 2),
            "accuracy_percent": accuracy,
            "correct_count": correct_count,
            "partial_count": partial_count,
            "wrong_count": wrong_count,
            "unanswered_count": unanswered_count,
            "negative_deductions": round(negative_deductions, 2),
        }

    async def _grade_question(
        self,
        *,
        question: StoredQuizQuestion,
        response: StudentAnswerResponse,
        negative_marking: bool,
        use_ai_grading: bool,
    ) -> tuple[bool, bool, float, str, str]:
        is_c, is_p, pts, method, fb = self._grade_question_deterministic(
            question=question,
            response=response,
            negative_marking=negative_marking,
        )
        # Optional clearly labeled AI grading ONLY for written short/conceptual questions when opted-in
        if (
            use_ai_grading
            and not is_c
            and question.question_type in ("short_answer", "conceptual_reasoning")
            and len(response.text_answer.strip()) >= 12
        ):
            try:
                eval_res = await self.ai_provider.generate_structured(
                    system_prompt=(
                        "Evaluate the student written answer conservatively against the rubric and source explanation. "
                        "Award score_fraction in [0, 1]. Be concise and honest."
                    ),
                    user_prompt=(
                        f"QUESTION: {question.prompt}\n"
                        f"EXPECTED_ANSWER: {question.answer_key.expected_answer}\n"
                        f"RUBRIC: {', '.join(question.answer_key.rubric_points)}\n"
                        f"STUDENT_ANSWER: {response.text_answer}"
                    ),
                    response_model=_DraftAIWrittenEvaluation,
                    temperature=0.0,
                    max_output_tokens=400,
                )
                ev = eval_res.parsed
                ai_pts = round(question.points * ev.score_fraction, 2)
                return (
                    ev.is_correct,
                    ev.is_partial and not ev.is_correct,
                    ai_pts,
                    "ai_evaluated",
                    f"AI Rubric Assessment: {ev.feedback}",
                )
            except Exception:
                # Fall back silently to deterministic grading result rather than failing submission
                pass
        return is_c, is_p, pts, method, fb

    def _grade_question_deterministic(
        self,
        *,
        question: StoredQuizQuestion,
        response: StudentAnswerResponse,
        negative_marking: bool,
    ) -> tuple[bool, bool, float, str, str]:
        key = question.answer_key
        qtype = question.question_type
        neg_penalty = -abs(question.negative_points) if (negative_marking and question.negative_points > 0) else 0.0

        if qtype == "single_choice" or (qtype == "equation_interpretation" and question.options):
            picked = (response.selected_option_id or "").strip()
            if not picked:
                return False, False, 0.0, "deterministic", "No option selected."
            if picked == key.correct_option_id:
                return True, False, question.points, "deterministic", "Correct option selected."
            return False, False, neg_penalty, "deterministic", "Selected option does not match the verified source derivation."

        if qtype == "true_false":
            picked_bool = response.selected_bool
            if picked_bool is None and response.selected_option_id in ("true", "false"):
                picked_bool = response.selected_option_id == "true"
            if picked_bool is None:
                return False, False, 0.0, "deterministic", "Select True or False."
            if picked_bool == key.correct_bool:
                return True, False, question.points, "deterministic", "Correct."
            return False, False, neg_penalty, "deterministic", f"Incorrect — statement is {'True' if key.correct_bool else 'False'}."

        if qtype == "multiple_choice":
            expected_set = set(key.correct_option_ids)
            picked_set = set(response.selected_option_ids)
            if not picked_set:
                return False, False, 0.0, "deterministic", "No options selected."
            if picked_set == expected_set:
                return True, False, question.points, "deterministic", "All correct options selected."
            hits = len(picked_set & expected_set)
            wrong = len(picked_set - expected_set)
            raw_frac = (hits - wrong) / max(1, len(expected_set))
            if raw_frac > 0:
                partial_pts = round(question.points * raw_frac, 2)
                return (
                    False,
                    True,
                    partial_pts,
                    "deterministic",
                    f"Partial credit ({hits} correct, {wrong} extra selection{'s' if wrong != 1 else ''}).",
                )
            return False, False, neg_penalty, "deterministic", "Selected choices did not match the expected set."

        if qtype == "numerical":
            is_c, is_p, pts, method, fb = _grade_numerical(question, response)
            if not is_c and not is_p:
                pts = neg_penalty
            return is_c, is_p, pts, method, fb

        if qtype == "fill_blank":
            total_blanks = len(question.blanks)
            if total_blanks == 0:
                return False, False, 0.0, "deterministic", "Invalid blank definition."
            matched = 0
            missed_labels: list[str] = []
            for slot in question.blanks:
                stu_raw = response.blank_values.get(slot.blank_id, "")
                stu_norm = _normalize_text_token(stu_raw)
                accepted_list = key.blank_answers.get(slot.blank_id, [])
                ok = False
                for acc in accepted_list:
                    acc_norm = _normalize_text_token(acc)
                    if stu_norm == acc_norm and stu_norm != "":
                        ok = True
                        break
                    # Try numeric equivalence if both parse as floats
                    try:
                        if stu_norm and abs(float(stu_norm) - float(acc_norm)) <= 1e-6:
                            ok = True
                            break
                    except ValueError:
                        pass
                if ok:
                    matched += 1
                else:
                    missed_labels.append(slot.label)
            if matched == total_blanks:
                return True, False, question.points, "deterministic", "All blanks match expected values."
            if matched > 0:
                pts = round(question.points * (matched / total_blanks), 2)
                return (
                    False,
                    True,
                    pts,
                    "deterministic",
                    f"Matched {matched}/{total_blanks} blanks. Review: {', '.join(missed_labels)}.",
                )
            return False, False, neg_penalty, "deterministic", "Filled values do not match expected answers."

        if qtype == "sequence_ordering":
            expected_order = key.correct_order_ids or [o.id for o in question.options]
            picked_order = [pid for pid in response.ordered_ids if pid]
            if len(picked_order) != len(expected_order):
                return False, False, 0.0, "ordering_exact", "Order all items before checking."
            if picked_order == expected_order:
                return True, False, question.points, "ordering_exact", "Exact sequence order matches the source derivation."
            exact_positions = sum(1 for a, b in zip(picked_order, expected_order) if a == b)
            if exact_positions >= max(1, len(expected_order) // 2):
                pts = round(question.points * (exact_positions / len(expected_order)), 2)
                return (
                    False,
                    True,
                    pts,
                    "ordering_exact",
                    f"{exact_positions}/{len(expected_order)} steps in exact target position.",
                )
            return False, False, neg_penalty, "ordering_exact", "Step sequence differs from the verified derivation order."

        # short_answer / conceptual_reasoning / open equation_interpretation
        is_c, is_p, pts, fb = _evaluate_keyword_rubric(
            response.text_answer,
            keywords=key.accepted_keywords,
            rubric_points=key.rubric_points,
            expected_answer=key.expected_answer,
            min_matches=key.min_keyword_matches,
            max_points=question.points,
        )
        if not is_c and not is_p:
            pts = neg_penalty
        return is_c, is_p, pts, "keyword_rubric", fb

    # ------------------------------------------------------------------
    # Results, Breakdown & Retry
    # ------------------------------------------------------------------

    def get_attempt_results(self, attempt_id: str) -> QuizResultSummary:
        """Return full post-submission results & grounded review items (never leaks pre-submit)."""
        self._expire_if_needed(attempt_id)
        bundle = self.quiz_repository.get_attempt_bundle(attempt_id)
        if bundle is None:
            raise QuizAttemptNotFoundError(attempt_id)
        quiz_summary, attempt, questions, option_orders, saved_answers = bundle

        if attempt.mode == "assessment" and attempt.status == "in_progress":
            raise QuizAttemptSubmittedError(
                "Assessment answers and explanations remain confidential until you submit your quiz."
            )
        if attempt.mode == "practice" and attempt.status == "in_progress":
            raise QuizAttemptSubmittedError(
                "Finish and submit your attempt to view full score breakdown and consolidated results."
            )

        review_items: list[QuizQuestionReviewItem] = []
        topic_stats: dict[str, dict[str, Any]] = {}
        diff_stats: dict[str, dict[str, Any]] = {}

        for idx, q in enumerate(questions):
            pub = q.to_public_view(
                order_override=idx,
                option_order=option_orders.get(q.id),
                expose_hint=True,
            )
            ans_state = build_saved_answer_state(
                raw_row=saved_answers.get(q.id),
                question=q,
                mode=attempt.mode,
                attempt_status=attempt.status,
            )
            review_items.append(
                QuizQuestionReviewItem(
                    question=pub,
                    student_answer=ans_state,
                    answer_key=q.answer_key,
                    explanation=q.explanation,
                )
            )

            t_key = q.topic_id or q.topic_title or "general"
            t_bucket = topic_stats.setdefault(
                t_key,
                {
                    "topic_id": q.topic_id,
                    "topic_title": q.topic_title or "Document Concepts",
                    "question_count": 0,
                    "correct_count": 0,
                    "partial_count": 0,
                    "wrong_count": 0,
                    "unanswered_count": 0,
                    "earned_points": 0.0,
                    "max_points": 0.0,
                },
            )
            t_bucket["question_count"] += 1
            t_bucket["max_points"] += q.points
            earned = float(ans_state.earned_points or 0.0)
            t_bucket["earned_points"] += earned
            if not ans_state.has_answer:
                t_bucket["unanswered_count"] += 1
            elif ans_state.is_correct:
                t_bucket["correct_count"] += 1
            elif ans_state.is_partial:
                t_bucket["partial_count"] += 1
            else:
                t_bucket["wrong_count"] += 1

            d_bucket = diff_stats.setdefault(
                q.difficulty,
                {
                    "difficulty": q.difficulty,
                    "question_count": 0,
                    "correct_count": 0,
                    "earned_points": 0.0,
                    "max_points": 0.0,
                },
            )
            d_bucket["question_count"] += 1
            d_bucket["max_points"] += q.points
            d_bucket["earned_points"] += earned
            if ans_state.is_correct:
                d_bucket["correct_count"] += 1

        topic_breakdown: list[TopicBreakdownItem] = []
        weak_topics: list[str] = []
        for tb in topic_stats.values():
            acc = (
                round(max(0.0, tb["earned_points"]) / tb["max_points"] * 100.0, 1)
                if tb["max_points"] > 0
                else 0.0
            )
            item = TopicBreakdownItem(
                topic_id=tb["topic_id"],
                topic_title=tb["topic_title"],
                question_count=tb["question_count"],
                correct_count=tb["correct_count"],
                partial_count=tb["partial_count"],
                wrong_count=tb["wrong_count"],
                unanswered_count=tb["unanswered_count"],
                earned_points=round(tb["earned_points"], 2),
                max_points=round(tb["max_points"], 2),
                accuracy_percent=acc,
            )
            topic_breakdown.append(item)
            if acc < 70.0:
                weak_topics.append(item.topic_title)

        difficulty_breakdown: list[DifficultyBreakdownItem] = []
        for diff in ("easy", "medium", "hard"):
            db = diff_stats.get(diff)
            if not db:
                continue
            acc = (
                round(max(0.0, db["earned_points"]) / db["max_points"] * 100.0, 1)
                if db["max_points"] > 0
                else 0.0
            )
            difficulty_breakdown.append(
                DifficultyBreakdownItem(
                    difficulty=diff,  # type: ignore[arg-type]
                    question_count=db["question_count"],
                    correct_count=db["correct_count"],
                    earned_points=round(db["earned_points"], 2),
                    max_points=round(db["max_points"], 2),
                    accuracy_percent=acc,
                )
            )

        return QuizResultSummary(
            quiz=quiz_summary,
            attempt=attempt,
            topic_breakdown=topic_breakdown,
            difficulty_breakdown=difficulty_breakdown,
            weak_topics=weak_topics,
            review_items=review_items,
        )

    def retry_attempt(
        self, attempt_id: str, request: QuizRetryRequest
    ) -> QuizAttemptDetailResponse:
        bundle = self.quiz_repository.get_attempt_bundle(attempt_id)
        if bundle is None:
            raise QuizAttemptNotFoundError(attempt_id)
        quiz_summary, _, _, _, _ = bundle
        return self.start_attempt(
            quiz_summary.id,
            QuizAttemptStartRequest(
                mode=request.mode,
                time_limit_seconds=request.time_limit_seconds,
                parent_attempt_id=attempt_id,
                retry_filter=request.retry_filter,
            ),
        )

    # ------------------------------------------------------------------
    # Real SQLite Analytics (Zero Fake Numbers)
    # ------------------------------------------------------------------

    def get_document_analytics(self, document_id: str) -> DocumentQuizAnalyticsResponse:
        if self.document_repository.get_document(document_id) is None:
            raise DocumentNotFoundError(document_id)

        total_quizzes, completed_attempts, graded_rows = (
            self.quiz_repository.get_document_analytics_rows(document_id)
        )
        if not completed_attempts:
            return DocumentQuizAnalyticsResponse(
                document_id=document_id,
                total_quizzes=total_quizzes,
                total_completed_attempts=0,
            )

        accuracies = [
            float(a.accuracy_percent)
            for a in completed_attempts
            if a.accuracy_percent is not None
        ]
        avg_acc = round(sum(accuracies) / len(accuracies), 1) if accuracies else None
        best_acc = max(accuracies) if accuracies else None

        topic_buckets: dict[str, dict[str, Any]] = {}
        diff_buckets: dict[str, dict[str, Any]] = {}
        total_answered = 0

        for r in graded_rows:
            if r["grading_method"] != "unanswered":
                total_answered += 1
            t_key = str(r["topic_id"] or r["topic_title"] or "general")
            tb = topic_buckets.setdefault(
                t_key,
                {
                    "topic_id": r["topic_id"],
                    "topic_title": r["topic_title"] or "Document Concepts",
                    "question_count": 0,
                    "correct_count": 0,
                    "partial_count": 0,
                    "wrong_count": 0,
                    "unanswered_count": 0,
                    "earned_points": 0.0,
                    "max_points": 0.0,
                },
            )
            tb["question_count"] += 1
            tb["max_points"] += float(r["max_points"] or 0.0)
            tb["earned_points"] += float(r["earned_points"] or 0.0)
            if r["grading_method"] == "unanswered":
                tb["unanswered_count"] += 1
            elif r["is_correct"]:
                tb["correct_count"] += 1
            elif r["is_partial"]:
                tb["partial_count"] += 1
            else:
                tb["wrong_count"] += 1

            diff = str(r["difficulty"])
            db = diff_buckets.setdefault(
                diff,
                {
                    "question_count": 0,
                    "correct_count": 0,
                    "earned_points": 0.0,
                    "max_points": 0.0,
                },
            )
            db["question_count"] += 1
            db["max_points"] += float(r["max_points"] or 0.0)
            db["earned_points"] += float(r["earned_points"] or 0.0)
            if r["is_correct"]:
                db["correct_count"] += 1

        topic_mastery: list[TopicBreakdownItem] = []
        weak_topics: list[str] = []
        for tb in topic_buckets.values():
            acc = (
                round(max(0.0, tb["earned_points"]) / tb["max_points"] * 100.0, 1)
                if tb["max_points"] > 0
                else 0.0
            )
            item = TopicBreakdownItem(
                topic_id=tb["topic_id"],
                topic_title=tb["topic_title"],
                question_count=tb["question_count"],
                correct_count=tb["correct_count"],
                partial_count=tb["partial_count"],
                wrong_count=tb["wrong_count"],
                unanswered_count=tb["unanswered_count"],
                earned_points=round(tb["earned_points"], 2),
                max_points=round(tb["max_points"], 2),
                accuracy_percent=acc,
            )
            topic_mastery.append(item)
            if acc < 70.0:
                weak_topics.append(item.topic_title)

        difficulty_mastery: list[DifficultyBreakdownItem] = []
        for diff in ("easy", "medium", "hard"):
            db = diff_buckets.get(diff)
            if not db:
                continue
            acc = (
                round(max(0.0, db["earned_points"]) / db["max_points"] * 100.0, 1)
                if db["max_points"] > 0
                else 0.0
            )
            difficulty_mastery.append(
                DifficultyBreakdownItem(
                    difficulty=diff,  # type: ignore[arg-type]
                    question_count=db["question_count"],
                    correct_count=db["correct_count"],
                    earned_points=round(db["earned_points"], 2),
                    max_points=round(db["max_points"], 2),
                    accuracy_percent=acc,
                )
            )

        return DocumentQuizAnalyticsResponse(
            document_id=document_id,
            total_quizzes=total_quizzes,
            total_completed_attempts=len(completed_attempts),
            average_accuracy_percent=avg_acc,
            best_accuracy_percent=best_acc,
            total_questions_answered=total_answered,
            recent_attempts=completed_attempts[:10],
            topic_mastery=topic_mastery,
            difficulty_mastery=difficulty_mastery,
            weak_topics=weak_topics,
        )
