"""PyMuPDF-powered PDF validation, page text extraction, and heading detection."""

from collections import Counter
from dataclasses import dataclass
from pathlib import Path
import re
from typing import Literal

import pymupdf

from app.core.exceptions import InvalidDocumentError
from app.models.document import DocumentMetadata, DocumentPage, DocumentSection

_NUMBERED_HEADING_RE = re.compile(
    r"^(?:chapter|section|unit|module|part|lesson)\s+[A-Za-z0-9IVXLC]+|\d+(?:\.\d+){0,3}\s+[A-Z]",
    re.IGNORECASE,
)
_PURE_NUMERIC_RE = re.compile(r"^[0-9ivxlcdm.\-/\s]+$", re.IGNORECASE)
_PDF_DATE_RE = re.compile(
    r"^(?:D:)?(\d{4})(\d{2})?(\d{2})?(\d{2})?(\d{2})?(\d{2})?(?:([+-])(\d{2})'?(\d{2})?'?|Z)?$"
)
_MAX_SECTIONS = 250
CURRENT_EXTRACTOR_VERSION = "2.0"


@dataclass(frozen=True)
class _VisualLine:
    page_number: int
    text: str
    font_size: float
    is_bold: bool
    y0: float
    y1: float
    page_height: float
    char_count: int


@dataclass
class _RawHeading:
    title: str
    level: int
    page_start: int
    source: Literal["toc", "typography"]
    font_size: float = 0.0
    is_bold: bool = False
    y1: float = 0.0


@dataclass(frozen=True)
class ExtractionResult:
    """Validated result of extracting text, metadata, and structure from a PDF."""

    page_count: int
    extracted_characters: int
    text_page_count: int
    empty_page_count: int
    ocr_needed_page_count: int
    has_selectable_text: bool
    heading_source: Literal["toc", "typography", "none"]
    extractor_version: str
    metadata: DocumentMetadata
    pages: list[DocumentPage]
    sections: list[DocumentSection]


def _clean_page_text(raw_text: str) -> str:
    normalized = (
        raw_text.replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace("\xa0", " ")
        .replace("\u200b", "")
        .replace("\ufeff", "")
    )
    lines = [line.rstrip() for line in normalized.splitlines()]
    text = "\n".join(lines).strip()
    return re.sub(r"\n{3,}", "\n\n", text)


def _format_pdf_date(raw: str | None) -> str:
    text = str(raw or "").strip()
    if not text:
        return ""
    match = _PDF_DATE_RE.match(text)
    if not match:
        return text
    year = match.group(1)
    month = match.group(2) or "01"
    day = match.group(3) or "01"
    hour = match.group(4) or "00"
    minute = match.group(5) or "00"
    second = match.group(6) or "00"
    sign = match.group(7)
    tz_h = match.group(8)
    tz_m = match.group(9) or "00"
    if sign and tz_h:
        tz = f"{sign}{tz_h}:{tz_m}"
    elif text.endswith("Z"):
        tz = "Z"
    else:
        tz = ""
    return f"{year}-{month}-{day}T{hour}:{minute}:{second}{tz}"


def _analyze_page_meaningfulness(page: pymupdf.Page, cleaned_text: str) -> tuple[bool, bool]:
    """Determine if a page contains meaningful text and whether it requires future OCR."""
    compact = re.sub(r"\s+", "", cleaned_text)
    alnum_count = sum(1 for ch in compact if ch.isalnum())
    has_meaningful = len(compact) >= 4 and alnum_count >= 4
    if has_meaningful:
        return True, False
    has_visual_content = bool(page.get_images(full=False) or page.get_drawings())
    return False, has_visual_content


def _normalize_inline(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _is_bold_span(span: dict) -> bool:
    flags = int(span.get("flags", 0))
    font_name = str(span.get("font", "")).lower()
    return bool(flags & 16) or any(
        token in font_name for token in ("bold", "demi", "black", "heavy", "semibold")
    )


def _collect_visual_lines(pdf: pymupdf.Document) -> tuple[list[_VisualLine], float]:
    """Extract visual lines and compute the character-weighted dominant body font size."""
    visual_lines: list[_VisualLine] = []
    size_weights: Counter[float] = Counter()

    for page_number, page in enumerate(pdf, start=1):
        page_height = float(page.rect.height or 792.0)
        page_dict = page.get_text("dict")
        for block in page_dict.get("blocks", []):
            if block.get("type") != 0:
                continue
            for line in block.get("lines", []):
                spans = [s for s in line.get("spans", []) if str(s.get("text", "")).strip()]
                if not spans:
                    continue

                raw_chunks: list[str] = []
                size_counter: Counter[float] = Counter()
                bold_chars = 0
                total_chars = 0

                for span in spans:
                    span_text = str(span.get("text", ""))
                    raw_chunks.append(span_text)
                    non_ws = len(re.sub(r"\s+", "", span_text))
                    if non_ws == 0:
                        continue
                    rounded_size = round(float(span.get("size", 11.0)), 1)
                    size_counter[rounded_size] += non_ws
                    size_weights[rounded_size] += non_ws
                    total_chars += non_ws
                    if _is_bold_span(span):
                        bold_chars += non_ws

                text = _normalize_inline("".join(raw_chunks))
                if not text or total_chars == 0:
                    continue

                dominant_size = size_counter.most_common(1)[0][0]
                is_bold = (bold_chars / total_chars) >= 0.6
                bbox = line.get("bbox", (0.0, 0.0, 0.0, 0.0))
                visual_lines.append(
                    _VisualLine(
                        page_number=page_number,
                        text=text,
                        font_size=dominant_size,
                        is_bold=is_bold,
                        y0=float(bbox[1]),
                        y1=float(bbox[3]),
                        page_height=page_height,
                        char_count=total_chars,
                    )
                )

    body_size = size_weights.most_common(1)[0][0] if size_weights else 11.0
    return visual_lines, body_size


def _repeated_margin_texts(visual_lines: list[_VisualLine], page_count: int) -> set[str]:
    """Identify running headers/footers repeated across pages so they are not flagged as headings."""
    if page_count < 3:
        return set()
    page_hits: dict[str, set[int]] = {}
    for line in visual_lines:
        in_margin = line.y0 <= line.page_height * 0.11 or line.y1 >= line.page_height * 0.89
        if in_margin:
            page_hits.setdefault(line.text.lower(), set()).add(line.page_number)

    threshold = max(3, int(page_count * 0.4))
    return {text for text, pages in page_hits.items() if len(pages) >= threshold}


def _looks_like_heading_text(text: str, is_large: bool, is_bold: bool) -> bool:
    if len(text) < 3 or len(text) > 110:
        return False
    if _PURE_NUMERIC_RE.fullmatch(text):
        return False
    if not any(ch.isalpha() for ch in text):
        return False
    words = text.split()
    if len(words) > 14:
        return False

    ends_like_sentence = text.endswith((",", ";")) or (
        text.endswith(".") and not _NUMBERED_HEADING_RE.match(text)
    )
    if ends_like_sentence and not is_large:
        return False
    if not is_large and not is_bold:
        return False
    if not is_large and is_bold:
        # Avoid flagging bold inline lead-ins inside dense prose paragraphs.
        if text[0].islower() or len(words) > 10:
            return False
    return True


def _extract_toc_headings(pdf: pymupdf.Document, page_count: int) -> list[_RawHeading]:
    raw_toc = pdf.get_toc(simple=True) or []
    headings: list[_RawHeading] = []
    seen: set[tuple[int, str, int]] = set()

    for entry in raw_toc:
        if len(entry) < 3:
            continue
        raw_level, raw_title, raw_page = entry[0], entry[1], entry[2]
        title = _normalize_inline(str(raw_title or ""))
        if not title:
            continue
        page_num = int(raw_page) if isinstance(raw_page, (int, float)) else 1
        page_num = max(1, min(page_count, page_num))
        level = max(1, min(6, int(raw_level or 1)))
        key = (level, title.lower(), page_num)
        if key in seen:
            continue
        seen.add(key)
        headings.append(
            _RawHeading(
                title=title,
                level=level,
                page_start=page_num,
                source="toc",
            )
        )
        if len(headings) >= _MAX_SECTIONS:
            break

    return headings


def _extract_typography_headings(pdf: pymupdf.Document, page_count: int) -> list[_RawHeading]:
    visual_lines, body_size = _collect_visual_lines(pdf)
    if not visual_lines:
        return []

    margin_noise = _repeated_margin_texts(visual_lines, page_count)
    candidates: list[_VisualLine] = []
    for line in visual_lines:
        if line.text.lower() in margin_noise:
            continue
        is_large = line.font_size >= (body_size * 1.12) and (line.font_size - body_size) >= 0.8
        is_bold_heading = line.is_bold and line.font_size >= (body_size * 0.96)
        if _looks_like_heading_text(line.text, is_large=is_large, is_bold=is_bold_heading):
            candidates.append(line)

    if not candidates:
        return []

    large_sizes = sorted(
        {
            round(line.font_size, 1)
            for line in candidates
            if line.font_size >= (body_size * 1.12) and (line.font_size - body_size) >= 0.8
        },
        reverse=True,
    )
    size_to_level: dict[float, int] = {
        size: min(3, idx + 1) for idx, size in enumerate(large_sizes[:3])
    }
    fallback_bold_level = min(3, len(size_to_level) + 1) if size_to_level else 2

    merged: list[_RawHeading] = []
    for line in candidates:
        rounded = round(line.font_size, 1)
        level = size_to_level.get(rounded, fallback_bold_level)
        if (
            merged
            and merged[-1].page_start == line.page_number
            and abs(merged[-1].font_size - rounded) <= 0.6
            and merged[-1].is_bold == line.is_bold
            and (line.y0 - merged[-1].y1) <= max(10.0, line.font_size * 0.9)
            and len(merged[-1].title) + len(line.text) + 1 <= 140
        ):
            merged[-1].title = f"{merged[-1].title} {line.text}"
            merged[-1].y1 = line.y1
            continue

        merged.append(
            _RawHeading(
                title=line.text,
                level=level,
                page_start=line.page_number,
                source="typography",
                font_size=rounded,
                is_bold=line.is_bold,
                y1=line.y1,
            )
        )
        if len(merged) >= _MAX_SECTIONS:
            break

    return merged


def _build_section_excerpt(page_text: str, title: str, max_chars: int = 180) -> str:
    if not page_text:
        return ""
    lowered_page = page_text.lower()
    lowered_title = title.lower()
    idx = lowered_page.find(lowered_title)
    if idx != -1:
        remainder = page_text[idx + len(title) :].strip()
        snippet_source = remainder if remainder else page_text
    else:
        snippet_source = page_text
    compact = _normalize_inline(snippet_source)
    if len(compact) <= max_chars:
        return compact
    return compact[: max_chars - 1].rstrip() + "…"


def _finalize_sections(
    document_id: str,
    raw_headings: list[_RawHeading],
    pages: list[DocumentPage],
) -> list[DocumentSection]:
    page_count = len(pages)
    page_lookup = {page.page_number: page.text for page in pages}
    sections: list[DocumentSection] = []

    for idx, heading in enumerate(raw_headings):
        page_end = page_count
        for next_heading in raw_headings[idx + 1 :]:
            if next_heading.level <= heading.level:
                page_end = (
                    next_heading.page_start - 1
                    if next_heading.page_start > heading.page_start
                    else heading.page_start
                )
                break
        page_end = max(heading.page_start, min(page_count, page_end))
        sections.append(
            DocumentSection(
                id=f"{document_id}:sec:{idx}",
                order_index=idx,
                title=heading.title,
                level=heading.level,
                page_start=heading.page_start,
                page_end=page_end,
                source=heading.source,
                excerpt=_build_section_excerpt(page_lookup.get(heading.page_start, ""), heading.title),
            )
        )
    return sections


def _read_header_bytes(source: bytes | Path, limit: int = 1024) -> bytes:
    if isinstance(source, (bytes, bytearray)):
        return bytes(source[:limit])
    with source.open("rb") as handle:
        return handle.read(limit)


def _open_pdf(source: bytes | Path) -> pymupdf.Document:
    if isinstance(source, (bytes, bytearray)):
        return pymupdf.open(stream=bytes(source), filetype="pdf")
    return pymupdf.open(str(source), filetype="pdf")


def extract_pdf_content(content: bytes | Path, document_id: str) -> ExtractionResult:
    """Validate and extract pages, metadata, and sections from raw PDF bytes or path."""
    header = _read_header_bytes(content, 1024)
    if b"%PDF-" not in header:
        raise InvalidDocumentError(
            "File does not appear to be a valid PDF (missing %PDF header).",
            status_code=422,
            code="invalid_pdf_header",
        )

    pdf: pymupdf.Document | None = None
    try:
        pdf = _open_pdf(content)
        if not pdf.is_pdf:
            raise InvalidDocumentError(
                "Uploaded file is not a valid PDF document.",
                status_code=422,
                code="invalid_pdf",
            )
        if pdf.needs_pass:
            raise InvalidDocumentError(
                "This PDF is password-protected or encrypted. Please unlock it before uploading.",
                status_code=422,
                code="encrypted_pdf",
            )
        if pdf.page_count <= 0:
            raise InvalidDocumentError(
                "This PDF contains zero pages.",
                status_code=422,
                code="empty_pdf_pages",
            )

        pages: list[DocumentPage] = []
        for page_number, page in enumerate(pdf, start=1):
            cleaned = _clean_page_text(page.get_text("text"))
            has_meaningful_text, needs_ocr = _analyze_page_meaningfulness(page, cleaned)
            pages.append(
                DocumentPage(
                    page_number=page_number,
                    text=cleaned,
                    char_count=len(cleaned),
                    word_count=len(cleaned.split()) if cleaned else 0,
                    has_meaningful_text=has_meaningful_text,
                    needs_ocr=needs_ocr,
                )
            )

        raw_meta = pdf.metadata or {}
        metadata = DocumentMetadata(
            title=str(raw_meta.get("title") or "").strip(),
            author=str(raw_meta.get("author") or "").strip(),
            subject=str(raw_meta.get("subject") or "").strip(),
            creator=str(raw_meta.get("creator") or "").strip(),
            producer=str(raw_meta.get("producer") or "").strip(),
            creation_date=_format_pdf_date(raw_meta.get("creationDate")),
            mod_date=_format_pdf_date(raw_meta.get("modDate")),
        )
        page_count = pdf.page_count
        extracted_chars = sum(page.char_count for page in pages)
        text_page_count = sum(1 for page in pages if page.has_meaningful_text)
        empty_page_count = page_count - text_page_count
        ocr_needed_page_count = sum(1 for page in pages if page.needs_ocr)
        has_selectable_text = extracted_chars > 0 and text_page_count > 0

        raw_headings = _extract_toc_headings(pdf, page_count)
        heading_source: Literal["toc", "typography", "none"] = "toc" if raw_headings else "none"
        if not raw_headings and has_selectable_text:
            raw_headings = _extract_typography_headings(pdf, page_count)
            heading_source = "typography" if raw_headings else "none"

        sections = _finalize_sections(document_id, raw_headings, pages)
        return ExtractionResult(
            page_count=page_count,
            extracted_characters=extracted_chars,
            text_page_count=text_page_count,
            empty_page_count=empty_page_count,
            ocr_needed_page_count=ocr_needed_page_count,
            has_selectable_text=has_selectable_text,
            heading_source=heading_source,
            extractor_version=CURRENT_EXTRACTOR_VERSION,
            metadata=metadata,
            pages=pages,
            sections=sections,
        )
    except InvalidDocumentError:
        raise
    except Exception as exc:
        raise InvalidDocumentError(
            "This PDF could not be read. It may be corrupted or malformed.",
            status_code=422,
            code="malformed_pdf",
        ) from exc
    finally:
        if pdf is not None:
            pdf.close()
