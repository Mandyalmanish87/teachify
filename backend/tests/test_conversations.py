"""Comprehensive tests for Day 8 persistent tutoring conversations, multi-turn resolution, and modes."""

import json
import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import AIProviderOverloadedError
from app.db.curriculum_repository import CurriculumRepository
from app.db.knowledge_repository import KnowledgeRepository
from app.main import create_app
from app.models.curriculum import (
    Curriculum,
    CurriculumLesson,
    CurriculumTeachingStrategy,
    LessonCheckpoint,
)
from app.models.knowledge import (
    DocumentKnowledgeResponse,
    DocumentOverview,
    KnowledgeChapter,
    KnowledgeConcept,
    KnowledgeTopic,
)
from app.providers.base import (
    AIProvider,
    AIProviderStatus,
    AIUsageMetadata,
    StructuredGenerationResult,
)


class FakeConversationAIProvider(AIProvider):
    """Deterministic multi-turn mock recording system & contextual prompts."""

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
        self.calls.append(
            {
                "call_num": call_num,
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
            }
        )
        outcome = self.handler(system_prompt, user_prompt, call_num)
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
                latency_ms=20,
                input_tokens=220,
                output_tokens=140,
                fallback_used=False,
            ),
        )


def _make_bjt_sample_pdf() -> bytes:
    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_text(
        (72, 72),
        "Chapter 1: Fixed Bias\nFixed bias depends directly on beta because IB = (VCC - VBE)/RB.",
    )
    p2 = doc.new_page()
    p2.insert_text(
        (72, 72),
        "Chapter 2: Voltage-Divider Bias\n"
        "Voltage-divider bias uses R1 and R2 at the base to establish VTH and RTH.\n"
        "The emitter resistor RE provides negative feedback that makes ICQ stable against beta variations.\n"
        "Step 1: Find VTH = VCC * R2 / (R1 + R2). Step 2: Find RTH = R1 || R2. Step 3: Solve IB.",
    )
    p3 = doc.new_page()
    p3.insert_text(
        (72, 72),
        "Worked Numerical Example: Voltage-Divider Bias\n"
        "With VCC = 12 V, R1 = 39 kOhm, R2 = 10 kOhm, RE = 1 kOhm, VTH = 2.45 V and RTH = 7.96 kOhm.",
    )
    data = doc.tobytes()
    doc.close()
    return data


def _seed_knowledge_and_curriculum(test_settings, doc_id: str) -> tuple[str, str, str]:
    db_path = test_settings.resolve_database_path()
    k_repo = KnowledgeRepository(db_path)
    c_repo = CurriculumRepository(db_path)

    topic_id = "top_vdb_seed"
    ch_id = "ch_vdb_seed"
    knowledge = DocumentKnowledgeResponse(
        overview=DocumentOverview(
            document_id=doc_id,
            title="BJT Notes",
            subject="Electronics",
            document_type="textbook",
            short_description="Bias circuits.",
            total_pages=3,
            chapter_count=1,
            topic_count=1,
            concept_count=1,
            equation_count=0,
            dependency_count=0,
            structural_authority="toc",
            understanding_status="completed",
            understanding_version="1.0",
            extractor_version="2.0",
            provider="mock",
            model="mock",
        ),
        chapters=[
            KnowledgeChapter(
                id=ch_id,
                title="Voltage-Divider Bias",
                description="Stability and Thevenin analysis.",
                order_index=0,
                start_page=2,
                end_page=3,
                source_type="toc",
                topics=[
                    KnowledgeTopic(
                        id=topic_id,
                        title="Voltage-Divider Stability & Thevenin Reduction",
                        description="Deriving VTH and RTH for beta-independent Q-point.",
                        chapter_id=ch_id,
                        start_page=2,
                        end_page=3,
                        order_index=0,
                        source_type="toc",
                        source_pages=[2, 3],
                        learning_objectives=["Compute VTH and RTH cleanly"],
                        key_concepts=[
                            KnowledgeConcept(
                                id="con_vth_seed",
                                name="Thevenin Base Network",
                                definition="Replaces R1 and R2 with VTH and RTH.",
                                explanation="",
                                topic_id=topic_id,
                                source_pages=[2],
                                importance="core",
                            )
                        ],
                    )
                ],
            )
        ],
        prerequisites=[],
    )
    k_repo.save_knowledge_structure(knowledge)

    cur_id = "cur_seed_1"
    les_id = "les_vdb_seed"
    curriculum = Curriculum(
        id=cur_id,
        document_id=doc_id,
        title="BJT Curriculum",
        description="Structured BJT sequence.",
        subject="Electronics",
        total_lessons=1,
        estimated_total_minutes=30,
        learning_objectives=["Master Voltage-Divider Bias"],
        sequence_rationale="Divider analysis directly.",
        lessons=[
            CurriculumLesson(
                id=les_id,
                curriculum_id=cur_id,
                title="Voltage-Divider Bias & Stability",
                short_description="Thevenin model and numerical solution.",
                detailed_description="Full step-by-step divider stability lesson.",
                order_index=0,
                difficulty="intermediate",
                estimated_minutes=30,
                chapter_ids=[ch_id],
                topic_ids=[topic_id],
                concept_ids=["con_vth_seed"],
                equation_ids=[],
                learning_objectives=["Compute VTH and RTH cleanly"],
                prerequisites=[],
                source_pages=[2, 3],
                checkpoints=[
                    LessonCheckpoint(
                        id="cp_seed_1",
                        question="How is RTH found?",
                        expected_learning_outcome="R1 || R2",
                        topic_ids=[topic_id],
                        difficulty="intermediate",
                    )
                ],
                teaching_strategy=CurriculumTeachingStrategy(
                    approach="Step by step",
                    rationale="Reduces divider to Thevenin equivalent first.",
                ),
            )
        ],
    )
    c_repo.save_curriculum(curriculum=curriculum, request_signature="seed_sig")
    return cur_id, les_id, topic_id


def test_persistent_multiturn_conversation_modes_followup_and_restart_reload(test_settings):
    fail_once = False

    def tutor_handler(system_prompt: str, user_prompt: str, call_num: int):
        if fail_once:
            raise AIProviderOverloadedError("Simulated 503 overload")
        return {
            "grounding_status": "grounded",
            "main_explanation": f"Grounded reply #{call_num} addressing prompt cleanly.",
            "steps": [
                "Find Thevenin voltage VTH = VCC * R2 / (R1 + R2).",
                "Find Thevenin resistance RTH = R1 || R2 looking into base divider.",
            ],
            "supplementary_explanation": "Treat R1 and R2 as a stiff bias reference.",
            "document_evidence_summary": "Backed by page 2 and numerical example on page 3.",
            "key_concepts": [],
            "equations": [
                {
                    "label": "Thevenin Resistance",
                    "latex": "R_{TH} = R_1 \\parallel R_2",
                    "meaning": "Equivalent parallel base resistance.",
                    "source_refs": [{"page_number": 2, "section_id": None, "quote_snippet": ""}],
                }
            ],
            "examples": [
                {
                    "title": "Divider Example p.3",
                    "summary": "VTH = 2.45 V, RTH = 7.96 kOhm.",
                    "is_from_pdf": True,
                    "source_refs": [{"page_number": 3, "section_id": None, "quote_snippet": ""}],
                }
            ],
            "key_takeaways": ["RTH is the parallel combination of R1 and R2."],
            "check_question": "What happens to ICQ stability when RE increases?",
            "follow_up_resolution": "Resolved follow-up against voltage-divider bias discussion.",
            "source_refs": [
                {"page_number": 2, "section_id": None, "quote_snippet": "RTH = R1 || R2"}
            ],
            "follow_up_suggestions": ["Why does RE reduce beta sensitivity?"],
        }

    provider = FakeConversationAIProvider(tutor_handler)
    app1 = create_app(settings=test_settings, ai_provider=provider)

    with TestClient(app1) as client:
        doc_id = client.post(
            "/api/documents/upload",
            files={"file": ("bjt.pdf", _make_bjt_sample_pdf(), "application/pdf")},
        ).json()["document_id"]
        cur_id, les_id, topic_id = _seed_knowledge_and_curriculum(test_settings, doc_id)

        # 1. Create persistent conversation linked to curriculum + lesson + topic
        create_res = client.post(
            "/api/conversations",
            json={
                "document_id": doc_id,
                "curriculum_id": cur_id,
                "lesson_id": les_id,
                "topic_id": topic_id,
                "teaching_mode": "explain_simply",
            },
        )
        assert create_res.status_code == 201
        conv = create_res.json()
        conv_id = conv["id"]
        assert conv["curriculum_id"] == cur_id
        assert conv["lesson_id"] == les_id
        assert conv["topic_id"] == topic_id
        assert conv["teaching_mode"] == "explain_simply"

        # 2. Turn 1: initial question
        t1 = client.post(
            f"/api/conversations/{conv_id}/messages",
            json={
                "content": "Explain voltage-divider bias in simple terms.",
                "client_request_id": "req-turn-1",
            },
        )
        assert t1.status_code == 200
        d1 = t1.json()
        assert d1["user_message"]["sequence_number"] == 1
        assert d1["assistant_message"]["sequence_number"] == 2
        assert d1["assistant_message"]["teaching_mode"] == "explain_simply"
        assert "TEACHING MODE: EXPLAIN SIMPLY" in provider.calls[-1]["system_prompt"]
        assert "Curriculum: BJT Curriculum" in provider.calls[-1]["user_prompt"]

        # Duplicate client_request_id returns exact existing turn without creating duplicates
        dup = client.post(
            f"/api/conversations/{conv_id}/messages",
            json={
                "content": "Explain voltage-divider bias in simple terms.",
                "client_request_id": "req-turn-1",
            },
        ).json()
        assert dup["reused_duplicate"] is True
        assert dup["assistant_message"]["id"] == d1["assistant_message"]["id"]
        assert len(provider.calls) == 1

        # 3. Turn 2: pronoun follow-up ("it") & switch mode to step_by_step
        t2 = client.post(
            f"/api/conversations/{conv_id}/messages",
            json={
                "content": "Why is it more stable?",
                "teaching_mode": "step_by_step",
                "client_request_id": "req-turn-2",
            },
        )
        assert t2.status_code == 200
        assert "TEACHING MODE: STEP BY STEP" in provider.calls[-1]["system_prompt"]
        assert "Explain voltage-divider bias" in provider.calls[-1]["user_prompt"]
        assert t2.json()["assistant_message"]["sequence_number"] == 4

        # 4. Turn 3: meta follow-up referencing "second step" (NO explicit PDF nouns in question!)
        t3 = client.post(
            f"/api/conversations/{conv_id}/messages",
            json={
                "content": "Explain the second step again.",
                "teaching_mode": "exam_prep",
                "client_request_id": "req-turn-3",
            },
        )
        assert t3.status_code == 200
        assert "Step 2: Find Thevenin resistance" in provider.calls[-1]["user_prompt"]
        assert "TEACHING MODE: EXAM PREPARATION" in provider.calls[-1]["system_prompt"]

        # 5. Out-of-scope question inside active conversation still fails honestly with 0 citations
        calls_before_oos = len(provider.calls)
        oos = client.post(
            f"/api/conversations/{conv_id}/messages",
            json={"content": "Why was the Ming Dynasty agricultural tax reform enacted?"},
        )
        assert oos.status_code == 200
        oos_data = oos.json()
        assert oos_data["assistant_message"]["structured_response"]["grounding_status"] == "insufficient_source"
        assert oos_data["assistant_message"]["citations"] == []
        assert len(provider.calls) == calls_before_oos  # Zero hallucinated LLM calls

        # 6. Provider failure does NOT leave orphan user messages; retry cleanly appends once
        fail_once = True
        failed_send = client.post(
            f"/api/conversations/{conv_id}/messages",
            json={
                "content": "Can you show a numerical example?",
                "client_request_id": "req-turn-num",
            },
        )
        assert failed_send.status_code == 503
        after_fail = client.get(f"/api/conversations/{conv_id}").json()
        assert len(after_fail["messages"]) == 8  # 4 complete pairs untouched

        fail_once = False
        retried_send = client.post(
            f"/api/conversations/{conv_id}/messages",
            json={
                "content": "Can you show a numerical example?",
                "client_request_id": "req-turn-num",
            },
        )
        assert retried_send.status_code == 200
        after_retry = client.get(f"/api/conversations/{conv_id}").json()
        assert len(after_retry["messages"]) == 10

        # 7. Rename & Regenerate last assistant response without duplicates
        renamed = client.patch(
            f"/api/conversations/{conv_id}",
            json={"title": "Voltage-Divider Mastery Chat", "teaching_mode": "deep_dive"},
        )
        assert renamed.status_code == 200
        assert renamed.json()["title"] == "Voltage-Divider Mastery Chat"

        regen = client.post(
            f"/api/conversations/{conv_id}/regenerate",
            json={"teaching_mode": "deep_dive"},
        )
        assert regen.status_code == 200
        assert "TEACHING MODE: DEEP DIVE" in provider.calls[-1]["system_prompt"]
        after_regen = client.get(f"/api/conversations/{conv_id}").json()
        assert len(after_regen["messages"]) == 10  # Replaced in place!

        # 8. Legacy Day 5 POST /api/ai/ask still works intact
        legacy = client.post(
            "/api/ai/ask",
            json={"document_id": doc_id, "question": "Explain voltage-divider bias"},
        )
        assert legacy.status_code == 200
        assert legacy.json()["grounding_status"] == "grounded"

    # 9. Restart persistence verification across fresh FastAPI instance
    app2 = create_app(settings=test_settings, ai_provider=FakeConversationAIProvider(tutor_handler))
    with TestClient(app2) as client2:
        listed = client2.get(f"/api/documents/{doc_id}/conversations").json()
        assert len(listed) == 1
        assert listed[0]["title"] == "Voltage-Divider Mastery Chat"
        assert listed[0]["message_count"] == 10

        reloaded = client2.get(f"/api/conversations/{conv_id}").json()
        assert len(reloaded["messages"]) == 10
        assert [m["sequence_number"] for m in reloaded["messages"]] == list(range(1, 11))

        # 10. Delete conversation & handle invalid IDs cleanly
        assert client2.delete(f"/api/conversations/{conv_id}").status_code == 200
        assert client2.get(f"/api/conversations/{conv_id}").status_code == 404


def test_conversation_validation_bad_citations_xss_and_deleted_document_cascade(test_settings):
    bad_mode = "cite"

    def bad_handler(system_prompt: str, user_prompt: str, _call: int):
        if bad_mode == "cite":
            return {
                "grounding_status": "grounded",
                "main_explanation": "Invented page 99.",
                "source_refs": [{"page_number": 99, "section_id": None, "quote_snippet": ""}],
            }
        return {
            "grounding_status": "grounded",
            "main_explanation": "<script>alert(1)</script> Voltage divider.",
            "source_refs": [{"page_number": 2, "section_id": None, "quote_snippet": ""}],
        }

    app = create_app(settings=test_settings, ai_provider=FakeConversationAIProvider(bad_handler))
    with TestClient(app) as client:
        # Missing document rejected
        assert (
            client.post(
                "/api/conversations",
                json={"document_id": "nonexistent-doc"},
            ).status_code
            == 404
        )

        doc_id = client.post(
            "/api/documents/upload",
            files={"file": ("bjt.pdf", _make_bjt_sample_pdf(), "application/pdf")},
        ).json()["document_id"]
        conv_id = client.post(
            "/api/conversations",
            json={"document_id": doc_id},
        ).json()["id"]

        # Fabricated citation rejected with 502 and NO message persisted
        bad_mode = "cite"
        res_bad_cite = client.post(
            f"/api/conversations/{conv_id}/messages",
            json={"content": "Explain voltage-divider bias"},
        )
        assert res_bad_cite.status_code == 502
        assert res_bad_cite.json()["code"] == "ai_invalid_response"
        assert client.get(f"/api/conversations/{conv_id}").json()["messages"] == []

        # XSS payload rejected cleanly
        bad_mode = "xss"
        res_xss = client.post(
            f"/api/conversations/{conv_id}/messages",
            json={"content": "Explain voltage-divider bias"},
        )
        assert res_xss.status_code == 502
        assert res_xss.json()["code"] == "ai_invalid_response"

        # Deleting document cascades conversation deletion
        assert client.delete(f"/api/documents/{doc_id}").status_code == 200
        assert client.get(f"/api/conversations/{conv_id}").status_code == 404
