"""Unit and API integration tests for DocumentContextBuilder, LessonPlanner, citations, and SQLite."""

import json
import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import (
    AIInvalidResponseError,
    DocumentUnprocessableForLessonError,
    SectionNotFoundError,
)
from app.db.database import init_db
from app.db.document_repository import DocumentRepository
from app.main import create_app
from app.models.lesson import LessonGenerateRequest
from app.providers.base import AIProvider, AIUsageMetadata, StructuredGenerationResult
from app.services.document_context import DocumentContextBuilder
from app.services.lesson_planner import _DraftLessonPlan
from tests.conftest import make_image_only_pdf, make_toc_pdf


class FakeLessonAIProvider(AIProvider):
    """Deterministic mock AIProvider returning configurable structured payloads."""

    def __init__(self, payload_builder) -> None:
        self.payload_builder = payload_builder
        self.calls: list[dict] = []

    @property
    def provider_name(self) -> str:
        return "mock-ai"

    @property
    def model_name(self) -> str:
        return "mock-teacher-v1"

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model,
        temperature: float = 0.2,
    ) -> StructuredGenerationResult:
        self.calls.append(
            {
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
                "temperature": temperature,
            }
        )
        raw_payload = self.payload_builder(user_prompt, len(self.calls))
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
                latency_ms=42,
                input_tokens=450,
                output_tokens=320,
            ),
        )


def _valid_draft_payload(section_id_1: str | None = None, section_id_2: str | None = None) -> dict:
    return {
        "document_type": "textbook",
        "subject": "Differential & Integral Calculus",
        "overview": "Introduces derivatives, limits, continuity, and definite integration.",
        "teaching_sequence_rationale": "Start with rates of change and limits before accumulating area with integrals.",
        "source_refs": [
            {"page_number": 1, "section_id": section_id_1, "quote_snippet": "Derivatives measure instantaneous rate of change."}
        ],
        "topics": [
            {
                "order_index": 0,
                "title": "Derivatives & Instantaneous Change",
                "summary": "Derivatives quantify the instantaneous rate of change of a function.",
                "supplementary_guidance": "Think of a car speedometer reading rather than total trip average speed.",
                "subtopics": ["Rate of change", "Slope of tangent"],
                "prerequisites": ["Algebraic functions"],
                "estimated_minutes": 15,
                "teaching_strategy": {
                    "approach": "first_principles",
                    "rationale": "Builds geometric intuition before formal symbol manipulation.",
                    "pacing_minutes": 15,
                    "adaptation_notes": "Offer secant-to-tangent visual analogy if student struggles.",
                },
                "learning_objectives": [
                    {
                        "description": "Explain what a derivative measures at a point.",
                        "bloom_level": "understand",
                        "source_refs": [{"page_number": 1, "section_id": section_id_1, "quote_snippet": "instantaneous rate of change"}],
                    }
                ],
                "key_concepts": [
                    {
                        "term": "Derivative",
                        "source_definition": "Measure of instantaneous rate of change.",
                        "teacher_explanation": "Captures how rapidly output changes for tiny input nudges.",
                        "source_refs": [{"page_number": 1, "section_id": section_id_1, "quote_snippet": ""}],
                    }
                ],
                "equations": [
                    {
                        "label": "Difference Quotient",
                        "latex": "f'(x) = \\lim_{h \\to 0} \\frac{f(x+h) - f(x)}{h}",
                        "meaning": "Limit of average rate of change as step h approaches zero.",
                        "source_refs": [{"page_number": 2, "section_id": section_id_2, "quote_snippet": "limit"}],
                    }
                ],
                "visual_suggestions": [
                    {
                        "visual_type": "graph",
                        "title": "Secant lines converging to tangent",
                        "description": "Animate secant slopes narrowing toward a single tangent line.",
                        "key_elements": ["Curve y=f(x)", "Secant line", "Tangent line"],
                        "source_refs": [{"page_number": 1, "section_id": section_id_1, "quote_snippet": ""}],
                    }
                ],
                "examples": [
                    {
                        "title": "Velocity at an instant",
                        "walkthrough": "Compare average velocity over 1 hour against speedometer reading at t=2s.",
                        "is_supplementary_ai_example": True,
                        "source_refs": [{"page_number": 1, "section_id": section_id_1, "quote_snippet": ""}],
                    }
                ],
                "quiz_questions": [
                    {
                        "question_type": "conceptual",
                        "prompt": "Why does a function need a matching limit to be continuous?",
                        "options": [],
                        "expected_answer": "Its limit must exist and equal its function value at that point.",
                        "hint": "Review page 2 on continuity.",
                        "explanation": "Page 2 defines continuity by equating the limit and function value.",
                        "source_refs": [{"page_number": 2, "section_id": section_id_2, "quote_snippet": "limit equals its value"}],
                    }
                ],
                "source_refs": [{"page_number": 1, "section_id": section_id_1, "quote_snippet": ""}],
            }
        ],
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


def test_document_context_builder_bounded_and_section_retrieval(test_settings):
    provider = FakeLessonAIProvider(lambda _p, _c: _valid_draft_payload())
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

        # Bounded keyword + outline retrieval picks pages containing query keywords within limits
        ctx_large = builder.build_context(
            document_id=large_id,
            query_text="Understand eigenvalue spectral theorem",
        )
        assert ctx_large.strategy == "keyword_and_outline_sampled"
        assert ctx_large.truncated is True
        assert len(ctx_large.pages_included) <= 6
        assert 14 in ctx_large.page_numbers
        assert len(ctx_large.rendered_context) <= 10000  # header + bounded pages

        # Section-focused retrieval limits pages to the chosen section
        ctx_sec = builder.build_context(
            document_id=large_id,
            selected_section_id=target_sec["id"],
        )
        assert ctx_sec.strategy == "section_focused"
        assert all(target_sec["page_start"] <= p <= target_sec["page_end"] for p in ctx_sec.page_numbers)

        # Invalid section raises 404 SectionNotFoundError
        with pytest.raises(SectionNotFoundError):
            builder.build_context(document_id=large_id, selected_section_id="missing-sec")

        # Image-only / scanned PDF raises DocumentUnprocessableForLessonError
        up_scan = client.post(
            "/api/documents/upload",
            files={"file": ("scan.pdf", make_image_only_pdf(), "application/pdf")},
        )
        scan_id = up_scan.json()["document_id"]
        with pytest.raises(DocumentUnprocessableForLessonError):
            builder.build_context(document_id=scan_id)


def test_generate_lesson_persists_in_sqlite_and_prevents_duplicates(test_settings):
    captured_sections = {}

    def builder(prompt: str, _call_idx: int) -> dict:
        return _valid_draft_payload(
            section_id_1=captured_sections.get("s1"),
            section_id_2=captured_sections.get("s2"),
        )

    provider = FakeLessonAIProvider(builder)
    app = create_app(settings=test_settings, ai_provider=provider)
    with TestClient(app) as client:
        up_res = client.post(
            "/api/documents/upload",
            files={"file": ("calculus.pdf", make_toc_pdf(), "application/pdf")},
        )
        doc = up_res.json()
        doc_id = doc["document_id"]
        captured_sections["s1"] = doc["sections"][0]["id"]
        captured_sections["s2"] = doc["sections"][1]["id"]

        req_payload = {
            "document_id": doc_id,
            "learning_preferences": {
                "learning_goal": "Understand derivatives and continuity",
                "target_level": "beginner",
                "pacing": "balanced",
            },
        }
        gen_res = client.post("/api/lessons/generate", json=req_payload)
        assert gen_res.status_code == 201
        lesson = gen_res.json()
        lesson_id = lesson["lesson_id"]

        assert lesson["document_id"] == doc_id
        assert lesson["document_title"] == "Calculus Primer"
        assert lesson["subject"] == "Differential & Integral Calculus"
        assert lesson["generation_metadata"]["provider"] == "mock-ai"
        assert lesson["generation_metadata"]["reused_cached"] is False
        assert len(lesson["topics"]) == 1
        assert lesson["topics"][0]["examples"][0]["is_supplementary_ai_example"] is True
        assert len(provider.calls) == 1

        # Retry identical request: must NOT duplicate or re-call AI
        retry_res = client.post("/api/lessons/generate", json=req_payload)
        assert retry_res.status_code == 200
        retried = retry_res.json()
        assert retried["lesson_id"] == lesson_id
        assert retried["generation_metadata"]["reused_cached"] is True
        assert len(provider.calls) == 1

        # Explicit force_regenerate replaces the existing lesson without creating duplicates
        regen_payload = {**req_payload, "force_regenerate": True}
        regen_res = client.post("/api/lessons/generate", json=regen_payload)
        assert regen_res.status_code == 201
        regen_lesson = regen_res.json()
        assert regen_lesson["lesson_id"] != lesson_id
        assert regen_lesson["generation_metadata"]["reused_cached"] is False
        assert len(provider.calls) == 2

        # Retrieval endpoints return persisted lesson from SQLite (still only 1 lesson, no duplicate)
        get_res = client.get(f"/api/lessons/{regen_lesson['lesson_id']}")
        assert get_res.status_code == 200
        assert get_res.json()["subject"] == lesson["subject"]

        list_res = client.get(f"/api/documents/{doc_id}/lessons")
        assert list_res.status_code == 200
        summaries = list_res.json()
        assert len(summaries) == 1
        assert summaries[0]["lesson_id"] == regen_lesson["lesson_id"]
        assert summaries[0]["topic_count"] == 1

        # Deleting parent document cascades cleanly to lesson_plans in SQLite
        assert client.delete(f"/api/documents/{doc_id}").status_code == 200
        assert client.get(f"/api/lessons/{regen_lesson['lesson_id']}").status_code == 404


def test_rejects_invalid_citations_and_unsafe_markup_and_empty_docs(test_settings):
    mode = {"case": "bad_page"}
    captured_sections = {}

    def builder(_prompt: str, _call_idx: int) -> dict:
        payload = _valid_draft_payload()
        if mode["case"] == "bad_page":
            payload["topics"][0]["learning_objectives"][0]["source_refs"][0]["page_number"] = 99
        elif mode["case"] == "bad_section":
            payload["topics"][0]["source_refs"][0]["section_id"] = "nonexistent-section"
        elif mode["case"] == "mismatched_section_page":
            # Section 2 ("2. Integration") lives on page 3, but citation claims page 1
            payload["topics"][0]["source_refs"][0]["section_id"] = captured_sections["s3"]
            payload["topics"][0]["source_refs"][0]["page_number"] = 1
        elif mode["case"] == "unsafe_script":
            payload["topics"][0]["summary"] = "Read <script>alert(1)</script> carefully."
        return payload

    provider = FakeLessonAIProvider(builder)
    app = create_app(settings=test_settings, ai_provider=provider)
    with TestClient(app) as client:
        up_res = client.post(
            "/api/documents/upload",
            files={"file": ("calculus.pdf", make_toc_pdf(), "application/pdf")},
        )
        uploaded = up_res.json()
        doc_id = uploaded["document_id"]
        captured_sections["s3"] = uploaded["sections"][2]["id"]

        # Out-of-range page citation is rejected (502 ai_invalid_response) & not saved
        res_bad_page = client.post("/api/lessons/generate", json={"document_id": doc_id})
        assert res_bad_page.status_code == 502
        assert res_bad_page.json()["code"] == "ai_invalid_response"
        assert "non-existent page 99" in res_bad_page.json()["detail"]

        # Unknown section citation is rejected
        mode["case"] = "bad_section"
        res_bad_sec = client.post("/api/lessons/generate", json={"document_id": doc_id})
        assert res_bad_sec.status_code == 502
        assert res_bad_sec.json()["code"] == "ai_invalid_response"

        # Valid section_id paired with out-of-section page is rejected
        mode["case"] = "mismatched_section_page"
        res_mismatch = client.post("/api/lessons/generate", json={"document_id": doc_id})
        assert res_mismatch.status_code == 502
        assert res_mismatch.json()["code"] == "ai_invalid_response"

        # Unsafe HTML/script content is rejected by Pydantic safety validation
        mode["case"] = "unsafe_script"
        res_xss = client.post("/api/lessons/generate", json={"document_id": doc_id})
        assert res_xss.status_code == 502
        assert res_xss.json()["code"] == "ai_invalid_response"

        # Confirm zero invalid lessons persisted in SQLite
        assert client.get(f"/api/documents/{doc_id}/lessons").json() == []

        # Scanned PDF returns 422 without calling AI provider
        calls_before = len(provider.calls)
        scan_res = client.post(
            "/api/documents/upload",
            files={"file": ("scan.pdf", make_image_only_pdf(), "application/pdf")},
        )
        scan_id = scan_res.json()["document_id"]
        res_scan = client.post("/api/lessons/generate", json={"document_id": scan_id})
        assert res_scan.status_code == 422
        assert res_scan.json()["code"] == "document_no_selectable_text"
        assert len(provider.calls) == calls_before

        # Missing lesson / missing document return 404
        assert client.get("/api/lessons/missing-lesson").status_code == 404
        assert client.get("/api/documents/missing-doc/lessons").status_code == 404
