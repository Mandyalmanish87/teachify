"""Builds bounded, citation- and evidence-grounded prompt context from stored PDF documents."""

from collections.abc import Sequence
from dataclasses import dataclass, field
import re
from typing import TYPE_CHECKING, Literal
import unicodedata

from app.core.exceptions import (
    DocumentNotFoundError,
    DocumentUnprocessableForLessonError,
    InvalidDocumentError,
    SectionNotFoundError,
)
from app.db.document_repository import DocumentRepository
from app.models.document import DocumentDetail, DocumentPage, DocumentSection
from app.models.evidence import DocumentEvidenceUnit
from app.services.evidence_indexer import build_document_evidence_units

if TYPE_CHECKING:
    from app.db.evidence_repository import EvidenceRepository
    from app.db.knowledge_repository import KnowledgeRepository
    from app.models.knowledge import DocumentKnowledgeResponse

_TOKEN_RE = re.compile(r"[a-z0-9]{3,}", re.IGNORECASE)
_SYMBOL_TOKEN_RE = re.compile(r"\b(?:[IVRQh][A-Z0-9]{1,3}|[rv][0-9]|[A-Z]{2,4})\b")
_LATEX_SUBSCRIPT_RE = re.compile(r"\b([A-Za-z])_\{?([A-Za-z0-9]{1,4})\}?")
_NUMERIC_TOKEN_RE = re.compile(r"\b\d+(?:\.\d+)?\b")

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
        "previous",
        "method",
        "methods",
        "former",
        "latter",
        "mentioned",
        "above",
        "passage",
        "passages",
        "supporting",
        "arrow",
        "arrows",
        "diagram",
        "diagrams",
        "board",
        "whiteboard",
        "drawn",
        "draw",
        "highlighted",
        "highlight",
        "circuit",
        "object",
        "curve",
        "curves",
        "graph",
        "plot",
        "flowchart",
        "node",
        "nodes",
        "ground",
        "resistance",
        "branch",
        "derivation",
        "lecture",
        "section",
        "segment",
        "recap",
        "checkpoint",
    }
)

# Question scaffolding / conversational filler that should NOT act as standalone match triggers
_SCAFFOLD_WORDS = frozenset(
    {
        "equation",
        "equations",
        "formula",
        "formulas",
        "passage",
        "passages",
        "supporting",
        "support",
        "represent",
        "represents",
        "relates",
        "relate",
        "related",
        "mean",
        "means",
        "meaning",
        "limitation",
        "limitations",
        "limit",
        "every",
        "entire",
        "compare",
        "comparison",
        "difference",
        "previous",
        "method",
        "methods",
        "statement",
        "claim",
        "show",
        "showing",
        "answer",
        "question",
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
        "than",
        "more",
        "less",
        "very",
        "much",
        "only",
    }
)

_GREEK_EXPANSIONS: tuple[tuple[str, str], ...] = (
    ("β", " beta "),
    ("α", " alpha "),
    ("γ", " gamma "),
    ("δ", " delta "),
    ("Δ", " delta "),
    ("θ", " theta "),
    ("λ", " lambda "),
    ("μ", " micro "),
    ("µ", " micro "),
    ("π", " pi "),
    ("ρ", " rho "),
    ("σ", " sigma "),
    ("φ", " phi "),
    ("ω", " omega "),
    ("Ω", " ohm "),
    ("Ω", " ohm "),
    ("∥", " parallel "),
)


@dataclass(frozen=True)
class ContextPageSlice:
    """A document page (optionally bounded) included in the AI context."""

    page_number: int
    text: str
    truncated: bool


@dataclass(frozen=True)
class RetrievedEvidenceItem:
    """Single persisted PDF paragraph selected by Day 9 hybrid retrieval."""

    unit: DocumentEvidenceUnit
    score: float
    score_reasons: list[str] = field(default_factory=list)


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
    evidence_items: list[RetrievedEvidenceItem]
    matched_keywords: list[str]
    knowledge_matches: list[str]
    ocr_needed_pages_skipped: list[int]
    empty_pages_skipped: list[int]
    has_relevant_matches: bool
    context_chars: int
    truncated: bool
    rendered_context: str
    retrieval_strategy: str = "hybrid_passage_kg"

    @property
    def page_numbers(self) -> list[int]:
        return [page.page_number for page in self.pages_included]

    @property
    def evidence_units(self) -> list[DocumentEvidenceUnit]:
        return [item.unit for item in self.evidence_items]


def normalize_for_search(text: str) -> str:
    """Normalize mathematical Italic/Greek Unicode & LaTeX subscripts strictly for matching."""
    nfkc = unicodedata.normalize("NFKC", text or "")
    for char, replacement in _GREEK_EXPANSIONS:
        if char in nfkc:
            nfkc = nfkc.replace(char, replacement)

    # Convert common LaTeX macro tokens before stripping slashes
    nfkc = re.sub(
        r"\\(beta|alpha|gamma|delta|theta|lambda|mu|pi|rho|sigma|phi|omega|parallel|approx)\b",
        lambda m: f" {m.group(1)} ",
        nfkc,
    )
    # Collapse subscripted variable notation: I_C, V_{TH}, R_1 -> IC, VTH, R1
    nfkc = _LATEX_SUBSCRIPT_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}", nfkc)
    # Also separate glued variable+Greek like "betaIB" or lowercase->Uppercase boundaries
    nfkc = re.sub(r"([a-z]{2,})([A-Z])", r"\1 \2", nfkc)
    return re.sub(r"\s+", " ", nfkc).strip()


def extract_symbol_tokens(text: str) -> set[str]:
    """Extract case-sensitive circuit/math symbols like IC, IB, VTH, VBE, R1, R2, RE, hFE."""
    normalized = normalize_for_search(text)
    symbols: set[str] = set()
    for sym in _SYMBOL_TOKEN_RE.findall(normalized):
        if sym in {"IN", "ON", "OF", "TO", "AT", "BY", "OR", "AS", "IF", "IS", "IT", "NO", "PDF"}:
            continue
        symbols.add(sym)
    return symbols


def extract_domain_tokens(query_text: str) -> list[str]:
    """Extract meaningful domain words (>=3 chars) excluding stopwords and generic scaffolding."""
    normalized = normalize_for_search(query_text).lower()
    ordered: list[str] = []
    seen: set[str] = set()
    for raw in _TOKEN_RE.findall(normalized):
        if raw in _STOPWORDS or raw in _SCAFFOLD_WORDS or raw.isdigit():
            continue
        if raw not in seen:
            seen.add(raw)
            ordered.append(raw)
    return ordered


def _extract_ordered_tokens(query_text: str) -> list[str]:
    """Legacy-compatible keyword list omitting stopwords & generic filler."""
    return extract_domain_tokens(query_text)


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
    norm_hyphens = normalize_for_search(query_text).lower()
    for match in re.findall(r"[a-z0-9]+-[a-z0-9-]+", norm_hyphens):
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
    symbol_tokens: set[str] | None = None,
) -> tuple[float, list[str]]:
    if not keywords and not phrases and not symbol_tokens:
        return 0.0, []

    nfkc_text = normalize_for_search(page.text)
    lowered_text = nfkc_text.lower()
    section_text = " ".join(normalize_for_search(sec.title).lower() for sec in covering_sections).replace("-", " ")

    matched_kws: list[str] = []
    score = 0.0
    for kw in sorted(keywords):
        suffix = r"(?:s|es|ed|ing|er|ers|ed|tion)?" if len(kw) >= 4 else r"(?:s)?"
        kw_pattern = re.compile(rf"\b{re.escape(kw)}{suffix}\b")
        text_hits = len(kw_pattern.findall(lowered_text))
        sec_hits = len(kw_pattern.findall(section_text))
        if text_hits > 0 or sec_hits > 0:
            matched_kws.append(kw)
        if text_hits > 0:
            score += 4.5 + min(3, text_hits) * 1.5
        if sec_hits > 0:
            score += 4.0

    for sym in sorted(symbol_tokens or ()):
        if re.search(rf"\b{re.escape(sym)}\b", nfkc_text):
            score += 5.0
            if sym.lower() not in matched_kws:
                matched_kws.append(sym)

    normalized_text = lowered_text.replace("-", " ")
    for phrase in phrases:
        phrase_pattern = re.compile(rf"\b{re.escape(phrase)}\b")
        if phrase_pattern.search(normalized_text):
            score += 8.0
        if phrase_pattern.search(section_text):
            score += 6.0

    return score, matched_kws


@dataclass
class _KnowledgeHintResult:
    page_boosts: dict[int, float]
    page_labels: dict[int, list[str]]
    matched_labels: list[str]
    expanded_symbols: set[str]
    expanded_keywords: set[str]


def _collect_knowledge_hints(
    knowledge: "DocumentKnowledgeResponse | None",
    *,
    query_text: str,
    keywords: set[str],
    symbols: set[str],
) -> _KnowledgeHintResult:
    """Leverage persisted Day 6 chapters, topics, concepts, equations & DAG edges for retrieval."""
    if knowledge is None:
        return _KnowledgeHintResult({}, {}, [], set(), set())

    query_lower = normalize_for_search(query_text).lower()
    wants_deep_context = any(
        cue in query_lower
        for cue in ("why", "stable", "stability", "depend", "compare", "derive", "relate", "foundation")
    )

    page_boosts: dict[int, float] = {}
    page_labels: dict[int, list[str]] = {}
    matched_labels: list[str] = []
    expanded_symbols: set[str] = set()
    expanded_keywords: set[str] = set()
    matched_topic_ids: set[str] = set()

    def _add_page_hint(page_num: int, weight: float, label: str) -> None:
        page_boosts[page_num] = max(page_boosts.get(page_num, 0.0), weight)
        labels = page_labels.setdefault(page_num, [])
        if label not in labels:
            labels.append(label)

    for chapter in knowledge.chapters:
        ch_tokens = _extract_keywords(chapter.title)
        ch_overlap = keywords & ch_tokens
        if ch_overlap and len(ch_overlap) >= min(2, len(ch_tokens)):
            lbl = f"Chapter: {chapter.title}"
            if lbl not in matched_labels:
                matched_labels.append(lbl)
            _add_page_hint(chapter.start_page, 3.0, lbl)

        for topic in chapter.topics:
            topic_tokens = _extract_keywords(f"{topic.title} {topic.description}")
            topic_overlap = keywords & topic_tokens
            if topic_overlap and (len(topic_overlap) >= 2 or len(keywords) <= 2):
                matched_topic_ids.add(topic.id)
                lbl = f"Topic: {topic.title}"
                if lbl not in matched_labels:
                    matched_labels.append(lbl)
                for pg in topic.source_pages or [topic.start_page]:
                    _add_page_hint(pg, 4.5, lbl)

            for concept in topic.key_concepts:
                concept_name_tokens = _extract_keywords(concept.name)
                concept_def_tokens = _extract_keywords(concept.definition)
                concept_symbols = extract_symbol_tokens(f"{concept.name} {concept.definition}")
                overlap_count = len(keywords & (concept_name_tokens | concept_def_tokens))
                sym_overlap = symbols & concept_symbols
                if overlap_count >= 2 or (overlap_count >= 1 and keywords & concept_name_tokens) or sym_overlap:
                    lbl = f"Concept: {concept.name}"
                    if lbl not in matched_labels:
                        matched_labels.append(lbl)
                    for pg in concept.source_pages or topic.source_pages:
                        _add_page_hint(pg, 5.5, lbl)
                    expanded_symbols.update(concept_symbols)
                    expanded_keywords.update(concept_name_tokens)

            for eq in topic.equations:
                eq_text = f"{eq.name} {eq.latex} {eq.description} " + " ".join(
                    f"{v.symbol} {v.name} {v.meaning}" for v in eq.variables
                )
                eq_kw = _extract_keywords(eq_text)
                eq_syms = extract_symbol_tokens(eq_text)
                sym_hits = symbols & eq_syms
                kw_hits = keywords & eq_kw
                # Equation matches strongly if equation symbols overlap (>=2) or variable meaning & equation keywords match
                strong_eq = len(sym_hits) >= 2 or (len(kw_hits) >= 2) or (len(sym_hits) >= 1 and len(kw_hits) >= 1)
                if strong_eq:
                    lbl = f"Eq: {eq.name}"
                    if lbl not in matched_labels:
                        matched_labels.append(lbl)
                    for pg in eq.source_pages or topic.source_pages:
                        _add_page_hint(pg, 7.5 if len(sym_hits) >= 2 else 6.0, lbl)
                    expanded_symbols.update(eq_syms)
                    for v in eq.variables:
                        expanded_keywords.update(_extract_keywords(f"{v.name} {v.meaning}"))

    # Gentle prerequisite expansion when explanatory cues appear
    if matched_topic_ids and wants_deep_context and knowledge.prerequisites:
        topics_by_id = {
            t.id: t
            for ch in knowledge.chapters
            for t in ch.topics
        }
        for edge in knowledge.prerequisites:
            if edge.source_topic_id in matched_topic_ids:
                prereq = topics_by_id.get(edge.prerequisite_topic_id)
                if prereq is not None:
                    lbl = f"Prerequisite: {prereq.title}"
                    if lbl not in matched_labels:
                        matched_labels.append(lbl)
                    for pg in prereq.source_pages[:2] or [prereq.start_page]:
                        _add_page_hint(pg, 2.5, lbl)

    return _KnowledgeHintResult(
        page_boosts=page_boosts,
        page_labels=page_labels,
        matched_labels=matched_labels[:8],
        expanded_symbols=expanded_symbols,
        expanded_keywords=expanded_keywords,
    )


def _score_evidence_unit(
    *,
    unit: DocumentEvidenceUnit,
    covering_sections: list[DocumentSection],
    keywords: set[str],
    symbols: set[str],
    phrases: list[str],
    question_lower: str,
    priority_page_set: set[int],
    is_referential_followup: bool,
    kg_hints: _KnowledgeHintResult,
    expanded_keywords: set[str],
    expanded_symbols: set[str],
) -> tuple[float, list[str], set[str]]:
    """Compute transparent deterministic score for one persisted paragraph unit."""
    nfkc_unit = normalize_for_search(unit.text)
    lowered_unit = nfkc_unit.lower()
    norm_unit_spaces = lowered_unit.replace("-", " ")
    section_text = " ".join(
        normalize_for_search(sec.title).lower() for sec in covering_sections
    ).replace("-", " ")

    matched_kws: set[str] = set()
    reasons: list[str] = []
    score = 0.0

    # 1. Whole-word primary query keyword hits
    unit_kw_hits = 0
    sec_kw_hits = 0
    for kw in sorted(keywords):
        suffix = r"(?:s|es|ed|ing|er|ers|tion)?" if len(kw) >= 4 else r"(?:s)?"
        kw_re = re.compile(rf"\b{re.escape(kw)}{suffix}\b")
        hits = len(kw_re.findall(lowered_unit))
        s_hits = len(kw_re.findall(section_text))
        if hits > 0 or s_hits > 0:
            matched_kws.add(kw)
        if hits > 0:
            unit_kw_hits += 1
            score += 5.0 + min(2, hits - 1) * 1.5
        if s_hits > 0:
            sec_kw_hits += 1
            score += 4.0

    if unit_kw_hits > 0:
        reasons.append(f"Keyword match ({unit_kw_hits})")
    if sec_kw_hits > 0:
        reasons.append("Section title match")

    # 2. Exact symbol hits (IC, IB, VTH, R1, RE, etc.)
    sym_hits = 0
    for sym in sorted(symbols):
        if re.search(rf"\b{re.escape(sym)}\b", nfkc_unit):
            sym_hits += 1
            matched_kws.add(sym)
            score += 5.5
    if sym_hits > 0:
        reasons.append(f"Symbol match ({sym_hits})")

    # 3. Exact phrase / multi-word / hyphenated matches
    phrase_hits = 0
    for phrase in phrases:
        p_re = re.compile(rf"\b{re.escape(phrase)}\b")
        if p_re.search(norm_unit_spaces):
            phrase_hits += 1
            score += 10.0
        if p_re.search(section_text):
            score += 6.0
    if phrase_hits > 0:
        reasons.append("Exact phrase match")

    # 4. Expanded KG symbol/keyword matches (only when KG connected query -> PDF terms like I_C -> collector current)
    kg_exp_hits = 0
    for sym in sorted(expanded_symbols - symbols):
        if re.search(rf"\b{re.escape(sym)}\b", nfkc_unit):
            kg_exp_hits += 1
            score += 3.0
    for kw in sorted(expanded_keywords - keywords):
        if len(kw) >= 4 and re.search(rf"\b{re.escape(kw)}(?:s|es)?\b", lowered_unit):
            kg_exp_hits += 1
            score += 2.0

    # 5. Knowledge Graph source-page boost
    kg_page_boost = kg_hints.page_boosts.get(unit.page_number, 0.0)
    if kg_page_boost > 0 and (unit_kw_hits > 0 or sym_hits > 0 or phrase_hits > 0 or kg_exp_hits > 0):
        score += kg_page_boost
        labels = kg_hints.page_labels.get(unit.page_number, [])
        reasons.append(f"KG ({labels[0]})" if labels else "Knowledge graph match")
    elif kg_page_boost >= 5.5 and len(unit.text.strip()) >= 20:
        # High-confidence KG entity explicitly pinpointed this page (e.g., formula I_C = beta*I_B)
        score += kg_page_boost * 0.85
        labels = kg_hints.page_labels.get(unit.page_number, [])
        reasons.append(f"KG ({labels[0]})" if labels else "Knowledge graph source")

    # If neither query terms nor KG anchored this passage, do not promote on lesson/scaffold noise alone.
    if score <= 0.0:
        return 0.0, [], set()

    # 6. Tiebreaker cues (equations, definitions, limitations, numerical examples) AFTER lexical/KG hit
    if any(w in question_lower for w in ("equation", "formula", "relates", "relate", "derive")) and (
        "=" in unit.text or "≈" in unit.text or "∥" in unit.text
    ):
        score += 2.2
        reasons.append("Contains equation")

    if any(w in question_lower for w in ("represent", "mean", "meaning", "define", "definition", "what is", "what are")) and (
        "means" in lowered_unit or "defined" in lowered_unit or "denotes" in lowered_unit or "represents" in lowered_unit or "=" in unit.text
    ):
        has_explicit_def = any(
            re.search(
                rf"\b{re.escape(kw)}(?:s)?\b\s+(?:means|is\s+(?:the|a|an|defined\s+as)|represents|denotes|refers\s+to)\b",
                lowered_unit,
            )
            for kw in matched_kws
        )
        score += 8.5 if has_explicit_def else 2.5
        reasons.append("Defines term/symbol")

    if any(w in question_lower for w in ("limitation", "limit", "error", "approximate", "when")) and any(
        cue in lowered_unit for cue in ("error", "allowed when", "grows", "ignore", "approximate", "stiff")
    ):
        score += 2.5
        reasons.append("Discusses validity/limits")

    if any(w in question_lower for w in ("numerical", "example", "calculate", "problem")) and (
        bool(_NUMERIC_TOKEN_RE.search(unit.text))
        and any(u in lowered_unit for u in ("ohm", "kohm", "ma", " v ", "v,", "example", "find"))
    ):
        score += 2.2
        reasons.append("Worked numbers")

    # 7. Controlled lesson/conversation page priority (kept small so other chapters can win!)
    if unit.page_number in priority_page_set:
        boost = 3.5 if is_referential_followup else 1.5
        score += boost
        reasons.append(
            "Conversation/lesson follow-up priority" if is_referential_followup else "Current lesson context"
        )

    return round(score, 2), reasons, matched_kws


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
    """Retrieves stored pages, paragraphs & KG hints to construct bounded, evidence-ready context."""

    def __init__(
        self,
        repository: DocumentRepository,
        *,
        evidence_repository: "EvidenceRepository | None" = None,
        knowledge_repository: "KnowledgeRepository | None" = None,
        default_max_chars: int = 24000,
        default_max_pages: int = 12,
    ) -> None:
        self.repository = repository
        self.evidence_repository = evidence_repository
        self.knowledge_repository = knowledge_repository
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

    def _get_or_build_evidence_units(
        self, document: DocumentDetail
    ) -> list[DocumentEvidenceUnit]:
        if self.evidence_repository is not None:
            units, _ = self.evidence_repository.ensure_indexed(document)
            return units
        return build_document_evidence_units(document)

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
        max_evidence_units: int = 12,
    ) -> QuestionContext:
        """Retrieve ranked, budget-bounded paragraph evidence units & pages for a student question."""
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

        allowed_page_nums = {p.page_number for p in candidate_pool}
        all_units = self._get_or_build_evidence_units(document)
        candidate_units = [u for u in all_units if u.page_number in allowed_page_nums]

        char_budget = max_chars or min(self.default_max_chars, 14000)
        page_budget = max_pages or min(self.default_max_pages, 6)

        history_hint = " ".join(
            text for role, text in list(conversation_history)[-4:] if role in {"user", "system", "assistant"}
        )
        question_norm_lower = normalize_for_search(question).lower()
        question_words = set(re.findall(r"[a-z0-9]+", question_norm_lower))
        primary_keywords = _extract_keywords(question)
        primary_symbols = extract_symbol_tokens(question)

        is_referential_followup = bool(history_hint or priority_pages) and (
            bool(question_words & _FOLLOWUP_CUE_TOKENS)
            or (len(primary_keywords) == 0 and not primary_symbols)
        )

        if is_referential_followup:
            user_sys_hint = " ".join(
                text for role, text in list(conversation_history)[-4:] if role in {"user", "system"}
            )
            combined_query = f"{question} {user_sys_hint or history_hint}".strip()
            keywords = primary_keywords | _extract_keywords(combined_query)
            symbols = primary_symbols | extract_symbol_tokens(combined_query)
            phrases = _extract_phrases(combined_query)
        else:
            keywords = primary_keywords
            symbols = primary_symbols
            phrases = _extract_phrases(question)

        priority_page_set = {p for p in priority_pages if 1 <= p <= document.page_count}

        knowledge = (
            self.knowledge_repository.get_knowledge(document_id, reused_cached=True)
            if self.knowledge_repository is not None
            else None
        )
        kg_hints = _collect_knowledge_hints(
            knowledge,
            query_text=question if not is_referential_followup else f"{question} {history_hint[:300]}",
            keywords=keywords,
            symbols=symbols,
        )

        sections_by_page: dict[int, list[DocumentSection]] = {}
        for sec in document.sections:
            for p_num in range(sec.page_start, sec.page_end + 1):
                sections_by_page.setdefault(p_num, []).append(sec)

        scored_units: list[tuple[float, int, int, DocumentEvidenceUnit, list[str]]] = []
        matched_keywords_set: set[str] = set()
        for unit in candidate_units:
            score, reasons, unit_matched_kws = _score_evidence_unit(
                unit=unit,
                covering_sections=sections_by_page.get(unit.page_number, []),
                keywords=keywords,
                symbols=symbols,
                phrases=phrases,
                question_lower=question_norm_lower,
                priority_page_set=priority_page_set,
                is_referential_followup=is_referential_followup,
                kg_hints=kg_hints,
                expanded_keywords=kg_hints.expanded_keywords,
                expanded_symbols=kg_hints.expanded_symbols,
            )
            if score > 0:
                matched_keywords_set.update(unit_matched_kws)
                scored_units.append((score, -unit.page_number, -unit.paragraph_index, unit, reasons))

        if not scored_units:
            return QuestionContext(
                document=document,
                question=question,
                pages_included=[],
                evidence_items=[],
                matched_keywords=[],
                knowledge_matches=[],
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

        scored_units.sort(reverse=True)
        pool_by_num = {p.page_number: p for p in candidate_pool}
        units_by_page: dict[int, list[DocumentEvidenceUnit]] = {}
        for u in candidate_units:
            units_by_page.setdefault(u.page_number, []).append(u)

        selected_items: dict[str, RetrievedEvidenceItem] = {}
        selected_page_nums: list[int] = []
        used_chars = 0
        any_truncated = False

        # 1. Select highest-scoring evidence passages under page, unit, and character budgets.
        for score, _, _, unit, reasons in scored_units:
            if len(selected_items) >= max_evidence_units:
                any_truncated = True
                break
            if unit.page_number not in selected_page_nums and len(selected_page_nums) >= page_budget:
                any_truncated = True
                continue
            unit_len = len(unit.text)
            if used_chars > 0 and used_chars + unit_len > char_budget:
                any_truncated = True
                continue
            selected_items[unit.evidence_id] = RetrievedEvidenceItem(
                unit=unit,
                score=score,
                score_reasons=reasons,
            )
            if unit.page_number not in selected_page_nums:
                selected_page_nums.append(unit.page_number)
            used_chars += unit_len

        # 2. Include adjacent paragraph / next-page continuation units up to remaining budget.
        anchor_units = list(selected_items.values())[:3]
        for anchor in anchor_units:
            if len(selected_items) >= max_evidence_units or used_chars >= char_budget:
                break
            same_page_units = units_by_page.get(anchor.unit.page_number, [])
            neighbors: list[DocumentEvidenceUnit] = [
                cand
                for cand in same_page_units
                if cand.paragraph_index in (anchor.unit.paragraph_index + 1, anchor.unit.paragraph_index - 1)
            ]
            # Also pull first paragraph on p+1 (or p-1) as continuation page context if page budget allows
            for adj_p in (anchor.unit.page_number + 1, anchor.unit.page_number - 1):
                if adj_p in pool_by_num and (adj_p in selected_page_nums or len(selected_page_nums) < page_budget):
                    adj_units = units_by_page.get(adj_p, [])
                    if adj_units:
                        neighbors.append(adj_units[0])

            for neighbor in neighbors:
                if len(selected_items) >= max_evidence_units:
                    break
                if neighbor.evidence_id in selected_items:
                    continue
                if used_chars + len(neighbor.text) > char_budget:
                    continue
                selected_items[neighbor.evidence_id] = RetrievedEvidenceItem(
                    unit=neighbor,
                    score=round(anchor.score * 0.45, 2),
                    score_reasons=["Adjacent continuation context"],
                )
                if neighbor.page_number not in selected_page_nums:
                    selected_page_nums.append(neighbor.page_number)
                used_chars += len(neighbor.text)

        ordered_items = sorted(
            selected_items.values(),
            key=lambda item: (item.unit.page_number, item.unit.paragraph_index),
        )
        final_page_nums = sorted({item.unit.page_number for item in ordered_items})
        page_slices = [
            ContextPageSlice(
                page_number=p_num,
                text="\n\n".join(
                    item.unit.text for item in ordered_items if item.unit.page_number == p_num
                ),
                truncated=False,
            )
            for p_num in final_page_nums
        ]
        was_truncated = any_truncated or (len(selected_items) < len(scored_units))

        rendered = self._render_evidence_context(
            document=document,
            evidence_items=ordered_items,
            pages_included=page_slices,
            knowledge_matches=kg_hints.matched_labels,
            truncated=was_truncated,
        )
        return QuestionContext(
            document=document,
            question=question,
            pages_included=page_slices,
            evidence_items=ordered_items,
            matched_keywords=sorted(matched_keywords_set),
            knowledge_matches=kg_hints.matched_labels,
            ocr_needed_pages_skipped=ocr_needed_pages,
            empty_pages_skipped=empty_pages,
            has_relevant_matches=True,
            context_chars=sum(len(item.unit.text) for item in ordered_items),
            truncated=was_truncated,
            rendered_context=rendered,
            retrieval_strategy="hybrid_passage_kg",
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

        keywords = _extract_keywords(query_text)
        phrases = _extract_phrases(query_text)
        symbols = extract_symbol_tokens(query_text)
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
                symbol_tokens=symbols,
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
    def _render_evidence_context(
        *,
        document: DocumentDetail,
        evidence_items: list[RetrievedEvidenceItem],
        pages_included: list[ContextPageSlice],
        knowledge_matches: list[str],
        truncated: bool,
    ) -> str:
        sections_by_id = {sec.id: sec for sec in document.sections}
        lines: list[str] = [
            f"DOCUMENT_ID: {document.document_id}",
            f"FILENAME: {document.filename}",
            f"TITLE: {document.metadata.title or document.filename}",
            f"TOTAL_PAGES: {document.page_count}",
            "CONTEXT_STRATEGY: hybrid_passage_kg",
            f"CONTEXT_TRUNCATED: {'yes' if truncated else 'no'}",
            "",
            "DETECTED_DOCUMENT_SECTIONS:",
        ]
        relevant_section_ids = {
            sec.id
            for sec in document.sections
            if any(sec.page_start <= p.page_number <= sec.page_end for p in pages_included)
        }
        relevant_sections = [s for s in document.sections if s.id in relevant_section_ids]
        if relevant_sections:
            for sec in relevant_sections:
                lines.append(
                    f"- section_id={sec.id} | level={sec.level} | pages={sec.page_start}-{sec.page_end} | title={sec.title}"
                )
        else:
            lines.append("- (No embedded sections cover these pages; omit section_id or set null.)")

        if knowledge_matches:
            lines.append("")
            lines.append("RELATED_KNOWLEDGE_GRAPH_HINTS (discovery only—cite ONLY extracted passages below):")
            for label in knowledge_matches:
                lines.append(f"- {label}")

        lines.append("")
        lines.append("AVAILABLE_SOURCE_PAGES_FOR_CITATION:")
        lines.append(
            ", ".join(str(p.page_number) for p in pages_included)
            + f" (document has pages 1..{document.page_count}; empty/unlisted pages must NOT be fabricated)"
        )
        lines.append("")
        lines.append("AVAILABLE_EVIDENCE_IDS_FOR_CITATION:")
        lines.append(", ".join(item.unit.evidence_id for item in evidence_items))
        lines.append("")
        lines.append("EXTRACTED_PAGE_CONTENT:")

        current_page: int | None = None
        for item in evidence_items:
            u = item.unit
            if u.page_number != current_page:
                current_page = u.page_number
                matching_sections = [
                    sec.id
                    for sec in document.sections
                    if sec.page_start <= u.page_number <= sec.page_end
                ]
                sec_tag = ",".join(matching_sections) if matching_sections else "none"
                lines.append(f"--- [PAGE {u.page_number} | sections={sec_tag}] ---")

            sec_obj = sections_by_id.get(u.section_id) if u.section_id else None
            sec_title = f" | section_title={sec_obj.title}" if sec_obj else ""
            lines.append(
                f"[EVIDENCE id={u.evidence_id} | page={u.page_number} | para={u.paragraph_index} | section={u.section_id or 'none'}{sec_title}]"
            )
            lines.append(u.text)
            lines.append("")

        return "\n".join(lines).strip()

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
