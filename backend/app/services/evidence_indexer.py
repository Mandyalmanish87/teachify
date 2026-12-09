"""Deterministic paragraph-level evidence passage indexer preserving math symbols & exact page offsets."""

import hashlib
import re

from app.models.document import DocumentDetail, DocumentPage, DocumentSection
from app.models.evidence import CURRENT_EVIDENCE_INDEX_VERSION, DocumentEvidenceUnit

_BULLET_START_RE = re.compile(r"^(?:[•▪◦→]|[-*]\s+)\s*")
_ITEM_MARKER_RE = re.compile(
    r"^(?:"
    r"[A-Z]\d+\s*•|"
    r"(?:Part|Chapter|Section|Unit|Problem|Example|Step|Theorem|Definition|Corollary|Proof)\s+[A-Za-z0-9]+|"
    r"\d+(?:\.\d+)*\.\s+\S|"
    r"\([a-z0-9]{1,2}\)(?:\s|$)"
    r")"
)
_SENTENCE_END_RE = re.compile(r"[.?!:]$")


def resolve_covering_section_id(
    sections: list[DocumentSection], page_number: int
) -> str | None:
    """Return the most specific section ID covering a given 1-based page number."""
    covering = [sec for sec in sections if sec.page_start <= page_number <= sec.page_end]
    if not covering:
        return None
    best = max(covering, key=lambda sec: (sec.level, sec.page_start, sec.order_index))
    return best.id


def make_evidence_id(
    *,
    document_id: str,
    extraction_version: str,
    evidence_index_version: str,
    page_number: int,
    paragraph_index: int,
    start_offset: int,
    end_offset: int,
    text: str,
) -> str:
    """Create a deterministic, extraction-version-bound evidence identifier."""
    payload = (
        f"{document_id}|{extraction_version}|{evidence_index_version}|"
        f"{page_number}|{paragraph_index}|{start_offset}:{end_offset}|{text}"
    )
    digest = hashlib.sha1(payload.encode("utf-8")).hexdigest()[:6]
    return f"ev_p{page_number}_u{paragraph_index}_{digest}"


def _tighten_span(raw_text: str, start: int, end: int) -> tuple[int, int] | None:
    while start < end and raw_text[start].isspace():
        start += 1
    while end > start and raw_text[end - 1].isspace():
        end -= 1
    if start >= end:
        return None
    return start, end


def _is_line_boundary(
    *,
    current_text: str,
    prev_line: str,
    next_line: str,
    next_line_index_in_block: int,
    block_line_count: int,
) -> bool:
    stripped_next = next_line.strip()
    stripped_prev = prev_line.strip()
    if not stripped_next:
        return True

    # Explicit bullets, lettered problem subparts (a)/(b), problem tags (V1 •), numbered sections
    if _BULLET_START_RE.match(stripped_next):
        return True
    if _ITEM_MARKER_RE.match(stripped_next):
        return True

    # Separate standalone trailing bare page numbers so footer doesn't glue into prose/equations
    if (
        next_line_index_in_block == block_line_count - 1
        and stripped_next.isdigit()
        and len(stripped_next) <= 4
        and len(current_text) >= 24
    ):
        return True

    # Split short document headers / subheadings when followed by an item or long prose block
    if (
        len(current_text) >= 28
        and len(stripped_prev) <= 48
        and _SENTENCE_END_RE.search(stripped_prev)
        and (stripped_next[0].isupper() or not stripped_next[0].isalnum())
    ):
        if len(current_text) >= 180 or (
            next_line_index_in_block >= 2 and not _SENTENCE_END_RE.search(stripped_next)
        ):
            return True

    # Cap overly long single-newline blocks at clean sentence breaks without shattering formulas
    if (
        len(current_text) >= 460
        and _SENTENCE_END_RE.search(stripped_prev)
        and len(stripped_next) >= 12
        and (stripped_next[0].isupper() or not stripped_next[0].islower())
    ):
        return True

    return False


def segment_page_into_spans(page_text: str) -> list[tuple[int, int]]:
    """Split a single page's exact extracted text into character-offset paragraph spans."""
    if not page_text or not page_text.strip():
        return []

    spans: list[tuple[int, int]] = []
    # 1. Partition by explicit blank lines while tracking exact offsets in page_text.
    block_ranges: list[tuple[int, int]] = []
    cursor = 0
    for sep_match in re.finditer(r"\n[ \t]*\n+", page_text):
        seg_end = sep_match.start()
        if seg_end > cursor:
            block_ranges.append((cursor, seg_end))
        cursor = sep_match.end()
    if cursor < len(page_text):
        block_ranges.append((cursor, len(page_text)))

    # 2. Subdivide single-newline technical/editorial blocks carefully.
    for b_start, b_end in block_ranges:
        block = page_text[b_start:b_end]
        lines_with_offsets: list[tuple[int, int, str]] = []
        pos = b_start
        for raw_line in block.splitlines(keepends=True):
            line_no_nl = raw_line.rstrip("\r\n")
            lines_with_offsets.append((pos, pos + len(line_no_nl), line_no_nl))
            pos += len(raw_line)

        if not lines_with_offsets:
            continue

        unit_start = lines_with_offsets[0][0]
        unit_end = lines_with_offsets[0][1]
        for idx in range(1, len(lines_with_offsets)):
            l_start, l_end, l_text = lines_with_offsets[idx]
            prev_text = lines_with_offsets[idx - 1][2]
            current_slice = page_text[unit_start:unit_end]

            if _is_line_boundary(
                current_text=current_slice,
                prev_line=prev_text,
                next_line=l_text,
                next_line_index_in_block=idx,
                block_line_count=len(lines_with_offsets),
            ):
                tight = _tighten_span(page_text, unit_start, unit_end)
                if tight is not None:
                    spans.append(tight)
                unit_start = l_start
            unit_end = l_end

        tight_last = _tighten_span(page_text, unit_start, unit_end)
        if tight_last is not None:
            spans.append(tight_last)

    # Drop isolated trailing 1-3 digit bare page number footers if meaningful units already exist.
    meaningful = [
        (s, e)
        for s, e in spans
        if not (page_text[s:e].strip().isdigit() and len(page_text[s:e].strip()) <= 4)
    ]
    if meaningful:
        return meaningful

    tight_fallback = _tighten_span(page_text, 0, len(page_text))
    return [tight_fallback] if tight_fallback is not None else []


def build_page_evidence_units(
    *,
    document_id: str,
    page: DocumentPage,
    sections: list[DocumentSection],
    extraction_version: str,
    evidence_index_version: str = CURRENT_EVIDENCE_INDEX_VERSION,
) -> list[DocumentEvidenceUnit]:
    """Extract ordered, deterministic paragraph evidence units for a single PDF page."""
    if page.needs_ocr or not page.has_meaningful_text or not page.text.strip():
        return []

    spans = segment_page_into_spans(page.text)
    if not spans:
        return []

    covering_section_id = resolve_covering_section_id(sections, page.page_number)
    units: list[DocumentEvidenceUnit] = []
    for para_idx, (start_off, end_off) in enumerate(spans):
        exact_text = page.text[start_off:end_off]
        if not exact_text.strip():
            continue
        ev_id = make_evidence_id(
            document_id=document_id,
            extraction_version=extraction_version,
            evidence_index_version=evidence_index_version,
            page_number=page.page_number,
            paragraph_index=para_idx,
            start_offset=start_off,
            end_offset=end_off,
            text=exact_text,
        )
        units.append(
            DocumentEvidenceUnit(
                evidence_id=ev_id,
                document_id=document_id,
                page_number=page.page_number,
                paragraph_index=para_idx,
                text=exact_text,
                start_offset=start_off,
                end_offset=end_off,
                section_id=covering_section_id,
                extraction_version=extraction_version,
                evidence_index_version=evidence_index_version,
            )
        )
    return units


def build_document_evidence_units(
    document: DocumentDetail,
    *,
    evidence_index_version: str = CURRENT_EVIDENCE_INDEX_VERSION,
) -> list[DocumentEvidenceUnit]:
    """Build deterministic evidence units across all meaningful text pages of a document."""
    units: list[DocumentEvidenceUnit] = []
    for page in sorted(document.pages, key=lambda p: p.page_number):
        units.extend(
            build_page_evidence_units(
                document_id=document.document_id,
                page=page,
                sections=document.sections,
                extraction_version=document.extractor_version,
                evidence_index_version=evidence_index_version,
            )
        )
    return units
