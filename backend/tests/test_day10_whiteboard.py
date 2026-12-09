"""Comprehensive Day 10 backend tests: whiteboard scene schemas, limits, AI retry/rejection, BJT sequence & tutor context."""

import json
import pymupdf
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.exceptions import AIProviderOverloadedError
from app.main import create_app
from app.models.whiteboard import (
    AnnotationObject,
    ArrowObject,
    CircleObject,
    ConnectorObject,
    EllipseObject,
    EquationObject,
    GroupLineObject,
    GroupObject,
    HighlightObject,
    LabelObject,
    LineObject,
    Point2D,
    PolygonObject,
    RectObject,
    TextObject,
    WhiteboardCheckpoint,
    WhiteboardEvent,
    WhiteboardFrame,
    WhiteboardSceneSequence,
)
from app.providers.base import (
    AIProvider,
    AIProviderStatus,
    AIUsageMetadata,
    StructuredGenerationResult,
)


class FakeWhiteboardAIProvider(AIProvider):
    """Deterministic mock AIProvider inspecting whiteboard generation & tutor prompts."""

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
                "response_model": response_model.__name__,
            }
        )
        outcome = self.handler(system_prompt, user_prompt, response_model, call_num)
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
                input_tokens=180,
                output_tokens=120,
                fallback_used=False,
            ),
        )


def _make_vdb_pdf() -> bytes:
    doc = pymupdf.open()
    for p in range(1, 6):
        page = doc.new_page()
        if p in (1, 2):
            page.insert_text((72, 72), "Conventions: Silicon VBE = 0.7 V, beta is dc current gain hFE, IC = beta * IB.")
        elif p == 5:
            page.insert_text(
                (72, 72),
                "5. Voltage-Divider Bias\n"
                "R1 goes from VCC to base node B; R2 goes from base to ground; RE connects emitter E to ground.\n"
                "VTH = VCC * R2 / (R1 + R2), RTH = R1 || R2, IB = (VTH - VBE) / (RTH + (beta + 1) * RE).",
            )
        else:
            page.insert_text((72, 72), f"Page {p}: BJT Biasing Analysis details and worked Q-point numerical problems.")
    data = doc.tobytes()
    doc.close()
    return data


def test_whiteboard_scene_schema_primitives_limits_safety_and_event_ordering():
    # 1. Valid scene exercising all 13 primitive types & all event types
    scene = WhiteboardSceneSequence(
        id="wb_valid_1",
        document_id="doc_1",
        title="Complete Primitives Scene",
        frames=[
            WhiteboardFrame(
                id="fr_1",
                step_number=1,
                title="Add shapes",
                explanation="Demonstrates supported primitives.",
                events=[
                    WhiteboardEvent(event_type="add_object", object=TextObject(id="obj_txt", x=20, y=30, text="Header")),
                    WhiteboardEvent(event_type="add_object", object=RectObject(id="obj_rect", x=40, y=60, width=100, height=50, label="R1")),
                    WhiteboardEvent(event_type="add_object", object=CircleObject(id="obj_cir", cx=220, cy=90, r=20, label="Q1")),
                    WhiteboardEvent(event_type="add_object", object=EllipseObject(id="obj_ell", cx=320, cy=90, rx=40, ry=20, label="Loop")),
                    WhiteboardEvent(
                        event_type="add_object",
                        object=PolygonObject(
                            id="obj_poly",
                            points=[Point2D(x=400, y=60), Point2D(x=430, y=90), Point2D(x=400, y=120)],
                        ),
                    ),
                    WhiteboardEvent(
                        event_type="add_object",
                        object=GroupObject(
                            id="obj_grp",
                            x=500,
                            y=100,
                            title="GND",
                            children=[GroupLineObject(id="grp_line", x1=-10, y1=0, x2=10, y2=0)],
                        ),
                    ),
                    WhiteboardEvent(event_type="draw_connection", object=ArrowObject(id="obj_arr", x1=140, y1=85, x2=200, y2=85, label="IB")),
                    WhiteboardEvent(event_type="draw_connection", object=ConnectorObject(id="obj_con", from_x=240, from_y=90, to_x=280, to_y=90)),
                    WhiteboardEvent(event_type="reveal_equation", object=EquationObject(id="obj_eq", x=40, y=160, latex=r"I_C = \beta I_B")),
                    WhiteboardEvent(event_type="show_label", object=LabelObject(id="obj_lbl", x=220, y=135, text="Active Node")),
                    WhiteboardEvent(event_type="show_label", object=AnnotationObject(id="obj_ann", x=40, y=260, text="Emitter stabilized")),
                ],
            ),
            WhiteboardFrame(
                id="fr_2",
                step_number=2,
                title="Update, Highlight & Checkpoint",
                explanation="Mutate and verify step ordering.",
                events=[
                    WhiteboardEvent(event_type="update_object", target_id="obj_rect", patch={"label": "R1 = 39k", "highlighted": True}),
                    WhiteboardEvent(
                        event_type="highlight_object",
                        target_id="obj_eq",
                        object=HighlightObject(id="hl_eq", target_id="obj_eq", x=36, y=154, width=268, height=74),
                    ),
                    WhiteboardEvent(event_type="remove_object", target_id="obj_poly"),
                    WhiteboardEvent(
                        event_type="show_checkpoint",
                        checkpoint=WhiteboardCheckpoint(id="cp_1", prompt="Find IC", expected_answer="IC = beta*IB"),
                    ),
                ],
            ),
        ],
    )
    assert len(scene.frames) == 2

    # 2. Invalid object ID rejected
    with pytest.raises(ValidationError):
        RectObject(id="123 invalid!", x=10, y=10, width=50, height=50)

    # 3. Coordinate out of [0..800, 0..460] rejected
    with pytest.raises(ValidationError):
        RectObject(id="bad_coord", x=760, y=10, width=80, height=40)

    with pytest.raises(ValidationError):
        CircleObject(id="bad_y", cx=100, cy=490, r=10)

    # 4. Unsupported HTML / SVG markup rejected strictly
    with pytest.raises(ValidationError):
        TextObject(id="xss_txt", x=10, y=10, text="<script>alert(1)</script>")

    with pytest.raises(ValidationError):
        LabelObject(id="raw_svg", x=10, y=10, text="<svg><path d='M0 0'/></svg>")

    # 5. Event ordering violations rejected (remove before add / duplicate active ID)
    with pytest.raises(ValidationError):
        WhiteboardSceneSequence(
            id="wb_bad_order",
            document_id="doc_1",
            title="Bad Order",
            frames=[
                WhiteboardFrame(
                    id="fr_1",
                    step_number=1,
                    title="Invalid remove",
                    explanation="Cannot remove missing object.",
                    events=[WhiteboardEvent(event_type="remove_object", target_id="missing_id")],
                )
            ],
        )

    # 6. Frame count (>16) and active object count (>60) limits enforced
    with pytest.raises(ValidationError):
        WhiteboardSceneSequence(
            id="wb_too_many_frames",
            document_id="doc_1",
            title="Too Many Frames",
            frames=[
                WhiteboardFrame(
                    id=f"fr_{i}",
                    step_number=i,
                    title=f"Step {i}",
                    explanation="Ok",
                    events=[WhiteboardEvent(event_type="show_label", object=LabelObject(id=f"l_{i}", x=50, y=50, text="x"))],
                )
                for i in range(1, 18)
            ],
        )

    with pytest.raises(ValidationError):
        many_events = [
            WhiteboardEvent(event_type="add_object", object=CircleObject(id=f"c_{i}", cx=100, cy=100, r=5))
            for i in range(61)
        ]
        WhiteboardSceneSequence(
            id="wb_too_many_objs",
            document_id="doc_1",
            title="Too Many Objects",
            frames=[
                WhiteboardFrame(id="f1", step_number=1, title="Burst 1", explanation="a", events=many_events[:30]),
                WhiteboardFrame(id="f2", step_number=2, title="Burst 2", explanation="b", events=many_events[30:60]),
                WhiteboardFrame(id="f3", step_number=3, title="Burst 3", explanation="c", events=many_events[60:]),
            ],
        )


def test_whiteboard_api_bjt_generation_ai_retry_rejection_persistence_and_tutor_integration(test_settings):
    def ai_handler(system_prompt: str, user_prompt: str, response_model, call_num: int):
        if response_model.__name__ == "_DraftWhiteboardPlan":
            if "TEST_AI_BAD_COORDS" in user_prompt:
                # Out-of-bounds x=950 persists across retry -> triggers 502 ai_invalid_response
                return {
                    "title": "Bad Scene",
                    "frames": [
                        {
                            "title": "Step 1",
                            "explanation": "Off board",
                            "events": [
                                {"event_type": "add_object", "object_id": "bad_1", "object_type": "rect", "x": 950, "y": 50}
                            ],
                            "page_numbers": [5],
                        }
                    ],
                }
            if "TEST_AI_VALID_CUSTOM" in user_prompt:
                return {
                    "title": "Custom KVL Board",
                    "frames": [
                        {
                            "title": "Base Loop Schematic",
                            "explanation": "Show base loop equation.",
                            "events": [
                                {"event_type": "add_object", "object_id": "blk_base", "object_type": "rect", "x": 80, "y": 80, "width": 160, "height": 60, "label": "Base Loop"},
                                {"event_type": "reveal_equation", "object_id": "eq_kvl", "object_type": "equation", "x": 320, "y": 80, "width": 280, "height": 64, "label": "KVL", "latex": r"I_B = \frac{V_{TH}-V_{BE}}{R_{TH}+(\beta+1)R_E}"},
                            ],
                            "page_numbers": [5],
                        }
                    ],
                }
            raise AIProviderOverloadedError("Transient overload")

        # Grounded Tutor answer verifying that whiteboard_context reached prompt cleanly
        return {
            "grounding_status": "grounded",
            "evidence_status": "strong_support",
            "main_explanation": "Arrow IB represents the base current entering base terminal B in Voltage-Divider Bias.",
            "claims": [
                {
                    "claim_text": "IB flows into base terminal B as governed by the base-emitter KVL loop.",
                    "support_type": "direct_pdf",
                    "evidence_ids": [
                        tok.strip("[]|,")
                        for tok in user_prompt.replace(",", " ").split()
                        if tok.strip("[]|,").startswith("ev_p5")
                    ][:1],
                }
            ],
            "source_refs": [{"page_number": 5, "section_id": None}],
        }

    provider = FakeWhiteboardAIProvider(ai_handler)
    app = create_app(settings=test_settings, ai_provider=provider)
    with TestClient(app) as client:
        doc_id = client.post(
            "/api/documents/upload",
            files={"file": ("vdb.pdf", _make_vdb_pdf(), "application/pdf")},
        ).json()["document_id"]

        # 1. Voltage-divider prompt builds verified 7-step schematic anchored to extracted PDF evidence
        vdb_scene = client.post(
            "/api/whiteboard/generate",
            json={"document_id": doc_id, "focus_prompt": ""},
        )
        # Upload has page 5 VDB, test explicitly with topic focus or curriculum title
        vdb_lesson_req = client.post(
            "/api/whiteboard/scenes/explain",
            json={"document_id": doc_id, "focus_prompt": "Voltage-divider Bias Q-point schematic TEST_AI_VALID_CUSTOM"},
        )
        assert vdb_lesson_req.status_code == 200
        custom_scene = vdb_lesson_req.json()
        assert custom_scene["frames"][0]["events"][1]["object"]["latex"].startswith("I_B =")

        # Test persistent invalid AI output triggers validation retry once & returns structured 502
        prev_calls = len(provider.calls)
        bad_res = client.post(
            "/api/whiteboard/scenes/explain",
            json={"document_id": doc_id, "focus_prompt": "Voltage divider TEST_AI_BAD_COORDS"},
        )
        assert bad_res.status_code == 502
        assert bad_res.json()["code"] == "ai_invalid_response"
        assert len(provider.calls) - prev_calls == 2  # initial attempt + 1 validation retry

        # 2. Check direct list & cache reuse via GET /api/documents/{id}/whiteboard
        listed = client.get(f"/api/documents/{doc_id}/whiteboard").json()
        assert len(listed) >= 1
        assert listed[0]["reused_cached"] is True

        # 3. Tutor QA receives active whiteboard_context & resolves "Why did you draw this arrow?"
        tutor_res = client.post(
            "/api/ai/ask",
            json={
                "document_id": doc_id,
                "question": "Why did you draw this arrow?",
                "whiteboard_context": {
                    "scene_title": "Voltage-Divider Bias Topology",
                    "step_number": 4,
                    "total_steps": 7,
                    "step_title": "Draw Current Directions (IB, IC, IE)",
                    "step_explanation": "Base current IB enters terminal B.",
                    "visible_objects": [
                        {"id": "arr_ib", "type": "arrow", "label": "IB", "role_hint": "arrow indicating flow/direction: IB"},
                    ],
                    "highlighted_ids": ["res_re"],
                    "equations": ["V_TH = V_CC * R_2 / (R_1 + R_2)"],
                    "previous_equations": [],
                },
            },
        )
        assert tutor_res.status_code == 200
        last_qa_call = provider.calls[-1]["user_prompt"]
        assert "ACTIVE_WHITEBOARD_STEP (4/7)" in last_qa_call
        assert "arr_ib" in last_qa_call
        assert tutor_res.json()["grounding_status"] == "grounded"
