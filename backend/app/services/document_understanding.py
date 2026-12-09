"""Batched, checkpointed Document Understanding & Knowledge Graph Engine (Day 6)."""

from datetime import datetime, timezone
import re
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field

from app.core.exceptions import (
    AIInvalidResponseError,
    AppError,
    DocumentNotFoundError,
    DocumentUnprocessableForLessonError,
    KnowledgeNotFoundError,
    TopicNotFoundError,
)
from app.db.document_repository import DocumentRepository
from app.db.knowledge_repository import KnowledgeRepository
from app.models.document import DocumentDetail, DocumentPage, DocumentSection
from app.models.knowledge import (
    CURRENT_UNDERSTANDING_VERSION,
    DocumentKnowledgeResponse,
    DocumentOverview,
    KnowledgeChapter,
    KnowledgeConcept,
    KnowledgeEquation,
    KnowledgeGraphResponse,
    KnowledgeTopic,
    KnowledgeTopicDetailResponse,
    KnowledgeTopicsPageResponse,
    KnowledgeVariable,
    PrerequisiteEdge,
    StructuralSourceType,
    UnderstandingJobStatus,
    stable_knowledge_id,
    validate_knowledge_grounding,
    validate_prerequisite_dag,
)
from app.models.lesson import assert_safe_strings, assert_safe_text
from app.providers.base import AIProvider

_MAX_BATCH_PAGES = 7
_MAX_BATCH_CHARS = 9500


# ------------------------------------------------------------------
# Structured AI Draft Schemas
# ------------------------------------------------------------------


class _DraftVariable(BaseModel):
    symbol: str
    name: str
    meaning: str
    unit: str | None = None


class _DraftEquation(BaseModel):
    name: str
    latex: str
    description: str
    variables: list[_DraftVariable] = Field(default_factory=list)
    source_pages: list[int] = Field(default_factory=list)


class _DraftConcept(BaseModel):
    name: str
    definition: str
    explanation: str = ""
    source_pages: list[int] = Field(default_factory=list)
    importance: Literal["foundational", "core", "supporting"] = "core"


class _DraftBatchTopic(BaseModel):
    chapter_key: str
    chapter_title_override: str | None = None
    chapter_description: str = ""
    title: str
    description: str
    start_page: int
    end_page: int
    source_pages: list[int] = Field(default_factory=list)
    learning_objectives: list[str] = Field(default_factory=list)
    worked_examples: list[str] = Field(default_factory=list)
    key_concepts: list[_DraftConcept] = Field(default_factory=list)
    equations: list[_DraftEquation] = Field(default_factory=list)


class _DraftChapterSummary(BaseModel):
    chapter_key: str
    description: str


class _DraftBatchKnowledge(BaseModel):
    chapter_summaries: list[_DraftChapterSummary] = Field(default_factory=list)
    topics: list[_DraftBatchTopic] = Field(default_factory=list)


class _DraftPrerequisiteEdge(BaseModel):
    source_topic_id: str
    prerequisite_topic_id: str
    relationship_reason: str
    confidence: float = 0.8


class _DraftOverviewAndGraph(BaseModel):
    title: str
    subject: str
    document_type: str
    short_description: str
    learning_level: str | None = None
    language: str | None = None
    prerequisites: list[_DraftPrerequisiteEdge] = Field(default_factory=list)


_BATCH_SYSTEM_PROMPT = """You are AI Learning Studio's Document Understanding & Knowledge Extraction Engine.
Analyze the provided PDF page slice and extract structured chapters, topics, concepts, equations, and variables strictly grounded in those pages.

CRITICAL STRUCTURAL RULES:
1. Preserve verified chapter anchors passed in `CHAPTER_ANCHORS`: assign each extracted topic's `chapter_key` to the exact matching `chapter_key` string provided. Only use `chapter_title_override` when a chapter has `source_type=ai_inferred` (no PDF outline/headings existed).
2. Cite ONLY integer page numbers listed in `AVAILABLE_BATCH_PAGES` inside every `source_pages`, `start_page`, and `end_page`. NEVER invent pages outside that list.
3. Extract ONLY equations that genuinely appear in the PDF pages (`equations`), capturing exact mathematical relationships, LaTeX notation, variables, and units ONLY when stated or reliably inferable from context.
4. Keep `definition` faithful to the document and put intuition or elaboration in `explanation`.
5. Never emit HTML, `<script>` tags, or executable markup. Return valid JSON only."""


_GRAPH_SYSTEM_PROMPT = """You are AI Learning Studio's Knowledge Graph & Document Overview Architect.
Given extracted chapters and topics from an analyzed PDF, synthesize an accurate `DocumentOverview` and a lightweight directed acyclic prerequisite graph (`prerequisites`).

CRITICAL RULES:
1. Identify subject, document_type, short_description, learning_level (null if unclear), and language (null if unclear).
2. Construct directed prerequisite edges where `prerequisite_topic_id` teaches foundational knowledge needed BEFORE `source_topic_id`.
3. Do NOT blindly chain topics sequentially unless conceptually justified; derive dependencies from actual topic concepts and progression.
4. Cite ONLY exact `topic_id` identifiers from `TOPIC_CATALOG`.
5. Strictly avoid self-loops and circular dependencies (graph MUST be a DAG). Never output HTML or scripts."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _build_structural_anchors_and_batches(
    document: DocumentDetail,
) -> tuple[list[dict], list[dict], StructuralSourceType]:
    """Derive authoritative chapter anchors and pack bounded batches from persisted PDF pages."""
    text_pages = [p for p in document.pages if p.char_count > 0 and p.text.strip()]
    if not text_pages or not document.has_selectable_text:
        raise DocumentUnprocessableForLessonError(
            "This PDF contains no selectable extracted text (it may be scanned or image-only). "
            "Cannot build a knowledge structure without extracted text."
        )

    anchors: list[dict] = []
    if document.sections and document.heading_source in {"toc", "typography"}:
        min_level = min(s.level for s in document.sections)
        primary_sections: list[DocumentSection] = [
            s for s in document.sections if s.level == min_level
        ]
        sub_sections = [s for s in document.sections if s.level > min_level]
        authority: StructuralSourceType = (
            "toc" if document.heading_source == "toc" else "typography"
        )

        for idx, sec in enumerate(primary_sections):
            sub_hints = [
                {
                    "title": sub.title,
                    "page_start": sub.page_start,
                    "page_end": sub.page_end,
                    "source": sub.source,
                }
                for sub in sub_sections
                if sec.page_start <= sub.page_start <= sec.page_end
            ]
            anchors.append(
                {
                    "chapter_key": f"sec:{sec.id}",
                    "order_index": idx,
                    "title": sec.title,
                    "start_page": sec.page_start,
                    "end_page": sec.page_end,
                    "source_type": "toc" if sec.source == "toc" else "typography",
                    "source_section_id": sec.id,
                    "sub_hints": sub_hints,
                }
            )
    else:
        authority = "ai_inferred"
        # Group non-empty pages into sequential reading blocks up to batch limits.
        current_pages: list[DocumentPage] = []
        current_chars = 0
        block_idx = 0
        for page in text_pages:
            would_exceed = bool(current_pages) and (
                len(current_pages) >= _MAX_BATCH_PAGES
                or current_chars + len(page.text) > _MAX_BATCH_CHARS
            )
            if would_exceed:
                anchors.append(
                    {
                        "chapter_key": f"inferred:{block_idx}",
                        "order_index": block_idx,
                        "title": f"Section Block {block_idx + 1} (Pages {current_pages[0].page_number}–{current_pages[-1].page_number})",
                        "start_page": current_pages[0].page_number,
                        "end_page": current_pages[-1].page_number,
                        "source_type": "ai_inferred",
                        "source_section_id": None,
                        "sub_hints": [],
                    }
                )
                block_idx += 1
                current_pages = []
                current_chars = 0
            current_pages.append(page)
            current_chars += len(page.text)
        if current_pages:
            anchors.append(
                {
                    "chapter_key": f"inferred:{block_idx}",
                    "order_index": block_idx,
                    "title": f"Section Block {block_idx + 1} (Pages {current_pages[0].page_number}–{current_pages[-1].page_number})",
                    "start_page": current_pages[0].page_number,
                    "end_page": current_pages[-1].page_number,
                    "source_type": "ai_inferred",
                    "source_section_id": None,
                    "sub_hints": [],
                }
            )

    # Map every text page to a primary anchor cleanly without dropping pages.
    text_by_num = {p.page_number: p for p in text_pages}
    anchor_segments: list[tuple[dict, list[int]]] = []
    assigned_pages: set[int] = set()

    for anchor in anchors:
        p_nums = [
            p_num
            for p_num in range(anchor["start_page"], anchor["end_page"] + 1)
            if p_num in text_by_num and p_num not in assigned_pages
        ]
        if not p_nums:
            continue
        assigned_pages.update(p_nums)
        anchor_segments.append((anchor, p_nums))

    leftover_pages = sorted(p_num for p_num in text_by_num if p_num not in assigned_pages)
    if leftover_pages:
        extra_anchor = {
            "chapter_key": f"inferred:extra",
            "order_index": len(anchors),
            "title": f"Supplemental Pages ({leftover_pages[0]}–{leftover_pages[-1]})",
            "start_page": leftover_pages[0],
            "end_page": leftover_pages[-1],
            "source_type": "ai_inferred",
            "source_section_id": None,
            "sub_hints": [],
        }
        anchors.append(extra_anchor)
        anchor_segments.append((extra_anchor, leftover_pages))

    # Split any huge chapter segments (e.g. BJT Answer Key p.39-75) and pack tiny neighbors cleanly.
    unit_chunks: list[tuple[dict, list[int]]] = []
    for anchor, p_nums in anchor_segments:
        chunk_nums: list[int] = []
        chunk_chars = 0
        for p_num in p_nums:
            p_len = len(text_by_num[p_num].text)
            if chunk_nums and (
                len(chunk_nums) >= _MAX_BATCH_PAGES or chunk_chars + p_len > _MAX_BATCH_CHARS
            ):
                unit_chunks.append((anchor, chunk_nums))
                chunk_nums = []
                chunk_chars = 0
            chunk_nums.append(p_num)
            chunk_chars += p_len
        if chunk_nums:
            unit_chunks.append((anchor, chunk_nums))

    batches: list[dict] = []
    cur_anchors: list[dict] = []
    cur_pages: list[int] = []
    cur_chars = 0

    for anchor, chunk_nums in unit_chunks:
        chunk_chars = sum(len(text_by_num[n].text) for n in chunk_nums)
        if cur_pages and (
            len(cur_pages) + len(chunk_nums) > _MAX_BATCH_PAGES
            or cur_chars + chunk_chars > _MAX_BATCH_CHARS
        ):
            batches.append(
                {
                    "batch_index": len(batches),
                    "label": (
                        f"{cur_anchors[0]['title']} (p. {cur_pages[0]}–{cur_pages[-1]})"
                        if len(cur_anchors) == 1
                        else f"{cur_anchors[0]['title']} … +{len(cur_anchors) - 1} more (p. {cur_pages[0]}–{cur_pages[-1]})"
                    ),
                    "anchors": cur_anchors,
                    "page_numbers": cur_pages,
                }
            )
            cur_anchors = []
            cur_pages = []
            cur_chars = 0

        if anchor not in cur_anchors:
            cur_anchors.append(anchor)
        cur_pages.extend(chunk_nums)
        cur_chars += chunk_chars

    if cur_pages:
        batches.append(
            {
                "batch_index": len(batches),
                "label": (
                    f"{cur_anchors[0]['title']} (p. {cur_pages[0]}–{cur_pages[-1]})"
                    if len(cur_anchors) == 1
                    else f"{cur_anchors[0]['title']} … +{len(cur_anchors) - 1} more (p. {cur_pages[0]}–{cur_pages[-1]})"
                ),
                "anchors": cur_anchors,
                "page_numbers": cur_pages,
            }
        )

    return anchors, batches, authority


class DocumentUnderstandingService:
    """Orchestrates structural PDF understanding, resumable batch checkpoints, and DAG persistence."""

    def __init__(
        self,
        *,
        ai_provider: AIProvider,
        document_repository: DocumentRepository,
        knowledge_repository: KnowledgeRepository,
    ) -> None:
        self.ai_provider = ai_provider
        self.document_repository = document_repository
        self.knowledge_repository = knowledge_repository

    def get_understanding_status(self, document_id: str) -> UnderstandingJobStatus:
        doc = self.document_repository.get_document(document_id)
        if doc is None:
            raise DocumentNotFoundError(document_id)
        return self.knowledge_repository.get_job_status(
            document_id,
            current_understanding_version=CURRENT_UNDERSTANDING_VERSION,
            current_extractor_version=doc.extractor_version,
        )

    def get_knowledge(self, document_id: str) -> DocumentKnowledgeResponse:
        doc = self.document_repository.get_document(document_id)
        if doc is None:
            raise DocumentNotFoundError(document_id)
        knowledge = self.knowledge_repository.get_knowledge(document_id, reused_cached=True)
        if knowledge is None:
            raise KnowledgeNotFoundError(document_id)
        return knowledge

    def list_chapters(self, document_id: str) -> list[KnowledgeChapter]:
        if self.document_repository.get_document(document_id) is None:
            raise DocumentNotFoundError(document_id)
        chapters = self.knowledge_repository.list_chapters(document_id)
        if chapters is None:
            raise KnowledgeNotFoundError(document_id)
        return chapters

    def list_topics(
        self,
        document_id: str,
        *,
        chapter_id: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> KnowledgeTopicsPageResponse:
        if self.document_repository.get_document(document_id) is None:
            raise DocumentNotFoundError(document_id)
        page = self.knowledge_repository.list_topics(
            document_id, chapter_id=chapter_id, offset=offset, limit=limit
        )
        if page is None:
            raise KnowledgeNotFoundError(document_id)
        return page

    def get_topic_detail(self, topic_id: str) -> KnowledgeTopicDetailResponse:
        detail = self.knowledge_repository.get_topic_detail(topic_id)
        if detail is None:
            raise TopicNotFoundError(topic_id)
        return detail

    def get_knowledge_graph(self, document_id: str) -> KnowledgeGraphResponse:
        if self.document_repository.get_document(document_id) is None:
            raise DocumentNotFoundError(document_id)
        graph = self.knowledge_repository.get_knowledge_graph(document_id)
        if graph is None:
            raise KnowledgeNotFoundError(document_id)
        return graph

    async def understand_document(
        self,
        document_id: str,
        *,
        force: bool = False,
        resume: bool = True,
    ) -> DocumentKnowledgeResponse:
        """Analyze a PDF in bounded, resumable batches and persist normalized knowledge in SQLite."""
        document = self.document_repository.get_document(document_id)
        if document is None:
            raise DocumentNotFoundError(document_id)
        if document.extraction_status == "failed":
            raise DocumentUnprocessableForLessonError(
                "PDF text extraction failed. Retry PDF extraction before running Document Understanding."
            )

        existing = self.knowledge_repository.get_knowledge(document_id, reused_cached=True)
        if (
            not force
            and existing is not None
            and existing.overview.understanding_version == CURRENT_UNDERSTANDING_VERSION
            and existing.overview.extractor_version == document.extractor_version
            and existing.overview.understanding_status == "completed"
        ):
            return existing

        anchors, planned_batches, authority = _build_structural_anchors_and_batches(document)
        total_batches = len(planned_batches)

        # Resume partially completed checkpoints seamlessly unless forced or version changed.
        completed_batch_payloads: list[dict] = []
        resumed = False
        existing_checkpoint = self.knowledge_repository.get_job_checkpoint(document_id)
        if (
            not force
            and resume
            and existing_checkpoint is not None
            and existing_checkpoint.understanding_version == CURRENT_UNDERSTANDING_VERSION
            and existing_checkpoint.extractor_version == document.extractor_version
            and existing_checkpoint.status in {"partially_completed", "failed", "processing"}
            and len(existing_checkpoint.batches) == total_batches
            and existing_checkpoint.completed_results
        ):
            completed_batch_payloads = list(existing_checkpoint.completed_results)
            resumed = True

        self.knowledge_repository.init_or_reset_job(
            job_id=f"ujob_{uuid4().hex[:14]}",
            document_id=document_id,
            understanding_version=CURRENT_UNDERSTANDING_VERSION,
            extractor_version=document.extractor_version,
            batches=planned_batches,
            provider=self.ai_provider.provider_name,
            active_model=self.ai_provider.model_name,
            resumed_from_partial=resumed,
            existing_results=completed_batch_payloads,
        )

        pages_by_num = {p.page_number: p for p in document.pages}
        last_model = self.ai_provider.model_name
        any_fallback = False

        # Stage B: Process remaining page/section batches with checkpoint after every batch.
        for batch in planned_batches[len(completed_batch_payloads) :]:
            batch_idx = int(batch["batch_index"])
            batch_label = str(batch["label"])
            batch_pages = [int(p) for p in batch["page_numbers"]]

            self.knowledge_repository.save_batch_checkpoint(
                document_id=document_id,
                completed_results=completed_batch_payloads,
                completed_batches=len(completed_batch_payloads),
                current_batch_label=batch_label,
                stage="analyzing_batches",
                message=f"Analyzing batch {batch_idx + 1} of {total_batches}: {batch_label}",
            )

            try:
                user_prompt = self._build_batch_prompt(
                    document=document,
                    batch=batch,
                    pages_by_num=pages_by_num,
                )
                result = await self.ai_provider.generate_structured(
                    system_prompt=_BATCH_SYSTEM_PROMPT,
                    user_prompt=user_prompt,
                    response_model=_DraftBatchKnowledge,
                    temperature=0.15,
                    max_output_tokens=8192,
                )
                draft: _DraftBatchKnowledge = result.parsed
                self._validate_batch_draft(
                    draft=draft,
                    valid_batch_pages=set(batch_pages),
                    valid_chapter_keys={str(a["chapter_key"]) for a in batch["anchors"]},
                )

                last_model = result.usage.model or last_model
                any_fallback = any_fallback or result.usage.fallback_used

                completed_batch_payloads.append(draft.model_dump())
                self.knowledge_repository.save_batch_checkpoint(
                    document_id=document_id,
                    completed_results=completed_batch_payloads,
                    completed_batches=len(completed_batch_payloads),
                    current_batch_label=batch_label,
                    stage="analyzing_batches",
                    message=f"Saved batch {len(completed_batch_payloads)}/{total_batches}.",
                    active_model=last_model,
                    fallback_used=any_fallback,
                )
            except AppError as exc:
                self.knowledge_repository.mark_job_failed(
                    document_id=document_id,
                    completed_batches=len(completed_batch_payloads),
                    error_code=exc.code,
                    error_detail=exc.detail,
                )
                raise
            except Exception as exc:
                self.knowledge_repository.mark_job_failed(
                    document_id=document_id,
                    completed_batches=len(completed_batch_payloads),
                    error_code="ai_provider_error",
                    error_detail=str(exc),
                )
                raise

        # Stage C: Merge topics/concepts/equations & synthesize DocumentOverview + Prerequisite DAG.
        try:
            self.knowledge_repository.save_batch_checkpoint(
                document_id=document_id,
                completed_results=completed_batch_payloads,
                completed_batches=len(completed_batch_payloads),
                current_batch_label="Synthesizing overview & prerequisite DAG",
                stage="building_knowledge_graph",
                message="Merging topics, equations, and prerequisite relationships...",
                active_model=last_model,
                fallback_used=any_fallback,
            )

            chapters, catalog_rows = self._merge_batches_into_chapters(
                document=document,
                anchors=anchors,
                batch_payloads=completed_batch_payloads,
            )

            graph_prompt = self._build_graph_prompt(
                document=document,
                chapters=chapters,
                catalog_rows=catalog_rows,
            )
            graph_result = await self.ai_provider.generate_structured(
                system_prompt=_GRAPH_SYSTEM_PROMPT,
                user_prompt=graph_prompt,
                response_model=_DraftOverviewAndGraph,
                temperature=0.15,
                max_output_tokens=4096,
            )
            graph_draft: _DraftOverviewAndGraph = graph_result.parsed
            last_model = graph_result.usage.model or last_model
            any_fallback = any_fallback or graph_result.usage.fallback_used

            knowledge = self._assemble_final_knowledge(
                document=document,
                authority=authority,
                chapters=chapters,
                graph_draft=graph_draft,
                provider=graph_result.usage.provider or self.ai_provider.provider_name,
                model=last_model,
            )
            validate_knowledge_grounding(knowledge, document)
            saved = self.knowledge_repository.save_knowledge_structure(knowledge)
            self.knowledge_repository.mark_job_completed(
                document_id=document_id,
                total_batches=total_batches,
                active_model=last_model,
                fallback_used=any_fallback,
            )
            return saved
        except AppError as exc:
            self.knowledge_repository.mark_job_failed(
                document_id=document_id,
                completed_batches=len(completed_batch_payloads),
                error_code=exc.code,
                error_detail=exc.detail,
            )
            raise
        except Exception as exc:
            self.knowledge_repository.mark_job_failed(
                document_id=document_id,
                completed_batches=len(completed_batch_payloads),
                error_code="ai_provider_error",
                error_detail=str(exc),
            )
            raise

    # ------------------------------------------------------------------
    # Prompt builders, validation, merging & DAG construction
    # ------------------------------------------------------------------

    @staticmethod
    def _build_batch_prompt(
        *,
        document: DocumentDetail,
        batch: dict,
        pages_by_num: dict[int, DocumentPage],
    ) -> str:
        lines: list[str] = [
            f"DOCUMENT_TITLE: {document.metadata.title or document.filename}",
            f"FILENAME: {document.filename}",
            f"TOTAL_PAGES: {document.page_count}",
            f"HEADING_SOURCE: {document.heading_source}",
            "",
            "CHAPTER_ANCHORS (use these exact chapter_key strings):",
        ]
        for anchor in batch["anchors"]:
            lines.append(
                f"- chapter_key={anchor['chapter_key']} | source_type={anchor['source_type']} "
                f"| pages={anchor['start_page']}-{anchor['end_page']} | title={anchor['title']}"
            )
            for sub in anchor.get("sub_hints", []):
                lines.append(
                    f"  * subsection_hint ({sub['source']} p.{sub['page_start']}): {sub['title']}"
                )

        batch_pages = [int(p) for p in batch["page_numbers"]]
        lines.extend(
            [
                "",
                "AVAILABLE_BATCH_PAGES (cite ONLY integers from this list):",
                ", ".join(str(p) for p in batch_pages),
                "",
                "EXTRACTED_PAGE_CONTENT:",
            ]
        )
        for p_num in batch_pages:
            page = pages_by_num.get(p_num)
            if page is None:
                continue
            lines.append(f"--- [PAGE {p_num}] ---")
            lines.append(page.text)
            lines.append("")
        return "\n".join(lines).strip()

    @staticmethod
    def _validate_batch_draft(
        *,
        draft: _DraftBatchKnowledge,
        valid_batch_pages: set[int],
        valid_chapter_keys: set[str],
    ) -> None:
        if not draft.topics:
            raise AIInvalidResponseError("AI returned zero topics for this PDF batch.")

        for item_sum in draft.chapter_summaries:
            assert_safe_text(item_sum.description, f"chapter_summaries[{item_sum.chapter_key}]")

        for idx, topic in enumerate(draft.topics):
            if topic.chapter_key not in valid_chapter_keys:
                raise AIInvalidResponseError(
                    f"Topic[{idx}] '{topic.title}' referenced unknown chapter_key '{topic.chapter_key}'."
                )
            if not topic.title.strip() or not topic.description.strip():
                raise AIInvalidResponseError(
                    f"Topic[{idx}] is missing a required title or description."
                )
            if topic.end_page < topic.start_page:
                raise AIInvalidResponseError(
                    f"Topic[{idx}] '{topic.title}' has end_page {topic.end_page} < start_page {topic.start_page}."
                )
            assert_safe_text(topic.title, f"topic[{idx}].title")
            assert_safe_text(topic.description, f"topic[{idx}].description")
            assert_safe_strings(topic.learning_objectives, f"topic[{idx}].learning_objectives")
            assert_safe_strings(topic.worked_examples, f"topic[{idx}].worked_examples")

            if not topic.source_pages:
                topic.source_pages = [
                    p for p in range(topic.start_page, topic.end_page + 1) if p in valid_batch_pages
                ]

            for page_num in [topic.start_page, topic.end_page, *topic.source_pages]:
                if page_num not in valid_batch_pages:
                    raise AIInvalidResponseError(
                        f"Topic '{topic.title}' cited page {page_num} outside allowed batch pages."
                    )

            for c_idx, concept in enumerate(topic.key_concepts):
                assert_safe_text(concept.name, f"concept[{c_idx}].name")
                assert_safe_text(concept.definition, f"concept[{c_idx}].definition")
                assert_safe_text(concept.explanation, f"concept[{c_idx}].explanation")
                if not concept.source_pages:
                    concept.source_pages = list(topic.source_pages)
                for p in concept.source_pages:
                    if p not in valid_batch_pages:
                        raise AIInvalidResponseError(
                            f"Concept '{concept.name}' cited page {p} outside allowed batch pages."
                        )

            for e_idx, eq in enumerate(topic.equations):
                assert_safe_text(eq.name, f"equation[{e_idx}].name")
                assert_safe_text(eq.latex, f"equation[{e_idx}].latex")
                assert_safe_text(eq.description, f"equation[{e_idx}].description")
                if not eq.source_pages:
                    eq.source_pages = list(topic.source_pages)
                for p in eq.source_pages:
                    if p not in valid_batch_pages:
                        raise AIInvalidResponseError(
                            f"Equation '{eq.name}' cited page {p} outside allowed batch pages."
                        )

    @staticmethod
    def _merge_batches_into_chapters(
        *,
        document: DocumentDetail,
        anchors: list[dict],
        batch_payloads: list[dict],
    ) -> tuple[list[KnowledgeChapter], list[dict]]:
        """Merge batched drafts by stable chapter_key & deduplicate overlapping topics/concepts/equations."""
        anchors_by_key = {str(a["chapter_key"]): a for a in anchors}
        chapter_descriptions: dict[str, str] = {}
        chapter_titles: dict[str, str] = {}
        topics_by_chapter_and_norm: dict[str, dict[str, dict]] = {}

        for payload in batch_payloads:
            draft = _DraftBatchKnowledge.model_validate(payload)
            for item_sum in draft.chapter_summaries:
                if item_sum.description.strip() and item_sum.chapter_key not in chapter_descriptions:
                    chapter_descriptions[item_sum.chapter_key] = item_sum.description.strip()

            for item in draft.topics:
                anchor = anchors_by_key[item.chapter_key]
                if (
                    anchor["source_type"] == "ai_inferred"
                    and item.chapter_title_override
                    and item.chapter_key not in chapter_titles
                ):
                    chapter_titles[item.chapter_key] = item.chapter_title_override.strip()
                if item.chapter_description.strip() and item.chapter_key not in chapter_descriptions:
                    chapter_descriptions[item.chapter_key] = item.chapter_description.strip()

                ch_id = stable_knowledge_id("ch", document.document_id, item.chapter_key)
                norm_title = _normalize_key(item.title) or f"topic_{len(topics_by_chapter_and_norm.get(item.chapter_key, {}))}"
                ch_bucket = topics_by_chapter_and_norm.setdefault(item.chapter_key, {})

                if norm_title not in ch_bucket:
                    ch_bucket[norm_title] = {
                        "chapter_id": ch_id,
                        "title": item.title.strip(),
                        "description": item.description.strip(),
                        "start_page": item.start_page,
                        "end_page": item.end_page,
                        "source_type": anchor["source_type"],
                        "source_pages": set(item.source_pages),
                        "objectives": [],
                        "examples": [],
                        "concepts": {},
                        "equations": {},
                    }
                acc = ch_bucket[norm_title]
                acc["start_page"] = min(acc["start_page"], item.start_page)
                acc["end_page"] = max(acc["end_page"], item.end_page)
                acc["source_pages"].update(item.source_pages)
                if len(item.description.strip()) > len(acc["description"]):
                    acc["description"] = item.description.strip()

                for obj in item.learning_objectives:
                    clean = obj.strip()
                    if clean and clean not in acc["objectives"]:
                        acc["objectives"].append(clean)
                for ex in item.worked_examples:
                    clean = ex.strip()
                    if clean and clean not in acc["examples"]:
                        acc["examples"].append(clean)

                for c in item.key_concepts:
                    c_norm = _normalize_key(c.name) or c.name.lower()
                    if c_norm not in acc["concepts"]:
                        acc["concepts"][c_norm] = {
                            "name": c.name.strip(),
                            "definition": c.definition.strip(),
                            "explanation": c.explanation.strip(),
                            "source_pages": set(c.source_pages),
                            "importance": c.importance,
                        }
                    else:
                        acc["concepts"][c_norm]["source_pages"].update(c.source_pages)
                        if not acc["concepts"][c_norm]["explanation"] and c.explanation.strip():
                            acc["concepts"][c_norm]["explanation"] = c.explanation.strip()

                for eq in item.equations:
                    eq_norm = _normalize_key(eq.name) or eq.name.lower()
                    if eq_norm not in acc["equations"]:
                        acc["equations"][eq_norm] = {
                            "name": eq.name.strip(),
                            "latex": eq.latex.strip(),
                            "description": eq.description.strip(),
                            "variables": {
                                v.symbol.strip(): KnowledgeVariable(
                                    symbol=v.symbol.strip(),
                                    name=v.name.strip(),
                                    meaning=v.meaning.strip(),
                                    unit=v.unit.strip() if v.unit and v.unit.strip() else None,
                                )
                                for v in eq.variables
                            },
                            "source_pages": set(eq.source_pages),
                        }
                    else:
                        acc["equations"][eq_norm]["source_pages"].update(eq.source_pages)
                        for v in eq.variables:
                            sym = v.symbol.strip()
                            if sym not in acc["equations"][eq_norm]["variables"]:
                                acc["equations"][eq_norm]["variables"][sym] = KnowledgeVariable(
                                    symbol=sym,
                                    name=v.name.strip(),
                                    meaning=v.meaning.strip(),
                                    unit=v.unit.strip() if v.unit and v.unit.strip() else None,
                                )

        chapters: list[KnowledgeChapter] = []
        catalog_rows: list[dict] = []
        global_topic_order = 0

        for ch_idx, anchor in enumerate(anchors):
            ch_key = str(anchor["chapter_key"])
            ch_id = stable_knowledge_id("ch", document.document_id, ch_key)
            topic_buckets = list(topics_by_chapter_and_norm.get(ch_key, {}).values())
            if not topic_buckets:
                continue

            topic_buckets.sort(key=lambda b: (b["start_page"], b["end_page"]))
            chapter_topics: list[KnowledgeTopic] = []
            for acc in topic_buckets:
                topic_id = stable_knowledge_id(
                    "top", document.document_id, ch_id, _normalize_key(acc["title"])
                )
                concepts = [
                    KnowledgeConcept(
                        id=stable_knowledge_id("con", document.document_id, topic_id, c_norm),
                        name=c_data["name"],
                        definition=c_data["definition"],
                        explanation=c_data["explanation"],
                        topic_id=topic_id,
                        source_pages=sorted(c_data["source_pages"]),
                        importance=c_data["importance"],
                    )
                    for c_norm, c_data in acc["concepts"].items()
                ]
                equations = [
                    KnowledgeEquation(
                        id=stable_knowledge_id("eq", document.document_id, topic_id, eq_norm),
                        name=eq_data["name"],
                        latex=eq_data["latex"],
                        description=eq_data["description"],
                        variables=list(eq_data["variables"].values()),
                        topic_id=topic_id,
                        source_pages=sorted(eq_data["source_pages"]),
                    )
                    for eq_norm, eq_data in acc["equations"].items()
                ]
                topic_obj = KnowledgeTopic(
                    id=topic_id,
                    title=acc["title"],
                    description=acc["description"],
                    chapter_id=ch_id,
                    start_page=acc["start_page"],
                    end_page=acc["end_page"],
                    order_index=global_topic_order,
                    source_type=acc["source_type"],
                    source_pages=sorted(acc["source_pages"]),
                    learning_objectives=acc["objectives"],
                    worked_examples=acc["examples"],
                    key_concepts=concepts,
                    equations=equations,
                    prerequisites=[],
                )
                chapter_topics.append(topic_obj)
                catalog_rows.append(
                    {
                        "topic_id": topic_id,
                        "title": topic_obj.title,
                        "chapter": chapter_titles.get(ch_key, str(anchor["title"])),
                        "pages": f"{topic_obj.start_page}-{topic_obj.end_page}",
                        "concepts": [c.name for c in concepts[:6]],
                    }
                )
                global_topic_order += 1

            ch_title = chapter_titles.get(ch_key, str(anchor["title"]))
            ch_desc = chapter_descriptions.get(ch_key) or (
                f"Covers {len(chapter_topics)} structured topic(s) across pages {anchor['start_page']}–{anchor['end_page']}."
            )
            chapters.append(
                KnowledgeChapter(
                    id=ch_id,
                    title=ch_title,
                    description=ch_desc,
                    order_index=len(chapters),
                    start_page=min(t.start_page for t in chapter_topics),
                    end_page=max(t.end_page for t in chapter_topics),
                    source_type=anchor["source_type"],
                    source_section_id=anchor["source_section_id"],
                    topics=chapter_topics,
                )
            )

        return chapters, catalog_rows

    @staticmethod
    def _build_graph_prompt(
        *,
        document: DocumentDetail,
        chapters: list[KnowledgeChapter],
        catalog_rows: list[dict],
    ) -> str:
        lines = [
            f"DOCUMENT_TITLE: {document.metadata.title or document.filename}",
            f"FILENAME: {document.filename}",
            f"AUTHOR: {document.metadata.author or 'Unknown'}",
            f"SUBJECT_METADATA: {document.metadata.subject or 'None'}",
            f"TOTAL_PAGES: {document.page_count}",
            "",
            "CHAPTERS:",
        ]
        for ch in chapters:
            lines.append(
                f"- [{ch.id}] {ch.title} (pages {ch.start_page}-{ch.end_page}, source={ch.source_type}): {ch.description}"
            )
        lines.extend(["", "TOPIC_CATALOG (cite ONLY these exact topic_id values in edges):"])
        for row in catalog_rows:
            concepts_str = ", ".join(row["concepts"]) if row["concepts"] else "general"
            lines.append(
                f"- topic_id={row['topic_id']} | chapter={row['chapter']} | pages={row['pages']} "
                f"| title={row['title']} | concepts=[{concepts_str}]"
            )
        return "\n".join(lines)

    @staticmethod
    def _assemble_final_knowledge(
        *,
        document: DocumentDetail,
        authority: StructuralSourceType,
        chapters: list[KnowledgeChapter],
        graph_draft: _DraftOverviewAndGraph,
        provider: str,
        model: str,
    ) -> DocumentKnowledgeResponse:
        assert_safe_text(graph_draft.title, "overview.title")
        assert_safe_text(graph_draft.subject, "overview.subject")
        assert_safe_text(graph_draft.document_type, "overview.document_type")
        assert_safe_text(graph_draft.short_description, "overview.short_description")
        if graph_draft.learning_level:
            assert_safe_text(graph_draft.learning_level, "overview.learning_level")
        if graph_draft.language:
            assert_safe_text(graph_draft.language, "overview.language")

        edges_by_source: dict[str, list[PrerequisiteEdge]] = {}
        all_edges: list[PrerequisiteEdge] = []
        seen_pairs: set[tuple[str, str]] = set()
        for raw_edge in graph_draft.prerequisites:
            assert_safe_text(raw_edge.relationship_reason, "prerequisite.relationship_reason")
            pair = (raw_edge.source_topic_id, raw_edge.prerequisite_topic_id)
            if pair in seen_pairs:
                continue
            seen_pairs.add(pair)
            edge = PrerequisiteEdge(
                source_topic_id=raw_edge.source_topic_id,
                prerequisite_topic_id=raw_edge.prerequisite_topic_id,
                relationship_reason=raw_edge.relationship_reason.strip(),
                confidence=max(0.0, min(1.0, float(raw_edge.confidence))),
            )
            all_edges.append(edge)
            edges_by_source.setdefault(edge.source_topic_id, []).append(edge)

        topic_ids = {t.id for ch in chapters for t in ch.topics}
        validate_prerequisite_dag(topic_ids, all_edges)

        concept_count = 0
        equation_count = 0
        for ch in chapters:
            for t in ch.topics:
                t.prerequisites = edges_by_source.get(t.id, [])
                concept_count += len(t.key_concepts)
                equation_count += len(t.equations)

        overview = DocumentOverview(
            document_id=document.document_id,
            title=graph_draft.title.strip() or (document.metadata.title or document.filename),
            subject=graph_draft.subject.strip(),
            document_type=graph_draft.document_type.strip(),
            short_description=graph_draft.short_description.strip(),
            learning_level=(
                graph_draft.learning_level.strip()
                if graph_draft.learning_level and graph_draft.learning_level.strip()
                else None
            ),
            language=(
                graph_draft.language.strip()
                if graph_draft.language and graph_draft.language.strip()
                else None
            ),
            total_pages=document.page_count,
            chapter_count=len(chapters),
            topic_count=len(topic_ids),
            concept_count=concept_count,
            equation_count=equation_count,
            dependency_count=len(all_edges),
            structural_authority=authority,
            understanding_status="completed",
            understanding_version=CURRENT_UNDERSTANDING_VERSION,
            extractor_version=document.extractor_version,
            generated_at=_utc_now(),
            provider=provider,
            model=model,
        )
        return DocumentKnowledgeResponse(
            overview=overview,
            chapters=chapters,
            prerequisites=all_edges,
            reused_cached=False,
        )
