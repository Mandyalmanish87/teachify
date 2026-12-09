"""Comprehensive Day 13 backend tests: lecture schemas, evidence verification, visual links, checkpoints, resume, regeneration & tutor context."""

import json
import pymupdf
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.exceptions import AIInvalidResponseError, AIProviderOverloadedError
from app.main import create_app
from app.models.document import DocumentDetail
from app.models.knowledge import (
    DocumentKnowledgeResponse,
    DocumentOverview,
    KnowledgeChapter,
    KnowledgeVariable,
    KnowledgeConcept,
    KnowledgeEquation,
    KnowledgeTopic,
)
from app.models.lecture import (
    Lecture,
    LectureCheckpointData,
    LectureDerivationStep,
    LectureEquationBlock,
    LectureSection,
    LectureSegment,
    LectureVisualDemonstration,
    LectureWorkedExample,
    validate_lecture_references,
)
from app.models.lesson import SourceReference
from app.providers.base import (
    AIProvider,
    AIProviderStatus,
    AIUsageMetadata,
    StructuredGenerationResult,
)


def _make_bjt_lecture_pdf() -> bytes:
    """Create a realistic 18-page synthetic BJT PDF with real Thévenin & stability text for tests."""
    doc = pymupdf.open()
    for p in range(1, 19):
        page = doc.new_page()
        if p == 5:
            page.insert_text(
                (72, 72),
                (
                    "5. The voltage divider: exact and approximate methods\n"
                    "With R1 from VCC to the base and R2 from the base to ground:\n"
                    "VTH = VCC * R2 / (R1 + R2), RTH = R1 || R2.\n"
                    "IB = (VTH - VBE) / (RTH + (beta + 1) * RE).\n"
                    "Approximate method allowed when beta*RE >= 10*R2."
                ),
            )
        elif p == 17:
            page.insert_text(
                (72, 72),
                (
                    "Part 4 Voltage-divider Bias\n"
                    "V1 Voltage-divider bias: Silicon npn, beta = 120.\n"
                    "VCC = +18 V, R1 = 39 kOhm, R2 = 8.2 kOhm, RC = 3.3 kOhm, RE = 1 kOhm.\n"
                    "Thévenin equivalent gives VTH = 3.13 V and RTH = 6.78 kOhm, IC = 2.28 mA."
                ),
            )
        else:
            page.insert_text(
                (72, 72),
                f"Page {p}: BJT DC Biasing fundamentals, active region KVL and current gain IC = beta * IB.",
            )
    data = doc.tobytes()
    doc.close()
    return data


def _seed_bjt_knowledge(client: TestClient, doc_id: str) -> None:
    knowledge_repo = client.app.state.knowledge_repository
    kg = DocumentKnowledgeResponse(
        overview=DocumentOverview(
            document_id=doc_id,
            title="BJT DC Biasing",
            subject="Analog Electronics",
            document_type="textbook",
            short_description="Structured BJT biasing analysis and design.",
            structural_authority="toc",
            total_pages=18,
            chapter_count=1,
            topic_count=2,
            concept_count=1,
            equation_count=2,
            dependency_count=0,
            understanding_status="completed",
            understanding_version="1.0",
            extractor_version="2.0",
            generated_at="2026-12-10T00:00:00Z",
        ),
        chapters=[
            KnowledgeChapter(
                id="ch_bjt",
                title="Voltage-Divider Bias",
                description="Exact Thevenin & approximate bias analysis.",
                order_index=0,
                start_page=5,
                end_page=18,
                source_type="toc",
                topics=[
                    KnowledgeTopic(
                        id="top_vdb",
                        title="BJT Voltage-Divider Bias Analysis",
                        description="Derive VTH, RTH, IB, IC, and stabilization with RE.",
                        chapter_id="ch_bjt",
                        order_index=0,
                        start_page=5,
                        end_page=17,
                        source_type="toc",
                        learning_objectives=[
                            "Derive the base Thévenin equivalent VTH and RTH.",
                            "Compute IB and IC cleanly and explain RE negative feedback.",
                        ],
                        source_pages=[5, 17],
                        key_concepts=[
                            KnowledgeConcept(
                                id="con_vdb",
                                name="Thévenin Base Equivalent",
                                definition="Replaces R1 and R2 with VTH and RTH seen from the base.",
                                explanation="Simplifies base-emitter KVL loop.",
                                topic_id="top_vdb",
                                source_pages=[5, 17],
                                importance="core",
                            )
                        ],
                        equations=[
                            KnowledgeEquation(
                                id="eq_vth",
                                name="Thévenin Voltage",
                                latex=r"V_{TH} = V_{CC}\frac{R_2}{R_1 + R_2}",
                                description="Open-circuit divider base voltage.",
                                variables=[
                                    KnowledgeVariable(
                                        symbol="V_{TH}",
                                        name="Thevenin voltage",
                                        meaning="Open-circuit base voltage",
                                        unit="V",
                                    ),
                                    KnowledgeVariable(
                                        symbol="V_{CC}",
                                        name="Collector supply",
                                        meaning="DC supply voltage",
                                        unit="V",
                                    ),
                                ],
                                topic_id="top_vdb",
                                source_pages=[5],
                            ),
                            KnowledgeEquation(
                                id="eq_ib",
                                name="Exact Base Current",
                                latex=r"I_B = \frac{V_{TH} - V_{BE}}{R_{TH} + (\beta + 1)R_E}",
                                description="Base-emitter KVL loop current.",
                                variables=[],
                                topic_id="top_vdb",
                                source_pages=[5],
                            ),
                        ],
                    ),
                    KnowledgeTopic(
                        id="top_fb",
                        title="Fixed-Bias Baseline",
                        description="Single base resistor biasing baseline.",
                        chapter_id="ch_bjt",
                        order_index=1,
                        start_page=1,
                        end_page=4,
                        source_type="toc",
                        learning_objectives=["Compare beta sensitivity against voltage-divider."],
                        source_pages=[2],
                    ),
                ],
            )
        ],
        prerequisites=[],
    )
    knowledge_repo.save_knowledge_structure(kg)


class FakeLectureAIProvider(AIProvider):
    """Deterministic mock AIProvider inspecting lecture prompts and returning schema-valid JSON."""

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
            status_message="Ready",
            timeout_seconds=30,
        )

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model,
        temperature: float = 0.2,
        max_output_tokens: int = 8192,
    ) -> StructuredGenerationResult:
        self.calls.append(
            {
                "model": response_model.__name__,
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
            }
        )
        payload = self.handler(response_model.__name__, user_prompt, len(self.calls))
        parsed = response_model.model_validate(payload)
        return StructuredGenerationResult(
            parsed=parsed,
            raw_text=json.dumps(payload),
            usage=AIUsageMetadata(provider=self.provider_name, model=self.model_name, latency_ms=15),
        )


def _upload_and_seed(client: TestClient) -> tuple[str, dict[int, str]]:
    upload = client.post(
        "/api/documents/upload",
        files={"file": ("BJT_Test.pdf", _make_bjt_lecture_pdf(), "application/pdf")},
    )
    assert upload.status_code == 201
    doc_id = upload.json()["document_id"]
    _seed_bjt_knowledge(client, doc_id)
    ev_repo = client.app.state.evidence_repository
    by_page: dict[int, str] = {}
    for p in (5, 17):
        for u in ev_repo.list_evidence(doc_id, page_number=p, limit=50):
            by_page.setdefault(u.page_number, u.evidence_id)
    return doc_id, by_page


def test_lecture_pydantic_validators_and_safety():
    # Valid hierarchical lecture passes cleanly
    sec = LectureSection(
        id="lsec_1",
        lecture_id="lec_1",
        order_index=0,
        title="Foundations",
        segments=[
            LectureSegment(
                id="seg_1",
                section_id="lsec_1",
                lecture_id="lec_1",
                order_index=0,
                segment_type="derivation",
                heading="Base KVL Loop",
                body="Apply KVL around the base-emitter loop using $V_{TH}$.",
                derivation_steps=[
                    LectureDerivationStep(
                        step_number=1,
                        title="Divider reduction",
                        latex=r"V_{TH} = V_{CC}\frac{R_2}{R_1+R_2}",
                        explanation="Find Thévenin voltage.",
                    )
                ],
                equations=[
                    LectureEquationBlock(
                        number="(1)",
                        label="Thevenin Voltage",
                        latex=r"V_{TH} = V_{CC}\frac{R_2}{R_1+R_2}",
                    )
                ],
                source_refs=[SourceReference(document_id="doc_1", page_number=5)],
            )
        ],
    )
    lec = Lecture(
        id="lec_1",
        document_id="doc_1",
        topic_title="Voltage-Divider Bias",
        title="Voltage-Divider Bias Lecture",
        description="Structured lecture",
        subject="Electronics",
        sections=[sec],
    )
    validate_lecture_references(lec, page_count=10)

    # Disallowed script tag raises ValidationError
    with pytest.raises(ValidationError):
        LectureSegment(
            id="seg_bad",
            section_id="lsec_1",
            lecture_id="lec_1",
            order_index=0,
            segment_type="explanation",
            heading="Bad",
            body="<script>alert(1)</script>",
        )

    # Checkpoint segment without checkpoint payload must fail validation
    with pytest.raises(ValidationError):
        LectureSegment(
            id="seg_cp_bad",
            section_id="lsec_1",
            lecture_id="lec_1",
            order_index=0,
            segment_type="checkpoint",
            heading="Missing Check",
            body="Try this question.",
        )

    # Out-of-order segment fails section validation
    with pytest.raises(ValidationError):
        LectureSection(
            id="lsec_1",
            lecture_id="lec_1",
            order_index=0,
            title="Out of order",
            segments=[
                LectureSegment(
                    id="seg_9",
                    section_id="lsec_1",
                    lecture_id="lec_1",
                    order_index=2,
                    segment_type="explanation",
                    heading="Wrong index",
                    body="Text.",
                )
            ],
        )


def test_lecture_generation_persistence_visuals_citations_and_progress(test_settings):
    ev_by_page_holder: dict[int, str] = {}

    def handler(model_name: str, user_prompt: str, call_idx: int) -> dict:
        ev5 = ev_by_page_holder[5]
        ev17 = ev_by_page_holder[17]
        if model_name == "_DraftLectureOutline":
            return {
                "title": "BJT Voltage-Divider Bias Analysis",
                "description": "Guided lecture from Thévenin reduction to stabilization.",
                "subject": "Analog Electronics",
                "learning_objectives": [
                    "Derive VTH and RTH of the base bias divider.",
                    "Calculate IB, IC, and evaluate emitter stabilization.",
                ],
                "prerequisites": ["Fixed-Bias Baseline"],
                "sections": [
                    {
                        "title": "Thévenin Base Circuit & Equations",
                        "description": "Reduce R1/R2 divider and apply base loop KVL.",
                        "learning_objective_refs": ["Derive VTH and RTH"],
                        "focus_segment_types": ["introduction", "derivation", "visual_demonstration"],
                        "target_pages": [5],
                        "target_visual_ids": ["vis_bjt_vdb_circuit"],
                        "target_concept_ids": ["con_vdb"],
                        "target_equation_ids": ["eq_vth", "eq_ib"],
                    },
                    {
                        "title": "Worked Problem & Understanding Check",
                        "description": "Solve the PDF V1 numerical example and verify concepts.",
                        "learning_objective_refs": ["Calculate IB, IC"],
                        "focus_segment_types": ["worked_example", "checkpoint"],
                        "target_pages": [17],
                        "target_visual_ids": [],
                        "target_concept_ids": ["con_vdb"],
                        "target_equation_ids": ["eq_ib"],
                    },
                ],
                "key_takeaways": ["RE introduces negative feedback that stabilizes IC against beta drift."],
                "suggested_follow_ups": ["Why did we replace R1 and R2 with VTH and RTH?"],
            }

        if "SECTION 1 OF 2" in user_prompt:
            return {
                "section_summary": "Reducing the base divider via Thévenin's theorem.",
                "segments": [
                    {
                        "segment_type": "introduction",
                        "heading": "Why Voltage-Divider Bias Stabilizes Q-Point",
                        "body": "Voltage-divider bias reduces sensitivity to $\\beta$ using negative emitter feedback.",
                        "grounding_status": "directly_supported",
                        "estimated_duration_seconds": 60,
                        "key_points": ["R1 and R2 set base potential VTH."],
                        "evidence_ids": [ev5],
                        "page_numbers": [5],
                        "related_concept_ids": ["con_vdb"],
                    },
                    {
                        "segment_type": "derivation",
                        "heading": "Deriving the Exact Base Current IB",
                        "body": "Applying KVL through $V_{TH}$, $R_{TH}$, and $(1+\\beta)R_E$.",
                        "grounding_status": "derived",
                        "estimated_duration_seconds": 120,
                        "derivation_steps": [
                            {
                                "step_number": 1,
                                "title": "Thévenin equivalent",
                                "latex": r"V_{TH} = V_{CC}\frac{R_2}{R_1+R_2}",
                                "explanation": "Open-circuit divider voltage.",
                                "transformation_or_assumption": "Thévenin reduction",
                                "evidence_ids": [ev5],
                                "page_numbers": [5],
                            },
                            {
                                "step_number": 2,
                                "title": "Solve KVL for IB",
                                "latex": r"I_B = \frac{V_{TH} - V_{BE}}{R_{TH} + (\beta + 1)R_E}",
                                "explanation": "Express emitter current as $(\\beta+1)I_B$.",
                                "transformation_or_assumption": "Active region IE = (beta+1)IB",
                                "evidence_ids": [ev5],
                                "page_numbers": [5],
                            },
                        ],
                        "equations": [
                            {
                                "equation_id": "eq_vth",
                                "number": "(1)",
                                "label": "Thévenin Voltage",
                                "latex": r"V_{TH} = V_{CC}\frac{R_2}{R_1 + R_2}",
                                "assumptions": ["Negligible reverse leakage"],
                                "interpretation": "Fixes effective base bias potential.",
                                "evidence_ids": [ev5],
                                "page_numbers": [5],
                            }
                        ],
                        "evidence_ids": [ev5],
                        "page_numbers": [5],
                        "related_equation_ids": ["eq_vth", "eq_ib"],
                    },
                    {
                        "segment_type": "visual_demonstration",
                        "heading": "Inspecting the Voltage-Divider Circuit Schematic",
                        "body": "Observe how $R_1$, $R_2$, $R_E$, and $V_{BE}$ connect to form the base loop.",
                        "grounding_status": "directly_supported",
                        "estimated_duration_seconds": 90,
                        "visual_demonstration": {
                            "visual_id": "vis_bjt_vdb_circuit",
                            "what_to_observe": "Note RE between emitter and ground creating negative feedback.",
                            "key_points": ["Explicit base junction node", "Highlighted RE feedback path"],
                            "evidence_ids": [ev5],
                            "page_numbers": [5],
                        },
                        "evidence_ids": [ev5],
                        "page_numbers": [5],
                    },
                ],
            }

        return {
            "section_summary": "Solving Problem V1 and checking stability intuition.",
            "segments": [
                {
                    "segment_type": "worked_example",
                    "heading": "Problem V1 Exact Thévenin Solution",
                    "body": "Using exact component values from Problem V1 on PDF page 17.",
                    "grounding_status": "directly_supported",
                    "estimated_duration_seconds": 120,
                    "worked_example": {
                        "title": "PDF Problem V1 (VCC = +18 V)",
                        "problem_statement": "R1 = 39 kOhm, R2 = 8.2 kOhm, RE = 1 kOhm, RC = 3.3 kOhm, beta = 120.",
                        "is_illustrative": False,
                        "solution_steps": [
                            "VTH = 18 * 8.2 / (39 + 8.2) = 3.13 V",
                            "RTH = 39 || 8.2 = 6.78 kOhm",
                            "IC = 2.28 mA",
                        ],
                        "final_result": "IC = 2.28 mA (exact Thévenin method).",
                        "takeaway": "Exact Thévenin accounts for base-current loading on RTH.",
                        "evidence_ids": [ev17],
                        "page_numbers": [17],
                    },
                    "evidence_ids": [ev17],
                    "page_numbers": [17],
                },
                {
                    "segment_type": "checkpoint",
                    "heading": "Check: Stiff Divider Approximation",
                    "body": "Verify when you can safely skip Thévenin reduction.",
                    "grounding_status": "directly_supported",
                    "estimated_duration_seconds": 60,
                    "checkpoint": {
                        "prompt_type": "equation_interpretation",
                        "question": "Which inequality justifies using the approximate voltage-divider method?",
                        "choices": [
                            "$\\beta R_E \\ge 10 R_2$",
                            "$R_1 \\le R_2$",
                            "$V_{CE} = 0$",
                        ],
                        "expected_answer": "$\\beta R_E \\ge 10 R_2$",
                        "explanation": "When $(\\beta+1)R_E \\gg R_{TH}$, base loading is negligible.",
                        "hint": "Compare reflected emitter resistance to R2.",
                        "evidence_ids": [ev5],
                        "page_numbers": [5],
                    },
                    "evidence_ids": [ev5],
                    "page_numbers": [5],
                },
            ],
        }

    app = create_app(settings=test_settings, ai_provider=FakeLectureAIProvider(handler))
    with TestClient(app) as client:
        doc_id, ev_map = _upload_and_seed(client)
        ev_by_page_holder.update(ev_map)

        gen_resp = client.post(
            "/api/lectures/generate",
            json={"document_id": doc_id, "topic_id": "top_vdb"},
        )
        assert gen_resp.status_code == 201
        lec = gen_resp.json()
        assert lec["status"] == "completed"
        assert len(lec["sections"]) == 2
        assert lec["sections"][0]["segments"][1]["equations"][0]["variables"][0]["symbol"] == "V_{TH}"
        assert lec["sections"][0]["segments"][2]["visual_id"] == "vis_bjt_vdb_circuit"
        assert lec["sections"][0]["segments"][2]["visual_demonstration"]["visual_spec"]["visual_type"] == "circuit_diagram"
        assert len(lec["sections"][0]["segments"][0]["evidence_excerpts"]) == 1

        # Cached repeat returns 200 and reused_cached=True without re-invoking AI
        calls_before = len(app.state.lecture_generator_service.ai_provider.calls)
        cached_resp = client.post(
            "/api/lectures/generate",
            json={"document_id": doc_id, "topic_id": "top_vdb"},
        )
        assert cached_resp.status_code == 200
        assert cached_resp.json()["generation_metadata"]["reused_cached"] is True
        assert len(app.state.lecture_generator_service.ai_provider.calls) == calls_before

        # List, section & segment endpoints work cleanly
        list_resp = client.get(f"/api/documents/{doc_id}/lectures")
        assert list_resp.status_code == 200
        assert len(list_resp.json()) == 1
        assert client.get(f"/api/lectures/{lec['id']}/sections").status_code == 200
        segs_resp = client.get(f"/api/lectures/{lec['id']}/segments")
        assert segs_resp.status_code == 200
        assert len(segs_resp.json()) == 5

        # Idempotent progress tracking + invalid ID rejection
        seg2 = lec["sections"][0]["segments"][1]["id"]
        p1 = client.patch(
            f"/api/lectures/{lec['id']}/progress",
            json={
                "current_section_id": lec["sections"][0]["id"],
                "current_segment_id": seg2,
                "completed_segment_id": lec["sections"][0]["segments"][0]["id"],
                "mark_segment_complete": True,
            },
        )
        assert p1.status_code == 200
        assert p1.json()["current_segment_id"] == seg2
        # Repeat same update idempotently does not duplicate completed IDs
        p2 = client.patch(
            f"/api/lectures/{lec['id']}/progress",
            json={"completed_segment_id": lec["sections"][0]["segments"][0]["id"], "mark_segment_complete": True},
        )
        assert p2.status_code == 200
        assert len(p2.json()["completed_segment_ids"]) == 1

        bad_prog = client.patch(
            f"/api/lectures/{lec['id']}/progress",
            json={"current_segment_id": "seg_does_not_exist"},
        )
        assert bad_prog.status_code == 422


def test_lecture_checkpoint_partial_failure_resume_and_regeneration(test_settings):
    ev_by_page_holder: dict[int, str] = {}
    state = {"fail_sec2": True}

    def handler(model_name: str, user_prompt: str, call_idx: int) -> dict:
        ev5 = ev_by_page_holder[5]
        if model_name == "_DraftLectureOutline":
            return {
                "title": "Resumable Voltage-Divider Lecture",
                "description": "Two-section outline to test resume & versioning.",
                "subject": "Analog Electronics",
                "learning_objectives": ["Understand divider analysis."],
                "prerequisites": [],
                "sections": [
                    {
                        "title": "Section 1: Overview",
                        "description": "Intro",
                        "focus_segment_types": ["introduction"],
                        "target_pages": [5],
                        "target_visual_ids": [],
                    },
                    {
                        "title": "Section 2: Stability",
                        "description": "Stability",
                        "focus_segment_types": ["summary"],
                        "target_pages": [5],
                        "target_visual_ids": [],
                    },
                ],
                "key_takeaways": ["Saved safely."],
                "suggested_follow_ups": ["Explain RE stabilization."],
            }

        if "SECTION 2 OF 2" in user_prompt and state["fail_sec2"]:
            raise AIProviderOverloadedError("Simulated upstream 503 during section 2.")

        return {
            "section_summary": "Grounded section content.",
            "segments": [
                {
                    "segment_type": "explanation",
                    "heading": "Section Teaching Point",
                    "body": "Voltage-divider uses $V_{TH}$ and $R_{TH}$ from page 5.",
                    "grounding_status": "directly_supported",
                    "estimated_duration_seconds": 60,
                    "evidence_ids": [ev5],
                    "page_numbers": [5],
                }
            ],
        }

    app = create_app(settings=test_settings, ai_provider=FakeLectureAIProvider(handler))
    with TestClient(app) as client:
        doc_id, ev_map = _upload_and_seed(client)
        ev_by_page_holder.update(ev_map)

        # Fail during Section 2 -> HTTP 503 and lecture saved as partially_completed
        fail_resp = client.post(
            "/api/lectures/generate",
            json={"document_id": doc_id, "topic_id": "top_vdb"},
        )
        assert fail_resp.status_code == 503
        listed = client.get(f"/api/documents/{doc_id}/lectures").json()
        assert len(listed) == 1
        partial_id = listed[0]["id"]
        assert listed[0]["status"] == "partially_completed"
        assert listed[0]["completed_sections"] == 1
        assert client.get(f"/api/lectures/{partial_id}/status").json()["status"] == "partially_completed"

        # Clear transient failure & resume -> completes WITHOUT duplicating section 1!
        state["fail_sec2"] = False
        calls_before = len(app.state.lecture_generator_service.ai_provider.calls)
        resumed = client.post(
            "/api/lectures/generate",
            json={"document_id": doc_id, "topic_id": "top_vdb", "resume": True},
        )
        assert resumed.status_code == 201
        resumed_json = resumed.json()
        assert resumed_json["id"] == partial_id
        assert resumed_json["status"] == "completed"
        assert resumed_json["generation_metadata"]["resumed_from_partial"] is True
        assert len(resumed_json["sections"]) == 2
        # Only 1 AI call made on resume (Section 2 only, skipped Outline & Section 1)
        assert len(app.state.lecture_generator_service.ai_provider.calls) - calls_before == 1

        # Regenerate preserves v1 and creates v2!
        regen = client.post(f"/api/lectures/{partial_id}/regenerate", json={})
        assert regen.status_code == 201
        regen_json = regen.json()
        assert regen_json["id"] != partial_id
        assert regen_json["version_number"] == 2
        assert len(client.get(f"/api/documents/{doc_id}/lectures").json()) == 2
        # v1 remains retrievable
        assert client.get(f"/api/lectures/{partial_id}").status_code == 200


def test_lecture_rejects_fabricated_visual_or_bad_citation_and_supports_tutor_context(test_settings):
    ev_by_page_holder: dict[int, str] = {}

    def handler(model_name: str, user_prompt: str, call_idx: int) -> dict:
        ev5 = ev_by_page_holder[5]
        if model_name == "_DraftLectureOutline":
            return {
                "title": "Validation & Tutor Lecture",
                "description": "Valid outline.",
                "subject": "Electronics",
                "learning_objectives": ["Validate visuals and tutor context."],
                "prerequisites": [],
                "sections": [
                    {
                        "title": "Divider Theory",
                        "description": "Theory",
                        "focus_segment_types": ["explanation"],
                        "target_pages": [5],
                        "target_visual_ids": [],
                    }
                ],
                "key_takeaways": ["Citations checked strictly."],
                "suggested_follow_ups": ["Explain this derivation again"],
            }
        if model_name == "_DraftLectureSectionContent":
            # Always try fabricating an invalid visual_id to ensure 502 AIInvalidResponseError after retry
            if "bad_visual_case" in user_prompt:
                return {
                    "section_summary": "Bad visual.",
                    "segments": [
                        {
                            "segment_type": "visual_demonstration",
                            "heading": "Fabricated Diagram",
                            "body": "Bad visual id.",
                            "visual_demonstration": {
                                "visual_id": "vis_nonexistent_999",
                                "what_to_observe": "N/A",
                            },
                            "evidence_ids": [ev5],
                            "page_numbers": [5],
                        }
                    ],
                }
            return {
                "section_summary": "Valid supplementary section.",
                "segments": [
                    {
                        "segment_type": "explanation",
                        "heading": "Thévenin Intuition",
                        "body": "Intuitive note comparing base divider currents.",
                        "grounding_status": "directly_supported",
                        "evidence_ids": [],
                        "page_numbers": [],
                    }
                ],
            }
        # Tutor _DraftGroundedQA response
        return {
            "grounding_status": "grounded",
            "evidence_status": "strong_support",
            "main_explanation": "Looking at the current lecture derivation step, VTH simplifies base KVL.",
            "claims": [
                {
                    "claim_text": "VTH equals VCC * R2 / (R1 + R2) from page 5.",
                    "support_type": "direct_pdf",
                    "evidence_ids": [ev5],
                    "page_numbers": [5],
                }
            ],
            "steps": ["Replace R1/R2 by VTH and RTH."],
            "source_refs": [{"page_number": 5, "evidence_id": ev5}],
            "follow_up_suggestions": ["Continue to worked example"],
        }

    fake = FakeLectureAIProvider(handler)
    app = create_app(settings=test_settings, ai_provider=fake)
    with TestClient(app) as client:
        doc_id, ev_map = _upload_and_seed(client)
        ev_by_page_holder.update(ev_map)

        # Fabricated visual_id fails cleanly after bounded retry (502)
        bad = client.post(
            "/api/lectures/generate",
            json={"document_id": doc_id, "topic_id": "top_vdb", "focus_prompt": "bad_visual_case"},
        )
        assert bad.status_code == 502
        assert bad.json()["code"] == "ai_invalid_response"

        # Valid generation where directly_supported lacked evidence downgrades honestly to supplementary
        ok = client.post(
            "/api/lectures/generate",
            json={"document_id": doc_id, "topic_id": "top_vdb"},
        )
        assert ok.status_code == 201
        lec = ok.json()
        assert lec["sections"][0]["segments"][0]["grounding_status"] == "supplementary"

        # Conversation tutor receives active lecture context WITHOUT clearing chat history
        conv = client.post("/api/conversations", json={"document_id": doc_id}).json()
        turn = client.post(
            f"/api/conversations/{conv['id']}/messages",
            json={
                "content": "Explain this derivation again",
                "lecture_context": {
                    "lecture_id": lec["id"],
                    "lecture_title": lec["title"],
                    "topic_title": "Voltage-Divider Bias",
                    "section_id": lec["sections"][0]["id"],
                    "section_title": "Divider Theory",
                    "segment_id": lec["sections"][0]["segments"][0]["id"],
                    "segment_heading": "Deriving the Exact Base Current IB",
                    "segment_type": "derivation",
                    "segment_excerpt": "Apply KVL through VTH and RTH.",
                    "previous_section_title": "Intro",
                    "previous_segment_heading": "Why Divider Stabilizes",
                    "equations": [r"V_{TH} = V_{CC} \frac{R_2}{R_1+R_2}"],
                    "visual_id": "vis_bjt_vdb_circuit",
                    "visual_title": "Voltage-Divider Bias Schematic",
                    "source_pages": [5],
                },
            },
        )
        assert turn.status_code == 200
        qa_call = next(c for c in fake.calls if c["model"] == "_DraftGroundedQA")
        assert "ACTIVE_LECTURE" in qa_call["user_prompt"]
        assert "Deriving the Exact Base Current IB" in qa_call["user_prompt"]
