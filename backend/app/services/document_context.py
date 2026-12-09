"""Builds bounded, citation-grounded prompt context from stored PDF documents."""

from dataclasses import dataclass
import re
from typing import Literal

from app.core.exceptions import (
    DocumentNotFoundError,
    DocumentUnprocessableForLessonError,
    SectionNotFoundError,
)
from app.db.document_repository import DocumentRepository
from app.models.document import DocumentDetail, DocumentPage, DocumentSection

_TOKEN_RE = re.compile(r"[a-z0-9]{3,}", re.IGNORECASE)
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
        "how",
        "why",
        "are",
        "was",
        "were",
        "will",
        "can",
        "could",
        "should",
        "would",
        "learn",
        "study",
        "understand",
        "explain",
        "focus",
        "please",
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


def _extract_keywords(query_text: str) -> set[str]:
    tokens = {tok.lower() for tok in _TOKEN_RE.findall(query_text)}
    return {tok for tok in tokens if tok not in _STOPWORDS}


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

        # Large document retrieval: score pages by keyword hits, section starts, and coverage.
        keywords = _extract_keywords(query_text)
        section_start_pages = {sec.page_start: sec.level for sec in document.sections}
        scored: list[tuple[float, int, DocumentPage]] = []
        total_non_empty = len(non_empty_pages)

        for idx, page in enumerate(non_empty_pages):
            lowered = page.text.lower()
            keyword_score = sum(min(4, lowered.count(kw)) for kw in keywords) * 3.0 if keywords else 0.0
            section_bonus = 0.0
            if page.page_number in section_start_pages:
                level = section_start_pages[page.page_number]
                section_bonus = 4.0 if level == 1 else 2.5

            # Ensure representation across intro, evenly spaced body intervals, and conclusion.
            anchor_bonus = 0.0
            if idx == 0 or idx == total_non_empty - 1:
                anchor_bonus = 3.5
            elif page_budget > 2 and idx % max(1, total_non_empty // max(1, page_budget - 2)) == 0:
                anchor_bonus = 1.8

            score = keyword_score + section_bonus + anchor_bonus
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
