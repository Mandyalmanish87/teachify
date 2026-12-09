"""Unit and API integration tests for context builder, staged lesson planning, citations, and SQLite."""

import json
import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import (
    AIProviderOverloadedError,
    DocumentUnprocessableForLessonError,
    SectionNotFoundError,
)
from app.db.document_repository import DocumentRepository
from app.main import create_app
from app.providers.base import AIProvider, AIUsageMetadata, StructuredGenerationResult
from app.services.document_context import DocumentContextBuilder
from tests.conftest import make_image_only_pdf, make_toc_pdf


class FakeStagedAIProvider(AIProvider):
    """Deterministic mock AIProvider supporting Stage 1 outline + Stage 2 per-topic schemas."""

    def __init__(self, payload_builder) -> None:
        self.payload_builder = payload_builder
        self.calls: list[dict] = []

    @property
    def provider_name(self) -> str:
        return "mock-ai"

    @property
    def model_name(self) -> str:
        return "mock-teacher-v2"

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model,
        temperature: float = 0.2,
        max_output_tokens: int | None = None,
    ) -> StructuredGenerationResult:
        stage = "outline" if "topic_outlines" in response_model.model_fields else "topic"
        self.calls.append(
            {
                "stage": stage,
                "schema": response_model.__name__,
                "user_prompt": user_prompt,
                "max_output_tokens": max_output_tokens,
            }
        )
        raw_payload = self.payload_builder(stage, user_prompt, len(self.calls))
        if isinstance(raw_payload, Exception):
            raise raw_payload
        raw_json = raw_payload if isinstance(raw_payload, str) else json.dumps(raw_payload)
        parsed = response_model.model_validate_json(raw_json)
        return StructuredGenerationResult(
            parsed=parsed,
            raw_text=raw_json,
            usage=AIUsageMetadata(
                provider=self.provider_name,
                model=self.model_name,
                latency_ms=35,
                input_tokens=220,
                output_tokens=180,
                fallback_used=False,
            ),
        )


def _valid_outline_payload(section_id_1: str | None = None, section_id_2: str | None = None) -> dict:
    return {
        "document_type": "textbook",
        "subject": "Differential & Integral Calculus",
        "overview": "Introduces derivatives, limits, continuity, and definite integration.",
        "teaching_sequence_rationale": "Build rate-of-change intuition first before area accumulation.",
        "source_refs": [
            {
                "page_number": 1,
                "section_id": section_id_1,
                "quote_snippet": "Derivatives measure instantaneous rate of change.",
            }
        ],
        "topic_outlines": [
            {
                "order_index": 0,
                "title": "Derivatives & Instantaneous Change",
                "focus_summary": "Rates of change and continuity via limits.",
                "target_pages": [1, 2],
                "target_section_ids": [s for s in (section_id_1, section_id_2) if s],
                "prerequisites": ["Algebraic functions"],
                "estimated_minutes": 15,
            },
            {
                "order_index": 1,
                "title": "Definite Integrals & Signed Area",
                "focus_summary": "Accumulating signed area under curves.",
                "target_pages": [3],
                "target_section_ids": [],
                "prerequisites": ["Derivatives & Instantaneous Change"],
                "estimated_minutes": 20,
            },
        ],
    }


def _valid_topic_payload(
    *,
    title: str,
    page_number: int,
    section_id: str | None = None,
    quote: str = "",
) -> dict:
    return {
        "title": title,
        "summary": f"Covers {title} grounded on page {page_number}.",
        "supplementary_guidance": "Think geometrically before memorizing algebraic shortcuts.",
        "subtopics": ["Core definition", "Geometric meaning"],
        "prerequisites": ["Functions"],
        "estimated_minutes": 15,
        "teaching_strategy": {
            "approach": "first_principles",
            "rationale": "Connect visual intuition directly to formal notation.",
            "pacing_minutes": 15,
            "adaptation_notes": "Review tangent slopes if student gets stuck.",
        },
        "learning_objectives": [
            {
                "description": f"Explain {title} using document examples.",
                "bloom_level": "understand",
                "source_refs": [{"page_number": page_number, "section_id": section_id, "quote_snippet": quote}],
            }
        ],
        "key_concepts": [
            {
                "term": title.split()[0],
                "source_definition": f"Concept introduced on page {page_number}.",
                "teacher_explanation": "Connects local rate and total accumulation.",
                "source_refs": [{"page_number": page_number, "section_id": section_id, "quote_snippet": ""}],
            }
        ],
        "equations": [
            {
                "label": "Core Relation",
                "latex": "y = f(x)",
                "meaning": "Functional relationship studied in this unit.",
                "source_refs": [{"page_number": page_number, "section_id": section_id, "quote_snippet": ""}],
            }
        ],
        "visual_suggestions": [
            {
                "visual_type": "graph",
                "title": f"Visualizing {title}",
                "description": "Plot curve alongside tangent or shaded area.",
                "key_elements": ["Curve", "Axes"],
                "source_refs": [{"page_number": page_number, "section_id": section_id, "quote_snippet": ""}],
            }
        ],
        "examples": [
            {
                "title": "Illustrative Walkthrough",
                "walkthrough": "Step through a concrete numerical evaluation.",
                "is_supplementary_ai_example": True,
                "source_refs": [{"page_number": page_number, "section_id": section_id, "quote_snippet": ""}],
            }
        ],
        "quiz_questions": [
            {
                "question_type": "conceptual",
                "prompt": f"What key idea defines {title}?",
                "options": [],
                "expected_answer": "The formal definition stated in the source page.",
                "hint": f"Re-read page {page_number}.",
                "explanation": f"Grounded directly on page {page_number}.",
                "source_refs": [{"page_number": page_number, "section_id": section_id, "quote_snippet": ""}],
            }
        ],
        "source_refs": [{"page_number": page_number, "section_id": section_id, "quote_snippet": quote}],
    }


def _make_large_pdf(page_count: int = 24) -> bytes:
    doc = pymupdf.open()
    toc = []
    for p in range(1, page_count + 1):
        page = doc.new_page()
        keyword = "Eigenvalue spectral theorem decomposition" if p in (14, 15) else f"General topic narrative {p}"
        page.insert_text((72, 72), f"Section {p}: Study Material\n{keyword}\n" + ("Detailed explanatory text. " * 25))
        if p in (1, 8, 14, 20):
            toc.append([1, f"Chapter at page {p}", p])
    doc.set_metadata({"title": "Large Engineering Compendium"})
    doc.set_toc(toc)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def test_document_context_builder_bounded_and_topic_scoped_retrieval(test_settings):
    provider = FakeStagedAIProvider(lambda _s, _p, _c: _valid_outline_payload())
    app = create_app(settings=test_settings, ai_provider=provider)
    with TestClient(app) as client:
        up_large = client.post(
            "/api/documents/upload",
            files={"file": ("large.pdf", _make_large_pdf(24), "application/pdf")},
        )
        assert up_large.status_code == 201
        large_doc = up_large.json()
        large_id = large_doc["document_id"]
        target_sec = large_doc["sections"][2]  # page 14..19

        repo = DocumentRepository(test_settings.resolve_database_path())
        builder = DocumentContextBuilder(repo, default_max_chars=5000, default_max_pages=6)

        ctx_large = builder.build_context(
            document_id=large_id,
            query_text="Understand eigenvalue spectral theorem",
        )
        assert ctx_large.strategy == "keyword_and_outline_sampled"
        assert ctx_large.truncated is True
        assert len(ctx_large.pages_included) <= 6
        assert 14 in ctx_large.page_numbers

        # Stage 2 topic-scoped context fetches ONLY target pages (does not repeat whole PDF)
        topic_ctx = builder.build_topic_context(
            document=ctx_large.document,
            target_pages=[14, 15],
            target_section_ids=[target_sec["id"]],
            fallback_pages=ctx_large.page_numbers,
        )
        assert topic_ctx.page_numbers[0] == 14
        assert 1 not in topic_ctx.page_numbers
        assert len(topic_ctx.pages_included) <= 4

        ctx_sec = builder.build_context(
            document_id=large_id,
            selected_section_id=target_sec["id"],
        )
        assert ctx_sec.strategy == "section_focused"
        assert all(target_sec["page_start"] <= p <= target_sec["page_end"] for p in ctx_sec.page_numbers)

        with pytest.raises(SectionNotFoundError):
            builder.build_context(document_id=large_id, selected_section_id="missing-sec")

        up_scan = client.post(
            "/api/documents/upload",
            files={"file": ("scan.pdf", make_image_only_pdf(), "application/pdf")},
        )
        scan_id = up_scan.json()["document_id"]
        with pytest.raises(DocumentUnprocessableForLessonError):
            builder.build_context(document_id=scan_id)


def test_staged_lesson_persists_in_sqlite_and_prevents_duplicates(test_settings):
    captured = {}

    def builder(stage: str, prompt: str, _call_idx: int) -> dict:
        if stage == "outline":
            return _valid_outline_payload(captured.get("s1"), captured.get("s2"))
        if "Topic 1 of 2" in prompt:
            return _valid_topic_payload(
                title="Derivatives & Instantaneous Change",
                page_number=1,
                section_id=captured.get("s1"),
                quote="instantaneous rate of change",
            )
        return _valid_topic_payload(
            title="Definite Integrals & Signed Area",
            page_number=3,
            section_id=captured.get("s3"),
            quote="signed area under a curve",
        )

    provider = FakeStagedAIProvider(builder)
    app = create_app(settings=test_settings, ai_provider=provider)
    with TestClient(app) as client:
        up_res = client.post(
            "/api/documents/upload",
            files={"file": ("calculus.pdf", make_toc_pdf(), "application/pdf")},
        )
        doc = up_res.json()
        doc_id = doc["document_id"]
        captured["s1"] = doc["sections"][0]["id"]
        captured["s2"] = doc["sections"][1]["id"]
        captured["s3"] = doc["sections"][2]["id"]

        req_payload = {
            "document_id": doc_id,
            "learning_preferences": {
                "learning_goal": "Understand derivatives and integrals",
                "target_level": "beginner",
                "pacing": "balanced",
            },
        }
        gen_res = client.post("/api/lessons/generate", json=req_payload)
        assert gen_res.status_code == 201
        lesson = gen_res.json()
        lesson_id = lesson["lesson_id"]

        # 1 outline call + 2 topic calls = 3 staged calls
        assert len(provider.calls) == 3
        assert provider.calls[0]["stage"] == "outline"
        assert provider.calls[1]["stage"] == "topic"
        assert provider.calls[2]["stage"] == "topic"
        # Stage 2 topic 2 received ONLY page 3 content, not page 1
        assert "[PAGE 3 |" in provider.calls[2]["user_prompt"]
        assert "[PAGE 1 |" not in provider.calls[2]["user_prompt"]

        assert lesson["subject"] == "Differential & Integral Calculus"
        assert lesson["generation_metadata"]["staged_generation"] is True
        assert lesson["generation_metadata"]["reused_cached"] is False
        assert len(lesson["topics"]) == 2
        assert lesson["topics"][0]["examples"][0]["is_supplementary_ai_example"] is True

        # Status endpoint reports completed
        status_res = client.get(f"/api/documents/{doc_id}/lesson-status")
        assert status_res.status_code == 200
        assert status_res.json()["status"] == "completed"
        assert status_res.json()["completed_topics"] == 2

        # Retry identical request: must NOT duplicate or re-call AI
        retry_res = client.post("/api/lessons/generate", json=req_payload)
        assert retry_res.status_code == 200
        assert retry_res.json()["lesson_id"] == lesson_id
        assert retry_res.json()["generation_metadata"]["reused_cached"] is True
        assert len(provider.calls) == 3

        # Explicit force_regenerate replaces the existing lesson without creating duplicates
        regen_res = client.post("/api/lessons/generate", json={**req_payload, "force_regenerate": True})
        assert regen_res.status_code == 201
        regen_lesson = regen_res.json()
        assert regen_lesson["lesson_id"] != lesson_id
        assert len(provider.calls) == 6

        list_res = client.get(f"/api/documents/{doc_id}/lessons")
        assert list_res.status_code == 200
        assert len(list_res.json()) == 1
        assert list_res.json()[0]["topic_count"] == 2

        # Deleting parent document cascades cleanly
        assert client.delete(f"/api/documents/{doc_id}").status_code == 200
        assert client.get(f"/api/lessons/{regen_lesson['lesson_id']}").status_code == 404


def test_staged_generation_preserves_partial_progress_and_resumes(test_settings):
    state = {"fail_topic_2": True}

    def builder(stage: str, prompt: str, _call_idx: int) -> dict:
        if stage == "outline":
            return _valid_outline_payload()
        if "Topic 1 of 2" in prompt:
            return _valid_topic_payload(title="Derivatives & Instantaneous Change", page_number=1)
        if state["fail_topic_2"]:
            raise AIProviderOverloadedError("Temporary high demand during topic 2.")
        return _valid_topic_payload(title="Definite Integrals & Signed Area", page_number=3)

    provider = FakeStagedAIProvider(builder)
    app = create_app(settings=test_settings, ai_provider=provider)
    with TestClient(app) as client:
        doc_id = client.post(
            "/api/documents/upload",
            files={"file": ("calculus.pdf", make_toc_pdf(), "application/pdf")},
        ).json()["document_id"]

        # First run succeeds on outline + topic 1, fails on topic 2
        fail_res = client.post("/api/lessons/generate", json={"document_id": doc_id})
        assert fail_res.status_code == 503
        assert fail_res.json()["code"] == "ai_provider_overloaded"
        assert len(provider.calls) == 3  # outline + topic 1 + failed topic 2

        # SQLite saved partial progress: 1 of 2 topics completed
        status_res = client.get(f"/api/documents/{doc_id}/lesson-status")
        assert status_res.status_code == 200
        status_data = status_res.json()
        assert status_data["status"] == "partial_failed"
        assert status_data["completed_topics"] == 1
        assert status_data["total_topics"] == 2
        assert status_data["error_code"] == "ai_provider_overloaded"

        # Now topic 2 succeeds on resume: outline and topic 1 are NOT re-generated!
        state["fail_topic_2"] = False
        resume_res = client.post("/api/lessons/generate", json={"document_id": doc_id})
        assert resume_res.status_code == 201
        resumed_lesson = resume_res.json()
        assert len(resumed_lesson["topics"]) == 2
        assert len(provider.calls) == 4  # Only 1 additional call for topic 2!
        assert provider.calls[-1]["stage"] == "topic"

        done_status = client.get(f"/api/documents/{doc_id}/lesson-status").json()
        assert done_status["status"] == "completed"
        assert done_status["resumed_from_partial"] is True


def test_rejects_invalid_citations_and_unsafe_markup_and_empty_docs(test_settings):
    mode = {"case": "bad_outline_page"}
    captured_sections = {}

    def builder(stage: str, _prompt: str, _call_idx: int):
        if stage == "outline":
            outline = _valid_outline_payload()
            if mode["case"] == "bad_outline_page":
                outline["topic_outlines"][0]["target_pages"] = [99]
            elif mode["case"] == "unsafe_outline_script":
                outline["subject"] = "<script>alert(1)</script>"
            return outline

        topic = _valid_topic_payload(title="Derivatives", page_number=1)
        if mode["case"] == "bad_topic_page":
            topic["learning_objectives"][0]["source_refs"][0]["page_number"] = 99
        elif mode["case"] == "bad_section":
            topic["source_refs"][0]["section_id"] = "nonexistent-section"
        elif mode["case"] == "mismatched_section_page":
            topic["source_refs"][0]["section_id"] = captured_sections["s3"]
            topic["source_refs"][0]["page_number"] = 1
        elif mode["case"] == "unsafe_topic_script":
            topic["summary"] = "Read <script>alert(1)</script> carefully."
        return topic

    provider = FakeStagedAIProvider(builder)
    app = create_app(settings=test_settings, ai_provider=provider)
    with TestClient(app) as client:
        uploaded = client.post(
            "/api/documents/upload",
            files={"file": ("calculus.pdf", make_toc_pdf(), "application/pdf")},
        ).json()
        doc_id = uploaded["document_id"]
        captured_sections["s3"] = uploaded["sections"][2]["id"]

        for case, expected_snippet in [
            ("bad_outline_page", "non-existent page 99"),
            ("unsafe_outline_script", "disallowed HTML"),
            ("bad_topic_page", "non-existent page 99"),
            ("bad_section", "unknown section_id"),
            ("mismatched_section_page", "pairs page 1"),
            ("unsafe_topic_script", "schema validation"),
        ]:
            mode["case"] = case
            res = client.post(
                "/api/lessons/generate",
                json={"document_id": doc_id, "force_regenerate": True},
            )
            assert res.status_code == 502, f"Case {case} returned {res.status_code}: {res.text}"
            assert res.json()["code"] == "ai_invalid_response"
            assert expected_snippet.lower() in res.json()["detail"].lower()

        assert client.get(f"/api/documents/{doc_id}/lessons").json() == []

        # Scanned PDF returns 422 without calling AI provider
        calls_before = len(provider.calls)
        scan_id = client.post(
            "/api/documents/upload",
            files={"file": ("scan.pdf", make_image_only_pdf(), "application/pdf")},
        ).json()["document_id"]
        res_scan = client.post("/api/lessons/generate", json={"document_id": scan_id})
        assert res_scan.status_code == 422
        assert res_scan.json()["code"] == "document_no_selectable_text"
        assert len(provider.calls) == calls_before

        assert client.get("/api/lessons/missing-lesson").status_code == 404
        assert client.get("/api/documents/missing-doc/lessons").status_code == 404
        assert client.get("/api/documents/missing-doc/lesson-status").status_code == 404
