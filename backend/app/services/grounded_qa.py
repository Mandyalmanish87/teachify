"""Document-grounded AI Tutor question answering with Day 8 teaching modes & strict citations."""

from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, Field

from app.core.exceptions import AIInvalidResponseError, DocumentNotFoundError
from app.db.document_repository import DocumentRepository
from app.db.lesson_repository import LessonRepository
from app.models.lesson import SourceReference, assert_safe_text
from app.models.qa import (
    AIProviderStatusResponse,
    ContextPagePreview,
    ContextPreviewResponse,
    ConversationTurn,
    GroundedAnswerRequest,
    GroundedAnswerResponse,
    GroundedConcept,
    GroundedEquation,
    GroundedExample,
    RetrievalDiagnostics,
    TeachingMode,
    audit_grounded_answer_citations,
)
from app.providers.base import AIProvider
from app.services.document_context import DocumentContextBuilder, QuestionContext

_MAX_HISTORY_TURNS = 6
_MAX_HISTORY_CHARS = 3200

_TEACHING_MODE_INSTRUCTIONS: dict[TeachingMode, str] = {
    "explain_simply": (
        "TEACHING MODE: EXPLAIN SIMPLY.\n"
        "- Use approachable beginner-friendly language and intuitive real-world analogies inside `supplementary_explanation`.\n"
        "- Define unfamiliar terminology and every physical symbol plainly.\n"
        "- Keep `main_explanation` concise, clear, and free of avoidable jargon."
    ),
    "step_by_step": (
        "TEACHING MODE: STEP BY STEP.\n"
        "- Populate `steps` with clean numbered reasoning stages so each logical step stands out.\n"
        "- Walk progressively through equations or circuit/mathematical derivations one stage at a time."
    ),
    "deep_dive": (
        "TEACHING MODE: DEEP DIVE.\n"
        "- Include technical rigor, underlying modeling assumptions, limitations, symbol definitions, and derivation nuances grounded in the PDF."
    ),
    "exam_prep": (
        "TEACHING MODE: EXAM PREPARATION.\n"
        "- Deliver concise crisp definitions, essential formulas in `equations`, common mistakes in `key_takeaways`, and a targeted practice prompt in `check_question`."
    ),
}

_QA_SYSTEM_PROMPT = """You are AI Learning Studio's interactive classroom tutor.
The uploaded PDF is the strict source of truth.

CRITICAL GROUNDING RULES:
1. Answer the student's question primarily from the provided EXTRACTED_PAGE_CONTENT slices and RECENT_CONVERSATION_CONTEXT (resolving pronouns like "it", "the second step", or follow-up examples accurately).
2. NEVER invent page numbers, section IDs, or quotes. Cite ONLY page numbers listed in AVAILABLE_SOURCE_PAGES_FOR_CITATION.
3. Always populate top-level `source_refs` with the retrieved page(s) backing `main_explanation`, in addition to nested `source_refs` on key_concepts, equations, and PDF examples.
4. Separate factual statements verified in the PDF (`main_explanation`, `document_evidence_summary`, `definition_from_pdf`, `steps`) from pedagogical intuition/analogies (`supplementary_explanation`, `explanation`). Set `is_from_pdf=false` on worked numerical examples you synthesize for teaching clarity.
5. Set `grounding_status` to `"grounded"` when retrieved PDF pages support the core answer, `"partially_grounded"` when the PDF partially covers the answer alongside intuition, or `"insufficient_source"` ONLY when retrieved pages lack relevant evidence for the question.
6. Keep responses natural and appropriately concise—do not write an essay for a simple question. Populate `steps`, `key_takeaways`, and `check_question` cleanly when helpful.
7. Return strictly valid JSON matching the schema. Do NOT output HTML, `<script>`, or markdown fences."""


# Lightweight outer schemas (unconstrained nested field bounds for Gemini grammar compatibility)
class _DraftQARef(BaseModel):
    page_number: int
    section_id: str | None = None
    quote_snippet: str = ""


class _DraftQAConcept(BaseModel):
    term: str
    definition_from_pdf: str
    explanation: str = ""
    source_refs: list[_DraftQARef] = Field(default_factory=list)


class _DraftQAEquation(BaseModel):
    label: str
    latex: str
    meaning: str
    source_refs: list[_DraftQARef] = Field(default_factory=list)


class _DraftQAExample(BaseModel):
    title: str
    summary: str
    is_from_pdf: bool = True
    source_refs: list[_DraftQARef] = Field(default_factory=list)


class _DraftGroundedQA(BaseModel):
    grounding_status: Literal["grounded", "partially_grounded", "insufficient_source"]
    main_explanation: str
    steps: list[str] = Field(default_factory=list)
    supplementary_explanation: str = ""
    document_evidence_summary: str = ""
    key_concepts: list[_DraftQAConcept] = Field(default_factory=list)
    equations: list[_DraftQAEquation] = Field(default_factory=list)
    examples: list[_DraftQAExample] = Field(default_factory=list)
    key_takeaways: list[str] = Field(default_factory=list)
    check_question: str = ""
    follow_up_resolution: str = ""
    source_refs: list[_DraftQARef] = Field(default_factory=list)
    follow_up_suggestions: list[str] = Field(default_factory=list)


def _bound_conversation_history(
    turns: list[ConversationTurn], *, lesson_summary: str = ""
) -> list[tuple[str, str]]:
    bounded: list[tuple[str, str]] = []
    remaining = _MAX_HISTORY_CHARS

    if lesson_summary:
        clipped = lesson_summary[:800]
        bounded.append(("system", clipped))
        remaining -= len(clipped)

    for turn in turns[-_MAX_HISTORY_TURNS:]:
        text = turn.content.strip()
        if not text or remaining < 80:
            continue
        if len(text) > remaining:
            text = text[: remaining - 3].rstrip() + "..."
        bounded.append((turn.role, text))
        remaining -= len(text)
    return bounded


def _build_diagnostics(ctx: QuestionContext) -> RetrievalDiagnostics:
    text_pages_count = sum(1 for p in ctx.document.pages if p.has_meaningful_text and p.text.strip())
    return RetrievalDiagnostics(
        total_pages=ctx.document.page_count,
        text_pages_searched=text_pages_count,
        ocr_needed_pages_skipped=ctx.ocr_needed_pages_skipped,
        empty_pages_skipped=ctx.empty_pages_skipped,
        pages_retrieved=ctx.page_numbers,
        matched_keywords=ctx.matched_keywords,
        context_chars=ctx.context_chars,
        truncated=ctx.truncated,
        has_relevant_matches=ctx.has_relevant_matches,
    )


def _map_refs(
    refs: list[_DraftQARef],
    document_id: str,
    fallback_pages: list[int] | None = None,
) -> list[SourceReference]:
    if not refs and fallback_pages:
        return [
            SourceReference(
                document_id=document_id,
                page_number=p,
                section_id=None,
                quote_snippet="",
            )
            for p in fallback_pages[:1]
        ]
    return [
        SourceReference(
            document_id=document_id,
            page_number=ref.page_number,
            section_id=ref.section_id,
            quote_snippet=ref.quote_snippet[:240],
        )
        for ref in refs
    ]


class GroundedQAService:
    """Coordinates SQLite page retrieval, AI provider execution, teaching modes, and citation checks."""

    def __init__(
        self,
        *,
        ai_provider: AIProvider,
        context_builder: DocumentContextBuilder,
        document_repository: DocumentRepository,
        lesson_repository: LessonRepository | None = None,
    ) -> None:
        self.ai_provider = ai_provider
        self.context_builder = context_builder
        self.document_repository = document_repository
        self.lesson_repository = lesson_repository

    def get_provider_status(self) -> AIProviderStatusResponse:
        status = self.ai_provider.get_status()
        return AIProviderStatusResponse(
            provider=status.provider,
            primary_model=status.primary_model,
            fallback_models=list(status.fallback_models),
            configured=status.configured,
            available=status.available,
            status_message=status.status_message,
            timeout_seconds=status.timeout_seconds,
            cooling_down_models=list(status.cooling_down_models),
        )

    def preview_context(
        self,
        *,
        document_id: str,
        question: str,
        page_constraints: list[int] | None = None,
    ) -> ContextPreviewResponse:
        ctx = self.context_builder.build_question_context(
            document_id=document_id,
            question=question,
            page_constraints=page_constraints,
        )
        diagnostics = _build_diagnostics(ctx)
        previews = [
            ContextPagePreview(
                page_number=s.page_number,
                char_count=len(s.text),
                truncated=s.truncated,
                excerpt=(s.text[:260].rstrip() + "...") if len(s.text) > 260 else s.text,
            )
            for s in ctx.pages_included
        ]
        return ContextPreviewResponse(
            document_id=ctx.document.document_id,
            question=question,
            diagnostics=diagnostics,
            pages=previews,
        )

    async def answer_question(
        self,
        request: GroundedAnswerRequest,
        *,
        lesson_context_override: str = "",
        priority_pages: Sequence[int] = (),
    ) -> GroundedAnswerResponse:
        lesson_context_note = lesson_context_override.strip()
        if not lesson_context_note and request.lesson_id and self.lesson_repository is not None:
            lesson = self.lesson_repository.get_lesson(request.lesson_id)
            if lesson is not None and lesson.document_id == request.document_id:
                topic_part = ""
                if request.topic_id:
                    topic = next((t for t in lesson.topics if t.id == request.topic_id), None)
                    if topic is not None:
                        topic_part = f" | Current Topic: {topic.title}"
                lesson_context_note = f"Active Lesson: {lesson.subject}{topic_part}"

        history_turns = _bound_conversation_history(
            request.conversation_history, lesson_summary=lesson_context_note
        )
        ctx = self.context_builder.build_question_context(
            document_id=request.document_id,
            question=request.question,
            page_constraints=request.page_constraints,
            conversation_history=history_turns,
            priority_pages=priority_pages,
        )
        diagnostics = _build_diagnostics(ctx)
        doc_title = ctx.document.metadata.title or ctx.document.filename

        if not ctx.has_relevant_matches or not ctx.pages_included:
            ocr_note = (
                f" Note: {len(ctx.ocr_needed_pages_skipped)} scanned/image-only page(s) in this PDF "
                "do not yet have selectable OCR text."
                if ctx.ocr_needed_pages_skipped
                else ""
            )
            section_titles = [sec.title for sec in ctx.document.sections[:4]]
            topic_suggestions = (
                [f"Explain {title}" for title in section_titles[:3]]
                if section_titles
                else [f"Summarize key concepts covered in {doc_title}"]
            )
            return GroundedAnswerResponse(
                document_id=ctx.document.document_id,
                document_title=doc_title,
                question=request.question,
                grounding_status="insufficient_source",
                teaching_mode=request.teaching_mode,
                main_explanation=(
                    f"No relevant material matching '{request.question}' was found in the extracted text "
                    f"of '{doc_title}' ({ctx.document.page_count} pages).{ocr_note}"
                ),
                supplementary_explanation=(
                    "To protect citation accuracy, I will not guess or invent unsupported claims from this PDF. "
                    "Try asking about topics covered in its outline or inspect the source pages directly."
                ),
                document_evidence_summary="",
                key_concepts=[],
                equations=[],
                examples=[],
                key_takeaways=[],
                check_question="",
                follow_up_resolution="",
                source_refs=[],
                follow_up_suggestions=topic_suggestions,
                retrieval=diagnostics,
                provider=self.ai_provider.provider_name,
                model=self.ai_provider.model_name,
                latency_ms=0,
                fallback_used=False,
            )

        mode_instruction = _TEACHING_MODE_INSTRUCTIONS.get(
            request.teaching_mode, _TEACHING_MODE_INSTRUCTIONS["step_by_step"]
        )
        system_prompt = f"{_QA_SYSTEM_PROMPT}\n\n{mode_instruction}"

        result = await self.ai_provider.generate_contextual_response(
            system_prompt=system_prompt,
            context_block=ctx.rendered_context,
            user_question=request.question,
            response_model=_DraftGroundedQA,
            conversation_history=history_turns,
            temperature=0.2,
            max_output_tokens=4096,
        )
        draft: _DraftGroundedQA = result.parsed

        fallback_pages = [
            r.page_number for r in draft.source_refs if r.page_number in set(ctx.page_numbers)
        ] or list(ctx.page_numbers[:1])

        mapped_top_refs = _map_refs(draft.source_refs, ctx.document.document_id)
        mapped_concepts = [
            GroundedConcept(
                term=c.term.strip(),
                definition_from_pdf=c.definition_from_pdf.strip(),
                explanation=c.explanation.strip(),
                source_refs=_map_refs(c.source_refs, ctx.document.document_id, fallback_pages),
            )
            for c in draft.key_concepts
            if c.term.strip() and c.definition_from_pdf.strip()
        ]
        mapped_equations = [
            GroundedEquation(
                label=eq.label.strip(),
                latex=eq.latex.strip(),
                meaning=eq.meaning.strip(),
                source_refs=_map_refs(eq.source_refs, ctx.document.document_id, fallback_pages),
            )
            for eq in draft.equations
            if eq.label.strip() and eq.latex.strip() and eq.meaning.strip()
        ]
        mapped_examples = [
            GroundedExample(
                title=ex.title.strip(),
                summary=ex.summary.strip(),
                is_from_pdf=ex.is_from_pdf,
                source_refs=_map_refs(ex.source_refs, ctx.document.document_id),
            )
            for ex in draft.examples
            if ex.title.strip() and ex.summary.strip()
        ]

        deduped_refs: list[SourceReference] = []
        seen_ref_keys: set[tuple[int, str | None]] = set()
        for ref in [
            *mapped_top_refs,
            *(ref for c in mapped_concepts for ref in c.source_refs),
            *(ref for eq in mapped_equations for ref in eq.source_refs),
            *(ref for ex in mapped_examples if ex.is_from_pdf for ref in ex.source_refs),
        ]:
            key = (ref.page_number, ref.section_id)
            if key not in seen_ref_keys:
                seen_ref_keys.add(key)
                deduped_refs.append(ref)

        effective_top_refs = mapped_top_refs or deduped_refs

        status_normalized = draft.grounding_status.strip().lower()
        if status_normalized not in {"grounded", "partially_grounded", "insufficient_source"}:
            status_normalized = "partially_grounded" if effective_top_refs else "insufficient_source"
        if status_normalized == "grounded" and not effective_top_refs:
            raise AIInvalidResponseError(
                "AI claimed grounded status without providing supporting PDF page references."
            )

        try:
            assert_safe_text(draft.main_explanation, "main_explanation")
            answer = GroundedAnswerResponse(
                document_id=ctx.document.document_id,
                document_title=doc_title,
                question=request.question,
                grounding_status=status_normalized,  # type: ignore[arg-type]
                teaching_mode=request.teaching_mode,
                main_explanation=draft.main_explanation.strip(),
                steps=[s.strip() for s in draft.steps if s.strip()][:8],
                supplementary_explanation=draft.supplementary_explanation.strip(),
                document_evidence_summary=draft.document_evidence_summary.strip(),
                key_concepts=mapped_concepts,
                equations=mapped_equations,
                examples=mapped_examples,
                key_takeaways=[k.strip() for k in draft.key_takeaways if k.strip()][:5],
                check_question=draft.check_question.strip(),
                follow_up_resolution=draft.follow_up_resolution.strip(),
                source_refs=effective_top_refs,
                follow_up_suggestions=[
                    s.strip() for s in draft.follow_up_suggestions if s.strip()
                ][:4],
                retrieval=diagnostics,
                provider=result.usage.provider,
                model=result.usage.model,
                latency_ms=result.usage.latency_ms,
                fallback_used=result.usage.fallback_used,
                input_tokens=result.usage.input_tokens,
                output_tokens=result.usage.output_tokens,
            )
        except ValueError as exc:
            raise AIInvalidResponseError(
                f"AI response failed safety validation: {exc}"
            ) from exc

        audit_grounded_answer_citations(
            answer,
            document=ctx.document,
            retrieved_pages=set(ctx.page_numbers),
        )
        return answer
