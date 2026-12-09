"""Document-grounded AI Tutor QA with Day 9 claim-level evidence verification & confidence states."""

from collections.abc import Sequence
import re
from typing import Literal

from pydantic import BaseModel, Field

from app.core.exceptions import AIInvalidResponseError, DocumentNotFoundError
from app.db.document_repository import DocumentRepository
from app.db.lesson_repository import LessonRepository
from app.models.document import DocumentDetail
from app.models.evidence import DocumentEvidenceUnit
from app.models.lecture import LectureContextSnapshot
from app.models.lesson import SourceReference, assert_safe_text
from app.models.qa import (
    AIProviderStatusResponse,
    ClaimSupportType,
    ContextPagePreview,
    ContextPreviewResponse,
    ConversationTurn,
    EvidenceCitation,
    EvidenceStatus,
    GroundedAnswerRequest,
    GroundedAnswerResponse,
    GroundedClaim,
    GroundedConcept,
    GroundedEquation,
    GroundedExample,
    RetrievalDiagnostics,
    RetrievedEvidenceSummary,
    TeachingMode,
    audit_grounded_answer_citations,
)
from app.models.whiteboard import WhiteboardContextSnapshot
from app.providers.base import AIProvider
from app.services.document_context import (
    DocumentContextBuilder,
    QuestionContext,
    extract_domain_tokens,
    extract_symbol_tokens,
    normalize_for_search,
)

_MAX_HISTORY_TURNS = 6
_MAX_HISTORY_CHARS = 3200
_EXCERPT_LIMIT = 240
_EVIDENCE_EXCERPT_LIMIT = 300
_NUMERIC_CONST_RE = re.compile(r"\b\d+(?:\.\d+)?\b")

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

CRITICAL EVIDENCE & GROUNDING RULES:
1. Answer the student's question using ONLY the provided `[EVIDENCE id=...]` passages in EXTRACTED_PAGE_CONTENT and RECENT_CONVERSATION_CONTEXT (resolving pronouns like "it", "that equation", "the second step", or follow-up requests accurately).
2. NEVER invent `evidence_id` values, page numbers, section IDs, or quotes. Cite ONLY `page_number` values listed in AVAILABLE_SOURCE_PAGES_FOR_CITATION and `evidence_id` values listed in AVAILABLE_EVIDENCE_IDS_FOR_CITATION.
3. Populate `claims` for each key factual statement in your answer:
   - Set `support_type` to:
     * `"direct_pdf"` when the cited `evidence_ids` directly state or mathematically express the claim;
     * `"inferred_from_pdf"` when the claim reasonably interprets or combines retrieved passages;
     * `"supplementary"` when adding general background intuition or limitations NOT explicitly stated in the PDF (leave `evidence_ids=[]`);
     * `"insufficient_source"` when the retrieved passages do not confirm that claim (leave `evidence_ids=[]`).
   - Do NOT claim the PDF proves limits, applications, or assumptions that are absent from retrieved text.
4. Set `evidence_status` transparently:
   - `"strong_support"` when all key factual claims are directly verified by cited passages;
   - `"partial_support"` when the PDF covers part of the answer while gaps, approximations, or unverified aspects remain;
   - `"supplementary"` when relying primarily on general knowledge rather than explicit PDF statements;
   - `"insufficient_source"` when retrieved passages lack relevant evidence.
   Keep `grounding_status` aligned (`"grounded"`, `"partially_grounded"`, or `"insufficient_source"`).
5. Always populate top-level `source_refs` with verified `page_number` and `evidence_id` values backing `main_explanation`, plus nested `source_refs` on key_concepts, equations, and PDF examples (`is_from_pdf=true`). Set `is_from_pdf=false` on worked practice examples you construct.
6. Format mathematical expressions inside prose using LaTeX delimiters (`\\( ... \\)` inline and `\\[ ... \\]` for standalone derivations) and place structured formulas in `equations[].latex`. Return strictly valid JSON matching the schema without HTML, `<script>`, or markdown fences."""


# Lightweight outer schemas (unconstrained nested field bounds for Gemini grammar compatibility)
class _DraftQARef(BaseModel):
    page_number: int
    section_id: str | None = None
    quote_snippet: str = ""
    evidence_id: str | None = None


class _DraftClaim(BaseModel):
    claim_text: str
    support_type: Literal[
        "direct_pdf", "inferred_from_pdf", "supplementary", "insufficient_source"
    ] = "direct_pdf"
    evidence_ids: list[str] = Field(default_factory=list)
    page_numbers: list[int] = Field(default_factory=list)
    supplementary_note: str = ""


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
    evidence_status: Literal[
        "strong_support", "partial_support", "supplementary", "insufficient_source"
    ] = "strong_support"
    evidence_status_explanation: str = ""
    main_explanation: str
    claims: list[_DraftClaim] = Field(default_factory=list)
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


def _trim_excerpt(text: str, limit: int = _EXCERPT_LIMIT) -> str:
    compact = re.sub(r"\s+", " ", text).strip()
    if len(compact) <= limit:
        return compact
    return compact[: limit - 3].rstrip() + "..."


def _unit_to_citation(unit: DocumentEvidenceUnit) -> EvidenceCitation:
    return EvidenceCitation(
        evidence_id=unit.evidence_id,
        document_id=unit.document_id,
        page_number=unit.page_number,
        paragraph_index=unit.paragraph_index,
        section_id=unit.section_id,
        start_offset=unit.start_offset,
        end_offset=unit.end_offset,
        excerpt=_trim_excerpt(unit.text, _EVIDENCE_EXCERPT_LIMIT),
    )


def _format_whiteboard_note(wb: WhiteboardContextSnapshot | None) -> str:
    if wb is None:
        return ""
    lines = [
        f"ACTIVE_WHITEBOARD_STEP ({wb.step_number}/{wb.total_steps}): {wb.step_title or wb.scene_title}"
    ]
    if wb.visual_type and wb.visual_type != "whiteboard":
        lines.append(
            f"VISUAL_LENS ({wb.visual_type}, grounding={wb.grounding_mode}): {wb.active_component_title or wb.scene_title}"
        )
    if wb.step_explanation:
        lines.append(f"Step Summary: {wb.step_explanation[:260]}")
    if wb.visual_details:
        details = "; ".join(wb.visual_details[:8])
        lines.append(f"Active Visual Structure: {details[:420]}")
    if wb.visible_objects:
        objs = "; ".join(
            f"{o.id} ({o.type}: {o.label or o.role_hint})"
            for o in wb.visible_objects[:15]
            if (o.label or o.role_hint or o.type in {"arrow", "equation", "highlight", "visual_component"})
        )
        if objs:
            lines.append(f"Visible Board Objects: {objs[:420]}")
    if wb.highlighted_ids:
        lines.append(f"Highlighted Object IDs: {', '.join(wb.highlighted_ids[:8])}")
    if wb.equations:
        lines.append(f"Equations Shown on Board: {'; '.join(wb.equations[:6])}")
    if wb.previous_equations:
        lines.append(f"Earlier Step Equations: {'; '.join(wb.previous_equations[:6])}")
    return "\n".join(lines)


def _format_lecture_note(lec: LectureContextSnapshot | None) -> str:
    if lec is None:
        return ""
    lines = [
        f"ACTIVE_LECTURE ({lec.lecture_id}): {lec.lecture_title or lec.topic_title}"
    ]
    if lec.section_title:
        lines.append(f"Current Section ({lec.section_id}): {lec.section_title}")
    lines.append(
        f"Current Segment ({lec.segment_type or 'explanation'} · {lec.segment_id}): {lec.segment_heading}"
    )
    if lec.segment_excerpt:
        lines.append(f"Segment Summary: {lec.segment_excerpt[:550]}")
    if lec.equations:
        lines.append(f"Segment Equations: {'; '.join(lec.equations[:5])}")
    if lec.visual_title:
        lines.append(f"Segment Visual ({lec.visual_id or ''}): {lec.visual_title}")
    if lec.previous_section_title or lec.previous_segment_heading:
        prev_parts = [p for p in (lec.previous_section_title, lec.previous_segment_heading) if p]
        lines.append(f"Previous Context: {' / '.join(prev_parts)}")
    if lec.source_pages:
        lines.append(f"Segment Pages: {lec.source_pages[:8]}")
    return "\n".join(lines)


def _bound_conversation_history(
    turns: list[ConversationTurn],
    *,
    lesson_summary: str = "",
    whiteboard_summary: str = "",
    lecture_summary: str = "",
) -> list[tuple[str, str]]:
    bounded: list[tuple[str, str]] = []
    remaining = _MAX_HISTORY_CHARS

    if lesson_summary:
        clipped = lesson_summary[:650]
        bounded.append(("system", clipped))
        remaining -= len(clipped)

    if whiteboard_summary:
        clipped_wb = whiteboard_summary[:750]
        bounded.append(("system", clipped_wb))
        remaining -= len(clipped_wb)

    if lecture_summary:
        clipped_lec = lecture_summary[:850]
        bounded.append(("system", clipped_lec))
        remaining -= len(clipped_lec)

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
    ranked_items = sorted(
        ctx.evidence_items,
        key=lambda item: (-item.score, item.unit.page_number, item.unit.paragraph_index),
    )
    evidence_summaries = [
        RetrievedEvidenceSummary(
            evidence_id=item.unit.evidence_id,
            page_number=item.unit.page_number,
            paragraph_index=item.unit.paragraph_index,
            section_id=item.unit.section_id,
            start_offset=item.unit.start_offset,
            end_offset=item.unit.end_offset,
            excerpt=_trim_excerpt(item.unit.text, _EXCERPT_LIMIT),
            score=item.score,
            score_reasons=item.score_reasons,
        )
        for item in ranked_items
    ]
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
        retrieved_evidence=evidence_summaries,
        knowledge_matches=ctx.knowledge_matches,
        retrieval_strategy=ctx.retrieval_strategy,
    )


def _enrich_ref_with_evidence(
    ref: SourceReference,
    *,
    evidence_by_id: dict[str, DocumentEvidenceUnit],
    units_by_page: dict[int, list[DocumentEvidenceUnit]],
) -> SourceReference:
    unit: DocumentEvidenceUnit | None = None
    if ref.evidence_id and ref.evidence_id in evidence_by_id:
        candidate = evidence_by_id[ref.evidence_id]
        if candidate.page_number == ref.page_number:
            unit = candidate
    if unit is None and ref.quote_snippet.strip():
        snippet_norm = normalize_for_search(ref.quote_snippet).lower()[:48]
        for cand in units_by_page.get(ref.page_number, []):
            if snippet_norm and snippet_norm in normalize_for_search(cand.text).lower():
                unit = cand
                break
    if unit is None:
        page_units = units_by_page.get(ref.page_number, [])
        if page_units:
            unit = page_units[0]

    if unit is None:
        return ref

    return SourceReference(
        document_id=ref.document_id,
        page_number=ref.page_number,
        section_id=ref.section_id or unit.section_id,
        quote_snippet=ref.quote_snippet[:240] or _trim_excerpt(unit.text, 220),
        evidence_id=unit.evidence_id,
        paragraph_index=unit.paragraph_index,
        start_offset=unit.start_offset,
        end_offset=unit.end_offset,
    )


def _map_refs(
    refs: list[_DraftQARef],
    document_id: str,
    fallback_pages: list[int] | None = None,
    *,
    evidence_by_id: dict[str, DocumentEvidenceUnit] | None = None,
    units_by_page: dict[int, list[DocumentEvidenceUnit]] | None = None,
    retrieved_pages: set[int] | None = None,
    allow_page_only_strip_invalid_ev: bool = False,
) -> list[SourceReference]:
    ev_map = evidence_by_id or {}
    u_by_page = units_by_page or {}

    raw_refs = refs
    if not raw_refs and fallback_pages:
        raw_refs = [
            _DraftQARef(page_number=p, section_id=None, quote_snippet="")
            for p in fallback_pages[:1]
        ]

    mapped: list[SourceReference] = []
    for ref in raw_refs:
        ev_id = ref.evidence_id
        # Never blindly accept a fabricated evidence_id
        if ev_id is not None and ev_id not in ev_map:
            if not allow_page_only_strip_invalid_ev:
                # Let validation/retry see and handle invalid ID explicitly first
                pass
            ev_id = None

        src = SourceReference(
            document_id=document_id,
            page_number=ref.page_number,
            section_id=ref.section_id,
            quote_snippet=ref.quote_snippet[:240],
            evidence_id=ev_id,
        )
        if retrieved_pages is None or src.page_number in retrieved_pages:
            src = _enrich_ref_with_evidence(src, evidence_by_id=ev_map, units_by_page=u_by_page)
        mapped.append(src)
    return mapped


def _has_invalid_draft_references(
    draft: _DraftGroundedQA,
    *,
    document: DocumentDetail,
    retrieved_pages: set[int],
    evidence_by_id: dict[str, DocumentEvidenceUnit],
) -> list[str]:
    """Detect fabricated/invalid pages, sections, or evidence IDs for single-retry repair."""
    issues: list[str] = []
    valid_section_ids = {sec.id for sec in document.sections}

    def _inspect_ref_list(refs: list[_DraftQARef], label: str) -> None:
        for r in refs:
            if r.page_number < 1 or r.page_number > document.page_count:
                issues.append(f"{label} cited out-of-range page {r.page_number}")
            elif retrieved_pages and r.page_number not in retrieved_pages:
                issues.append(f"{label} cited unretrieved page {r.page_number}")
            if r.section_id is not None and r.section_id not in valid_section_ids:
                issues.append(f"{label} cited unknown section '{r.section_id}'")
            if r.evidence_id and r.evidence_id not in evidence_by_id:
                issues.append(f"{label} cited unknown evidence_id '{r.evidence_id}'")

    _inspect_ref_list(draft.source_refs, "source_refs")
    for c in draft.key_concepts:
        _inspect_ref_list(c.source_refs, f"concept '{c.term}'")
    for eq in draft.equations:
        _inspect_ref_list(eq.source_refs, f"equation '{eq.label}'")
    for ex in draft.examples:
        if ex.is_from_pdf:
            _inspect_ref_list(ex.source_refs, f"example '{ex.title}'")

    for idx, claim in enumerate(draft.claims):
        for eid in claim.evidence_ids:
            if eid not in evidence_by_id:
                issues.append(f"claim[{idx}] referenced invalid evidence_id '{eid}'")
        for pg in claim.page_numbers:
            if pg < 1 or pg > document.page_count or (retrieved_pages and pg not in retrieved_pages):
                issues.append(f"claim[{idx}] referenced unretrieved page {pg}")

    return issues


def _assess_claim_correspondence(
    claim_text: str,
    cited_units: list[DocumentEvidenceUnit],
    *,
    question: str = "",
) -> tuple[Literal["strong", "weak", "none"], str]:
    """Check whether cited PDF evidence actually discusses the entities & facts in a claim."""
    if not cited_units:
        return "none", ""

    claim_norm = normalize_for_search(claim_text).lower()
    claim_tokens = set(extract_domain_tokens(claim_text))
    claim_symbols = extract_symbol_tokens(claim_text)

    combined_ev_text = " ".join(u.text for u in cited_units)
    ev_norm = normalize_for_search(combined_ev_text).lower()
    ev_tokens = set(extract_domain_tokens(combined_ev_text))
    ev_symbols = extract_symbol_tokens(combined_ev_text)

    # Whole-word or stem-prefix match against evidence text
    matched_tokens = 0
    for tok in claim_tokens:
        if tok in ev_tokens or (len(tok) >= 4 and re.search(rf"\b{re.escape(tok[:4])}", ev_norm)):
            matched_tokens += 1

    matched_symbols = len(claim_symbols & ev_symbols)
    # Also check Greek/math tokens explicitly
    math_matches = sum(1 for sym in ("beta", "alpha", "theta", "ohm") if sym in claim_tokens and sym in ev_tokens)

    total_anchors = matched_tokens + matched_symbols + math_matches
    total_claim_terms = max(1, len(claim_tokens) + len(claim_symbols))

    if total_anchors == 0 and (len(claim_tokens) >= 2 or len(claim_symbols) >= 1):
        return (
            "none",
            "Cited passage did not contain matching terminology or equations for this claim.",
        )

    # Check if the claim asserts explicit numeric quantities absent from both evidence & question
    ev_and_q_nums = set(_NUMERIC_CONST_RE.findall(ev_norm)) | set(
        _NUMERIC_CONST_RE.findall(normalize_for_search(question).lower())
    )
    claim_nums = set(_NUMERIC_CONST_RE.findall(claim_norm))
    unverified_nums = [n for n in claim_nums if n not in ev_and_q_nums and len(n) >= 2]

    recall = total_anchors / total_claim_terms
    if unverified_nums:
        return (
            "weak",
            f"Contains specific numeric value(s) ({', '.join(unverified_nums[:3])}) not verbatim in cited passages.",
        )

    if len(claim_tokens) >= 5 and matched_tokens < 2 and matched_symbols == 0:
        return (
            "weak",
            "Cited passage discusses related context; claim phrasing goes slightly beyond verbatim wording.",
        )

    if recall < 0.16 and total_anchors < 2 and len(claim_tokens) >= 4:
        return (
            "weak",
            "Related passage found, though only partial keyword overlap confirms this claim.",
        )

    return "strong", ""


def _build_evidence_status_explanation(
    status: EvidenceStatus,
    *,
    cited_page_count: int,
    had_warning: bool = False,
) -> str:
    if status == "strong_support":
        return (
            f"Strong source support: core statements match verified passage evidence "
            f"across {cited_page_count} retrieved PDF page(s)."
        )
    if status == "partial_support":
        detail = (
            " Some unverified references or extra details were flagged."
            if had_warning
            else ""
        )
        return (
            "Partial source support: foundational points cite extracted PDF passages, while "
            f"labeled inferences, limits, or supplementary notes go beyond verbatim PDF text.{detail}"
        )
    if status == "supplementary":
        return (
            "Supplementary explanation: statements reflect general educational context rather than "
            "direct wording inside the retrieved PDF passages."
        )
    return (
        "Insufficient source evidence: the extracted PDF passages do not verify this answer."
    )


class GroundedQAService:
    """Coordinates SQLite passage retrieval, AI execution, claim verification, and citation checks."""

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

    def _verify_and_build_claims(
        self,
        *,
        draft: _DraftGroundedQA,
        question: str,
        document: DocumentDetail,
        evidence_by_id: dict[str, DocumentEvidenceUnit],
        units_by_page: dict[int, list[DocumentEvidenceUnit]],
        retrieved_pages: set[int],
        verified_top_refs: list[SourceReference],
    ) -> tuple[list[GroundedClaim], bool]:
        """Verify claim-level evidence references and strip/flag unverified statements."""
        verified_claims: list[GroundedClaim] = []
        any_stripped_or_downgraded = False

        if not draft.claims:
            # Compatibility synthesis when provider omits explicit claims (e.g., Day 5/8 mocks)
            if draft.grounding_status == "insufficient_source":
                return [], False
            synth_units: list[DocumentEvidenceUnit] = []
            seen_ids: set[str] = set()
            for ref in verified_top_refs:
                unit = (
                    evidence_by_id.get(ref.evidence_id)
                    if ref.evidence_id
                    else (units_by_page.get(ref.page_number) or [None])[0]
                )
                if unit is not None and unit.evidence_id not in seen_ids:
                    seen_ids.add(unit.evidence_id)
                    synth_units.append(unit)
            if synth_units and draft.main_explanation.strip():
                support_t: ClaimSupportType = (
                    "inferred_from_pdf"
                    if draft.grounding_status == "partially_grounded"
                    else "direct_pdf"
                )
                ev_stat: EvidenceStatus = (
                    "partial_support" if support_t == "inferred_from_pdf" else "strong_support"
                )
                verified_claims.append(
                    GroundedClaim(
                        claim_id="clm_1",
                        claim_text=_trim_excerpt(draft.main_explanation, 280),
                        support_type=support_t,
                        evidence_status=ev_stat,
                        evidence_ids=[u.evidence_id for u in synth_units],
                        citations=[_unit_to_citation(u) for u in synth_units],
                    )
                )
            return verified_claims, False

        for idx, raw_claim in enumerate(draft.claims):
            text = raw_claim.claim_text.strip()
            if not text:
                continue
            assert_safe_text(text, f"claims[{idx}].claim_text")
            note = raw_claim.supplementary_note.strip()
            if note:
                assert_safe_text(note, f"claims[{idx}].supplementary_note")

            raw_support = raw_claim.support_type
            had_claimed_pdf_refs = bool(raw_claim.evidence_ids or raw_claim.page_numbers)

            # Strictly validate IDs and page bounds against server-indexed units
            valid_units: list[DocumentEvidenceUnit] = []
            seen_ev_ids: set[str] = set()
            invalid_ref_removed = False

            for eid in raw_claim.evidence_ids:
                u = evidence_by_id.get(eid)
                if u is None or u.document_id != document.document_id or u.page_number not in retrieved_pages:
                    invalid_ref_removed = True
                    continue
                if u.evidence_id not in seen_ev_ids:
                    seen_ev_ids.add(u.evidence_id)
                    valid_units.append(u)

            # Track any invalid raw page numbers on the claim
            for pg in raw_claim.page_numbers:
                if pg < 1 or pg > document.page_count or pg not in retrieved_pages:
                    invalid_ref_removed = True

            # Only when raw_claim cited valid retrieved page_numbers without specifying IDs, resolve safely on that page
            if not valid_units and not invalid_ref_removed and raw_claim.page_numbers:
                for pg in raw_claim.page_numbers:
                    if pg in retrieved_pages:
                        page_units = units_by_page.get(pg, [])
                        if page_units and page_units[0].evidence_id not in seen_ev_ids:
                            seen_ev_ids.add(page_units[0].evidence_id)
                            valid_units.append(page_units[0])

            if invalid_ref_removed:
                any_stripped_or_downgraded = True

            if raw_support == "supplementary":
                verified_claims.append(
                    GroundedClaim(
                        claim_id=f"clm_{idx + 1}",
                        claim_text=text,
                        support_type="supplementary",
                        evidence_status="supplementary",
                        evidence_ids=[],
                        citations=[],
                        supplementary_note=note,
                    )
                )
                continue

            if raw_support == "insufficient_source" or (
                (invalid_ref_removed or had_claimed_pdf_refs) and not valid_units
            ):
                any_stripped_or_downgraded = True
                warn_msg = (
                    "Removed invalid or unverified PDF citation; this claim lacks confirmed source backing."
                    if invalid_ref_removed
                    else "The retrieved PDF passages do not provide verified evidence for this claim."
                )
                verified_claims.append(
                    GroundedClaim(
                        claim_id=f"clm_{idx + 1}",
                        claim_text=text,
                        support_type="insufficient_source",
                        evidence_status="insufficient_source",
                        evidence_ids=[],
                        citations=[],
                        supplementary_note=note,
                        warning=warn_msg,
                    )
                )
                continue

            if not valid_units:
                # Model marked direct/inferred without attaching any reference
                any_stripped_or_downgraded = True
                verified_claims.append(
                    GroundedClaim(
                        claim_id=f"clm_{idx + 1}",
                        claim_text=text,
                        support_type="insufficient_source",
                        evidence_status="insufficient_source",
                        evidence_ids=[],
                        citations=[],
                        supplementary_note=note,
                        warning="No valid source passage was attached to verify this claim.",
                    )
                )
                continue

            # Assess text correspondence between claim and the valid retrieved passage(s)
            correspondence, corr_reason = _assess_claim_correspondence(
                text, valid_units, question=question
            )
            citations = [_unit_to_citation(u) for u in valid_units]
            evidence_ids = [u.evidence_id for u in valid_units]
            warnings: list[str] = []
            if invalid_ref_removed:
                warnings.append("Removed an invalid passage reference from this claim.")

            final_support: ClaimSupportType = raw_support
            final_status: EvidenceStatus = (
                "strong_support" if raw_support == "direct_pdf" else "partial_support"
            )

            if correspondence == "none":
                any_stripped_or_downgraded = True
                final_support = "insufficient_source"
                final_status = "insufficient_source"
                citations = []
                evidence_ids = []
                warnings.append(corr_reason)
            elif correspondence == "weak" and raw_support == "direct_pdf":
                any_stripped_or_downgraded = True
                final_support = "inferred_from_pdf"
                final_status = "partial_support"
                warnings.append(corr_reason)

            verified_claims.append(
                GroundedClaim(
                    claim_id=f"clm_{idx + 1}",
                    claim_text=text,
                    support_type=final_support,
                    evidence_status=final_status,
                    evidence_ids=evidence_ids,
                    citations=citations,
                    supplementary_note=note,
                    warning=" ".join(warnings).strip(),
                )
            )

        return verified_claims, any_stripped_or_downgraded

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

        wb_note = _format_whiteboard_note(request.whiteboard_context)
        lec_note = _format_lecture_note(request.lecture_context)
        merged_priority = list(priority_pages)
        if request.lecture_context and request.lecture_context.source_pages:
            for p in request.lecture_context.source_pages:
                if p not in merged_priority:
                    merged_priority.insert(0, p)

        history_turns = _bound_conversation_history(
            request.conversation_history,
            lesson_summary=lesson_context_note,
            whiteboard_summary=wb_note,
            lecture_summary=lec_note,
        )
        ctx = self.context_builder.build_question_context(
            document_id=request.document_id,
            question=request.question,
            page_constraints=request.page_constraints,
            conversation_history=history_turns,
            priority_pages=merged_priority,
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
                evidence_status="insufficient_source",
                evidence_status_explanation=_build_evidence_status_explanation(
                    "insufficient_source", cited_page_count=0
                ),
                teaching_mode=request.teaching_mode,
                main_explanation=(
                    f"No relevant material matching '{request.question}' was found in the extracted text "
                    f"of '{doc_title}' ({ctx.document.page_count} pages).{ocr_note}"
                ),
                claims=[],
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

        evidence_by_id = {item.unit.evidence_id: item.unit for item in ctx.evidence_items}
        units_by_page: dict[int, list[DocumentEvidenceUnit]] = {}
        for item in sorted(ctx.evidence_items, key=lambda x: (-x.score, x.unit.paragraph_index)):
            units_by_page.setdefault(item.unit.page_number, []).append(item.unit)
        retrieved_pages = set(ctx.page_numbers)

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

        total_latency_ms = result.usage.latency_ms
        total_input_tokens = result.usage.input_tokens
        total_output_tokens = result.usage.output_tokens
        any_fallback = result.usage.fallback_used
        final_provider = result.usage.provider
        final_model = result.usage.model

        # Objective 4: Single corrective structured retry if invalid citations/evidence_ids detected
        citation_issues = _has_invalid_draft_references(
            draft,
            document=ctx.document,
            retrieved_pages=retrieved_pages,
            evidence_by_id=evidence_by_id,
        )
        if citation_issues:
            retry_note = (
                "\n\nCITATION VALIDATION CORRECTION: Your previous JSON included invalid reference(s): "
                + "; ".join(citation_issues[:4])
                + f". Cite ONLY pages {sorted(retrieved_pages)} and evidence IDs {list(evidence_by_id.keys())}, "
                "or mark unconfirmed statements as support_type=\"insufficient_source\" / \"supplementary\" with empty refs."
            )
            retry_result = await self.ai_provider.generate_contextual_response(
                system_prompt=system_prompt + retry_note,
                context_block=ctx.rendered_context,
                user_question=request.question,
                response_model=_DraftGroundedQA,
                conversation_history=history_turns,
                temperature=0.1,
                max_output_tokens=4096,
            )
            draft = retry_result.parsed
            total_latency_ms += retry_result.usage.latency_ms
            if total_input_tokens is not None and retry_result.usage.input_tokens is not None:
                total_input_tokens += retry_result.usage.input_tokens
            if total_output_tokens is not None and retry_result.usage.output_tokens is not None:
                total_output_tokens += retry_result.usage.output_tokens
            any_fallback = any_fallback or retry_result.usage.fallback_used
            final_provider = retry_result.usage.provider
            final_model = retry_result.usage.model

        # Hard XSS check immediately
        try:
            assert_safe_text(draft.main_explanation, "main_explanation")
        except ValueError as exc:
            raise AIInvalidResponseError(
                f"AI response failed safety validation: {exc}"
            ) from exc

        fallback_pages = [
            r.page_number for r in draft.source_refs if r.page_number in retrieved_pages
        ] or list(ctx.page_numbers[:1])

        # Verify hard page bounds on source_refs, key_concepts, equations, and PDF examples
        mapped_top_refs = _map_refs(
            draft.source_refs,
            ctx.document.document_id,
            evidence_by_id=evidence_by_id,
            units_by_page=units_by_page,
            retrieved_pages=retrieved_pages,
            allow_page_only_strip_invalid_ev=True,
        )
        mapped_concepts = [
            GroundedConcept(
                term=c.term.strip(),
                definition_from_pdf=c.definition_from_pdf.strip(),
                explanation=c.explanation.strip(),
                source_refs=_map_refs(
                    c.source_refs,
                    ctx.document.document_id,
                    fallback_pages,
                    evidence_by_id=evidence_by_id,
                    units_by_page=units_by_page,
                    retrieved_pages=retrieved_pages,
                    allow_page_only_strip_invalid_ev=True,
                ),
            )
            for c in draft.key_concepts
            if c.term.strip() and c.definition_from_pdf.strip()
        ]
        mapped_equations = [
            GroundedEquation(
                label=eq.label.strip(),
                latex=eq.latex.strip(),
                meaning=eq.meaning.strip(),
                source_refs=_map_refs(
                    eq.source_refs,
                    ctx.document.document_id,
                    fallback_pages,
                    evidence_by_id=evidence_by_id,
                    units_by_page=units_by_page,
                    retrieved_pages=retrieved_pages,
                    allow_page_only_strip_invalid_ev=True,
                ),
            )
            for eq in draft.equations
            if eq.label.strip() and eq.latex.strip() and eq.meaning.strip()
        ]
        mapped_examples = [
            GroundedExample(
                title=ex.title.strip(),
                summary=ex.summary.strip(),
                is_from_pdf=ex.is_from_pdf,
                source_refs=_map_refs(
                    ex.source_refs,
                    ctx.document.document_id,
                    evidence_by_id=evidence_by_id,
                    units_by_page=units_by_page,
                    retrieved_pages=retrieved_pages,
                    allow_page_only_strip_invalid_ev=True,
                ),
            )
            for ex in draft.examples
            if ex.title.strip() and ex.summary.strip()
        ]

        # Run strict claim verification & correspondence audit
        verified_claims, claim_downgraded = self._verify_and_build_claims(
            draft=draft,
            question=request.question,
            document=ctx.document,
            evidence_by_id=evidence_by_id,
            units_by_page=units_by_page,
            retrieved_pages=retrieved_pages,
            verified_top_refs=mapped_top_refs,
        )

        # Build deduplicated verified source_refs (preferring claim citations + verified top refs)
        deduped_refs: list[SourceReference] = []
        seen_ref_keys: set[tuple[int, str | None]] = set()
        claim_source_refs = [
            SourceReference(
                document_id=cit.document_id,
                page_number=cit.page_number,
                section_id=cit.section_id,
                quote_snippet=cit.excerpt[:240],
                evidence_id=cit.evidence_id,
                paragraph_index=cit.paragraph_index,
                start_offset=cit.start_offset,
                end_offset=cit.end_offset,
            )
            for cl in verified_claims
            for cit in cl.citations
        ]

        for ref in [
            *mapped_top_refs,
            *claim_source_refs,
            *(ref for c in mapped_concepts for ref in c.source_refs),
            *(ref for eq in mapped_equations for ref in eq.source_refs),
            *(ref for ex in mapped_examples if ex.is_from_pdf for ref in ex.source_refs),
        ]:
            key = (ref.page_number, ref.evidence_id or ref.section_id)
            if key not in seen_ref_keys:
                seen_ref_keys.add(key)
                deduped_refs.append(ref)

        effective_top_refs = deduped_refs

        # Compute conservative EvidenceStatus and synchronized GroundingStatus
        has_direct_claim = any(cl.support_type == "direct_pdf" and cl.citations for cl in verified_claims)
        has_inferred_claim = any(cl.support_type == "inferred_from_pdf" for cl in verified_claims)
        has_supp_claim = any(cl.support_type == "supplementary" for cl in verified_claims)
        has_insuff_claim = any(cl.support_type == "insufficient_source" for cl in verified_claims)

        raw_grounding = draft.grounding_status.strip().lower()
        if raw_grounding not in {"grounded", "partially_grounded", "insufficient_source"}:
            raw_grounding = "partially_grounded" if effective_top_refs else "insufficient_source"

        # If model claimed grounded status on an explicit refusal/hard missing top refs with 0 surviving refs:
        if raw_grounding == "grounded" and not effective_top_refs:
            raise AIInvalidResponseError(
                "AI claimed grounded status without providing supporting PDF page references."
            )

        if verified_claims:
            if has_direct_claim and not (
                has_inferred_claim
                or has_supp_claim
                or has_insuff_claim
                or claim_downgraded
                or draft.evidence_status == "partial_support"
                or raw_grounding == "partially_grounded"
            ):
                final_evidence_status: EvidenceStatus = "strong_support"
                final_grounding = "grounded"
            elif has_direct_claim or has_inferred_claim:
                final_evidence_status = "partial_support"
                final_grounding = (
                    "grounded"
                    if (
                        raw_grounding == "grounded"
                        and has_direct_claim
                        and not has_insuff_claim
                        and not claim_downgraded
                    )
                    else "partially_grounded"
                )
            elif has_supp_claim or draft.supplementary_explanation.strip():
                final_evidence_status = "supplementary"
                final_grounding = "partially_grounded"
                effective_top_refs = []
            else:
                final_evidence_status = "insufficient_source"
                final_grounding = "insufficient_source"
                effective_top_refs = []
        else:
            if raw_grounding == "insufficient_source" or not effective_top_refs:
                final_evidence_status = "insufficient_source"
                final_grounding = "insufficient_source"
            elif raw_grounding == "partially_grounded" or draft.evidence_status == "partial_support":
                final_evidence_status = "partial_support"
                final_grounding = "partially_grounded"
            elif draft.evidence_status == "supplementary":
                final_evidence_status = "supplementary"
                final_grounding = "partially_grounded"
            else:
                final_evidence_status = "strong_support"
                final_grounding = "grounded"

        cited_page_count = len({r.page_number for r in effective_top_refs})
        status_explanation = _build_evidence_status_explanation(
            final_evidence_status,
            cited_page_count=cited_page_count,
            had_warning=claim_downgraded,
        )

        try:
            answer = GroundedAnswerResponse(
                document_id=ctx.document.document_id,
                document_title=doc_title,
                question=request.question,
                grounding_status=final_grounding,  # type: ignore[arg-type]
                evidence_status=final_evidence_status,
                evidence_status_explanation=status_explanation,
                teaching_mode=request.teaching_mode,
                main_explanation=draft.main_explanation.strip(),
                claims=verified_claims,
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
                provider=final_provider,
                model=final_model,
                latency_ms=total_latency_ms,
                fallback_used=any_fallback,
                input_tokens=total_input_tokens,
                output_tokens=total_output_tokens,
            )
        except ValueError as exc:
            raise AIInvalidResponseError(
                f"AI response failed safety validation: {exc}"
            ) from exc

        audit_grounded_answer_citations(
            answer,
            document=ctx.document,
            retrieved_pages=retrieved_pages,
        )
        return answer
