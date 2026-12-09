"""Comprehensive Day 9 tests: paragraph indexing, Unicode/KG hybrid retrieval, claim verification, and API compatibility."""

import json
import sqlite3
import pymupdf
from fastapi.testclient import TestClient

from app.db.database import get_connection
from app.db.document_repository import DocumentRepository
from app.db.evidence_repository import EvidenceRepository
from app.db.knowledge_repository import KnowledgeRepository
from app.main import create_app
from app.models.document import DocumentPage
from app.models.knowledge import (
    DocumentKnowledgeResponse,
    DocumentOverview,
    KnowledgeChapter,
    KnowledgeConcept,
    KnowledgeEquation,
    KnowledgeTopic,
    KnowledgeVariable,
)
from app.providers.base import (
    AIProvider,
    AIProviderStatus,
    AIUsageMetadata,
    StructuredGenerationResult,
)
from app.services.evidence_indexer import build_page_evidence_units
from app.services.pdf_extractor import CURRENT_EXTRACTOR_VERSION


class FakeDay9AIProvider(AIProvider):
    """Deterministic mock provider inspecting prompts and returning scripted outcomes."""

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
                latency_ms=15,
                input_tokens=200,
                output_tokens=110,
                fallback_used=False,
            ),
        )


def _make_unicode_bjt_pdf() -> bytes:
    """Create a realistic multi-page PDF with Mathematical Italic Unicode symbols & TOC."""
    doc = pymupdf.open()

    p1 = doc.new_page()
    p1.insert_text(
        (72, 72),
        "Part 1 - Fixed Bias Fundamentals\n\n"
        "- Beta means the dc current gain hFE.\n"
        "Collector current obeys IC = beta * IB in the active region.\n\n"
        "- Fixed bias uses a single base resistor RB connected to VCC.",
    )

    p2 = doc.new_page()
    p2.insert_text(
        (72, 72),
        "Part 2 - Voltage-Divider Bias\n\n"
        "Voltage-divider bias uses R1 and R2 at the base node.\n"
        "Thevenin voltage VTH = VCC * R2 / (R1 + R2) and RTH = R1 || R2.\n\n"
        "Step 1: Reduce R1 and R2 to VTH and RTH.\n"
        "Step 2: Apply emitter stabilization via RE so ICQ is stable against beta.",
    )

    p3 = doc.new_page()
    p3.insert_text(
        (72, 72),
        "Worked Approximate Analysis\n\n"
        "The approximate method ignores IB only when (beta + 1)RE >= 10 RTH.\n"
        "Otherwise error grows rapidly when divider resistors are large.\n\n"
        "Example V1: VCC = 18 V, R1 = 39 kOhm, R2 = 8.2 kOhm, RE = 1 kOhm.",
    )

    p4 = doc.new_page()
    # Unstructured sparse page with short text & large whitespace block
    p4.insert_text((72, 72), "Appendix Symbols Summary without explicit paragraph breaks.")

    doc.set_toc(
        [
            [1, "1. Fixed Bias Fundamentals", 1],
            [1, "2. Voltage-Divider Bias", 2],
            [1, "3. Approximate Analysis Limits", 3],
        ]
    )
    data = doc.tobytes()
    doc.close()
    return data


def _seed_day6_knowledge(test_settings, doc_id: str) -> None:
    db_path = test_settings.resolve_database_path()
    k_repo = KnowledgeRepository(db_path)
    knowledge = DocumentKnowledgeResponse(
        overview=DocumentOverview(
            document_id=doc_id,
            title="BJT Biasing Notes",
            subject="Analog Electronics",
            document_type="textbook",
            short_description="Bias configurations.",
            total_pages=4,
            chapter_count=1,
            topic_count=1,
            concept_count=1,
            equation_count=1,
            dependency_count=0,
            structural_authority="toc",
            understanding_status="completed",
            understanding_version="1.0",
            extractor_version=CURRENT_EXTRACTOR_VERSION,
            provider="mock",
            model="mock",
        ),
        chapters=[
            KnowledgeChapter(
                id="ch_bjt",
                title="BJT Fundamentals",
                description="Current relationships.",
                order_index=0,
                start_page=1,
                end_page=2,
                source_type="toc",
                topics=[
                    KnowledgeTopic(
                        id="top_gain",
                        title="Active Current Gain",
                        description="Relates collector current to base current via beta.",
                        chapter_id="ch_bjt",
                        start_page=1,
                        end_page=1,
                        order_index=0,
                        source_type="toc",
                        source_pages=[1],
                        learning_objectives=["State the active-region current law"],
                        key_concepts=[
                            KnowledgeConcept(
                                id="con_beta",
                                name="DC Current Gain Beta",
                                definition="Ratio of collector current IC to base current IB.",
                                explanation="",
                                topic_id="top_gain",
                                source_pages=[1],
                                importance="core",
                            )
                        ],
                        equations=[
                            KnowledgeEquation(
                                id="eq_ic_beta_ib",
                                name="Collector-Base Current Law",
                                latex=r"I_C = \beta I_B",
                                description="Active-mode collector current proportionally follows base current.",
                                variables=[
                                    KnowledgeVariable(
                                        symbol="I_C",
                                        name="Collector current",
                                        meaning="Current entering collector terminal",
                                        unit="mA",
                                    ),
                                    KnowledgeVariable(
                                        symbol="I_B",
                                        name="Base current",
                                        meaning="Current entering base terminal",
                                        unit="uA",
                                    ),
                                ],
                                topic_id="top_gain",
                                source_pages=[1],
                            )
                        ],
                    )
                ],
            )
        ],
        prerequisites=[],
    )
    k_repo.save_knowledge_structure(knowledge)


def test_evidence_extraction_offsets_unicode_stability_persistence_and_reindex(test_settings):
    app = create_app(settings=test_settings, ai_provider=FakeDay9AIProvider(lambda *_: {}))
    with TestClient(app) as client:
        upload = client.post(
            "/api/documents/upload",
            files={"file": ("bjt_unicode.pdf", _make_unicode_bjt_pdf(), "application/pdf")},
        )
        assert upload.status_code == 201
        doc_id = upload.json()["document_id"]

        ev_res = client.get(f"/api/documents/{doc_id}/evidence")
        assert ev_res.status_code == 200
        ev_payload = ev_res.json()
        units = ev_payload["units"]
        assert len(units) >= 6

        doc_detail = client.get(f"/api/documents/{doc_id}").json()
        page_texts = {p["page_number"]: p["text"] for p in doc_detail["pages"]}

        # Exact slice & math/symbol preservation invariant across PDF pages
        for u in units:
            raw_page_text = page_texts[u["page_number"]]
            assert raw_page_text[u["start_offset"] : u["end_offset"]] == u["text"]

        assert any("IC = beta * IB" in u["text"] and "hFE" in u["text"] for u in units)
        assert any("R1 || R2" in u["text"] for u in units)

        # Direct Plane-1 Mathematical Italic & Greek Unicode preservation check
        unicode_page = DocumentPage(
            page_number=1,
            text="• 𝛽 means the dc current gain ℎ𝐹𝐸.\n\n𝐼𝐶= 𝛽𝐼𝐵 and 𝑅1 ∥ 𝑅2.",
            char_count=55,
            word_count=10,
            has_meaningful_text=True,
            needs_ocr=False,
        )
        unicode_units = build_page_evidence_units(
            document_id=doc_id,
            page=unicode_page,
            sections=[],
            extraction_version="2.0",
        )
        assert len(unicode_units) == 2
        assert unicode_units[0].text == "• 𝛽 means the dc current gain ℎ𝐹𝐸."
        assert unicode_units[1].text == "𝐼𝐶= 𝛽𝐼𝐵 and 𝑅1 ∥ 𝑅2."
        for u in unicode_units:
            assert unicode_page.text[u.start_offset : u.end_offset] == u.text

        # Evidence IDs remain deterministic & persisted across fresh EvidenceRepository instance (restart simulation)
        db_path = test_settings.resolve_database_path()
        fresh_doc_repo = DocumentRepository(db_path)
        fresh_ev_repo = EvidenceRepository(db_path)
        doc_obj = fresh_doc_repo.get_document(doc_id)
        assert doc_obj is not None

        first_ids = [u["evidence_id"] for u in units]
        reloaded_units, info = fresh_ev_repo.ensure_indexed(doc_obj)
        assert info.reused_cached is True
        assert [u.evidence_id for u in reloaded_units] == first_ids

        # Simulated extraction version upgrade atomically invalidates old evidence IDs & writes new versioned IDs
        with get_connection(db_path) as conn:
            conn.execute(
                "UPDATE documents SET extractor_version = '2.5' WHERE id = ?",
                (doc_id,),
            )
        upgraded_doc = fresh_doc_repo.get_document(doc_id)
        assert upgraded_doc is not None
        upgraded_units, upgraded_info = fresh_ev_repo.ensure_indexed(upgraded_doc)
        assert upgraded_info.reused_cached is False
        assert upgraded_info.extraction_version == "2.5"
        assert set(u.evidence_id for u in upgraded_units).isdisjoint(set(first_ids))

        # No orphan stale rows remain from version 2.0
        with sqlite3.connect(str(db_path)) as raw_conn:
            old_count = raw_conn.execute(
                "SELECT COUNT(*) FROM document_evidence_units WHERE document_id = ? AND extraction_version = '2.0'",
                (doc_id,),
            ).fetchone()[0]
        assert old_count == 0

        # Cascade deletion cleans up all evidence units & state
        del_res = client.delete(f"/api/documents/{doc_id}")
        assert del_res.status_code == 200
        assert fresh_ev_repo.get_index_info(doc_id) is None


def test_hybrid_retrieval_kg_assistance_lesson_balance_and_budget(test_settings):
    app = create_app(settings=test_settings, ai_provider=FakeDay9AIProvider(lambda *_: {}))
    with TestClient(app) as client:
        doc_id = client.post(
            "/api/documents/upload",
            files={"file": ("bjt_unicode.pdf", _make_unicode_bjt_pdf(), "application/pdf")},
        ).json()["document_id"]
        _seed_day6_knowledge(test_settings, doc_id)

        # 1. Knowledge Graph + Unicode equation symbol query: "I_C = βI_B" resolves Page 1 even with LaTeX formatting
        ctx_eq = client.get(
            f"/api/ai/context?document_id={doc_id}&q=I_C%20%3D%20%CE%B2I_B"
        ).json()
        assert ctx_eq["diagnostics"]["has_relevant_matches"] is True
        assert 1 in ctx_eq["diagnostics"]["pages_retrieved"]
        assert any("Current" in k for k in ctx_eq["diagnostics"]["knowledge_matches"])

        # 2. Do NOT over-prioritize active lesson (p.1 Fixed Bias) when student explicitly asks about Voltage-Divider Bias (p.2)
        builder = app.state.grounded_qa_service.context_builder
        cross_ctx = builder.build_question_context(
            document_id=doc_id,
            question="How does voltage-divider bias compute VTH and stabilize ICQ?",
            priority_pages=[1],
        )
        assert cross_ctx.has_relevant_matches is True
        highest_scored = max(cross_ctx.evidence_items, key=lambda x: x.score)
        assert highest_scored.unit.page_number == 2

        # 3. Referential follow-up query ("Show the second step of that previous method") resolves cleanly via history
        followup_ctx = builder.build_question_context(
            document_id=doc_id,
            question="Show the second step of that previous method.",
            conversation_history=[
                ("user", "Explain voltage-divider bias."),
                ("assistant", "Step 1: Reduce R1 and R2. Step 2: Emitter resistor RE stabilizes ICQ."),
            ],
            priority_pages=[2],
        )
        assert followup_ctx.has_relevant_matches is True
        assert 2 in followup_ctx.page_numbers

        # 4. Context budget truncation works deterministically without crashing
        tight_ctx = builder.build_question_context(
            document_id=doc_id,
            question="voltage divider fixed bias approximate beta",
            max_chars=180,
            max_pages=1,
            max_evidence_units=1,
        )
        assert len(tight_ctx.evidence_items) == 1
        assert tight_ctx.truncated is True

        # 5. Unrelated question receives zero matches & zero KG fabrications
        unrelated = client.get(
            f"/api/ai/context?document_id={doc_id}&q=Byzantine%20silk%20tax%20edicts"
        ).json()
        assert unrelated["diagnostics"]["has_relevant_matches"] is False
        assert unrelated["diagnostics"]["retrieved_evidence"] == []


def test_claim_verification_retry_downgrade_confidence_states_and_day5_day8_compat(test_settings):
    call_log: list[str] = []

    def verifier_handler(system_prompt: str, user_prompt: str, call_num: int):
        call_log.append(system_prompt)
        all_ev_ids = [
            tok.strip("[]|,")
            for tok in user_prompt.replace(",", " ").split()
            if tok.strip("[]|,").startswith("ev_p")
        ]
        ev_p2 = next((eid for eid in all_ev_ids if eid.startswith("ev_p2_")), all_ev_ids[0] if all_ev_ids else "ev_missing")
        ev_p3 = next((eid for eid in all_ev_ids if eid.startswith("ev_p3_")), ev_p2)

        # Scenario A: first attempt returns a bogus evidence_id -> triggers single corrective retry
        if "TEST_INVALID_THEN_STRIP" in user_prompt:
            # Persistently cite one valid evidence_id + one hallucinated ID across both attempt 1 and retry
            return {
                "grounding_status": "grounded",
                "evidence_status": "strong_support",
                "main_explanation": "Voltage-divider bias uses R1 and R2; however, a bogus claim was made.",
                "claims": [
                    {
                        "claim_text": "Voltage-divider bias uses R1 and R2 at the base to compute VTH.",
                        "support_type": "direct_pdf",
                        "evidence_ids": [ev_p2],
                    },
                    {
                        "claim_text": "Voltage-divider efficiency triples above 940 MHz bandwidth.",
                        "support_type": "direct_pdf",
                        "evidence_ids": ["ev_fake_nonexistent_999"],
                    },
                ],
                "source_refs": [{"page_number": 2, "section_id": None, "evidence_id": ev_p2}],
            }

        # Scenario B: Claim makes unrelated numerical claim on valid passage -> correspondence check downgrades cleanly
        if "TEST_CORRESPONDENCE_MISMATCH" in user_prompt:
            return {
                "grounding_status": "grounded",
                "evidence_status": "strong_support",
                "main_explanation": "The approximate method depends on divider stiffness.",
                "claims": [
                    {
                        "claim_text": "The approximate method ignores IB when (beta+1)RE >= 10 RTH.",
                        "support_type": "direct_pdf",
                        "evidence_ids": [ev_p3],
                    },
                    {
                        "claim_text": "Microwave GaAs FET substrates exhibit 4750 dB thermal drift at 912 Kelvin.",
                        "support_type": "direct_pdf",
                        "evidence_ids": [ev_p3],
                    },
                    {
                        "claim_text": "This limitation reflects an intuitive rule of thumb in amplifier design.",
                        "support_type": "supplementary",
                        "evidence_ids": [],
                        "supplementary_note": "Added teacher context beyond verbatim PDF.",
                    },
                ],
                "source_refs": [{"page_number": 3, "section_id": None, "evidence_id": ev_p3}],
            }

        # Scenario C: Supplementary-only explanation without direct PDF claims
        if "TEST_SUPPLEMENTARY_ONLY" in user_prompt:
            return {
                "grounding_status": "partially_grounded",
                "evidence_status": "supplementary",
                "main_explanation": "Thermionic analogies help intuition even though the PDF defines symbols tersely.",
                "supplementary_explanation": "General amplifier intuition outside PDF scope.",
                "claims": [
                    {
                        "claim_text": "Consider fluid pressure analogies for base-emitter resistance intuition.",
                        "support_type": "supplementary",
                        "evidence_ids": [],
                    }
                ],
                "source_refs": [{"page_number": 1, "section_id": None}],
            }

        # Normal valid Day 9 claim-grounded response
        return {
            "grounding_status": "grounded",
            "evidence_status": "strong_support",
            "main_explanation": "Voltage-divider bias uses R1 and R2 to set VTH and RTH cleanly.",
            "claims": [
                {
                    "claim_text": "Voltage-divider bias uses R1 and R2 at the base node to establish VTH and RTH.",
                    "support_type": "direct_pdf",
                    "evidence_ids": [ev_p2],
                }
            ],
            "source_refs": [{"page_number": 2, "section_id": None, "evidence_id": ev_p2}],
        }

    provider = FakeDay9AIProvider(verifier_handler)
    app = create_app(settings=test_settings, ai_provider=provider)
    with TestClient(app) as client:
        doc_id = client.post(
            "/api/documents/upload",
            files={"file": ("bjt_unicode.pdf", _make_unicode_bjt_pdf(), "application/pdf")},
        ).json()["document_id"]

        # 1. Invalid evidence_id triggers 1 retry, removes fake ID, marks claim insufficient_source, sets partial_support
        res_a = client.post(
            "/api/ai/ask",
            json={
                "document_id": doc_id,
                "question": "Explain voltage-divider bias TEST_INVALID_THEN_STRIP",
            },
        )
        assert res_a.status_code == 200
        data_a = res_a.json()
        assert len(provider.calls) == 2  # Original attempt + 1 corrective retry
        assert "CITATION VALIDATION CORRECTION" in provider.calls[1]["system_prompt"]
        assert data_a["evidence_status"] == "partial_support"
        assert data_a["grounding_status"] == "partially_grounded"
        bad_claim = data_a["claims"][1]
        assert bad_claim["support_type"] == "insufficient_source"
        assert bad_claim["evidence_ids"] == []
        assert bad_claim["citations"] == []
        assert "invalid or unverified" in bad_claim["warning"].lower()

        # 2. Correspondence mismatch & supplementary distinction without fake percentage
        res_b = client.post(
            "/api/ai/ask",
            json={
                "document_id": doc_id,
                "question": "Explain approximate method limits TEST_CORRESPONDENCE_MISMATCH",
            },
        )
        assert res_b.status_code == 200
        data_b = res_b.json()
        assert data_b["evidence_status"] == "partial_support"
        assert data_b["claims"][0]["support_type"] == "direct_pdf"
        assert data_b["claims"][1]["support_type"] in ("inferred_from_pdf", "insufficient_source")
        assert data_b["claims"][2]["support_type"] == "supplementary"
        assert "%" not in data_b["evidence_status_explanation"]

        # 3. Supplementary-only response clears misleading citations cleanly
        res_c = client.post(
            "/api/ai/ask",
            json={
                "document_id": doc_id,
                "question": "Explain beta TEST_SUPPLEMENTARY_ONLY",
            },
        )
        assert res_c.status_code == 200
        assert res_c.json()["evidence_status"] == "supplementary"

        # 4. Day 8 Persistent Conversation stores claims & evidence_status across restart!
        conv_res = client.post(
            "/api/conversations",
            json={"document_id": doc_id, "teaching_mode": "step_by_step"},
        )
        assert conv_res.status_code == 201
        conv_id = conv_res.json()["id"]
        turn = client.post(
            f"/api/conversations/{conv_id}/messages",
            json={"content": "Explain voltage-divider bias VTH and RTH"},
        )
        assert turn.status_code == 200
        turn_body = turn.json()
        assert turn_body["assistant_message"]["structured_response"]["evidence_status"] == "strong_support"
        assert len(turn_body["assistant_message"]["structured_response"]["claims"]) == 1
        assert turn_body["assistant_message"]["citations"][0]["evidence_id"].startswith("ev_p")

    # Simulate backend restart with fresh FastAPI app reading the same SQLite DB
    app_restarted = create_app(settings=test_settings, ai_provider=provider)
    with TestClient(app_restarted) as client_restarted:
        reloaded = client_restarted.get(f"/api/conversations/{conv_id}")
        assert reloaded.status_code == 200
        msgs = reloaded.json()["messages"]
        assert len(msgs) == 2
        assert msgs[1]["structured_response"]["evidence_status"] == "strong_support"
        assert len(msgs[1]["structured_response"]["claims"][0]["citations"]) == 1
