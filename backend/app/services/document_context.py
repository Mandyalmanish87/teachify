"""Builds bounded, citation-grounded prompt context from stored PDF documents."""

from collections.abc import Sequence
from dataclasses import dataclass
import re
from typing import Literal

from app.core.exceptions import (
    DocumentNotFoundError,
    DocumentUnprocessableForLessonError,
    InvalidDocumentError,
    SectionNotFoundError,
)
from app.db.document_repository import DocumentRepository
from app.models.document import DocumentDetail, DocumentPage, DocumentSection

_TOKEN_RE = re.compile(r"[a-z0-9]{3,}", re.IGNORECASE)
_FOLLOWUP_CUE_TOKENS = frozenset(
    {
        "it",
        "its",
        "this",
        "that",
        "they",
        "them",
        "those",
        "these",
        "step",
        "steps",
        "first",
        "second",
        "third",
        "again",
        "example",
        "examples",
        "numerical",
        "simpler",
        "simple",
        "simply",
        "confused",
        "clarify",
        "elaborate",
        "rephrase",
        "differently",
    }
)
_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "into",
        "about",
        "what",
        "which",
        "when",
        "where",
        "who",
        "whom",
        "whose",
        "does",
        "did",
        "are",
        "was",
        "were",
        "will",
        "can",
        "could",
        "should",
        "would",
        "how",
        "why",
        "there",
        "their",
        "have",
        "has",
        "had",
        "not",
        "you",
        "your",
        "its",
        "use",
        "using",
        "used",
        "learn",
        "study",
        "understand",
        "explain",
        "describe",
        "tell",
        "show",
        "find",
        "give",
        "focus",
        "please",
        "page",
        "pages",
        "chapter",
        "section",
        "pdf",
        "document",
    }
)


@dataclass(frozen=True)
class ContextPageSlice:
    """A document page (optionally bounded) included in the AI context."""

    page_number: int
    text: str
    truncated: bool


@dataclass(frozen=True)
class DocumentContext:
    """Grounded document context assembled for AI lesson generation."""

    document: DocumentDetail
    selected_section: DocumentSection | None
    pages_included: list[ContextPageSlice]
    strategy: Literal["full_document", "section_focused", "keyword_and_outline_sampled"]
    truncated: bool
    rendered_context: str

    @property
    def page_numbers(self) -> list[int]:
        return [page.page_number for page in self.pages_included]


@dataclass(frozen=True)
class TopicContext:
    """Compact page-scoped context used in Stage 2 topic expansion."""

    document: DocumentDetail
    pages_included: list[ContextPageSlice]
    rendered_context: str

    @property
    def page_numbers(self) -> list[int]:
        return [page.page_number for page in self.pages_included]


@dataclass(frozen=True)
class QuestionContext:
    """Bounded, diagnostic-rich document context built for grounded Tutor Q&A."""

    document: DocumentDetail
    question: str
    pages_included: list[ContextPageSlice]
    matched_keywords: list[str]
    ocr_needed_pages_skipped: list[int]
    empty_pages_skipped: list[int]
    has_relevant_matches: bool
    context_chars: int
    truncated: bool
    rendered_context: str

    @property
    def page_numbers(self) -> list[int]:
        return [page.page_number for page in self.pages_included]


def _extract_ordered_tokens(query_text: str) -> list[str]:
    ordered: list[str] = []
    for raw in _TOKEN_RE.findall(query_text.lower()):
        if raw not in _STOPWORDS:
            ordered.append(raw)
    return ordered


def _extract_keywords(query_text: str) -> set[str]:
    return set(_extract_ordered_tokens(query_text))


def _extract_phrases(query_text: str) -> list[str]:
    tokens = _extract_ordered_tokens(query_text)
    phrases: list[str] = []
    seen: set[str] = set()
    for idx in range(len(tokens) - 1):
        phrase = f"{tokens[idx]} {tokens[idx + 1]}"
        if phrase not in seen:
            seen.add(phrase)
            phrases.append(phrase)
    # Also capture explicit hyphenated terms normalized as spaces (e.g. "voltage-divider").
    for match in re.findall(r"[a-z0-9]+-[a-z0-9-]+", query_text.lower()):
        normalized = match.replace("-", " ")
        if normalized not in seen:
            seen.add(normalized)
            phrases.append(normalized)
    return phrases


def _score_page_text_relevance(
    *,
    page: DocumentPage,
    covering_sections: list[DocumentSection],
    keywords: set[str],
    phrases: list[str],
) -> tuple[float, list[str]]:
    if not keywords and not phrases:
        return 0.0, []

    lowered_text = re.sub(r"\s+", " ", page.text.lower())
    section_text = " ".join(sec.title.lower() for sec in covering_sections).replace("-", " ")

    matched_kws: list[str] = []
    score = 0.0
    for kw in sorted(keywords):
        suffix = r"(?:s|es|ed|ing|er|ers)?" if len(kw) >= 4 else r"(?:s)?"
        kw_pattern = re.compile(rf"\b{re.escape(kw)}{suffix}\b")
        text_hits = len(kw_pattern.findall(lowered_text))
        sec_hits = len(kw_pattern.findall(section_text))
        if text_hits > 0 or sec_hits > 0:
            matched_kws.append(kw)
        if text_hits > 0:
            score += 4.5 + min(3, text_hits) * 1.5
        if sec_hits > 0:
            score += 4.0

    normalized_text = lowered_text.replace("-", " ")
    for phrase in phrases:
        phrase_pattern = re.compile(rf"\b{re.escape(phrase)}\b")
        if phrase_pattern.search(normalized_text):
            score += 8.0
        if phrase_pattern.search(section_text):
            score += 6.0

    return score, matched_kws


def _trim_page_text(text: str, char_budget: int) -> tuple[str, bool]:
    if len(text) <= char_budget:
        return text, False
    safe_budget = max(200, char_budget - 48)
    clipped = text[:safe_budget].rstrip()
    return f"{clipped}\n[...page excerpt truncated to fit context budget...]", True


def _pack_pages(
    candidate_pages: list[DocumentPage],
    *,
    max_chars: int,
    max_pages: int,
) -> tuple[list[ContextPageSlice], bool]:
    """Select and pack pages in ascending page order while respecting character and page caps."""
    slices: list[ContextPageSlice] = []
    remaining_chars = max_chars
    any_truncated = False

    ordered = sorted(candidate_pages, key=lambda page: page.page_number)[:max_pages]
    if len(candidate_pages) > max_pages:
        any_truncated = True

    for idx, page in enumerate(ordered):
        if remaining_chars < 200:
            any_truncated = True
            break

        pages_left = len(ordered) - idx
        per_page_cap = max(remaining_chars // max(1, pages_left), min(1200, remaining_chars))
        if len(page.text) <= remaining_chars and (len(page.text) <= per_page_cap or pages_left == 1):
            slices.append(ContextPageSlice(page_number=page.page_number, text=page.text, truncated=False))
            remaining_chars -= len(page.text)
        else:
            trimmed, was_trimmed = _trim_page_text(page.text, min(remaining_chars, per_page_cap))
            slices.append(ContextPageSlice(page_number=page.page_number, text=trimmed, truncated=was_trimmed))
            remaining_chars -= len(trimmed)
            if was_trimmed:
                any_truncated = True

    return slices, any_truncated


class DocumentContextBuilder:
    """Retrieves stored pages & sections and constructs bounded, citation-ready AI context."""

    def __init__(
        self,
        repository: DocumentRepository,
        *,
        default_max_chars: int = 24000,
        default_max_pages: int = 12,
    ) -> None:
        self.repository = repository
        self.default_max_chars = default_max_chars
        self.default_max_pages = default_max_pages

    def build_context(
        self,
        *,
        document_id: str,
        selected_section_id: str | None = None,
        query_text: str = "",
        max_chars: int | None = None,
        max_pages: int | None = None,
    ) -> DocumentContext:
        """Assemble bounded source context preserving page numbers and section IDs."""
        document = self.repository.get_document(document_id)
        if document is None:
            raise DocumentNotFoundError(document_id)

        non_empty_pages = [page for page in document.pages if page.char_count > 0 and page.text.strip()]
        if not document.has_selectable_text or not non_empty_pages:
            raise DocumentUnprocessableForLessonError(
                "This document contains no selectable text (it may be scanned or image-only). "
                "Cannot generate a grounded lesson plan without extracted text."
            )

        selected_section: DocumentSection | None = None
        if selected_section_id is not None:
            selected_section = next(
                (sec for sec in document.sections if sec.id == selected_section_id),
                None,
            )
            if selected_section is None:
                raise SectionNotFoundError(selected_section_id)

        char_budget = max_chars or self.default_max_chars
        page_budget = max_pages or self.default_max_pages

        chosen_pages, strategy, truncated = self._select_pages(
            document=document,
            non_empty_pages=non_empty_pages,
            selected_section=selected_section,
            query_text=query_text,
            char_budget=char_budget,
            page_budget=page_budget,
        )

        rendered = self._render_context(
            document=document,
            selected_section=selected_section,
            pages_included=chosen_pages,
            strategy=strategy,
            truncated=truncated,
        )
        return DocumentContext(
            document=document,
            selected_section=selected_section,
            pages_included=chosen_pages,
            strategy=strategy,
            truncated=truncated,
            rendered_context=rendered,
        )

    def build_topic_context(
        self,
        *,
        document: DocumentDetail,
        target_pages: list[int],
        target_section_ids: list[str],
        fallback_pages: list[int],
        max_chars: int = 9000,
        max_pages: int = 4,
    ) -> TopicContext:
        """Build a tight page-scoped context for expanding a single outline topic in Stage 2."""
        non_empty_by_num = {
            page.page_number: page
            for page in document.pages
            if page.char_count > 0 and page.text.strip()
        }

        requested_nums: list[int] = []
        for p in target_pages:
            if p in non_empty_by_num and p not in requested_nums:
                requested_nums.append(p)

        # If outline listed section IDs whose interior pages hold extra context, include up to budget.
        sections_by_id = {sec.id: sec for sec in document.sections}
        for sec_id in target_section_ids:
            sec = sections_by_id.get(sec_id)
            if sec is None:
                continue
            for p in range(sec.page_start, sec.page_end + 1):
                if len(requested_nums) >= max_pages:
                    break
                if p in non_empty_by_num and p not in requested_nums:
                    requested_nums.append(p)

        if not requested_nums:
            for p in fallback_pages:
                if p in non_empty_by_num and p not in requested_nums:
                    requested_nums.append(p)

        candidate_pages = [non_empty_by_num[p] for p in requested_nums if p in non_empty_by_num]
        slices, _ = _pack_pages(candidate_pages, max_chars=max_chars, max_pages=max_pages)

        included_nums = {s.page_number for s in slices}
        relevant_sections = [
            sec
            for sec in document.sections
            if sec.id in target_section_ids
            or any(sec.page_start <= p <= sec.page_end for p in included_nums)
        ]

        lines: list[str] = [
            f"DOCUMENT_ID: {document.document_id}",
            f"TITLE: {document.metadata.title or document.filename}",
            f"TOTAL_PAGES: {document.page_count}",
            "",
            "RELEVANT_DOCUMENT_SECTIONS:",
        ]
        if relevant_sections:
            for sec in relevant_sections:
                lines.append(
                    f"- section_id={sec.id} | level={sec.level} | pages={sec.page_start}-{sec.page_end} | title={sec.title}"
                )
        else:
            lines.append("- (No embedded sections cover these pages; omit section_id or set null.)")

        lines.append("")
        lines.append("AVAILABLE_SOURCE_PAGES_FOR_CITATION:")
        lines.append(", ".join(str(s.page_number) for s in slices))
        lines.append("")
        lines.append("TOPIC_SOURCE_PAGE_CONTENT:")
        for page in slices:
            matching_sections = [
                sec.id
                for sec in document.sections
                if sec.page_start <= page.page_number <= sec.page_end
            ]
            sec_tag = ",".join(matching_sections) if matching_sections else "none"
            lines.append(f"--- [PAGE {page.page_number} | sections={sec_tag}] ---")
            lines.append(page.text)
            lines.append("")

        return TopicContext(
            document=document,
            pages_included=slices,
            rendered_context="\n".join(lines).strip(),
        )

    def build_question_context(
        self,
        *,
        document_id: str,
        question: str,
        page_constraints: list[int] | None = None,
        conversation_history: Sequence[tuple[str, str]] = (),
        priority_pages: Sequence[int] = (),
        max_chars: int | None = None,
        max_pages: int | None = None,
    ) -> QuestionContext:
        """Retrieve relevant persisted pages for a student question respecting budgets."""
        document = self.repository.get_document(document_id)
        if document is None:
            raise DocumentNotFoundError(document_id)

        if document.extraction_status == "failed":
            raise DocumentUnprocessableForLessonError(
                "Text extraction failed for this PDF. Retry extraction before asking document questions."
            )

        ocr_needed_pages = [p.page_number for p in document.pages if p.needs_ocr]
        empty_pages = [
            p.page_number
            for p in document.pages
            if not (p.has_meaningful_text and p.text.strip()) and not p.needs_ocr
        ]
        non_empty_pages = [
            p
            for p in document.pages
            if p.char_count > 0 and p.text.strip() and not p.needs_ocr
        ]
        if not document.has_selectable_text or not non_empty_pages:
            raise DocumentUnprocessableForLessonError(
                "This PDF contains no selectable extracted text (scanned/image-only or empty). "
                "Cannot answer grounded questions without extracted page text."
            )

        if page_constraints:
            allowed = {p for p in page_constraints if 1 <= p <= document.page_count}
            if not allowed:
                raise InvalidDocumentError(
                    f"Requested page constraints fall outside document page bounds (1–{document.page_count}).",
                    status_code=422,
                    code="invalid_page_constraints",
                )
            candidate_pool = [p for p in non_empty_pages if p.page_number in allowed]
        else:
            candidate_pool = non_empty_pages

        char_budget = max_chars or min(self.default_max_chars, 16000)
        page_budget = max_pages or min(self.default_max_pages, 6)

        history_hint = " ".join(
            text for role, text in list(conversation_history)[-4:] if role in {"user", "system"}
        )
        question_words = set(re.findall(r"[a-z0-9]+", question.lower()))
        primary_keywords = _extract_keywords(question)
        is_referential_followup = bool(history_hint or priority_pages) and (
            bool(question_words & _FOLLOWUP_CUE_TOKENS) or len(primary_keywords) <= 1
        )

        if is_referential_followup:
            combined_query = f"{question} {history_hint}".strip()
            keywords = primary_keywords | _extract_keywords(combined_query)
            phrases = _extract_phrases(combined_query)
        else:
            keywords = primary_keywords
            phrases = _extract_phrases(question)

        priority_page_set = {p for p in priority_pages if 1 <= p <= document.page_count}

        sections_by_page: dict[int, list[DocumentSection]] = {}
        for sec in document.sections:
            for p_num in range(sec.page_start, sec.page_end + 1):
                sections_by_page.setdefault(p_num, []).append(sec)

        scored: list[tuple[float, int, DocumentPage]] = []
        matched_keywords_set: set[str] = set()
        for page in candidate_pool:
            score, matched_kws = _score_page_text_relevance(
                page=page,
                covering_sections=sections_by_page.get(page.page_number, []),
                keywords=keywords,
                phrases=phrases,
            )
            if score > 0 and page.page_number in priority_page_set:
                score += 3.5 if is_referential_followup else 1.5
            if score > 0:
                matched_keywords_set.update(matched_kws)
                scored.append((score, -page.page_number, page))

        if not scored:
            return QuestionContext(
                document=document,
                question=question,
                pages_included=[],
                matched_keywords=[],
                ocr_needed_pages_skipped=ocr_needed_pages,
                empty_pages_skipped=empty_pages,
                has_relevant_matches=False,
                context_chars=0,
                truncated=False,
                rendered_context=(
                    f"NO_RELEVANT_SOURCE_MATCHES for document '{document.metadata.title or document.filename}' "
                    f"(pages={document.page_count}). Do NOT invent PDF citations or claim facts are supported by the document."
                ),
            )

        scored.sort(reverse=True)
        pool_by_num = {p.page_number: p for p in candidate_pool}
        selected_pages: dict[int, DocumentPage] = {}

        # Include top matched pages first, plus adjacent continuation pages (p+1, p-1) up to budget.
        for _, _, page in scored:
            if len(selected_pages) >= page_budget:
                break
            selected_pages[page.page_number] = page

        if len(selected_pages) < page_budget:
            top_nums = [entry[2].page_number for entry in scored[:3]]
            for p_num in top_nums:
                for adj in (p_num + 1, p_num - 1):
                    if len(selected_pages) >= page_budget:
                        break
                    if adj in pool_by_num and adj not in selected_pages:
                        selected_pages[adj] = pool_by_num[adj]

        chosen_ordered = [selected_pages[n] for n in sorted(selected_pages.keys())]
        slices, was_trimmed = _pack_pages(
            chosen_ordered, max_chars=char_budget, max_pages=page_budget
        )
        was_truncated = was_trimmed or (len(slices) < len(scored))

        rendered = self._render_context(
            document=document,
            selected_section=None,
            pages_included=slices,
            strategy="question_keyword_and_adjacent",
            truncated=was_truncated,
        )
        return QuestionContext(
            document=document,
            question=question,
            pages_included=slices,
            matched_keywords=sorted(matched_keywords_set),
            ocr_needed_pages_skipped=ocr_needed_pages,
            empty_pages_skipped=empty_pages,
            has_relevant_matches=True,
            context_chars=sum(len(s.text) for s in slices),
            truncated=was_truncated,
            rendered_context=rendered,
        )

    def _select_pages(
        self,
        *,
        document: DocumentDetail,
        non_empty_pages: list[DocumentPage],
        selected_section: DocumentSection | None,
        query_text: str,
        char_budget: int,
        page_budget: int,
    ) -> tuple[
        list[ContextPageSlice],
        Literal["full_document", "section_focused", "keyword_and_outline_sampled"],
        bool,
    ]:
        if selected_section is not None:
            section_pages = [
                page
                for page in non_empty_pages
                if selected_section.page_start <= page.page_number <= selected_section.page_end
            ]
            if not section_pages:
                raise DocumentUnprocessableForLessonError(
                    f"Selected section '{selected_section.title}' spans pages "
                    f"{selected_section.page_start}-{selected_section.page_end}, "
                    "which contain no selectable text."
                )

            slices, trimmed = _pack_pages(section_pages, max_chars=char_budget, max_pages=page_budget)
            return slices, "section_focused", trimmed or (len(section_pages) < len(non_empty_pages))

        total_chars = sum(len(page.text) for page in non_empty_pages)
        if len(non_empty_pages) <= page_budget and total_chars <= char_budget:
            slices = [
                ContextPageSlice(page_number=page.page_number, text=page.text, truncated=False)
                for page in non_empty_pages
            ]
            return slices, "full_document", False

        # Large document retrieval: score pages by phrase/keyword hits, section starts, and coverage.
        keywords = _extract_keywords(query_text)
        phrases = _extract_phrases(query_text)
        sections_by_page: dict[int, list[DocumentSection]] = {}
        for sec in document.sections:
            for p_num in range(sec.page_start, sec.page_end + 1):
                sections_by_page.setdefault(p_num, []).append(sec)

        section_start_pages = {sec.page_start: sec.level for sec in document.sections}
        scored: list[tuple[float, int, DocumentPage]] = []
        total_non_empty = len(non_empty_pages)

        for idx, page in enumerate(non_empty_pages):
            kw_score, _ = _score_page_text_relevance(
                page=page,
                covering_sections=sections_by_page.get(page.page_number, []),
                keywords=keywords,
                phrases=phrases,
            )
            section_bonus = 0.0
            if page.page_number in section_start_pages:
                level = section_start_pages[page.page_number]
                section_bonus = 4.0 if level == 1 else 2.5

            anchor_bonus = 0.0
            if idx == 0 or idx == total_non_empty - 1:
                anchor_bonus = 3.5
            elif page_budget > 2 and idx % max(1, total_non_empty // max(1, page_budget - 2)) == 0:
                anchor_bonus = 1.8

            score = kw_score + section_bonus + anchor_bonus
            scored.append((score, -page.page_number, page))

        scored.sort(reverse=True)
        top_pages = [entry[2] for entry in scored[:page_budget]]
        slices, trimmed = _pack_pages(top_pages, max_chars=char_budget, max_pages=page_budget)
        was_truncated = trimmed or (len(slices) < len(non_empty_pages))
        return slices, "keyword_and_outline_sampled", was_truncated

    @staticmethod
    def _render_context(
        *,
        document: DocumentDetail,
        selected_section: DocumentSection | None,
        pages_included: list[ContextPageSlice],
        strategy: str,
        truncated: bool,
    ) -> str:
        lines: list[str] = [
            f"DOCUMENT_ID: {document.document_id}",
            f"FILENAME: {document.filename}",
            f"TITLE: {document.metadata.title or document.filename}",
            f"AUTHOR: {document.metadata.author or 'Unknown'}",
            f"SUBJECT_METADATA: {document.metadata.subject or 'None'}",
            f"TOTAL_PAGES: {document.page_count}",
            f"CONTEXT_STRATEGY: {strategy}",
            f"CONTEXT_TRUNCATED: {'yes' if truncated else 'no'}",
            "",
            "DETECTED_DOCUMENT_SECTIONS:",
        ]

        if document.sections:
            for sec in document.sections:
                marker = " [SELECTED_FOCUS]" if selected_section and sec.id == selected_section.id else ""
                lines.append(
                    f"- section_id={sec.id} | level={sec.level} | pages={sec.page_start}-{sec.page_end} | "
                    f"title={sec.title}{marker}"
                )
        else:
            lines.append("- (No embedded outline or distinct headings detected; use page numbers directly.)")

        lines.append("")
        lines.append("AVAILABLE_SOURCE_PAGES_FOR_CITATION:")
        lines.append(
            ", ".join(str(page.page_number) for page in pages_included)
            + f" (document has pages 1..{document.page_count}; empty/unlisted pages must NOT be fabricated)"
        )
        lines.append("")
        lines.append("EXTRACTED_PAGE_CONTENT:")

        for page in pages_included:
            matching_sections = [
                sec.id
                for sec in document.sections
                if sec.page_start <= page.page_number <= sec.page_end
            ]
            sec_tag = ",".join(matching_sections) if matching_sections else "none"
            lines.append(f"--- [PAGE {page.page_number} | sections={sec_tag}] ---")
            lines.append(page.text)
            lines.append("")

        return "\n".join(lines).strip()
