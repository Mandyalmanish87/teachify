"""SQLite repository for persisted Document Understanding knowledge structures and job checkpoints."""

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3

from app.db.database import get_connection
from app.models.knowledge import (
    CURRENT_UNDERSTANDING_VERSION,
    DocumentKnowledgeResponse,
    DocumentOverview,
    KnowledgeChapter,
    KnowledgeConcept,
    KnowledgeEquation,
    KnowledgeGraphNode,
    KnowledgeGraphResponse,
    KnowledgeTopic,
    KnowledgeTopicDetailResponse,
    KnowledgeTopicsPageResponse,
    KnowledgeVariable,
    PrerequisiteEdge,
    UnderstandingJobStatus,
    validate_prerequisite_dag,
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class UnderstandingJobCheckpoint:
    """Persisted intermediate batch state enabling resumable understanding runs."""

    id: str
    document_id: str
    status: str
    understanding_version: str
    extractor_version: str
    stage: str
    message: str
    total_batches: int
    completed_batches: int
    current_batch_label: str
    batches: list[dict]
    completed_results: list[dict]
    provider: str
    active_model: str
    fallback_used: bool
    resumed_from_partial: bool
    error_code: str
    error_detail: str
    created_at: str
    updated_at: str


class KnowledgeRepository:
    """Normalized transactional storage for document knowledge hierarchies and prerequisite DAGs."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    # ------------------------------------------------------------------
    # Job checkpoint queries & updates
    # ------------------------------------------------------------------

    def get_job_checkpoint(self, document_id: str) -> UnderstandingJobCheckpoint | None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                "SELECT * FROM understanding_jobs WHERE document_id = ?",
                (document_id,),
            ).fetchone()
        return self._row_to_checkpoint(row) if row is not None else None

    def get_job_status(
        self,
        document_id: str,
        *,
        current_understanding_version: str = CURRENT_UNDERSTANDING_VERSION,
        current_extractor_version: str = "2.0",
    ) -> UnderstandingJobStatus:
        checkpoint = self.get_job_checkpoint(document_id)
        existing_overview = self.get_overview(document_id)

        if checkpoint is None and existing_overview is None:
            return UnderstandingJobStatus(
                document_id=document_id,
                status="not_started",
                stage="not_started",
                message="Document has not been analyzed into a knowledge structure yet.",
                understanding_version=current_understanding_version,
            )

        if checkpoint is None and existing_overview is not None:
            needs_reproc = (
                existing_overview.understanding_version != current_understanding_version
                or existing_overview.extractor_version != current_extractor_version
            )
            return UnderstandingJobStatus(
                document_id=document_id,
                status=existing_overview.understanding_status,
                stage="completed",
                message="Knowledge structure ready.",
                understanding_version=existing_overview.understanding_version,
                provider=existing_overview.provider,
                active_model=existing_overview.model,
                needs_reprocessing=needs_reproc,
                updated_at=existing_overview.generated_at,
            )

        assert checkpoint is not None
        needs_reproc = (
            checkpoint.understanding_version != current_understanding_version
            or checkpoint.extractor_version != current_extractor_version
        )
        return UnderstandingJobStatus(
            job_id=checkpoint.id,
            document_id=checkpoint.document_id,
            status=checkpoint.status,  # type: ignore[arg-type]
            stage=checkpoint.stage,
            message=checkpoint.message,
            completed_batches=checkpoint.completed_batches,
            total_batches=checkpoint.total_batches,
            current_batch_label=checkpoint.current_batch_label,
            understanding_version=checkpoint.understanding_version,
            provider=checkpoint.provider,
            active_model=checkpoint.active_model,
            fallback_used=checkpoint.fallback_used,
            resumed_from_partial=checkpoint.resumed_from_partial,
            needs_reprocessing=needs_reproc,
            error_code=checkpoint.error_code,
            error_detail=checkpoint.error_detail,
            updated_at=checkpoint.updated_at,
        )

    def init_or_reset_job(
        self,
        *,
        job_id: str,
        document_id: str,
        understanding_version: str,
        extractor_version: str,
        batches: list[dict],
        provider: str,
        active_model: str,
        resumed_from_partial: bool = False,
        existing_results: list[dict] | None = None,
    ) -> UnderstandingJobCheckpoint:
        now = _utc_now()
        results = list(existing_results or [])
        with get_connection(self.db_path) as conn:
            conn.execute("DELETE FROM understanding_jobs WHERE document_id = ?", (document_id,))
            conn.execute(
                """
                INSERT INTO understanding_jobs (
                    id, document_id, status, understanding_version, extractor_version,
                    stage, message, total_batches, completed_batches, current_batch_label,
                    batches_json, completed_results_json, provider, active_model,
                    fallback_used, resumed_from_partial, error_code, error_detail,
                    created_at, updated_at
                ) VALUES (?, ?, 'processing', ?, ?, 'queued', ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, '', '', ?, ?)
                """,
                (
                    job_id,
                    document_id,
                    understanding_version,
                    extractor_version,
                    (
                        f"Resuming understanding analysis ({len(results)}/{len(batches)} batches cached)..."
                        if resumed_from_partial
                        else f"Starting document understanding across {len(batches)} batch(es)..."
                    ),
                    len(batches),
                    len(results),
                    batches[len(results)]["label"] if len(results) < len(batches) else "",
                    json.dumps(batches),
                    json.dumps(results),
                    provider,
                    active_model,
                    1 if resumed_from_partial else 0,
                    now,
                    now,
                ),
            )
        checkpoint = self.get_job_checkpoint(document_id)
        assert checkpoint is not None
        return checkpoint

    def save_batch_checkpoint(
        self,
        *,
        document_id: str,
        completed_results: list[dict],
        completed_batches: int,
        current_batch_label: str,
        stage: str,
        message: str,
        active_model: str = "",
        fallback_used: bool = False,
    ) -> None:
        now = _utc_now()
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                UPDATE understanding_jobs
                SET
                    status = 'processing',
                    stage = ?,
                    message = ?,
                    completed_batches = ?,
                    current_batch_label = ?,
                    completed_results_json = ?,
                    active_model = CASE WHEN ? != '' THEN ? ELSE active_model END,
                    fallback_used = MAX(fallback_used, ?),
                    error_code = '',
                    error_detail = '',
                    updated_at = ?
                WHERE document_id = ?
                """,
                (
                    stage,
                    message,
                    completed_batches,
                    current_batch_label,
                    json.dumps(completed_results),
                    active_model,
                    active_model,
                    1 if fallback_used else 0,
                    now,
                    document_id,
                ),
            )

    def mark_job_failed(
        self,
        *,
        document_id: str,
        completed_batches: int,
        error_code: str,
        error_detail: str,
    ) -> None:
        now = _utc_now()
        status = "partially_completed" if completed_batches > 0 else "failed"
        message = (
            f"Paused after {completed_batches} batch(es) due to upstream error; click Retry to resume."
            if completed_batches > 0
            else f"Document understanding failed: {error_detail}"
        )
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                UPDATE understanding_jobs
                SET
                    status = ?,
                    stage = ?,
                    message = ?,
                    completed_batches = ?,
                    error_code = ?,
                    error_detail = ?,
                    updated_at = ?
                WHERE document_id = ?
                """,
                (status, status, message, completed_batches, error_code, error_detail, now, document_id),
            )

    def mark_job_completed(
        self,
        *,
        document_id: str,
        total_batches: int,
        active_model: str,
        fallback_used: bool,
    ) -> None:
        now = _utc_now()
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                UPDATE understanding_jobs
                SET
                    status = 'completed',
                    stage = 'completed',
                    message = 'Document knowledge structure verified and saved.',
                    completed_batches = ?,
                    current_batch_label = '',
                    active_model = CASE WHEN ? != '' THEN ? ELSE active_model END,
                    fallback_used = MAX(fallback_used, ?),
                    error_code = '',
                    error_detail = '',
                    updated_at = ?
                WHERE document_id = ?
                """,
                (total_batches, active_model, active_model, 1 if fallback_used else 0, now, document_id),
            )

    # ------------------------------------------------------------------
    # Transactional normalized knowledge persistence & reads
    # ------------------------------------------------------------------

    def save_knowledge_structure(self, knowledge: DocumentKnowledgeResponse) -> DocumentKnowledgeResponse:
        """Atomically persist overview, chapters, topics, concepts, equations, variables, and DAG edges."""
        topic_ids = {t.id for ch in knowledge.chapters for t in ch.topics}
        validate_prerequisite_dag(topic_ids, knowledge.prerequisites)

        ov = knowledge.overview
        now = _utc_now()

        with get_connection(self.db_path) as conn:
            conn.execute("DELETE FROM topic_dependencies WHERE document_id = ?", (ov.document_id,))
            conn.execute("DELETE FROM knowledge_chapters WHERE document_id = ?", (ov.document_id,))
            conn.execute("DELETE FROM document_understandings WHERE document_id = ?", (ov.document_id,))

            conn.execute(
                """
                INSERT INTO document_understandings (
                    document_id, understanding_status, understanding_version, extractor_version,
                    title, subject, document_type, short_description, learning_level, language,
                    structural_authority, total_pages, chapter_count, topic_count, concept_count,
                    equation_count, dependency_count, provider, model, generated_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ov.document_id,
                    ov.understanding_status,
                    ov.understanding_version,
                    ov.extractor_version,
                    ov.title,
                    ov.subject,
                    ov.document_type,
                    ov.short_description,
                    ov.learning_level,
                    ov.language,
                    ov.structural_authority,
                    ov.total_pages,
                    ov.chapter_count,
                    ov.topic_count,
                    ov.concept_count,
                    ov.equation_count,
                    ov.dependency_count,
                    ov.provider,
                    ov.model,
                    ov.generated_at or now,
                    now,
                ),
            )

            conn.executemany(
                """
                INSERT INTO knowledge_chapters (
                    id, document_id, order_index, title, description,
                    start_page, end_page, source_type, source_section_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        ch.id,
                        ov.document_id,
                        ch.order_index,
                        ch.title,
                        ch.description,
                        ch.start_page,
                        ch.end_page,
                        ch.source_type,
                        ch.source_section_id,
                    )
                    for ch in knowledge.chapters
                ],
            )

            topic_rows = []
            concept_rows = []
            equation_rows = []
            variable_rows = []

            for ch in knowledge.chapters:
                for topic in ch.topics:
                    topic_rows.append(
                        (
                            topic.id,
                            ov.document_id,
                            ch.id,
                            topic.order_index,
                            topic.title,
                            topic.description,
                            topic.start_page,
                            topic.end_page,
                            topic.source_type,
                            json.dumps(topic.source_pages),
                            json.dumps(topic.learning_objectives),
                            json.dumps(topic.worked_examples),
                        )
                    )
                    for c_idx, concept in enumerate(topic.key_concepts):
                        concept_rows.append(
                            (
                                concept.id,
                                ov.document_id,
                                topic.id,
                                c_idx,
                                concept.name,
                                concept.definition,
                                concept.explanation,
                                json.dumps(concept.source_pages),
                                concept.importance,
                            )
                        )
                    for e_idx, eq in enumerate(topic.equations):
                        equation_rows.append(
                            (
                                eq.id,
                                ov.document_id,
                                topic.id,
                                e_idx,
                                eq.name,
                                eq.latex,
                                eq.description,
                                json.dumps(eq.source_pages),
                            )
                        )
                        for v_idx, var in enumerate(eq.variables):
                            variable_rows.append(
                                (
                                    eq.id,
                                    v_idx,
                                    var.symbol,
                                    var.name,
                                    var.meaning,
                                    var.unit,
                                )
                            )

            if topic_rows:
                conn.executemany(
                    """
                    INSERT INTO knowledge_topics (
                        id, document_id, chapter_id, order_index, title, description,
                        start_page, end_page, source_type, source_pages_json,
                        learning_objectives_json, worked_examples_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    topic_rows,
                )
            if concept_rows:
                conn.executemany(
                    """
                    INSERT INTO knowledge_concepts (
                        id, document_id, topic_id, order_index, name, definition,
                        explanation, source_pages_json, importance
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    concept_rows,
                )
            if equation_rows:
                conn.executemany(
                    """
                    INSERT INTO knowledge_equations (
                        id, document_id, topic_id, order_index, name, latex,
                        description, source_pages_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    equation_rows,
                )
            if variable_rows:
                conn.executemany(
                    """
                    INSERT INTO knowledge_variables (
                        equation_id, order_index, symbol, name, meaning, unit
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    variable_rows,
                )
            if knowledge.prerequisites:
                conn.executemany(
                    """
                    INSERT INTO topic_dependencies (
                        document_id, source_topic_id, prerequisite_topic_id,
                        relationship_reason, confidence
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            ov.document_id,
                            edge.source_topic_id,
                            edge.prerequisite_topic_id,
                            edge.relationship_reason,
                            edge.confidence,
                        )
                        for edge in knowledge.prerequisites
                    ],
                )

        saved = self.get_knowledge(ov.document_id, reused_cached=False)
        assert saved is not None
        return saved

    def get_overview(self, document_id: str) -> DocumentOverview | None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                "SELECT * FROM document_understandings WHERE document_id = ?",
                (document_id,),
            ).fetchone()
        return self._row_to_overview(row) if row is not None else None

    def get_knowledge(self, document_id: str, *, reused_cached: bool = True) -> DocumentKnowledgeResponse | None:
        with get_connection(self.db_path) as conn:
            ov_row = conn.execute(
                "SELECT * FROM document_understandings WHERE document_id = ?",
                (document_id,),
            ).fetchone()
            if ov_row is None:
                return None

            chapter_rows = conn.execute(
                "SELECT * FROM knowledge_chapters WHERE document_id = ? ORDER BY order_index ASC",
                (document_id,),
            ).fetchall()
            topic_rows = conn.execute(
                "SELECT * FROM knowledge_topics WHERE document_id = ? ORDER BY order_index ASC",
                (document_id,),
            ).fetchall()
            concept_rows = conn.execute(
                "SELECT * FROM knowledge_concepts WHERE document_id = ? ORDER BY order_index ASC",
                (document_id,),
            ).fetchall()
            eq_rows = conn.execute(
                "SELECT * FROM knowledge_equations WHERE document_id = ? ORDER BY order_index ASC",
                (document_id,),
            ).fetchall()
            var_rows = conn.execute(
                """
                SELECT v.*
                FROM knowledge_variables v
                INNER JOIN knowledge_equations e ON e.id = v.equation_id
                WHERE e.document_id = ?
                ORDER BY v.equation_id ASC, v.order_index ASC
                """,
                (document_id,),
            ).fetchall()
            dep_rows = conn.execute(
                "SELECT * FROM topic_dependencies WHERE document_id = ? ORDER BY id ASC",
                (document_id,),
            ).fetchall()

        chapters = self._assemble_chapters(
            chapter_rows=chapter_rows,
            topic_rows=topic_rows,
            concept_rows=concept_rows,
            eq_rows=eq_rows,
            var_rows=var_rows,
            dep_rows=dep_rows,
        )
        edges = [self._row_to_edge(row) for row in dep_rows]
        overview = self._row_to_overview(ov_row)
        return DocumentKnowledgeResponse(
            overview=overview,
            chapters=chapters,
            prerequisites=edges,
            reused_cached=reused_cached,
        )

    def list_chapters(self, document_id: str) -> list[KnowledgeChapter] | None:
        knowledge = self.get_knowledge(document_id, reused_cached=True)
        return knowledge.chapters if knowledge is not None else None

    def list_topics(
        self,
        document_id: str,
        *,
        chapter_id: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> KnowledgeTopicsPageResponse | None:
        knowledge = self.get_knowledge(document_id, reused_cached=True)
        if knowledge is None:
            return None
        all_topics: list[KnowledgeTopic] = []
        for ch in knowledge.chapters:
            if chapter_id is not None and ch.id != chapter_id:
                continue
            all_topics.extend(ch.topics)
        return KnowledgeTopicsPageResponse(
            document_id=document_id,
            chapter_id=chapter_id,
            total_topics=len(all_topics),
            offset=offset,
            limit=limit,
            topics=all_topics[offset : offset + limit],
        )

    def get_topic_detail(self, topic_id: str) -> KnowledgeTopicDetailResponse | None:
        with get_connection(self.db_path) as conn:
            t_row = conn.execute(
                "SELECT * FROM knowledge_topics WHERE id = ?",
                (topic_id,),
            ).fetchone()
            if t_row is None:
                return None
            document_id = str(t_row["document_id"])
            chapter_id = str(t_row["chapter_id"])
            ch_row = conn.execute(
                "SELECT title FROM knowledge_chapters WHERE id = ?",
                (chapter_id,),
            ).fetchone()

        knowledge = self.get_knowledge(document_id, reused_cached=True)
        if knowledge is None:
            return None

        target_topic: KnowledgeTopic | None = None
        for ch in knowledge.chapters:
            for t in ch.topics:
                if t.id == topic_id:
                    target_topic = t
                    break
            if target_topic is not None:
                break
        if target_topic is None:
            return None

        dependents = [
            edge for edge in knowledge.prerequisites if edge.prerequisite_topic_id == topic_id
        ]
        return KnowledgeTopicDetailResponse(
            document_id=document_id,
            chapter_id=chapter_id,
            chapter_title=str(ch_row["title"]) if ch_row else "",
            topic=target_topic,
            dependent_topics=dependents,
        )

    def get_knowledge_graph(self, document_id: str) -> KnowledgeGraphResponse | None:
        knowledge = self.get_knowledge(document_id, reused_cached=True)
        if knowledge is None:
            return None
        nodes: list[KnowledgeGraphNode] = []
        topic_ids: set[str] = set()
        for ch in knowledge.chapters:
            for t in ch.topics:
                topic_ids.add(t.id)
                nodes.append(
                    KnowledgeGraphNode(
                        topic_id=t.id,
                        title=t.title,
                        chapter_id=ch.id,
                        chapter_title=ch.title,
                        order_index=t.order_index,
                        start_page=t.start_page,
                        end_page=t.end_page,
                        source_type=t.source_type,
                        concept_count=len(t.key_concepts),
                        equation_count=len(t.equations),
                    )
                )
        topo_order = validate_prerequisite_dag(topic_ids, knowledge.prerequisites)
        return KnowledgeGraphResponse(
            document_id=document_id,
            nodes=nodes,
            edges=knowledge.prerequisites,
            is_dag=True,
            topological_order=topo_order,
        )

    # ------------------------------------------------------------------
    # Row hydration helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _row_to_checkpoint(row: sqlite3.Row) -> UnderstandingJobCheckpoint:
        return UnderstandingJobCheckpoint(
            id=str(row["id"]),
            document_id=str(row["document_id"]),
            status=str(row["status"]),
            understanding_version=str(row["understanding_version"]),
            extractor_version=str(row["extractor_version"]),
            stage=str(row["stage"]),
            message=str(row["message"]),
            total_batches=int(row["total_batches"]),
            completed_batches=int(row["completed_batches"]),
            current_batch_label=str(row["current_batch_label"]),
            batches=json.loads(row["batches_json"]),
            completed_results=json.loads(row["completed_results_json"]),
            provider=str(row["provider"]),
            active_model=str(row["active_model"]),
            fallback_used=bool(row["fallback_used"]),
            resumed_from_partial=bool(row["resumed_from_partial"]),
            error_code=str(row["error_code"]),
            error_detail=str(row["error_detail"]),
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )

    @staticmethod
    def _row_to_overview(row: sqlite3.Row) -> DocumentOverview:
        return DocumentOverview(
            document_id=str(row["document_id"]),
            title=str(row["title"]),
            subject=str(row["subject"]),
            document_type=str(row["document_type"]),
            short_description=str(row["short_description"]),
            learning_level=row["learning_level"],
            language=row["language"],
            total_pages=int(row["total_pages"]),
            chapter_count=int(row["chapter_count"]),
            topic_count=int(row["topic_count"]),
            concept_count=int(row["concept_count"]),
            equation_count=int(row["equation_count"]),
            dependency_count=int(row["dependency_count"]),
            structural_authority=row["structural_authority"],
            understanding_status=row["understanding_status"],
            understanding_version=str(row["understanding_version"]),
            extractor_version=str(row["extractor_version"]),
            generated_at=str(row["generated_at"]),
            provider=str(row["provider"]),
            model=str(row["model"]),
        )

    @staticmethod
    def _row_to_edge(row: sqlite3.Row) -> PrerequisiteEdge:
        return PrerequisiteEdge(
            source_topic_id=str(row["source_topic_id"]),
            prerequisite_topic_id=str(row["prerequisite_topic_id"]),
            relationship_reason=str(row["relationship_reason"]),
            confidence=float(row["confidence"]),
        )

    def _assemble_chapters(
        self,
        *,
        chapter_rows: list[sqlite3.Row],
        topic_rows: list[sqlite3.Row],
        concept_rows: list[sqlite3.Row],
        eq_rows: list[sqlite3.Row],
        var_rows: list[sqlite3.Row],
        dep_rows: list[sqlite3.Row],
    ) -> list[KnowledgeChapter]:
        vars_by_eq: dict[str, list[KnowledgeVariable]] = {}
        for v in var_rows:
            vars_by_eq.setdefault(str(v["equation_id"]), []).append(
                KnowledgeVariable(
                    symbol=str(v["symbol"]),
                    name=str(v["name"]),
                    meaning=str(v["meaning"]),
                    unit=v["unit"],
                )
            )

        eqs_by_topic: dict[str, list[KnowledgeEquation]] = {}
        for e in eq_rows:
            eq_id = str(e["id"])
            eqs_by_topic.setdefault(str(e["topic_id"]), []).append(
                KnowledgeEquation(
                    id=eq_id,
                    name=str(e["name"]),
                    latex=str(e["latex"]),
                    description=str(e["description"]),
                    variables=vars_by_eq.get(eq_id, []),
                    topic_id=str(e["topic_id"]),
                    source_pages=json.loads(e["source_pages_json"]),
                )
            )

        concepts_by_topic: dict[str, list[KnowledgeConcept]] = {}
        for c in concept_rows:
            concepts_by_topic.setdefault(str(c["topic_id"]), []).append(
                KnowledgeConcept(
                    id=str(c["id"]),
                    name=str(c["name"]),
                    definition=str(c["definition"]),
                    explanation=str(c["explanation"]),
                    topic_id=str(c["topic_id"]),
                    source_pages=json.loads(c["source_pages_json"]),
                    importance=c["importance"],
                )
            )

        deps_by_topic: dict[str, list[PrerequisiteEdge]] = {}
        for d in dep_rows:
            edge = self._row_to_edge(d)
            deps_by_topic.setdefault(edge.source_topic_id, []).append(edge)

        topics_by_chapter: dict[str, list[KnowledgeTopic]] = {}
        for t in topic_rows:
            tid = str(t["id"])
            topics_by_chapter.setdefault(str(t["chapter_id"]), []).append(
                KnowledgeTopic(
                    id=tid,
                    title=str(t["title"]),
                    description=str(t["description"]),
                    chapter_id=str(t["chapter_id"]),
                    start_page=int(t["start_page"]),
                    end_page=int(t["end_page"]),
                    order_index=int(t["order_index"]),
                    source_type=t["source_type"],
                    source_pages=json.loads(t["source_pages_json"]),
                    learning_objectives=json.loads(t["learning_objectives_json"]),
                    worked_examples=json.loads(t["worked_examples_json"]),
                    key_concepts=concepts_by_topic.get(tid, []),
                    equations=eqs_by_topic.get(tid, []),
                    prerequisites=deps_by_topic.get(tid, []),
                )
            )

        return [
            KnowledgeChapter(
                id=str(ch["id"]),
                title=str(ch["title"]),
                description=str(ch["description"]),
                order_index=int(ch["order_index"]),
                start_page=int(ch["start_page"]),
                end_page=int(ch["end_page"]),
                source_type=ch["source_type"],
                source_section_id=ch["source_section_id"],
                topics=topics_by_chapter.get(str(ch["id"]), []),
            )
            for ch in chapter_rows
        ]
