"""Automated tests for Day 16 Complete Quiz Engine, Security, Grading, Timer & Analytics."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.db.database import get_connection, init_db
from app.main import create_app
from app.providers.base import AIProvider, AIUsageMetadata, StructuredGenerationResult
from app.services.quiz_service import _DraftAIWrittenEvaluation, _DraftQuizBatch


def _seed_bjt_document(db_path: Path) -> str:
    init_db(db_path)
    doc_id = "doc_day16_bjt"
    now = "2026-12-10T01:00:00+00:00"
    page_texts = [
        (
            1,
            "Voltage-divider biasing stabilizes the transistor Q-point by reducing dependence on current gain beta. "
            "With R1 = 39 kOhm, R2 = 8.2 kOhm, VCC = 18 V, RE = 1 kOhm, RC = 2.2 kOhm, VBE = 0.7 V.",
        ),
        (
            2,
            "Open-circuit Thevenin voltage is VTH = VCC * R2 / (R1 + R2) = 18 * 8.2 / 47.2 = 3.13 V. "
            "Equivalent resistance RTH = R1 || R2 = 6.78 kOhm. Base current IB = (VTH - VBE) / (RTH + (beta + 1) RE). "
            "Collector current IC is approximately 2.43 mA when ignoring IB under the stiff divider condition.",
        ),
        (
            3,
            "Steps for exact Thevenin analysis: 1) Disconnect transistor base. 2) Compute VTH and RTH. "
            "3) Apply KVL around the base-emitter loop to solve IB. 4) Multiply by beta to obtain IC and find VCE.",
        ),
    ]
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO documents (
                id, filename, stored_path, file_size_bytes, sha256,
                page_count, extracted_characters, has_selectable_text,
                extraction_status, extractor_version, created_at
            ) VALUES (?, 'BJT_Biasing_Test.pdf', 'uploads/bjt16.pdf', 2048, 'sha16', 3, 900, 1, 'completed', '2.0', ?)
            """,
            (doc_id, now),
        )
        for p_num, txt in page_texts:
            conn.execute(
                """
                INSERT INTO document_pages (document_id, page_number, text, char_count, word_count, has_meaningful_text, needs_ocr)
                VALUES (?, ?, ?, ?, ?, 1, 0)
                """,
                (doc_id, p_num, txt, len(txt), len(txt.split())),
            )
        conn.execute(
            """
            INSERT INTO document_sections (id, document_id, order_index, title, level, page_start, page_end, source, excerpt)
            VALUES (?, ?, 0, 'Voltage-Divider Bias Analysis', 1, 1, 3, 'toc', 'Stabilizes transistor Q-point')
            """,
            (f"{doc_id}:sec:0", doc_id),
        )
    return doc_id


class _FakeQuizAIProvider(AIProvider):
    """Returns structured drafts covering all 9 types + deliberate duplicate & bad-citation tests."""

    def __init__(self, *, inject_defects_in_batch1: bool = False) -> None:
        self.calls: int = 0
        self.inject_defects = inject_defects_in_batch1

    @property
    def provider_name(self) -> str:
        return "mock_gemini"

    @property
    def model_name(self) -> str:
        return "mock-flash"

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[Any],
        temperature: float = 0.2,
        max_output_tokens: int | None = None,
    ) -> StructuredGenerationResult[Any]:
        self.calls += 1

        if response_model is _DraftAIWrittenEvaluation:
            parsed = _DraftAIWrittenEvaluation(
                is_correct=True,
                is_partial=False,
                score_fraction=1.0,
                feedback="Accurate explanation mentioning base divider stiffness and emitter feedback.",
            )
            return StructuredGenerationResult(
                parsed=parsed,
                raw_text=parsed.model_dump_json(),
                usage=AIUsageMetadata(provider="mock_gemini", model="mock-flash", latency_ms=25),
            )

        all_nine: list[dict[str, Any]] = [
            {
                "question_type": "single_choice",
                "difficulty": "easy",
                "points": 1.0,
                "prompt": "Why does voltage-divider bias stabilize the Q-point better than fixed bias?",
                "topic_title": "Q-Point Stability",
                "options": [
                    {"id": "opt_a", "text": "Base voltage is held nearly constant despite beta shifts"},
                    {"id": "opt_b", "text": "It removes the collector resistor RC completely"},
                    {"id": "opt_c", "text": "VBE becomes negative under active bias"},
                ],
                "correct_option_id": "opt_a",
                "hint": "Think about what R1, R2, and RE do to base-emitter variations.",
                "explanation_summary": "The divider establishes VTH independent of beta while RE provides negative feedback.",
                "reasoning_steps": ["R1 and R2 fix base potential when divider current exceeds IB."],
                "common_misconception": "Assuming beta multiplies R2 directly without emitter resistance.",
                "key_takeaway": "Stiff divider plus RE stabilizes IC.",
                "source_refs": [{"page_number": 1, "quote_snippet": "stabilizes the transistor Q-point"}],
            },
            {
                "question_type": "multiple_choice",
                "difficulty": "medium",
                "points": 2.0,
                "prompt": "Which circuit parameters directly affect VTH in the open-circuit base divider?",
                "topic_title": "Thevenin Reduction",
                "options": [
                    {"id": "opt_a", "text": "Supply voltage VCC"},
                    {"id": "opt_b", "text": "Bottom resistor R2"},
                    {"id": "opt_c", "text": "Collector resistor RC"},
                ],
                "correct_option_ids": ["opt_a", "opt_b"],
                "hint": "Recall VTH = VCC * R2 / (R1 + R2).",
                "explanation_summary": "Open-circuit Thevenin voltage depends on VCC, R1, and R2 only.",
                "reasoning_steps": ["Disconnect the base terminal, leaving only VCC, R1, and R2."],
                "source_refs": [{"page_number": 2, "quote_snippet": "VTH = VCC * R2 / (R1 + R2)"}],
            },
            {
                "question_type": "true_false",
                "difficulty": "easy",
                "points": 1.0,
                "prompt": "In exact analysis, RTH equals the series sum R1 + R2.",
                "topic_title": "Thevenin Reduction",
                "correct_bool": False,
                "hint": "How do R1 and R2 connect when VCC is shorted to ground?",
                "explanation_summary": "False. Looking into the divider with VCC zeroed places R1 in parallel with R2.",
                "reasoning_steps": ["Zeroing the DC source shorts VCC node to ground, making RTH = R1 || R2."],
                "source_refs": [{"page_number": 2, "quote_snippet": "RTH = R1 || R2"}],
            },
            {
                "question_type": "numerical",
                "difficulty": "medium",
                "points": 2.0,
                "prompt": "Calculate the approximate collector current IC ignoring IB for VTH = 3.13 V and RE = 1 kOhm.",
                "prompt_latex": "V_{TH} = 3.13\\,\\mathrm{V},\\; V_{BE} = 0.7\\,\\mathrm{V},\\; R_E = 1\\,\\mathrm{k\\Omega}",
                "topic_title": "Divider Bias Calculations",
                "expected_value": 2.43,
                "tolerance": 5.0,
                "tolerance_type": "percent",
                "expected_unit": "mA",
                "accepted_units": ["mA", "A", "uA"],
                "hint": "First subtract VBE = 0.7 V from VTH, then divide by RE.",
                "explanation_summary": "VE = 3.13 - 0.7 = 2.43 V, yielding IE = 2.43 V / 1 kOhm = 2.43 mA ≈ IC.",
                "reasoning_steps": ["VE = VTH - 0.7 V = 2.43 V.", "IE = VE / RE = 2.43 mA ≈ IC."],
                "source_refs": [{"page_number": 2, "quote_snippet": "Collector current IC is approximately 2.43 mA"}],
            },
            {
                "question_type": "fill_blank",
                "difficulty": "easy",
                "points": 2.0,
                "prompt": "Complete the base-emitter silicon diode drop and parallel Thevenin resistance.",
                "topic_title": "Divider Bias Calculations",
                "blanks": [
                    {"blank_id": "b1", "label": "Silicon VBE drop (V)", "unit": "V", "accepted_values": ["0.7", "0.70"]},
                    {"blank_id": "b2", "label": "RTH value (kOhm)", "unit": "kΩ", "accepted_values": ["6.78"]},
                ],
                "explanation_summary": "Standard active silicon VBE = 0.7 V and RTH = 39k || 8.2k = 6.78 kOhm.",
                "reasoning_steps": ["Read VBE = 0.7 V and RTH = 6.78 kOhm from pp. 1-2."],
                "source_refs": [{"page_number": 2, "quote_snippet": "Equivalent resistance RTH = R1 || R2 = 6.78 kOhm"}],
            },
            {
                "question_type": "short_answer",
                "difficulty": "medium",
                "points": 2.0,
                "prompt": "How is RTH formed looking into the voltage divider base node?",
                "topic_title": "Thevenin Reduction",
                "expected_answer": "Parallel combination of R1 and R2 with VCC grounded.",
                "accepted_keywords": ["parallel", "R1", "R2"],
                "min_keyword_matches": 2,
                "explanation_summary": "Turning off VCC connects top of R1 to ground, putting R1 in parallel with R2.",
                "reasoning_steps": ["Zero independent DC sources before looking back into the node."],
                "source_refs": [{"page_number": 2, "quote_snippet": "RTH = R1 || R2"}],
            },
            {
                "question_type": "conceptual_reasoning",
                "difficulty": "hard",
                "points": 3.0,
                "prompt": "Explain physically why a stiff voltage divider paired with RE keeps IC stable when beta doubles.",
                "topic_title": "Q-Point Stability",
                "expected_answer": "VB stays fixed by the divider while RE introduces emitter negative feedback reducing IB sensitivity.",
                "accepted_keywords": ["divider", "emitter", "feedback", "stable"],
                "min_keyword_matches": 2,
                "rubric_points": ["Fixed base divider voltage", "Negative feedback via RE"],
                "explanation_summary": "Stiff R1/R2 pins VB and RE opposes collector current changes via KVL.",
                "reasoning_steps": ["If beta rises, IE*RE tends to rise, lowering VBE unless IB drops automatically."],
                "source_refs": [{"page_number": 1, "quote_snippet": "stabilizes the transistor Q-point"}],
            },
            {
                "question_type": "equation_interpretation",
                "difficulty": "hard",
                "points": 2.0,
                "prompt": "What does the term (beta + 1) * RE represent in the exact IB equation?",
                "prompt_latex": "I_B = \\frac{V_{TH} - V_{BE}}{R_{TH} + (\\beta + 1)R_E}",
                "topic_title": "Thevenin Reduction",
                "options": [
                    {"id": "opt_a", "text": "Emitter resistance reflected into the base loop"},
                    {"id": "opt_b", "text": "Collector power dissipation factor"},
                    {"id": "opt_c", "text": "Open-circuit divider load capacitance"},
                ],
                "correct_option_id": "opt_a",
                "explanation_summary": "Because IE = (beta + 1) * IB, RE drops (beta + 1) * IB * RE in the base KVL loop.",
                "reasoning_steps": ["Substitute IE = (beta + 1) IB into VTH - IB RTH - VBE - IE RE = 0."],
                "source_refs": [{"page_number": 2, "quote_snippet": "(beta + 1) RE"}],
            },
            {
                "question_type": "sequence_ordering",
                "difficulty": "medium",
                "points": 2.0,
                "prompt": "Order the four steps for exact Thevenin voltage-divider BJT analysis.",
                "topic_title": "Thevenin Reduction",
                "options": [
                    {"id": "opt_1", "text": "Disconnect the transistor base terminal"},
                    {"id": "opt_2", "text": "Compute VTH and RTH"},
                    {"id": "opt_3", "text": "Apply base-emitter KVL to find IB"},
                    {"id": "opt_4", "text": "Compute IC = beta * IB and VCE"},
                ],
                "correct_order_ids": ["opt_1", "opt_2", "opt_3", "opt_4"],
                "explanation_summary": "First isolate the divider, find VTH/RTH, solve base KVL, then solve collector loop.",
                "reasoning_steps": ["Follow steps 1 through 4 shown on page 3."],
                "source_refs": [{"page_number": 3, "quote_snippet": "Steps for exact Thevenin analysis"}],
            },
        ]

        if "BATCH 1/" in user_prompt:
            batch = list(all_nine[:5])
            if self.inject_defects:
                # Bad citation (page 99 does not exist) and duplicate prompt!
                batch.append({**all_nine[0], "prompt": "Why does voltage-divider bias stabilize the Q-point better than fixed bias? "})
                batch.append({**all_nine[1], "prompt": "Hallucinated non-existent page question", "source_refs": [{"page_number": 99, "quote_snippet": "fake"}]})
        elif "BATCH 2/" in user_prompt:
            batch = list(all_nine[5:9])
        else:
            batch = list(all_nine[5:9])

        parsed = _DraftQuizBatch.model_validate(
            {
                "quiz_title": "BJT Voltage-Divider Mastery Quiz",
                "quiz_description": "Verified assessment grounded in BJT_Biasing_Test.pdf.",
                "questions": batch[:8],
            }
        )
        return StructuredGenerationResult(
            parsed=parsed,
            raw_text=parsed.model_dump_json(),
            usage=AIUsageMetadata(provider="mock_gemini", model="mock-flash", latency_ms=40),
        )


def _make_test_client(tmp_path: Path, *, inject_defects: bool = False) -> tuple[TestClient, str, Path]:
    db_path = tmp_path / "quiz_test.db"
    doc_id = _seed_bjt_document(db_path)
    settings = Settings(
        storage_dir=tmp_path / "storage",
        audio_storage_dir=tmp_path / "audio",
        database_path=db_path,
        gemini_api_key="test-key",
    )
    ai = _FakeQuizAIProvider(inject_defects_in_batch1=inject_defects)
    app = create_app(settings=settings, ai_provider=ai)
    client = TestClient(app)
    return client, doc_id, db_path


def test_day16_generation_dedup_and_citation_validation(tmp_path: Path) -> None:
    client, doc_id, _ = _make_test_client(tmp_path, inject_defects=True)
    with client:
        res = client.post(
            "/api/quizzes/generate",
            json={
                "document_id": doc_id,
                "preset": "custom",
                "question_count": 9,
                "scope": "document",
            },
        )
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["quiz"]["question_count"] == 9
        types_present = {q["question_type"] for q in data["questions"]}
        assert len(types_present) == 9
        # Hallucinated page 99 prompt MUST be rejected & duplicate MUST be eliminated
        prompts = [q["prompt"] for q in data["questions"]]
        assert "Hallucinated non-existent page question" not in prompts
        assert len(prompts) == len(set(prompts))

        # Confidentiality check on quiz detail payload: ZERO answer_key / explanation exposed!
        raw_json = json.dumps(data)
        assert "correct_option_id" not in raw_json
        assert "expected_value" not in raw_json
        assert "answer_key" not in raw_json
        assert "explanation" not in raw_json

        # Cache reuse vs delete
        cached_res = client.post(
            "/api/quizzes/generate",
            json={"document_id": doc_id, "preset": "custom", "question_count": 9, "scope": "document"},
        )
        assert cached_res.json()["quiz"]["id"] == data["quiz"]["id"]
        del_res = client.delete(f"/api/quizzes/{data['quiz']['id']}")
        assert del_res.status_code == 200
        assert client.get(f"/api/quizzes/{data['quiz']['id']}").status_code == 404


def test_day16_assessment_confidentiality_timer_grading_and_guards(tmp_path: Path) -> None:
    client, doc_id, db_path = _make_test_client(tmp_path)
    with client:
        quiz_res = client.post(
            "/api/quizzes/generate",
            json={
                "document_id": doc_id,
                "preset": "custom",
                "question_count": 9,
                "scope": "document",
                "mode": "assessment",
                "time_limit_seconds": 300,
                "negative_marking_enabled": True,
                "negative_marking_fraction": 0.25,
            },
        )
        assert quiz_res.status_code == 200
        quiz_id = quiz_res.json()["quiz"]["id"]

        # Start timed Assessment attempt
        att_res = client.post(f"/api/quizzes/{quiz_id}/attempts", json={"mode": "assessment"})
        assert att_res.status_code == 200
        att_bundle = att_res.json()
        attempt_id = att_bundle["attempt"]["id"]
        assert att_bundle["attempt"]["mode"] == "assessment"
        assert att_bundle["attempt"]["remaining_seconds"] is not None
        assert att_bundle["attempt"]["remaining_seconds"] <= 300

        # Active Assessment bundle MUST NEVER leak answer keys or explanations
        att_raw = json.dumps(att_bundle)
        assert "answer_key" not in att_raw or '"answer_key": null' in att_raw
        assert "correct_option_id" not in att_raw
        assert "expected_value" not in att_raw

        # Fetching results before submit MUST fail 409 Conflict
        pre_results = client.get(f"/api/quiz-attempts/{attempt_id}/results")
        assert pre_results.status_code == 409

        by_type = {q["question_type"]: q for q in att_bundle["questions"]}

        # Even passing check_answer=True during Assessment MUST NOT reveal grading or answers!
        chk_res = client.patch(
            f"/api/quiz-attempts/{attempt_id}/answers/{by_type['single_choice']['id']}",
            json={"response": {"selected_option_id": "opt_a"}, "check_answer": True},
        )
        assert chk_res.status_code == 200
        chk_data = chk_res.json()
        assert chk_data["is_correct"] is None
        assert chk_data["answer_key"] is None
        assert chk_data["explanation"] is None

        # Submit all 9 types: SI-converted 0.00243 A == 2.43 mA! Wrong negative on TF!
        client.patch(
            f"/api/quiz-attempts/{attempt_id}/answers/{by_type['multiple_choice']['id']}",
            json={"response": {"selected_option_ids": ["opt_a", "opt_b"]}},
        )
        client.patch(
            f"/api/quiz-attempts/{attempt_id}/answers/{by_type['true_false']['id']}",
            json={"response": {"selected_bool": True}, "flagged_for_review": True},  # Wrong (expected False) -> -0.25!
        )
        client.patch(
            f"/api/quiz-attempts/{attempt_id}/answers/{by_type['numerical']['id']}",
            json={"response": {"numeric_value": 0.00243, "numeric_unit": "A"}},  # 0.00243 A -> 2.43 mA == Correct!
        )
        client.patch(
            f"/api/quiz-attempts/{attempt_id}/answers/{by_type['fill_blank']['id']}",
            json={"response": {"blank_values": {"b1": "0.70", "b2": "6.78"}}},
        )
        client.patch(
            f"/api/quiz-attempts/{attempt_id}/answers/{by_type['short_answer']['id']}",
            json={"response": {"text_answer": "Parallel R1 and R2 resistance."}},
        )
        client.patch(
            f"/api/quiz-attempts/{attempt_id}/answers/{by_type['conceptual_reasoning']['id']}",
            json={
                "response": {
                    "text_answer": "The stiff base voltage divider locks VB while RE gives negative emitter feedback stabilizing IC."
                }
            },
        )
        client.patch(
            f"/api/quiz-attempts/{attempt_id}/answers/{by_type['equation_interpretation']['id']}",
            json={"response": {"selected_option_id": "opt_a"}},
        )
        client.patch(
            f"/api/quiz-attempts/{attempt_id}/answers/{by_type['sequence_ordering']['id']}",
            json={"response": {"ordered_ids": ["opt_1", "opt_2", "opt_3", "opt_4"]}},
        )

        # Submit once (with AI written eval opt-in on short/conceptual if needed)
        sub_res = client.post(
            f"/api/quiz-attempts/{attempt_id}/submit",
            json={"use_ai_grading": False},
        )
        assert sub_res.status_code == 200
        results = sub_res.json()
        # 8 correct (1 + 2 + 2 + 2 + 2 + 3 + 2 + 2 = 16 pts), 1 wrong (-0.25) -> 15.75 / 17.0
        assert results["attempt"]["status"] == "submitted"
        assert results["attempt"]["correct_count"] == 8
        assert results["attempt"]["wrong_count"] == 1
        assert results["attempt"]["negative_deductions"] == 0.25
        assert results["attempt"]["score"] == 15.75
        assert len(results["topic_breakdown"]) >= 3
        assert len(results["difficulty_breakdown"]) == 3

        # SI unit conversion verified for numerical question
        num_review = next(
            r for r in results["review_items"] if r["question"]["question_type"] == "numerical"
        )
        assert num_review["student_answer"]["is_correct"] is True
        assert num_review["student_answer"]["grading_method"] == "numerical_tolerance"
        assert num_review["explanation"]["reasoning_steps"]

        # Duplicate submit MUST return 409 Conflict
        dup_sub = client.post(f"/api/quiz-attempts/{attempt_id}/submit", json={})
        assert dup_sub.status_code == 409

        # Mutating answers after submit MUST return 409 Conflict
        mut_res = client.patch(
            f"/api/quiz-attempts/{attempt_id}/answers/{by_type['true_false']['id']}",
            json={"response": {"selected_bool": False}},
        )
        assert mut_res.status_code == 409

        # Retry wrong_only filters strictly to the 1 missed true_false question!
        retry_wrong = client.post(
            f"/api/quiz-attempts/{attempt_id}/retry",
            json={"retry_filter": "wrong_only", "mode": "practice"},
        )
        assert retry_wrong.status_code == 200
        rw_data = retry_wrong.json()
        assert len(rw_data["questions"]) == 1
        assert rw_data["questions"][0]["question_type"] == "true_false"

        # Practice Mode check_answer works AND AI grading path labels cleanly
        pract_q_id = rw_data["questions"][0]["id"]
        pract_chk = client.patch(
            f"/api/quiz-attempts/{rw_data['attempt']['id']}/answers/{pract_q_id}",
            json={"response": {"selected_bool": False}, "check_answer": True},
        )
        assert pract_chk.status_code == 200
        pc = pract_chk.json()
        assert pc["is_correct"] is True
        assert pc["explanation"] is not None

        # Server timer expiry auto-submission test: backdate expires_at in DB cleanly
        timed_att = client.post(f"/api/quizzes/{quiz_id}/attempts", json={"mode": "assessment"})
        timed_id = timed_att.json()["attempt"]["id"]
        with get_connection(db_path) as conn:
            conn.execute(
                "UPDATE quiz_attempts SET expires_at = '2020-01-01T00:00:00+00:00' WHERE id = ?",
                (timed_id,),
            )
        expired_get = client.get(f"/api/quiz-attempts/{timed_id}").json()
        assert expired_get["attempt"]["status"] == "expired"
        assert expired_get["attempt"]["auto_submitted"] is True
        assert expired_get["attempt"]["score"] == 0.0  # Unanswered questions get 0, NO negative deduction!

        # Analytics reflects only genuine stored attempts
        ana = client.get(f"/api/documents/{doc_id}/quiz-analytics").json()
        assert ana["total_quizzes"] == 1
        assert ana["total_completed_attempts"] == 2
        assert ana["best_accuracy_percent"] > 90.0


def test_day16_numerical_unit_mismatch_and_ai_written_eval(tmp_path: Path) -> None:
    client, doc_id, _ = _make_test_client(tmp_path)
    with client:
        q_res = client.post(
            "/api/quizzes/generate",
            json={"document_id": doc_id, "preset": "custom", "question_count": 9, "scope": "document"},
        )
        quiz_id = q_res.json()["quiz"]["id"]
        att = client.post(f"/api/quizzes/{quiz_id}/attempts", json={"mode": "practice"}).json()
        att_id = att["attempt"]["id"]
        by_type = {q["question_type"]: q for q in att["questions"]}

        # Wrong unit ("V" instead of "mA") must be rejected with clear unit feedback
        bad_unit = client.patch(
            f"/api/quiz-attempts/{att_id}/answers/{by_type['numerical']['id']}",
            json={"response": {"numeric_value": 2.43, "numeric_unit": "V"}, "check_answer": True},
        ).json()
        assert bad_unit["is_correct"] is False
        assert "Unit mismatch" in (bad_unit["grading_feedback"] or "")

        # Missing unit when required gets partial 50% credit with explicit unit hint
        no_unit = client.patch(
            f"/api/quiz-attempts/{att_id}/answers/{by_type['numerical']['id']}",
            json={"response": {"numeric_value": 2.43, "numeric_unit": ""}, "check_answer": True},
        ).json()
        assert no_unit["is_partial"] is True
        assert no_unit["earned_points"] == 1.0

        # Opt-in AI written evaluation clearly attributes grading_method == 'ai_evaluated'
        ai_written = client.patch(
            f"/api/quiz-attempts/{att_id}/answers/{by_type['conceptual_reasoning']['id']}",
            json={
                "response": {"text_answer": "Transistor operating current stays insulated when beta shifts because base loop resists swings."},
                "check_answer": True,
                "use_ai_grading": True,
            },
        ).json()
        assert ai_written["is_correct"] is True
        assert ai_written["grading_method"] == "ai_evaluated"
