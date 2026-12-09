"""Comprehensive tests for Day 6 Document Understanding, batched checkpoints, and DAG validation."""

import json
import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import (
    AIInvalidResponseError,
    AIProviderOverloadedError,
    AITimeoutError,
)
from app.main import create_app
from app.models.knowledge import PrerequisiteEdge, validate_prerequisite_dag
from app.providers.base import (
    AIProvider,
    AIProviderStatus,
    AIUsageMetadata,
    StructuredGenerationResult,
)
from tests.conftest import make_image_only_pdf, make_toc_pdf, make_typography_pdf


class FakeUnderstandingProvider(AIProvider):
    """Deterministic multi-call AIProvider mock supporting batch + graph synthesis stages."""

    def __init__(self, handler) -> None:
        self.handler = handler
        self.calls: list[dict] = []

    @property
    def provider_name(self) -> str:
        return "mock-gemini"

    @property
    def model_name(self) -> str:
        return "gemini-mock-flash"

    def get_status(self) -> AIProviderStatus:
        return AIProviderStatus(
            provider=self.provider_name,
            primary_model=self.model_name,
            fallback_models=("gemini-mock-lite",),
            configured=True,
            available=True,
            status_message="Healthy.",
            timeout_seconds=60,
        )

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model,
        temperature: float = 0.2,
        max_output_tokens: int | None = None,
    ) -> StructuredGenerationResult:
        call_num = len(self.calls) + 1
        stage = "graph" if "TOPIC_CATALOG" in user_prompt else "batch"
        self.calls.append({"call_num": call_num, "stage": stage, "prompt": user_prompt})
        outcome = self.handler(stage, user_prompt, call_num)
        if isinstance(outcome, Exception):
            raise outcome
        raw_json = outcome if isinstance(outcome, str) else json.dumps(outcome)
        parsed = response_model.model_validate_json(raw_json)
        return StructuredGenerationResult(
            parsed=parsed,
            raw_text=raw_json,
            usage=AIUsageMetadata(
                provider=self.provider_name,
                model=self.model_name,
                latency_ms=15,
                input_tokens=200,
                output_tokens=120,
                fallback_used=False,
            ),
        )


def _extract_anchor_keys(prompt: str) -> list[tuple[str, list[int]]]:
    anchors: list[tuple[str, list[int]]] = []
    for line in prompt.splitlines():
        if line.startswith("- chapter_key="):
            parts = dict(
                item.split("=", 1) for item in line[2:].split(" | ") if "=" in item
            )
            p_start, p_end = [int(x) for x in parts["pages"].split("-")]
            anchors.append((parts["chapter_key"], [p_start, p_end]))
    available: list[int] = []
    lines = prompt.splitlines()
    for idx, line in enumerate(lines):
        if line.startswith("AVAILABLE_BATCH_PAGES"):
            available = [int(x.strip()) for x in lines[idx + 1].split(",") if x.strip()]
            break
    return [(k, [p for p in range(r[0], r[1] + 1) if p in available] or available[:1]) for k, r in anchors]


def _extract_topic_ids(prompt: str) -> list[str]:
    tids: list[str] = []
    for line in prompt.splitlines():
        if line.startswith("- topic_id="):
            tid = line.split("topic_id=", 1)[1].split(" | ", 1)[0].strip()
            tids.append(tid)
    return tids


def _make_multipage_no_toc_pdf(page_count: int = 10) -> bytes:
    doc = pymupdf.open()
    for idx in range(1, page_count + 1):
        p = doc.new_page()
        p.insert_text(
            (72, 72),
            f"Lecture Notes Page {idx}\nVoltage V{idx} = I * R{idx} governs semiconductor conduction.",
        )
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def test_dag_validation_detects_cycles_and_invalid_topic_refs():
    topics = {"t1", "t2", "t3"}
    # Valid DAG: t1 -> t2 -> t3
    order = validate_prerequisite_dag(
        topics,
        [
            PrerequisiteEdge(
                source_topic_id="t2",
                prerequisite_topic_id="t1",
                relationship_reason="Foundations first",
                confidence=0.9,
            ),
            PrerequisiteEdge(
                source_topic_id="t3",
                prerequisite_topic_id="t2",
                relationship_reason="Applies core theorem",
                confidence=0.85,
            ),
        ],
    )
    assert order.index("t1") < order.index("t2") < order.index("t3")

    # Unknown topic ref rejected
    with pytest.raises(AIInvalidResponseError, match="does not exist"):
        validate_prerequisite_dag(
            topics,
            [
                PrerequisiteEdge(
                    source_topic_id="t2",
                    prerequisite_topic_id="t_ghost",
                    relationship_reason="Missing topic",
                    confidence=0.5,
                )
            ],
        )

    # Circular dependency t1 -> t2 -> t1 rejected
    with pytest.raises(AIInvalidResponseError, match="Circular prerequisite dependency"):
        validate_prerequisite_dag(
            topics,
            [
                PrerequisiteEdge(
                    source_topic_id="t2",
                    prerequisite_topic_id="t1",
                    relationship_reason="A before B",
                    confidence=0.8,
                ),
                PrerequisiteEdge(
                    source_topic_id="t1",
                    prerequisite_topic_id="t2",
                    relationship_reason="B before A creates cycle",
                    confidence=0.7,
                ),
            ],
        )


def test_understand_toc_document_persists_hierarchy_variables_stable_ids_and_reloads(test_settings):
    def smart_handler(stage: str, prompt: str, _call: int):
        if stage == "batch":
            anchor_pages = _extract_anchor_keys(prompt)
            topics = []
            for idx, (ch_key, pages) in enumerate(anchor_pages):
                p0 = pages[0]
                topics.append(
                    {
                        "chapter_key": ch_key,
                        "title": f"Topic for page {p0}",
                        "description": f"Core mathematical concept introduced on page {p0}.",
                        "start_page": p0,
                        "end_page": pages[-1],
                        "source_pages": pages,
                        "learning_objectives": [f"Apply principle from p.{p0}"],
                        "worked_examples": [f"Example on p.{p0}"],
                        "key_concepts": [
                            {
                                "name": "Instantaneous Rate" if p0 == 1 else f"Concept p{p0}",
                                "definition": "Exact derivative limit defined in text.",
                                "explanation": "Rate of change at one point.",
                                "source_pages": [p0],
                                "importance": "foundational" if p0 == 1 else "core",
                            }
                        ],
                        "equations": [
                            {
                                "name": f"Fundamental Relation {idx + 1}",
                                "latex": "f'(x) = \\lim_{h\\to 0} \\frac{f(x+h)-f(x)}{h}" if p0 == 1 else "F = \\int_a^b f(x)\\,dx",
                                "description": "Core mathematical identity present in PDF.",
                                "variables": [
                                    {
                                        "symbol": "x",
                                        "name": "Independent Variable",
                                        "meaning": "Domain input coordinate",
                                        "unit": None,
                                    }
                                ],
                                "source_pages": [p0],
                            }
                        ],
                    }
                )
            return {"chapter_summaries": [], "topics": topics}

        tids = _extract_topic_ids(prompt)
        edges = []
        if len(tids) >= 2:
            edges.append(
                {
                    "source_topic_id": tids[1],
                    "prerequisite_topic_id": tids[0],
                    "relationship_reason": "Derivatives provide the foundation before integration.",
                    "confidence": 0.92,
                }
            )
        return {
            "title": "Calculus Primer",
            "subject": "Mathematics",
            "document_type": "textbook",
            "short_description": "Covers derivatives, continuity, and integration.",
            "learning_level": "Undergraduate",
            "language": "English",
            "prerequisites": edges,
        }

    provider1 = FakeUnderstandingProvider(smart_handler)
    app1 = create_app(settings=test_settings, ai_provider=provider1)
    with TestClient(app1) as client:
        doc_id = client.post(
            "/api/documents/upload",
            files={"file": ("calc.pdf", make_toc_pdf(), "application/pdf")},
        ).json()["document_id"]

        res = client.post(f"/api/documents/{doc_id}/understand")
        assert res.status_code == 200
        knowledge = res.json()
        assert knowledge["reused_cached"] is False
        assert knowledge["overview"]["subject"] == "Mathematics"
        assert knowledge["overview"]["structural_authority"] == "toc"
        assert knowledge["overview"]["chapter_count"] == 2
        assert knowledge["overview"]["topic_count"] == 2
        assert knowledge["overview"]["equation_count"] == 2
        assert knowledge["chapters"][0]["title"] == "1. Foundations of Calculus"
        assert knowledge["chapters"][0]["source_type"] == "toc"
        assert knowledge["chapters"][0]["topics"][0]["equations"][0]["variables"][0]["symbol"] == "x"

        first_topic_ids = [t["id"] for ch in knowledge["chapters"] for t in ch["topics"]]
        first_ch_ids = [ch["id"] for ch in knowledge["chapters"]]

        # Cached hit skips AI calls
        cached_res = client.post(f"/api/documents/{doc_id}/understand")
        assert cached_res.status_code == 200
        assert cached_res.json()["reused_cached"] is True
        calls_before_force = len(provider1.calls)

        # Forced reprocessing produces identical deterministic IDs without duplicate rows
        forced_res = client.post(f"/api/documents/{doc_id}/understand", json={"force": True})
        assert forced_res.status_code == 200
        assert len(provider1.calls) > calls_before_force
        forced_data = forced_res.json()
        assert [t["id"] for ch in forced_data["chapters"] for t in ch["topics"]] == first_topic_ids
        assert [ch["id"] for ch in forced_data["chapters"]] == first_ch_ids

        # All read endpoints return consistent normalized structures
        chapters_res = client.get(f"/api/documents/{doc_id}/chapters")
        assert chapters_res.status_code == 200
        assert len(chapters_res.json()) == 2

        topics_page = client.get(f"/api/documents/{doc_id}/topics?offset=0&limit=1").json()
        assert topics_page["total_topics"] == 2
        assert len(topics_page["topics"]) == 1

        topic_detail = client.get(f"/api/topics/{first_topic_ids[1]}").json()
        assert topic_detail["chapter_title"] == "2. Integration"
        assert topic_detail["topic"]["prerequisites"][0]["prerequisite_topic_id"] == first_topic_ids[0]

        graph = client.get(f"/api/documents/{doc_id}/knowledge-graph").json()
        assert graph["is_dag"] is True
        assert graph["topological_order"] == first_topic_ids

    # Restart simulation: new FastAPI app reads SQLite knowledge cleanly without AI calls
    app2 = create_app(settings=test_settings, ai_provider=FakeUnderstandingProvider(smart_handler))
    with TestClient(app2) as client2:
        reloaded = client2.get(f"/api/documents/{doc_id}/knowledge")
        assert reloaded.status_code == 200
        assert reloaded.json()["overview"]["topic_count"] == 2
        status = client2.get(f"/api/documents/{doc_id}/understanding").json()
        assert status["status"] == "completed"


def test_batched_checkpoint_recovery_preserves_completed_batches_and_prior_results(test_settings):
    fail_on_second_batch = True

    def flaky_handler(stage: str, prompt: str, _call: int):
        nonlocal fail_on_second_batch
        if stage == "batch":
            anchors = _extract_anchor_keys(prompt)
            ch_key, pages = anchors[0]
            if pages[0] > 7 and fail_on_second_batch:
                raise AIProviderOverloadedError("Transient 503 overload on batch 2")
            return {
                "chapter_summaries": [
                    {"chapter_key": ch_key, "description": f"Section p.{pages[0]}–{pages[-1]}"}
                ],
                "topics": [
                    {
                        "chapter_key": ch_key,
                        "chapter_title_override": f"Conduction Unit p.{pages[0]}-{pages[-1]}",
                        "title": f"Ohm Relationship p.{pages[0]}",
                        "description": "Derived from batch text.",
                        "start_page": pages[0],
                        "end_page": pages[-1],
                        "source_pages": [pages[0]],
                        "learning_objectives": ["Analyze Ohm equations"],
                        "worked_examples": [],
                        "key_concepts": [
                            {
                                "name": "Conductance",
                                "definition": "Relates current and resistance.",
                                "explanation": "",
                                "source_pages": [pages[0]],
                                "importance": "core",
                            }
                        ],
                        "equations": [],
                    }
                ],
            }

        return {
            "title": "Semiconductor Notes",
            "subject": "Electrical Engineering",
            "document_type": "lecture_notes",
            "short_description": "Covers conduction fundamentals across 10 pages.",
            "learning_level": None,
            "language": "English",
            "prerequisites": [],
        }

    provider = FakeUnderstandingProvider(flaky_handler)
    app = create_app(settings=test_settings, ai_provider=provider)
    with TestClient(app) as client:
        doc_id = client.post(
            "/api/documents/upload",
            files={"file": ("notes.pdf", _make_multipage_no_toc_pdf(10), "application/pdf")},
        ).json()["document_id"]

        # First attempt fails on batch 2 while batch 1 is checkpointed cleanly.
        first_try = client.post(f"/api/documents/{doc_id}/understand")
        assert first_try.status_code == 503
        assert len(provider.calls) == 2

        status = client.get(f"/api/documents/{doc_id}/understanding").json()
        assert status["status"] == "partially_completed"
        assert status["completed_batches"] == 1
        assert status["total_batches"] == 2

        # Retry resumes at batch 2 WITHOUT repeating batch 1!
        fail_on_second_batch = False
        retried = client.post(f"/api/documents/{doc_id}/understanding/retry")
        assert retried.status_code == 200
        data = retried.json()
        assert data["overview"]["structural_authority"] == "ai_inferred"
        assert data["overview"]["chapter_count"] == 2
        # Only batch 2 + overview graph call ran on retry (2 calls, not 3)
        assert len(provider.calls) == 4

        # Subsequent forced re-run that fails preserves previously committed completed knowledge!
        fail_on_second_batch = True
        failed_rerun = client.post(f"/api/documents/{doc_id}/understand", json={"force": True})
        assert failed_rerun.status_code == 503
        preserved = client.get(f"/api/documents/{doc_id}/knowledge")
        assert preserved.status_code == 200
        assert preserved.json()["overview"]["chapter_count"] == 2


def test_understanding_rejects_fabricated_pages_cycles_and_scanned_pdfs(test_settings):
    # 1. Image-only scanned PDF rejected cleanly before calling AI
    app_scan = create_app(settings=test_settings, ai_provider=FakeUnderstandingProvider(lambda *_: {}))
    with TestClient(app_scan) as client:
        scan_id = client.post(
            "/api/documents/upload",
            files={"file": ("scan.pdf", make_image_only_pdf(), "application/pdf")},
        ).json()["document_id"]
        res_scan = client.post(f"/api/documents/{scan_id}/understand")
        assert res_scan.status_code == 422
        assert res_scan.json()["code"] == "document_no_selectable_text"

    # 2. Fabricated page reference rejected with AIInvalidResponseError (502)
    def bad_page_handler(stage: str, prompt: str, _call: int):
        anchors = _extract_anchor_keys(prompt)
        return {
            "chapter_summaries": [],
            "topics": [
                {
                    "chapter_key": anchors[0][0],
                    "title": "Hallucinated Page Topic",
                    "description": "Cites nonexistent page 99.",
                    "start_page": 99,
                    "end_page": 99,
                    "source_pages": [99],
                    "learning_objectives": [],
                    "worked_examples": [],
                    "key_concepts": [],
                    "equations": [],
                }
            ],
        }

    app_bad_page = create_app(settings=test_settings, ai_provider=FakeUnderstandingProvider(bad_page_handler))
    with TestClient(app_bad_page) as client:
        doc_id = client.post(
            "/api/documents/upload",
            files={"file": ("calc.pdf", make_toc_pdf(), "application/pdf")},
        ).json()["document_id"]
        res_bad = client.post(f"/api/documents/{doc_id}/understand")
        assert res_bad.status_code == 502
        assert res_bad.json()["code"] == "ai_invalid_response"

    # 3. Circular prerequisite graph from AI is rejected before persistence
    def cycle_handler(stage: str, prompt: str, _call: int):
        if stage == "batch":
            anchor_pages = _extract_anchor_keys(prompt)
            return {
                "chapter_summaries": [],
                "topics": [
                    {
                        "chapter_key": ch_key,
                        "title": f"Topic p.{pages[0]}",
                        "description": "Valid topic.",
                        "start_page": pages[0],
                        "end_page": pages[-1],
                        "source_pages": pages,
                        "learning_objectives": [],
                        "worked_examples": [],
                        "key_concepts": [],
                        "equations": [],
                    }
                    for ch_key, pages in anchor_pages
                ],
            }
        tids = _extract_topic_ids(prompt)
        return {
            "title": "Calculus Primer",
            "subject": "Mathematics",
            "document_type": "textbook",
            "short_description": "Cyclic graph test.",
            "prerequisites": [
                {
                    "source_topic_id": tids[0],
                    "prerequisite_topic_id": tids[1],
                    "relationship_reason": "Loop 1",
                    "confidence": 0.9,
                },
                {
                    "source_topic_id": tids[1],
                    "prerequisite_topic_id": tids[0],
                    "relationship_reason": "Loop 2",
                    "confidence": 0.9,
                },
            ],
        }

    app_cycle = create_app(settings=test_settings, ai_provider=FakeUnderstandingProvider(cycle_handler))
    with TestClient(app_cycle) as client:
        doc_id = client.post(
            "/api/documents/upload",
            files={"file": ("calc.pdf", make_toc_pdf(), "application/pdf")},
        ).json()["document_id"]
        res_cycle = client.post(f"/api/documents/{doc_id}/understand")
        assert res_cycle.status_code == 502
        assert res_cycle.json()["code"] == "ai_invalid_response"
        assert client.get(f"/api/documents/{doc_id}/knowledge").status_code == 404


def test_typography_heading_structure_preserved_when_toc_absent(test_settings):
    def typo_handler(stage: str, prompt: str, _call: int):
        if stage == "batch":
            anchors = _extract_anchor_keys(prompt)
            return {
                "chapter_summaries": [],
                "topics": [
                    {
                        "chapter_key": ch_key,
                        "title": f"Thermodynamics Unit {idx + 1}",
                        "description": "Derived from typography heading block.",
                        "start_page": pages[0],
                        "end_page": pages[-1],
                        "source_pages": pages,
                        "learning_objectives": [],
                        "worked_examples": [],
                        "key_concepts": [],
                        "equations": [],
                    }
                    for idx, (ch_key, pages) in enumerate(anchors)
                ],
            }
        return {
            "title": "Physics 101 Lecture Notes",
            "subject": "Thermodynamics",
            "document_type": "lecture_notes",
            "short_description": "Laws of thermodynamics and entropy.",
            "prerequisites": [],
        }

    app = create_app(settings=test_settings, ai_provider=FakeUnderstandingProvider(typo_handler))
    with TestClient(app) as client:
        doc_id = client.post(
            "/api/documents/upload",
            files={"file": ("physics.pdf", make_typography_pdf(), "application/pdf")},
        ).json()["document_id"]
        res = client.post(f"/api/documents/{doc_id}/understand")
        assert res.status_code == 200
        data = res.json()
        assert data["overview"]["structural_authority"] == "typography"
        assert data["chapters"][0]["source_type"] == "typography"
