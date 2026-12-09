"""Tests for Day 7 Curriculum Planner: DAG sequencing, coverage, checkpoints, rollback & preferences."""

import json
import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import AIInvalidResponseError, AIProviderOverloadedError
from app.db.knowledge_repository import KnowledgeRepository
from app.main import create_app
from app.models.curriculum import (
    Curriculum,
    CurriculumLesson,
    CurriculumPreferences,
    CurriculumTeachingStrategy,
    LessonCheckpoint,
    validate_curriculum_structure,
)
from app.models.knowledge import (
    DocumentKnowledgeResponse,
    DocumentOverview,
    KnowledgeChapter,
    KnowledgeConcept,
    KnowledgeEquation,
    KnowledgeTopic,
    KnowledgeVariable,
    PrerequisiteEdge,
)
from app.providers.base import (
    AIProvider,
    AIProviderStatus,
    AIUsageMetadata,
    StructuredGenerationResult,
)


class FakeCurriculumAIProvider(AIProvider):
    """Deterministic multi-stage AI mock covering sequence planning and enrichment batches."""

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
        stage = "enrich" if "LESSONS_TO_ENRICH" in user_prompt else "sequence"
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
                latency_ms=12,
                input_tokens=150,
                output_tokens=110,
                fallback_used=False,
            ),
        )


def _make_six_page_electronics_pdf() -> bytes:
    doc = pymupdf.open()
    for p in range(1, 7):
        page = doc.new_page()
        page.insert_text((72, 72), f"Electronics Textbook Page {p}\nTopic material p.{p}.")
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _build_synthetic_knowledge(document_id: str) -> DocumentKnowledgeResponse:
    """Create a 6-topic knowledge graph where pedagogical DAG order differs from raw chapter order."""
    # Deliberately test non-chapter dependency:
    # ch2 topic t2 depends on ch1 t1; ch3 t5 depends on t2; ch1 t6 depends on t5!
    t1 = KnowledgeTopic(
        id="top_1",
        title="Charge & Current",
        description="Charge carriers and current flow.",
        chapter_id="ch_1",
        start_page=1,
        end_page=1,
        order_index=0,
        source_type="toc",
        source_pages=[1],
        key_concepts=[
            KnowledgeConcept(
                id="con_1",
                name="Electric Current",
                definition="Rate of flow of charge.",
                explanation="Measured in Amperes.",
                topic_id="top_1",
                source_pages=[1],
                importance="foundational",
            )
        ],
        equations=[],
        prerequisites=[],
    )
    t6 = KnowledgeTopic(
        id="top_6",
        title="Advanced Circuit Optimization",
        description="Stability sensitivity in final design.",
        chapter_id="ch_1",
        start_page=2,
        end_page=2,
        order_index=1,
        source_type="toc",
        source_pages=[2],
        key_concepts=[],
        equations=[],
        prerequisites=[],
    )
    t2 = KnowledgeTopic(
        id="top_2",
        title="Transistor Terminal Currents",
        description="BJT collector and base currents.",
        chapter_id="ch_2",
        start_page=3,
        end_page=3,
        order_index=2,
        source_type="toc",
        source_pages=[3],
        key_concepts=[
            KnowledgeConcept(
                id="con_2",
                name="Beta Gain",
                definition="IC / IB ratio.",
                explanation="",
                topic_id="top_2",
                source_pages=[3],
                importance="core",
            )
        ],
        equations=[
            KnowledgeEquation(
                id="eq_2",
                name="Collector Current",
                latex="I_C = \\beta I_B",
                description="Active-region collector current.",
                variables=[
                    KnowledgeVariable(symbol="I_C", name="Collector Current", meaning="Output current", unit="A")
                ],
                topic_id="top_2",
                source_pages=[3],
            )
        ],
        prerequisites=[],
    )
    t3 = KnowledgeTopic(
        id="top_3",
        title="Fixed Bias Analysis",
        description="Base-emitter KVL for fixed bias.",
        chapter_id="ch_2",
        start_page=4,
        end_page=4,
        order_index=3,
        source_type="toc",
        source_pages=[4],
        key_concepts=[],
        equations=[],
        prerequisites=[],
    )
    t4 = KnowledgeTopic(
        id="top_4",
        title="Voltage Divider Equations",
        description="Base voltage from divider resistor pair.",
        chapter_id="ch_3",
        start_page=5,
        end_page=5,
        order_index=4,
        source_type="toc",
        source_pages=[5],
        key_concepts=[],
        equations=[],
        prerequisites=[],
    )
    t5 = KnowledgeTopic(
        id="top_5",
        title="Thevenin Q-Point Solution",
        description="Exact Thevenin reduction of divider bias.",
        chapter_id="ch_3",
        start_page=6,
        end_page=6,
        order_index=5,
        source_type="toc",
        source_pages=[6],
        key_concepts=[
            KnowledgeConcept(
                id="con_5",
                name="Thevenin Resistance",
                definition="Parallel combination R1 || R2.",
                explanation="",
                topic_id="top_5",
                source_pages=[6],
                importance="core",
            )
        ],
        equations=[
            KnowledgeEquation(
                id="eq_5",
                name="Thevenin Resistance",
                latex="R_{TH} = R_1 \\parallel R_2",
                description="Equivalent base resistance.",
                variables=[],
                topic_id="top_5",
                source_pages=[6],
            )
        ],
        prerequisites=[],
    )

    edges = [
        PrerequisiteEdge(
            source_topic_id="top_2",
            prerequisite_topic_id="top_1",
            relationship_reason="Terminal currents require current fundamentals.",
            confidence=0.95,
        ),
        PrerequisiteEdge(
            source_topic_id="top_3",
            prerequisite_topic_id="top_2",
            relationship_reason="Fixed bias uses active beta relation.",
            confidence=0.9,
        ),
        PrerequisiteEdge(
            source_topic_id="top_5",
            prerequisite_topic_id="top_4",
            relationship_reason="Thevenin reduction transforms the divider.",
            confidence=0.92,
        ),
        PrerequisiteEdge(
            source_topic_id="top_6",
            prerequisite_topic_id="top_5",
            relationship_reason="Optimization builds on exact Thevenin Q-point analysis.",
            confidence=0.88,
        ),
    ]

    ch1 = KnowledgeChapter(
        id="ch_1",
        title="Chapter 1 Fundamentals & Optimization",
        description="Primer and design synthesis.",
        order_index=0,
        start_page=1,
        end_page=2,
        source_type="toc",
        topics=[t1, t6],
    )
    ch2 = KnowledgeChapter(
        id="ch_2",
        title="Chapter 2 BJT Basics & Fixed Bias",
        description="Core transistor equations.",
        order_index=1,
        start_page=3,
        end_page=4,
        source_type="toc",
        topics=[t2, t3],
    )
    ch3 = KnowledgeChapter(
        id="ch_3",
        title="Chapter 3 Voltage-Divider Bias",
        description="Thevenin analysis.",
        order_index=2,
        start_page=5,
        end_page=6,
        source_type="toc",
        topics=[t4, t5],
    )

    return DocumentKnowledgeResponse(
        overview=DocumentOverview(
            document_id=document_id,
            title="Electronics Study Guide",
            subject="Analog Electronics",
            document_type="textbook",
            short_description="DC transistor analysis and design.",
            learning_level="Undergraduate",
            language="English",
            total_pages=6,
            chapter_count=3,
            topic_count=6,
            concept_count=3,
            equation_count=2,
            dependency_count=len(edges),
            structural_authority="toc",
            understanding_status="completed",
            understanding_version="1.0",
            extractor_version="2.0",
            provider="gemini",
            model="gemini-mock-flash",
        ),
        chapters=[ch1, ch2, ch3],
        prerequisites=edges,
    )


def _extract_enrich_indices(prompt: str) -> list[tuple[int, list[str]]]:
    slots: list[tuple[int, list[str]]] = []
    cur_idx: int | None = None
    for line in prompt.splitlines():
        if line.startswith("=== LESSON lesson_order_index="):
            idx_str = line.split("lesson_order_index=", 1)[1].split(" |", 1)[0].strip()
            cur_idx = int(idx_str)
        elif line.startswith("assigned_topic_ids: ") and cur_idx is not None:
            tids = [x.strip() for x in line.split("assigned_topic_ids: ", 1)[1].split(",") if x.strip()]
            slots.append((cur_idx, tids))
            cur_idx = None
    return slots


def test_curriculum_prerequisite_duplicate_and_reference_validators():
    doc_id = "doc-val"
    knowledge = _build_synthetic_knowledge(doc_id)

    def make_lesson(idx: int, tid: str, **overrides) -> CurriculumLesson:
        payload = {
            "id": f"les_{idx}",
            "curriculum_id": "cur_1",
            "title": f"Lesson {idx}",
            "short_description": "Short summary.",
            "detailed_description": "Detailed overview.",
            "order_index": idx,
            "difficulty": "intermediate",
            "estimated_minutes": 20,
            "chapter_ids": ["ch_1"],
            "topic_ids": [tid],
            "concept_ids": [],
            "equation_ids": [],
            "learning_objectives": ["Objective 1"],
            "prerequisites": [],
            "source_pages": [1],
            "checkpoints": [
                LessonCheckpoint(
                    id=f"cp_{idx}",
                    question=f"Check topic {tid}",
                    expected_learning_outcome="Can solve relation.",
                    topic_ids=[tid],
                    difficulty="intermediate",
                )
            ],
            "teaching_strategy": CurriculumTeachingStrategy(
                approach="Direct Instruction",
                rationale="Clear step sequence.",
            ),
        }
        payload.update(overrides)
        return CurriculumLesson(**payload)

    # 1. Prerequisite violation: schedule top_2 before top_1
    bad_order_lessons = [
        make_lesson(0, "top_2", source_pages=[3]),
        make_lesson(1, "top_1", source_pages=[1]),
        make_lesson(2, "top_3", source_pages=[4]),
        make_lesson(3, "top_4", source_pages=[5]),
        make_lesson(4, "top_5", source_pages=[6]),
        make_lesson(5, "top_6", source_pages=[2]),
    ]
    bad_curr = Curriculum(
        id="cur_1",
        document_id=doc_id,
        title="Bad Order",
        description="Tests prereq order.",
        subject="Electronics",
        total_lessons=6,
        estimated_total_minutes=120,
        learning_objectives=["Learn electronics"],
        sequence_rationale="Order test",
        lessons=bad_order_lessons,
    )
    with pytest.raises(AIInvalidResponseError, match="Prerequisite order violated"):
        validate_curriculum_structure(bad_curr, knowledge)

    # 2. Duplicate topic assignment rejected
    dup_lessons = [
        make_lesson(0, "top_1", source_pages=[1]),
        make_lesson(1, "top_1", source_pages=[1]),
    ]
    dup_curr = bad_curr.model_copy(
        update={"total_lessons": 2, "estimated_total_minutes": 40, "lessons": dup_lessons}
    )
    with pytest.raises(AIInvalidResponseError, match="Duplicate assignment"):
        validate_curriculum_structure(dup_curr, knowledge, require_full_coverage=False)

    # 3. Nonexistent equation ID rejected
    bad_eq_lessons = [make_lesson(0, "top_1", equation_ids=["eq_fake"], source_pages=[1])]
    bad_eq_curr = bad_curr.model_copy(
        update={"total_lessons": 1, "estimated_total_minutes": 20, "lessons": bad_eq_lessons}
    )
    with pytest.raises(AIInvalidResponseError, match="invalid or unassigned equation_id"):
        validate_curriculum_structure(bad_eq_curr, knowledge, require_full_coverage=False)


def test_curriculum_pipeline_end_to_end_persistence_preferences_and_checkpoint_retry(test_settings):
    fail_enrich_once = True

    def curriculum_handler(stage: str, prompt: str, _call: int):
        nonlocal fail_enrich_once
        if stage == "sequence":
            # Deliberately schedule top_6 AFTER top_5 even though top_6 is in Chapter 1!
            return {
                "curriculum_title": "BJT Circuit Mastery Curriculum",
                "description": "Prerequisite-ordered path from charge fundamentals to stability optimization.",
                "sequence_rationale": "Teaches charge/current before terminal equations, then divider Thevenin analysis, and optimization last.",
                "curriculum_learning_objectives": [
                    "Analyze BJT biasing networks step by step",
                    "Optimize DC Q-point stability",
                ],
                "lessons": [
                    {
                        "title": "Charge & Terminal Current Laws",
                        "short_description": "Fundamental charge flow and active-region beta relation.",
                        "difficulty": "beginner",
                        "topic_ids": ["top_1", "top_2"],
                    },
                    {
                        "title": "Fixed Bias Network Analysis",
                        "short_description": "Applying active-region relations to fixed bias.",
                        "difficulty": "intermediate",
                        "topic_ids": ["top_3"],
                    },
                    {
                        "title": "Voltage Divider & Thevenin Reduction",
                        "short_description": "Exact divider reduction into VTH and RTH.",
                        "difficulty": "intermediate",
                        "topic_ids": ["top_4", "top_5"],
                    },
                    {
                        "title": "Stability & Design Optimization",
                        "short_description": "Synthesizing divider equations for robust Q-point stability.",
                        "difficulty": "advanced",
                        "topic_ids": ["top_6"],
                    },
                ],
            }

        if fail_enrich_once:
            fail_enrich_once = False
            raise AIProviderOverloadedError("Simulated transient 503 during enrichment batch")

        slots = _extract_enrich_indices(prompt)
        return {
            "lessons": [
                {
                    "lesson_order_index": idx,
                    "detailed_description": f"Detailed guided lesson for topics {', '.join(tids)}.",
                    "learning_objectives": [f"Master topic {tids[0]}"],
                    "teaching_approach": "Worked Problem Progression",
                    "teaching_rationale": "Connects equation derivation to physical insight.",
                    "checkpoints": [
                        {
                            "question": f"Explain why {tids[0]} behaves this way using PDF equations.",
                            "expected_learning_outcome": "Explains equation dependence clearly.",
                            "topic_ids": [tids[0]],
                            "difficulty": "intermediate",
                        }
                    ],
                }
                for idx, tids in slots
            ]
        }

    provider = FakeCurriculumAIProvider(curriculum_handler)
    app = create_app(settings=test_settings, ai_provider=provider)
    with TestClient(app) as client:
        doc_id = client.post(
            "/api/documents/upload",
            files={"file": ("electronics.pdf", _make_six_page_electronics_pdf(), "application/pdf")},
        ).json()["document_id"]

        # Requesting curriculum before Day 6 understanding fails clearly (422 knowledge_required)
        missing_k = client.post(f"/api/documents/{doc_id}/curriculum")
        assert missing_k.status_code == 422
        assert missing_k.json()["code"] == "knowledge_required"

        # Seed Day 6 normalized knowledge in SQLite
        KnowledgeRepository(test_settings.resolve_database_path()).save_knowledge_structure(
            _build_synthetic_knowledge(doc_id)
        )

        # Attempt 1 checkpoints Sequence Stage 1 then fails transiently on Enrichment Stage 2
        prefs = {"depth": "detailed_mastery", "focus": "exam_oriented", "lesson_length": "short"}
        partial_res = client.post(
            f"/api/documents/{doc_id}/curriculum",
            json={"preferences": prefs},
        )
        assert partial_res.status_code == 503
        st_partial = client.get(f"/api/documents/{doc_id}/curriculum-status").json()
        assert st_partial["status"] == "partially_completed"
        assert st_partial["completed_steps"] == 1  # Stage 1 sequence saved!
        assert len(provider.calls) == 2

        # Retry resumes Stage 2 WITHOUT repeating Stage 1 sequence!
        resumed = client.post(
            f"/api/documents/{doc_id}/curriculum",
            json={"preferences": prefs},
        )
        assert resumed.status_code == 201
        assert len(provider.calls) == 3  # Only enrichment batch ran!
        cur = resumed.json()
        assert cur["total_lessons"] == 4
        assert cur["estimated_total_minutes"] == sum(l["estimated_minutes"] for l in cur["lessons"])
        assert [t for l in cur["lessons"] for t in l["topic_ids"]] == [
            "top_1",
            "top_2",
            "top_3",
            "top_4",
            "top_5",
            "top_6",
        ]
        # Equations and concepts assigned deterministically to exact owning lessons
        assert cur["lessons"][0]["equation_ids"] == ["eq_2"]
        assert cur["lessons"][2]["equation_ids"] == ["eq_5"]
        assert cur["lessons"][3]["prerequisites"][0]["prerequisite_topic_id"] == "top_5"

        # Second identical request hits cache with zero extra AI calls
        cached = client.post(
            f"/api/documents/{doc_id}/curriculum",
            json={"preferences": prefs},
        )
        assert cached.status_code == 200
        assert cached.json()["reused_cached"] is True
        assert len(provider.calls) == 3

        # Read endpoints all serve normalized SQLite curriculum records
        cur_id = cur["id"]
        assert client.get(f"/api/documents/{doc_id}/curriculum").json()["id"] == cur_id
        assert len(client.get(f"/api/curricula/{cur_id}/lessons").json()) == 4
        l_detail = client.get(f"/api/curricula/{cur_id}/lessons/{cur['lessons'][2]['id']}").json()
        assert l_detail["lesson"]["title"] == "Voltage Divider & Thevenin Reduction"

        # Failed regeneration does NOT overwrite valid saved curriculum!
        fail_enrich_once = True
        failed_regen = client.post(
            f"/api/curricula/{cur_id}/regenerate",
            json={"depth": "beginner_friendly", "focus": "concept_first", "lesson_length": "long"},
        )
        assert failed_regen.status_code == 503
        still_ready = client.get(f"/api/documents/{doc_id}/curriculum")
        assert still_ready.status_code == 200
        assert still_ready.json()["id"] == cur_id

    # Restart simulation: new FastAPI instance reads saved curriculum cleanly from SQLite
    app2 = create_app(settings=test_settings, ai_provider=FakeCurriculumAIProvider(curriculum_handler))
    with TestClient(app2) as client2:
        reloaded = client2.get(f"/api/documents/{doc_id}/curriculum")
        assert reloaded.status_code == 200
        assert reloaded.json()["total_lessons"] == 4
