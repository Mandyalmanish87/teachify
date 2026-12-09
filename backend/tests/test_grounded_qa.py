"""Tests for Day 5 document-grounded context retrieval, strict citation auditing, and AI routes."""

import json
import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import (
    AIAuthenticationError,
    AIInvalidResponseError,
    AIQuotaExceededError,
    AITimeoutError,
    DocumentUnprocessableForLessonError,
)
from app.main import create_app
from app.providers.base import AIProvider, AIProviderStatus, AIUsageMetadata, StructuredGenerationResult
from tests.conftest import make_image_only_pdf, make_toc_pdf


class FakeGroundedQAProvider(AIProvider):
    """Deterministic AIProvider mock for contextual QA responses and failure modes."""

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
            fallback_models=("gemini-fallback",),
            configured=True,
            available=True,
            status_message="Mock provider healthy.",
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
        self.calls.append({"system_prompt": system_prompt, "user_prompt": user_prompt})
        outcome = self.handler(user_prompt, len(self.calls))
        if isinstance(outcome, Exception):
            raise outcome
        raw_json = outcome if isinstance(outcome, str) else json.dumps(outcome)
        try:
            parsed = response_model.model_validate_json(raw_json)
        except Exception as exc:
            raise AIInvalidResponseError("Mock malformed structured response.") from exc
        return StructuredGenerationResult(
            parsed=parsed,
            raw_text=raw_json,
            usage=AIUsageMetadata(
                provider=self.provider_name,
                model=self.model_name,
                latency_ms=25,
                input_tokens=180,
                output_tokens=95,
                fallback_used=False,
            ),
        )


def _make_long_electronics_pdf() -> bytes:
    """Create a 12-page multi-section PDF with blank and image-only pages to test retrieval."""
    doc = pymupdf.open()
    for p in range(1, 13):
        page = doc.new_page()
        if p == 2:
            # Blank page
            continue
        if p == 4:
            # Image-only page (no selectable text)
            page.draw_rect(pymupdf.Rect(50, 50, 200, 180), color=(0.2, 0.2, 0.2), width=2)
            continue
        if p == 7:
            page.insert_text(
                (72, 72),
                "Section 3.1 Voltage-Divider Bias\n"
                "The voltage divider biasing network sets base voltage Vth using R1 and R2.\n"
                "Vth = Vcc * R2 / (R1 + R2). Rth = R1 || R2.",
            )
        elif p == 8:
            page.insert_text(
                (72, 72),
                "Emitter Stability Derivation Continuation\n"
                "Applying KVL to the base-emitter loop: IB = (Vth - Vbe) / (Rth + (beta + 1)*RE).",
            )
        else:
            page.insert_text(
                (72, 72),
                f"Page {p}: General Semiconductor Review\nOverview of diodes and rectifier efficiency.",
            )

    doc.set_metadata({"title": "Transistor Circuit Handbook", "author": "Prof. Shockley"})
    doc.set_toc(
        [
            [1, "1. Diode Review", 1],
            [1, "3.1 Voltage-Divider Bias", 7],
            [1, "4. Small-Signal Models", 10],
        ]
    )
    data = doc.tobytes()
    doc.close()
    return data


def test_question_context_retrieval_ranks_relevant_and_adjacent_pages_respecting_budget(test_settings):
    app = create_app(settings=test_settings, ai_provider=FakeGroundedQAProvider(lambda *_: {}))
    with TestClient(app) as client:
        res = client.post(
            "/api/documents/upload",
            files={"file": ("transistors.pdf", _make_long_electronics_pdf(), "application/pdf")},
        )
        assert res.status_code == 201
        doc_id = res.json()["document_id"]

        # Context preview diagnostic for phrase "voltage divider bias"
        preview = client.get(
            f"/api/ai/context?document_id={doc_id}&q=voltage%20divider%20bias%20Vth"
        )
        assert preview.status_code == 200
        diag = preview.json()["diagnostics"]
        assert diag["has_relevant_matches"] is True
        assert 7 in diag["pages_retrieved"]
        assert 8 in diag["pages_retrieved"]  # adjacent continuation page included
        assert 2 in diag["empty_pages_skipped"]
        assert 4 in diag["ocr_needed_pages_skipped"]
        assert 2 not in diag["pages_retrieved"]
        assert 4 not in diag["pages_retrieved"]

        # Unrelated question returns honest zero matches without dumping unrelated pages
        unrelated = client.get(
            f"/api/ai/context?document_id={doc_id}&q=medieval%20cathedral%20architecture"
        ).json()
        assert unrelated["diagnostics"]["has_relevant_matches"] is False
        assert unrelated["diagnostics"]["pages_retrieved"] == []


def test_grounded_qa_endpoint_cites_pages_separates_guidance_and_handles_insufficient_source(test_settings):
    provider = FakeGroundedQAProvider(
        lambda prompt, _n: {
            "grounding_status": "grounded",
            "main_explanation": "Voltage-divider bias uses R1 and R2 to compute Thevenin Vth before solving base current.",
            "supplementary_explanation": "Think of R1 and R2 as a stiff voltage reference before the transistor loads it.",
            "document_evidence_summary": "Page 7 defines Vth and Rth; page 8 derives IB with RE.",
            "key_concepts": [
                {
                    "term": "Thevenin Equivalent Bias",
                    "definition_from_pdf": "R1 and R2 reduce to Vth and Rth at the base node.",
                    "explanation": "Simplifies transistor DC loop KVL.",
                    "source_refs": [{"page_number": 7, "section_id": None, "quote_snippet": "Vth = Vcc * R2"}],
                }
            ],
            "equations": [
                {
                    "label": "Thevenin Voltage",
                    "latex": "V_{TH} = V_{CC} R_2 / (R_1 + R_2)",
                    "meaning": "Open-circuit base bias voltage.",
                    "source_refs": [{"page_number": 7, "section_id": None, "quote_snippet": ""}],
                }
            ],
            "examples": [],
            "source_refs": [
                {"page_number": 7, "section_id": None, "quote_snippet": ""},
                {"page_number": 8, "section_id": None, "quote_snippet": ""},
            ],
            "follow_up_suggestions": ["How does RE affect Q-point stability?"],
        }
    )
    app = create_app(settings=test_settings, ai_provider=provider)
    with TestClient(app) as client:
        status_res = client.get("/api/ai/status").json()
        assert status_res["provider"] == "mock-gemini"
        assert status_res["available"] is True

        doc_id = client.post(
            "/api/documents/upload",
            files={"file": ("transistors.pdf", _make_long_electronics_pdf(), "application/pdf")},
        ).json()["document_id"]

        ask_res = client.post(
            "/api/ai/ask",
            json={
                "document_id": doc_id,
                "question": "How does voltage divider bias calculate Vth and IB?",
                "conversation_history": [
                    {"role": "user", "content": "We are studying BJT biasing."},
                    {"role": "assistant", "content": "Ready to walk through bias equations."},
                ],
            },
        )
        assert ask_res.status_code == 200
        data = ask_res.json()
        assert data["grounding_status"] == "grounded"
        assert "Thevenin Vth" in data["main_explanation"]
        assert "stiff voltage reference" in data["supplementary_explanation"]
        assert {r["page_number"] for r in data["source_refs"]} == {7, 8}
        assert len(data["equations"]) == 1
        assert len(provider.calls) == 1
        assert "RECENT_CONVERSATION_CONTEXT" in provider.calls[0]["user_prompt"]

        # Unrelated question skips AI call and admits insufficient source honestly
        unsup_res = client.post(
            "/api/ai/ask",
            json={
                "document_id": doc_id,
                "question": "Explain Roman aqueduct concrete chemistry.",
            },
        )
        assert unsup_res.status_code == 200
        unsup = unsup_res.json()
        assert unsup["grounding_status"] == "insufficient_source"
        assert unsup["source_refs"] == []
        assert "No relevant material" in unsup["main_explanation"]
        assert len(provider.calls) == 1  # Zero wasted LLM calls when nothing matched


def test_grounded_qa_rejects_fabricated_citations_xss_and_propagates_provider_errors(test_settings):
    # 1. Fabricated citation (cites page 11 when only pages 1,2,3 exist or page wasn't retrieved)
    bad_citation_provider = FakeGroundedQAProvider(
        lambda *_: {
            "grounding_status": "grounded",
            "main_explanation": "Derivatives appear on page 3.",
            "source_refs": [{"page_number": 99, "section_id": None, "quote_snippet": ""}],
        }
    )
    app1 = create_app(settings=test_settings, ai_provider=bad_citation_provider)
    with TestClient(app1) as client1:
        doc_id = client1.post(
            "/api/documents/upload",
            files={"file": ("calc.pdf", make_toc_pdf(), "application/pdf")},
        ).json()["document_id"]

        res_bad = client1.post(
            "/api/ai/ask",
            json={"document_id": doc_id, "question": "Explain derivatives"},
        )
        assert res_bad.status_code == 502
        assert res_bad.json()["code"] == "ai_invalid_response"

    # 2. Unsafe HTML/script rejected strictly
    xss_provider = FakeGroundedQAProvider(
        lambda *_: {
            "grounding_status": "grounded",
            "main_explanation": "<script>alert('xss')</script> Derivatives measure slope.",
            "source_refs": [{"page_number": 1, "section_id": None, "quote_snippet": ""}],
        }
    )
    app2 = create_app(settings=test_settings, ai_provider=xss_provider)
    with TestClient(app2) as client2:
        doc_id = client2.post(
            "/api/documents/upload",
            files={"file": ("calc.pdf", make_toc_pdf(), "application/pdf")},
        ).json()["document_id"]
        res_xss = client2.post(
            "/api/ai/ask",
            json={"document_id": doc_id, "question": "Explain derivatives"},
        )
        assert res_xss.status_code == 502
        assert res_xss.json()["code"] == "ai_invalid_response"

    # 3. Timeout, Quota, Authentication errors propagate with structured HTTP codes
    for exc, expected_status, expected_code in [
        (AITimeoutError("Request timed out."), 504, "ai_timeout"),
        (AIQuotaExceededError("Rate limit reached."), 429, "ai_quota_exceeded"),
        (AIAuthenticationError("Invalid API key."), 502, "ai_authentication_failed"),
    ]:
        err_provider = FakeGroundedQAProvider(lambda *_a, e=exc: e)
        err_app = create_app(settings=test_settings, ai_provider=err_provider)
        with TestClient(err_app) as client_err:
            doc_id = client_err.post(
                "/api/documents/upload",
                files={"file": ("calc.pdf", make_toc_pdf(), "application/pdf")},
            ).json()["document_id"]
            res = client_err.post(
                "/api/ai/ask",
                json={"document_id": doc_id, "question": "Explain derivatives"},
            )
            assert res.status_code == expected_status
            assert res.json()["code"] == expected_code

    # 4. Scanned image-only PDF returns honest unprocessable 422 before calling provider
    with TestClient(app1) as client_scan:
        scan_id = client_scan.post(
            "/api/documents/upload",
            files={"file": ("scan.pdf", make_image_only_pdf(), "application/pdf")},
        ).json()["document_id"]
        res_scan = client_scan.post(
            "/api/ai/ask",
            json={"document_id": scan_id, "question": "Explain derivatives"},
        )
        assert res_scan.status_code == 422
        assert res_scan.json()["code"] == "document_no_selectable_text"


def test_word_boundary_retrieval_blocks_substring_false_positives_and_aggregates_nested_citations(
    test_settings,
):
    nested_only_provider = FakeGroundedQAProvider(
        lambda *_: {
            "grounding_status": "grounded",
            "main_explanation": "Voltage-divider bias calculates Thevenin Vth across R2.",
            "key_concepts": [
                {
                    "term": "Vth Divider",
                    "definition_from_pdf": "Vth = Vcc * R2 / (R1 + R2)",
                    "explanation": "",
                    "source_refs": [{"page_number": 7, "section_id": None, "quote_snippet": ""}],
                }
            ],
            "equations": [],
            "examples": [],
            "source_refs": [],
        }
    )
    doc_with_assuming = pymupdf.open()
    p1 = doc_with_assuming.new_page()
    p1.insert_text((72, 72), "Assuming silicon VBE = 0.7 V, determine divider bias.")
    for _ in range(5):
        doc_with_assuming.new_page()
    p7 = doc_with_assuming.new_page()
    p7.insert_text((72, 72), "Voltage-divider bias Vth = Vcc * R2 / (R1 + R2).")
    pdf_bytes = doc_with_assuming.tobytes()
    doc_with_assuming.close()

    app = create_app(settings=test_settings, ai_provider=nested_only_provider)
    with TestClient(app) as client:
        doc_id = client.post(
            "/api/documents/upload",
            files={"file": ("bjt_sample.pdf", pdf_bytes, "application/pdf")},
        ).json()["document_id"]

        # "ming" must NOT falsely match "Assuming" on page 1.
        ming = client.get(
            f"/api/ai/context?document_id={doc_id}&q=Ming%20Dynasty%20agricultural%20reforms"
        ).json()
        assert ming["diagnostics"]["has_relevant_matches"] is False
        assert ming["diagnostics"]["matched_keywords"] == []

        # Empty top-level source_refs promotes nested concept citations cleanly.
        ans = client.post(
            "/api/ai/ask",
            json={"document_id": doc_id, "question": "How is voltage divider Vth found?"},
        )
        assert ans.status_code == 200
        payload = ans.json()
        assert payload["grounding_status"] == "grounded"
        assert [r["page_number"] for r in payload["source_refs"]] == [7]
