"""Pydantic schemas and strict DAG/source-page validators for Day 6 Document Understanding."""

import hashlib
import re
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.core.exceptions import AIInvalidResponseError
from app.models.document import DocumentDetail
from app.models.lesson import MAX_LATEX_LENGTH, assert_safe_latex, assert_safe_strings, assert_safe_text

CURRENT_UNDERSTANDING_VERSION = "1.0"

StructuralSourceType = Literal["toc", "typography", "ai_inferred", "mixed"]
UnderstandingStatusType = Literal[
    "not_started",
    "queued",
    "processing",
    "completed",
    "partially_completed",
    "failed",
]


def stable_knowledge_id(prefix: str, document_id: str, *parts: str) -> str:
    """Create a deterministic, reload-safe identifier scoped to document_id."""
    normalized = "|".join(re.sub(r"\s+", " ", part.strip().lower()) for part in parts if part.strip())
    digest = hashlib.sha1(f"{document_id}|{prefix}|{normalized}".encode("utf-8")).hexdigest()[:16]
    return f"{prefix}_{digest}"


def _validate_page_list(
    pages: list[int],
    *,
    field_name: str,
    page_count: int,
    valid_text_pages: set[int] | None = None,
) -> None:
    if not pages:
        raise AIInvalidResponseError(f"Field '{field_name}' must cite at least one valid page number.")
    for p in pages:
        if p < 1 or p > page_count:
            raise AIInvalidResponseError(
                f"Field '{field_name}' cites non-existent page {p} (document has pages 1–{page_count})."
            )
        if valid_text_pages is not None and p not in valid_text_pages:
            raise AIInvalidResponseError(
                f"Field '{field_name}' cites empty or unextracted page {p}."
            )


class KnowledgeVariable(BaseModel):
    """Variable or physical quantity appearing inside an extracted PDF equation."""

    symbol: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=140)
    meaning: str = Field(min_length=1, max_length=320)
    unit: str | None = Field(default=None, max_length=64)

    @model_validator(mode="after")
    def validate_safety(self) -> "KnowledgeVariable":
        assert_safe_latex(self.symbol, "variable.symbol", max_length=64)
        assert_safe_text(self.name, "variable.name")
        assert_safe_text(self.meaning, "variable.meaning")
        if self.unit is not None:
            assert_safe_text(self.unit, "variable.unit")
        return self


class KnowledgeEquation(BaseModel):
    """PDF-grounded mathematical formula with variables and page references."""

    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    latex: str = Field(min_length=1, max_length=MAX_LATEX_LENGTH)
    description: str = Field(min_length=1)
    variables: list[KnowledgeVariable] = Field(default_factory=list)
    topic_id: str = Field(min_length=1)
    source_pages: list[int] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_safety(self) -> "KnowledgeEquation":
        assert_safe_text(self.name, "equation.name")
        assert_safe_latex(self.latex, "equation.latex")
        assert_safe_text(self.description, "equation.description")
        return self


class KnowledgeConcept(BaseModel):
    """Core concept defined in the PDF, separating extracted definition from explanation."""

    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    definition: str = Field(min_length=1)
    explanation: str = ""
    topic_id: str = Field(min_length=1)
    source_pages: list[int] = Field(min_length=1)
    importance: Literal["foundational", "core", "supporting"] = "core"

    @model_validator(mode="after")
    def validate_safety(self) -> "KnowledgeConcept":
        assert_safe_text(self.name, "concept.name")
        assert_safe_text(self.definition, "concept.definition")
        assert_safe_text(self.explanation, "concept.explanation")
        return self


class PrerequisiteEdge(BaseModel):
    """Directed prerequisite edge: prerequisite_topic_id must be understood before source_topic_id."""

    source_topic_id: str = Field(min_length=1)
    prerequisite_topic_id: str = Field(min_length=1)
    relationship_reason: str = Field(min_length=1)
    confidence: float = Field(default=0.75, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def validate_safety(self) -> "PrerequisiteEdge":
        if self.source_topic_id == self.prerequisite_topic_id:
            raise ValueError("A topic cannot list itself as a prerequisite.")
        assert_safe_text(self.relationship_reason, "prerequisite.relationship_reason")
        return self


class KnowledgeTopic(BaseModel):
    """Structured teachable topic mapped to a chapter and verified PDF page bounds."""

    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    chapter_id: str = Field(min_length=1)
    start_page: int = Field(ge=1)
    end_page: int = Field(ge=1)
    order_index: int = Field(ge=0)
    source_type: StructuralSourceType = "ai_inferred"
    source_pages: list[int] = Field(min_length=1)
    learning_objectives: list[str] = Field(default_factory=list)
    worked_examples: list[str] = Field(default_factory=list)
    key_concepts: list[KnowledgeConcept] = Field(default_factory=list)
    equations: list[KnowledgeEquation] = Field(default_factory=list)
    prerequisites: list[PrerequisiteEdge] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_fields(self) -> "KnowledgeTopic":
        if self.end_page < self.start_page:
            raise ValueError("Topic end_page cannot be smaller than start_page.")
        assert_safe_text(self.title, "topic.title")
        assert_safe_text(self.description, "topic.description")
        assert_safe_strings(self.learning_objectives, "topic.learning_objectives")
        assert_safe_strings(self.worked_examples, "topic.worked_examples")
        return self


class KnowledgeChapter(BaseModel):
    """Top-level chapter unit anchored to TOC/typography headings when present."""

    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    order_index: int = Field(ge=0)
    start_page: int = Field(ge=1)
    end_page: int = Field(ge=1)
    source_type: StructuralSourceType = "toc"
    source_section_id: str | None = None
    topics: list[KnowledgeTopic] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_fields(self) -> "KnowledgeChapter":
        if self.end_page < self.start_page:
            raise ValueError("Chapter end_page cannot be smaller than start_page.")
        assert_safe_text(self.title, "chapter.title")
        assert_safe_text(self.description, "chapter.description")
        return self


class DocumentOverview(BaseModel):
    """Machine-readable high-level summary and structural metadata for an analyzed PDF."""

    document_id: str
    title: str
    subject: str
    document_type: str
    short_description: str
    learning_level: str | None = None
    language: str | None = None
    total_pages: int = Field(ge=1)
    chapter_count: int = Field(ge=0)
    topic_count: int = Field(ge=0)
    concept_count: int = Field(default=0, ge=0)
    equation_count: int = Field(default=0, ge=0)
    dependency_count: int = Field(default=0, ge=0)
    structural_authority: StructuralSourceType = "ai_inferred"
    understanding_status: UnderstandingStatusType = "completed"
    understanding_version: str = CURRENT_UNDERSTANDING_VERSION
    extractor_version: str = "2.0"
    generated_at: str = ""
    provider: str = ""
    model: str = ""


class DocumentKnowledgeResponse(BaseModel):
    """Full normalized knowledge structure persisted for a PDF document."""

    overview: DocumentOverview
    chapters: list[KnowledgeChapter] = Field(default_factory=list)
    prerequisites: list[PrerequisiteEdge] = Field(default_factory=list)
    reused_cached: bool = False


class KnowledgeTopicsPageResponse(BaseModel):
    """Paginated/filtered topic list returned by GET /documents/{id}/topics."""

    document_id: str
    chapter_id: str | None = None
    total_topics: int = Field(ge=0)
    offset: int = Field(ge=0)
    limit: int = Field(ge=1)
    topics: list[KnowledgeTopic] = Field(default_factory=list)


class KnowledgeTopicDetailResponse(BaseModel):
    """Single topic detail alongside chapter title and dependent/prerequisite links."""

    document_id: str
    chapter_id: str
    chapter_title: str
    topic: KnowledgeTopic
    dependent_topics: list[PrerequisiteEdge] = Field(default_factory=list)


class KnowledgeGraphNode(BaseModel):
    """Node in the lightweight topic prerequisite DAG."""

    topic_id: str
    title: str
    chapter_id: str
    chapter_title: str
    order_index: int = Field(ge=0)
    start_page: int = Field(ge=1)
    end_page: int = Field(ge=1)
    source_type: StructuralSourceType
    concept_count: int = Field(ge=0)
    equation_count: int = Field(ge=0)


class KnowledgeGraphResponse(BaseModel):
    """Validated directed acyclic prerequisite graph for a document."""

    document_id: str
    nodes: list[KnowledgeGraphNode] = Field(default_factory=list)
    edges: list[PrerequisiteEdge] = Field(default_factory=list)
    is_dag: bool = True
    topological_order: list[str] = Field(default_factory=list)


class UnderstandingJobStatus(BaseModel):
    """Checkpoint-backed progress and retry status for document understanding."""

    job_id: str = ""
    document_id: str
    status: UnderstandingStatusType = "not_started"
    stage: str = "not_started"
    message: str = "Knowledge understanding has not been run for this document yet."
    completed_batches: int = Field(default=0, ge=0)
    total_batches: int = Field(default=0, ge=0)
    current_batch_label: str = ""
    understanding_version: str = CURRENT_UNDERSTANDING_VERSION
    provider: str = ""
    active_model: str = ""
    fallback_used: bool = False
    resumed_from_partial: bool = False
    needs_reprocessing: bool = False
    error_code: str = ""
    error_detail: str = ""
    updated_at: str = ""


class UnderstandDocumentRequest(BaseModel):
    """Optional trigger configuration for understanding analysis."""

    force: bool = False
    resume: bool = True


def validate_prerequisite_dag(
    topic_ids: set[str],
    edges: list[PrerequisiteEdge],
) -> list[str]:
    """Verify edge endpoints and acyclicity using Kahn's algorithm; return topological order."""
    if not topic_ids:
        if edges:
            raise AIInvalidResponseError("Prerequisite edges reference unknown topics.")
        return []

    indegree: dict[str, int] = {tid: 0 for tid in topic_ids}
    adjacency: dict[str, list[str]] = {tid: [] for tid in topic_ids}
    seen_pairs: set[tuple[str, str]] = set()

    for edge in edges:
        if edge.source_topic_id not in topic_ids:
            raise AIInvalidResponseError(
                f"Prerequisite edge source '{edge.source_topic_id}' does not exist in document topics."
            )
        if edge.prerequisite_topic_id not in topic_ids:
            raise AIInvalidResponseError(
                f"Prerequisite edge target '{edge.prerequisite_topic_id}' does not exist in document topics."
            )
        if edge.source_topic_id == edge.prerequisite_topic_id:
            raise AIInvalidResponseError(
                f"Topic '{edge.source_topic_id}' cannot depend on itself."
            )
        pair = (edge.prerequisite_topic_id, edge.source_topic_id)
        if pair in seen_pairs:
            continue
        seen_pairs.add(pair)
        # Edge direction for topological learning flow: prerequisite -> dependent source_topic
        adjacency[edge.prerequisite_topic_id].append(edge.source_topic_id)
        indegree[edge.source_topic_id] += 1

    queue = sorted(tid for tid, deg in indegree.items() if deg == 0)
    topo_order: list[str] = []
    while queue:
        current = queue.pop(0)
        topo_order.append(current)
        for dependent in adjacency[current]:
            indegree[dependent] -= 1
            if indegree[dependent] == 0:
                queue.append(dependent)
        queue.sort()

    if len(topo_order) != len(topic_ids):
        raise AIInvalidResponseError(
            "Circular prerequisite dependency detected among topics; graph must be a DAG."
        )
    return topo_order


def validate_knowledge_grounding(
    knowledge: DocumentKnowledgeResponse,
    document: DocumentDetail,
) -> None:
    """Audit all chapters, topics, concepts, equations, and prerequisite DAG against SQLite PDF data."""
    valid_text_pages = {p.page_number for p in document.pages if p.char_count > 0}
    sections_by_id = {sec.id for sec in document.sections}
    topic_ids: set[str] = set()

    for chapter in knowledge.chapters:
        if chapter.start_page < 1 or chapter.end_page > document.page_count:
            raise AIInvalidResponseError(
                f"Chapter '{chapter.title}' page span {chapter.start_page}-{chapter.end_page} exceeds document bounds (1–{document.page_count})."
            )
        if chapter.source_section_id is not None and chapter.source_section_id not in sections_by_id:
            raise AIInvalidResponseError(
                f"Chapter '{chapter.title}' references unknown source_section_id '{chapter.source_section_id}'."
            )
        for topic in chapter.topics:
            if topic.id in topic_ids:
                raise AIInvalidResponseError(f"Duplicate topic ID '{topic.id}' detected.")
            topic_ids.add(topic.id)
            _validate_page_list(
                topic.source_pages,
                field_name=f"topic('{topic.title}').source_pages",
                page_count=document.page_count,
                valid_text_pages=valid_text_pages,
            )
            for concept in topic.key_concepts:
                _validate_page_list(
                    concept.source_pages,
                    field_name=f"concept('{concept.name}').source_pages",
                    page_count=document.page_count,
                    valid_text_pages=valid_text_pages,
                )
            for eq in topic.equations:
                _validate_page_list(
                    eq.source_pages,
                    field_name=f"equation('{eq.name}').source_pages",
                    page_count=document.page_count,
                    valid_text_pages=valid_text_pages,
                )

    validate_prerequisite_dag(topic_ids, knowledge.prerequisites)
