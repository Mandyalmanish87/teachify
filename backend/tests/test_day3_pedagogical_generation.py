"""Day 3 tests: Teacher Preparation Plan, all 9 Pedagogical Scene Types, BJT Physics, Quality Gate & Repair Retry."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.db.knowledge_repository import KnowledgeRepository
from app.main import create_app
from app.models.knowledge import (
    DocumentKnowledgeResponse,
    DocumentOverview,
    KnowledgeChapter,
    KnowledgeEquation,
    KnowledgeTopic,
    PrerequisiteEdge,
)
from app.models.classroom_run import TeacherPreparationPlan
from app.models.classroom_scene import (
    ClassroomScene,
    DerivationSceneContent,
    DerivationStepBlock,
    DiagramSceneContent,
    NarrationScriptSpec,
    QuizOption,
    QuizSceneContent,
)
from app.models.document import (
    DocumentDetail,
    DocumentMetadata,
    DocumentPage,
    DocumentSection,
)
from app.models.lesson import SourceReference
from app.providers.base import AIProvider, AIUsageMetadata, StructuredGenerationResult
from app.services.classroom_pedagogy import (
    _DraftClassroomOutline,
    _DraftClassroomScenePayload,
    _DraftDiagramEdge,
    _DraftDiagramNode,
    _DraftDiscussionMessage,
    _DraftGroundingClaim,
    _DraftOutlineItem,
    _DraftProjectMilestone,
    _DraftQuizOptionItem,
    _DraftQuoteRef,
    _DraftSceneEquation,
    _DraftSceneStep,
    _DraftSimMetric,
    _DraftSimParam,
    _DraftTeacherPlan,
    build_visual_spec_from_draft,
)
from app.services.classroom_slim_schemas import (
    _DraftDiagramScene,
    _DraftQuizScene,
    _DraftSlideScene,
    _SlimDiagramEdge,
    _SlimDiagramNode,
    _SlimQuizOption,
    _SlimQuoteRef,
    build_bjt_operating_point_simulation_compact as build_bjt_operating_point_simulation,
    draft_model_for_scene_type,
)
from app.services.classroom_quality_validator import (
    validate_deck_coherence,
    validate_scene_quality,
)
from app.services.safe_math_expr import compile_safe_parametric_expression


def _make_bjt_test_pdf() -> bytes:
    """Create a 4-page BJT biasing PDF with TOC and Problem V1 specifications."""
    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_text(
        (72, 72),
        "1. BJT DC Biasing Fundamentals\n"
        "The DC operating point Q = (VCEQ, ICQ) anchors the transistor inside the active region.\n"
        "Voltage-divider bias (VDB) uses R1, R2, RC, and RE to keep ICQ stable across beta variations.\n"
        "Nominal Silicon base-emitter voltage drop is VBE = 0.7 V in forward active conduction.",
    )
    p2 = doc.new_page()
    p2.insert_text(
        (72, 72),
        "2. Exact Thevenin Equivalent of Voltage-Divider Bias\n"
        "Open the base terminal to compute Vth = VCC * R2 / (R1 + R2) and Rth = (R1 * R2) / (R1 + R2).\n"
        "Applying KVL around the base-emitter loop gives IB = (Vth - VBE) / (Rth + (beta + 1) * RE).\n"
        "Emitter feedback resistance (beta + 1)*RE swamps Rth when beta changes.",
    )
    p3 = doc.new_page()
    p3.insert_text(
        (72, 72),
        "3. Problem V1 and DC Load Line\n"
        "Given VCC = 18 V, R1 = 39 kOhm, R2 = 8.2 kOhm, RC = 3.3 kOhm, RE = 1 kOhm, beta = 120.\n"
        "Find Vth, IB, ICQ, and VCEQ using exact Thevenin analysis along the DC load line.\n"
        "Active saturation boundary occurs around VCE(sat) = 0.2 V where IC(sat) = (VCC - 0.2)/(RC + RE).",
    )
    p4 = doc.new_page()
    p4.insert_text(
        (72, 72),
        "4. Sensitivity and Design Verification\n"
        "Compare Q-point shift when beta drops from 120 to 60 in voltage-divider vs fixed bias.\n"
        "Verify thermal stability criteria Rth <= 0.1 * (beta + 1) * RE.",
    )
    doc.set_metadata({"title": "BJT Biasing Problems", "author": "Electronics Faculty", "subject": "Electronics"})
    doc.set_toc(
        [
            [1, "1. BJT DC Biasing Fundamentals", 1],
            [1, "2. Exact Thevenin Equivalent of Voltage-Divider Bias", 2],
            [1, "3. Problem V1 and DC Load Line", 3],
            [1, "4. Sensitivity and Design Verification", 4],
        ]
    )
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


class _PedagogicalDay3AI(AIProvider):
    """Deterministic Day 3 mock capturing teacher prep, per-scene instructions, continuity & repair."""

    def __init__(self, *, trigger_repair_once_for_derivation: bool = False) -> None:
        self.teacher_prep_calls = 0
        self.outline_calls = 0
        self.scene_prompts: list[tuple[str, str, str]] = []
        self.trigger_repair_once_for_derivation = trigger_repair_once_for_derivation
        self._derivation_attempts = 0

    @property
    def provider_name(self) -> str:
        return "mock-day3-ai"

    @property
    def model_name(self) -> str:
        return "mock-gemini-pedagogy"

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[Any],
        temperature: float = 0.2,
        max_output_tokens: int | None = None,
    ) -> StructuredGenerationResult[Any]:
        usage = AIUsageMetadata(provider="mock", model="mock-gemini-pedagogy", latency_ms=4)

        if response_model is _DraftTeacherPlan:
            self.teacher_prep_calls += 1
            return StructuredGenerationResult(
                parsed=_DraftTeacherPlan(
                    subject="Analog Electronics — BJT Biasing",
                    learning_objectives=[
                        "Establish beta-insensitive Q-point using Voltage-Divider Bias",
                        "Derive exact Thevenin base loop current IB and operating point (VCEQ, ICQ)",
                        "Verify active vs saturation margins via DC load line inspection",
                    ],
                    prerequisites=["Ohm law", "Kirchhoff Voltage Law", "Thevenin theorem"],
                    concept_dependencies=[
                        "Voltage Divider Vth -> Base-Emitter KVL -> Emitter Degeneration -> DC Load Line"
                    ],
                    teaching_order=[
                        "Q-point motivation",
                        "Voltage divider topology",
                        "Exact Thevenin derivation",
                        "Operating-point simulation",
                        "Problem V1 calculation",
                    ],
                    difficult_concepts=["Reflected emitter resistance (beta + 1)*RE", "Loading error in approximate VDB"],
                    likely_misconceptions=[
                        "Assuming VCE = 0 V in active region",
                        "Using approximate VB even when Rth is comparable to beta*RE",
                    ],
                    worked_examples_plan=["Problem V1 with VCC=18V, R1=39k, R2=8.2k, RC=3.3k, RE=1k, beta=120"],
                    required_diagrams=["NPN Voltage-Divider Bias Schematic"],
                    interactive_opportunities=["Sweep R2 and beta on DC load line to observe Q-point stability"],
                    assessment_objectives=["Compute Vth and predict Q-point direction when R2 increases"],
                    source_limitations=["Ac small-signal parameters are omitted in pages 1-4; focus on DC bias."],
                ),
                raw_text="{}",
                usage=usage,
            )

        if response_model is _DraftClassroomOutline:
            self.outline_calls += 1
            return StructuredGenerationResult(
                parsed=_DraftClassroomOutline(
                    title="Voltage-Divider Bias Mastery",
                    description="Progressive classroom covering BJT VDB fundamentals, derivation, lab, worked example, and design.",
                    subject="Analog Electronics",
                    items=[
                        _DraftOutlineItem(
                            title="1. Why Voltage-Divider Bias Stabilizes Q-Point",
                            scene_type="lecture_slide",
                            learning_objective="Explain why emitter feedback reduces ICQ drift across beta spread.",
                            key_concepts=["Q-point", "Voltage-Divider Bias", "Beta Stability"],
                            source_pages=[1],
                            estimated_duration_seconds=90,
                        ),
                        _DraftOutlineItem(
                            title="2. Visualizing the Base-Emitter Feedback Loop",
                            scene_type="whiteboard_explanation",
                            learning_objective="Trace how rising IE raises VE and opposes IB increase.",
                            key_concepts=["Emitter Feedback", "VBE"],
                            source_pages=[1, 2],
                            estimated_duration_seconds=105,
                        ),
                        _DraftOutlineItem(
                            title="3. Exact Thevenin Bias Derivation",
                            scene_type="derivation",
                            learning_objective="Derive exact IB and ICQ formulas without base loading approximations.",
                            key_concepts=["Thevenin Voltage", "Reflected Emitter Resistance"],
                            source_pages=[2],
                            estimated_duration_seconds=120,
                        ),
                        _DraftOutlineItem(
                            title="4. VDB Stage Schematic & Connections",
                            scene_type="diagram",
                            learning_objective="Identify base divider and collector-emitter loop components.",
                            key_concepts=["R1", "R2", "RC", "RE", "NPN BJT"],
                            source_pages=[1, 3],
                            estimated_duration_seconds=85,
                        ),
                        _DraftOutlineItem(
                            title="5. Live BJT Operating-Point Explorer",
                            scene_type="interactive_simulation",
                            learning_objective="Explore how R2 and beta move (VCEQ, ICQ) along the DC load line.",
                            key_concepts=["DC Load Line", "Saturation Clamping", "Operating Point"],
                            source_pages=[3, 4],
                            estimated_duration_seconds=140,
                        ),
                        _DraftOutlineItem(
                            title="6. Problem V1 Complete Solution",
                            scene_type="worked_example",
                            learning_objective="Solve Problem V1 step by step with units.",
                            key_concepts=["Problem V1", "ICQ", "VCEQ"],
                            source_pages=[3],
                            estimated_duration_seconds=135,
                        ),
                        _DraftOutlineItem(
                            title="7. Approximate vs Exact Method Debate",
                            scene_type="discussion",
                            learning_objective="Resolve when approximate VB formula introduces unacceptable error.",
                            key_concepts=["Stiff Divider Condition"],
                            source_pages=[2, 4],
                            estimated_duration_seconds=110,
                        ),
                        _DraftOutlineItem(
                            title="8. Voltage-Divider Bias Checkpoint Quiz",
                            scene_type="quiz",
                            learning_objective="Test Q-point response and Thevenin formula application.",
                            key_concepts=["Thevenin Voltage", "ICQ"],
                            source_pages=[2, 3],
                            estimated_duration_seconds=80,
                        ),
                        _DraftOutlineItem(
                            title="9. Design Your Own Stable Amplifier Bias",
                            scene_type="project_activity",
                            learning_objective="Select resistor values meeting stiffness and centered Q-point constraints.",
                            key_concepts=["Bias Stability Design"],
                            source_pages=[3, 4],
                            estimated_duration_seconds=180,
                        ),
                    ],
                ),
                raw_text="{}",
                usage=usage,
            )

        if response_model is _DraftClassroomScenePayload:
            title = "Scene"
            scene_type = "lecture_slide"
            for line in user_prompt.splitlines():
                if line.startswith("TITLE: "):
                    title = line[len("TITLE: ") :].strip()
                elif line.startswith("SCENE_TYPE: "):
                    scene_type = line[len("SCENE_TYPE: ") :].strip()

            self.scene_prompts.append((scene_type, system_prompt, user_prompt))

            if scene_type == "derivation" and self.trigger_repair_once_for_derivation:
                self._derivation_attempts += 1
                if self._derivation_attempts == 1:
                    # Intentionally thin derivation missing >=2 steps & proper justification -> triggers single repair retry
                    return StructuredGenerationResult(
                        parsed=_DraftClassroomScenePayload(
                            title=title,
                            learning_objective="Derive exact IB using Thevenin base loop equation.",
                            explanation="Thin initial derivation triggering repair gate.",
                            spoken_text="Short attempt.",
                            source_quotes=[_DraftQuoteRef(page_number=2, quote_snippet="Open the base terminal")],
                            steps=[_DraftSceneStep(title="Final", explanation="Done", latex=r"I_B = \frac{V_{TH}-0.7}{R_{TH}}")],
                        ),
                        raw_text="{}",
                        usage=usage,
                    )

            return StructuredGenerationResult(
                parsed=_DraftClassroomScenePayload(
                    title=title,
                    learning_objective=f"Master {title} with physical clarity and exact equations.",
                    explanation=(
                        f"Cohesive grounded instruction for {title}, building directly on Voltage-Divider Bias and Thevenin loop equations."
                    ),
                    spoken_text=(
                        f"Let us work carefully through {title} while tracking units, base-emitter polarity, and physical intuition."
                    ),
                    teacher_notes="Connect algebra directly to physical resistor divider currents.",
                    misconception_watch=["Neglecting emitter resistance reflection (beta + 1)*RE."],
                    prerequisite_concepts=["Voltage-Divider Bias", "VBE = 0.7 V"],
                    taught_concepts=["Thevenin Voltage", "Operating Point ICQ", "DC Load Line"],
                    grounding_note="Primary circuit values anchored in PDF Pages 1-4; silicon VBE = 0.7 V standard active convention.",
                    grounding_claims=[
                        _DraftGroundingClaim(
                            claim="Exact Thevenin base current includes reflected emitter resistance (beta + 1)*RE.",
                            basis="source_explicit",
                            source_pages=[2],
                        ),
                        _DraftGroundingClaim(
                            claim="Silicon active junction drop taken as 0.7 V when forward-biased.",
                            basis="illustrative_assumption",
                            source_pages=[1],
                        ),
                    ],
                    source_quotes=[
                        _DraftQuoteRef(
                            page_number=3 if scene_type in {"worked_example", "interactive_simulation"} else 2,
                            quote_snippet="Voltage-divider bias uses R1, R2, RC, and RE.",
                        )
                    ],
                    subtitle="BJT Bias Stability Principles",
                    summary_bullets=[
                        "Thevenin equivalence simplifies divider R1 and R2 into Vth and Rth.",
                        "Emitter feedback resistor RE stabilizes collector current against beta changes.",
                        "DC load line visually locates (VCEQ, ICQ) between cutoff and saturation.",
                    ],
                    callout_label="Design Check",
                    callout_body="Verify VCEQ remains safely above VCE(sat) = 0.2 V.",
                    equations=[
                        _DraftSceneEquation(
                            label="Thevenin Base Voltage",
                            latex=r"V_{TH} = V_{CC}\frac{R_2}{R_1 + R_2}",
                            meaning="Open-circuit divider voltage in Volts.",
                        ),
                        _DraftSceneEquation(
                            label="Base Current",
                            latex=r"I_B = \frac{V_{TH} - V_{BE}}{R_{TH} + (\beta + 1)R_E}",
                            meaning="Exact active base current using Thevenin resistance.",
                        ),
                    ],
                    steps=[
                        _DraftSceneStep(
                            title="1. Open-Circuit Thevenin Divider",
                            explanation="Remove the base connection and apply voltage division across R1 and R2.",
                            latex=r"V_{TH} = V_{CC}\frac{R_2}{R_1+R_2},\quad R_{TH} = \frac{R_1 R_2}{R_1+R_2}",
                        ),
                        _DraftSceneStep(
                            title="2. Apply KVL Around Base-Emitter Loop",
                            explanation="Substitute IE = (beta + 1) * IB and solve for IB with VBE = 0.7 V.",
                            latex=r"I_B = \frac{V_{TH} - 0.7\text{ V}}{R_{TH} + (\beta + 1)R_E}",
                        ),
                        _DraftSceneStep(
                            title="3. Evaluate ICQ and VCEQ",
                            explanation="Scale active collector current by beta and subtract RC and RE drops from VCC.",
                            latex=r"I_{CQ} = \beta I_B,\quad V_{CEQ} \approx V_{CC} - I_{CQ}(R_C + R_E)",
                        ),
                    ],
                    approach="Convert divider R1-R2 into a Thevenin source first, then solve one scalar KVL loop.",
                    given_values=[
                        "VCC = 18 V",
                        "R1 = 39 kOhm",
                        "R2 = 8.2 kOhm",
                        "RC = 3.3 kOhm",
                        "RE = 1 kOhm",
                        "beta = 120",
                    ],
                    final_answer="VTH = 3.13 V, ICQ = 2.27 mA, VCEQ = 8.23 V",
                    common_mistakes=[
                        "Forgetting the (beta + 1) factor multiplying RE in the base loop.",
                        "Computing ICQ using approximate VB without checking whether Rth << beta*RE.",
                    ],
                    diagram_kind="circuit_diagram" if scene_type == "diagram" else "concept_map",
                    diagram_nodes=[
                        _DraftDiagramNode(id="vth", label="Thevenin Divider", description="R1 and R2 establish base voltage"),
                        _DraftDiagramNode(id="loop", label="Base-Emitter KVL", description="Controls IB across RE"),
                        _DraftDiagramNode(id="qpt", label="Collector Q-Point", description="Places (VCEQ, ICQ) in active zone"),
                    ],
                    diagram_edges=[
                        _DraftDiagramEdge(source_id="vth", target_id="loop", label="feeds"),
                        _DraftDiagramEdge(source_id="loop", target_id="qpt", label="sets"),
                    ],
                    quiz_prompt="In a stiff voltage-divider bias circuit, raising R2 primarily causes which shift in the Q-point?",
                    quiz_options=[
                        _DraftQuizOptionItem(id="opt_a", text="Raises VTH and ICQ while lowering VCEQ toward saturation"),
                        _DraftQuizOptionItem(id="opt_b", text="Lowers VTH and drives the transistor into cutoff"),
                        _DraftQuizOptionItem(id="opt_c", text="Leaves VCEQ unchanged because beta cancels RC"),
                    ],
                    correct_option_id="opt_a",
                    quiz_hint="Check VTH = VCC * R2 / (R1 + R2) and the DC load line VCEQ = VCC - ICQ(RC + RE).",
                    quiz_explanation="Larger R2 raises divider VTH, increasing base and collector current ICQ, which increases IR drop across RC+RE and pulls VCEQ downward toward saturation.",
                    common_misconception="Confusing R1 (upper leg) with R2 (lower leg) divider sensitivity.",
                    simulation_prediction_prompt="Predict what happens to VCEQ along the DC load line when R2 doubles.",
                    simulation_kind="circuit_operating_point" if scene_type == "interactive_simulation" else "parametric_curve",
                    simulation_params=[],
                    simulation_metrics=[],
                    discussion_turns=[
                        _DraftDiscussionMessage(
                            role="classmate_skeptic",
                            speaker_name="Sam",
                            message="If approximate VB already assumes zero base current, why ever bother computing Rth?",
                        ),
                        _DraftDiscussionMessage(
                            role="teacher",
                            speaker_name="Dr. Lin",
                            message="When Rth approaches beta * RE, base current loads R1-R2 downward—exact Thevenin catches that shift automatically.",
                        ),
                    ],
                    discussion_hint_before_reveal="Compare base current magnitude against divider bleed current through R2.",
                    discussion_resolution_summary="Use exact Thevenin whenever Rth exceeds 0.1 * (beta + 1) * RE; it is always valid.",
                    project_objectives=[
                        "Design a Voltage-Divider Bias circuit centering VCEQ near 9 V on an 18 V rail.",
                        "Guarantee Q-point drift remains under 10% between beta = 60 and beta = 180.",
                    ],
                    project_constraints=[
                        "Supply VCC = 18 V, RE = 1 kOhm, Silicon VBE = 0.7 V.",
                        "Satisfy stiffness test Rth <= 0.1 * (beta_min + 1) * RE.",
                    ],
                    project_expected_output="Standard E12 resistor table for R1, R2, RC alongside computed VCEQ margins.",
                    project_milestones=[
                        _DraftProjectMilestone(
                            title="1. Target ICQ & RC Selection",
                            deliverable="Choose ICQ and RC placing quiescent VCEQ near VCC / 2.",
                            guidance="Account for voltage drop across both RC and RE.",
                        ),
                        _DraftProjectMilestone(
                            title="2. Stiff Divider Sizing",
                            deliverable="Solve R1 and R2 meeting Rth stiffness constraint.",
                            guidance="Test both beta = 60 and beta = 180 numerically.",
                        ),
                    ],
                    project_rubric=[
                        "Exact Thevenin verification shown for worst-case beta = 60 and beta = 180.",
                        "Active-region margin confirmed (VCEQ > 2 V and ICQ < 0.8 * IC_sat).",
                    ],
                ),
                raw_text="{}",
                usage=usage,
            )

        raise NotImplementedError(f"Unsupported model {response_model}")


def _wait_for_run_terminal(client: TestClient, run_id: str, target_statuses: set[str], timeout_s: float = 5.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout_s
    last: dict[str, Any] = {}
    while time.monotonic() < deadline:
        res = client.get(f"/api/classroom-runs/{run_id}")
        assert res.status_code == 200
        last = res.json()
        if last["status"] in target_statuses:
            return last
        time.sleep(0.03)
    raise AssertionError(f"Timed out waiting for {target_statuses}; last={last}")


def test_day3_teacher_preparation_and_all_nine_scene_types(tmp_path: Path):
    storage_dir = tmp_path / "storage"
    settings = Settings(
        storage_dir=storage_dir,
        database_path=storage_dir / "day3.db",
        max_upload_mb=4,
        rate_limit_enabled=False,
    )
    ai = _PedagogicalDay3AI()
    app = create_app(settings=settings, ai_provider=ai)

    with TestClient(app) as client:
        up = client.post(
            "/api/documents/upload",
            files={"file": ("BJT_Biasing_Problems.pdf", _make_bjt_test_pdf(), "application/pdf")},
        )
        assert up.status_code == 201
        doc_id = up.json()["document_id"]

        run_res = client.post(
            "/api/classroom-runs",
            json={
                "document_id": doc_id,
                "learning_goal": "Master exact Thevenin Voltage-Divider Bias analysis and Q-point stability",
                "target_depth": "rigorous",
                "include_simulations": True,
                "include_discussions": True,
                "max_scenes": 9,
            },
        )
        assert run_res.status_code == 202
        run_id = run_res.json()["id"]

        outlined = _wait_for_run_terminal(client, run_id, {"awaiting_outline_confirmation", "failed"})
        assert outlined["status"] == "awaiting_outline_confirmation", outlined
        assert ai.teacher_prep_calls == 1
        assert ai.outline_calls == 1
        assert outlined["teacher_plan"] is not None
        assert "BJT" in outlined["teacher_plan"]["subject"]
        assert len(outlined["teacher_plan"]["likely_misconceptions"]) >= 1

        confirm = client.post(
            f"/api/classroom-runs/{run_id}/outline/confirm",
            json={"outline": outlined["outline"]},
        )
        assert confirm.status_code == 200

        done = _wait_for_run_terminal(client, run_id, {"completed", "failed"})
        assert done["status"] == "completed", f"error={done.get('error_code')}: {done.get('error_message')}"
        assert done["completed_scenes"] == 9
        assert done["failed_scenes"] == 0
        deck_id = done["deck_id"]

        deck_detail = client.get(f"/api/classroom-decks/{deck_id}").json()
        assert deck_detail["teacher_plan"]["subject"] == "Analog Electronics — BJT Biasing"

        scenes_resp = client.get(f"/api/classroom-decks/{deck_id}/scenes").json()
        scenes = scenes_resp["scenes"]
        assert len(scenes) == 9
        scene_types = [s["scene_type"] for s in scenes]
        assert scene_types == [
            "lecture_slide",
            "whiteboard_explanation",
            "derivation",
            "diagram",
            "interactive_simulation",
            "worked_example",
            "discussion",
            "quiz",
            "project_activity",
        ]

        # Verify distinct dedicated per-scene instructions and cross-scene continuity were sent in prompts
        assert any("SCENE ROLE: MATHEMATICAL DERIVATION" in sys_p for st, sys_p, _ in ai.scene_prompts if st == "derivation")
        later_prompt = ai.scene_prompts[-1][2]
        assert "TEACHER_PREPARATION_BLUEPRINT:" in later_prompt
        assert "PRIOR_CLASSROOM_CONTINUITY:" in later_prompt
        assert "RANKED_SOURCE_EVIDENCE_PASSAGES:" in later_prompt

        # Verify Day 3 specific structured content payloads
        sim_scene = next(s for s in scenes if s["scene_type"] == "interactive_simulation")
        assert sim_scene["content"]["kind"] == "interactive_simulation"
        assert sim_scene["content"]["simulation_kind"] == "circuit_operating_point"
        assert len(sim_scene["content"]["model_assumptions"]) >= 2
        assert sim_scene["content"]["operating_point_expr"] is not None
        assert sim_scene["content"]["diagram_visual"] is not None

        ex_scene = next(s for s in scenes if s["scene_type"] == "worked_example")
        assert ex_scene["content"]["approach"]
        assert len(ex_scene["content"]["common_mistakes"]) >= 1

        disc_scene = next(s for s in scenes if s["scene_type"] == "discussion")
        assert disc_scene["content"]["hint_before_reveal"]
        assert disc_scene["content"]["resolution_summary"]

        proj_scene = next(s for s in scenes if s["scene_type"] == "project_activity")
        assert proj_scene["content"]["kind"] == "project_activity"
        assert len(proj_scene["content"]["objectives"]) >= 2
        assert len(proj_scene["content"]["constraints"]) >= 2
        assert proj_scene["content"]["expected_output"]
        assert len(proj_scene["content"]["evaluation_rubric"]) >= 2


def test_day3_bjt_operating_point_simulation_physics_exactness():
    sim = build_bjt_operating_point_simulation(
        document_id="doc_bjt",
        source_refs=[SourceReference(document_id="doc_bjt", page_number=17, quote_snippet="Problem V1")],
    )
    param_ids = tuple(p.id for p in sim.parameters)
    assert param_ids == ("VCC", "R1", "R2", "RC", "RE", "beta")

    fn_vth = compile_safe_parametric_expression(sim.metrics[0].expression, allowed_vars=param_ids)
    fn_icq = compile_safe_parametric_expression(sim.metrics[1].expression, allowed_vars=param_ids)
    fn_vceq = compile_safe_parametric_expression(sim.metrics[2].expression, allowed_vars=param_ids)
    fn_op_x = compile_safe_parametric_expression(sim.operating_point_expr[0], allowed_vars=param_ids)
    fn_op_y = compile_safe_parametric_expression(sim.operating_point_expr[1], allowed_vars=param_ids)

    v1_env = {p.id: p.default_value for p in sim.parameters}
    vth = fn_vth(v1_env)
    icq = fn_icq(v1_env)
    vceq = fn_vceq(v1_env)
    assert vth == pytest.approx(3.1271, abs=1e-3)
    assert icq == pytest.approx(2.279, abs=0.02)
    assert vceq == pytest.approx(8.198, abs=0.05)
    assert fn_op_x(v1_env) == pytest.approx(vceq)
    assert fn_op_y(v1_env) == pytest.approx(icq)

    # Problem V3(d): halving beta from 120 to 60 produces small Q-point shift due to emitter feedback
    low_beta_env = {**v1_env, "beta": 60.0}
    icq_low_beta = fn_icq(low_beta_env)
    assert 2.0 < icq_low_beta < icq

    # High R2 drives transistor cleanly into saturation VCE(sat) = 0.2 V clamp
    sat_env = {**v1_env, "R2": 22.0}
    assert fn_vceq(sat_env) == pytest.approx(0.2, abs=1e-4)
    assert fn_icq(sat_env) == pytest.approx((18.0 - 0.2) / 4.3, abs=1e-3)


def test_day3_quality_validator_and_single_repair_retry(tmp_path: Path):
    doc = DocumentDetail(
        document_id="doc_test",
        filename="notes.pdf",
        file_size_bytes=1024,
        page_count=2,
        extracted_characters=200,
        section_count=1,
        has_selectable_text=True,
        heading_source="toc",
        text_page_count=2,
        empty_page_count=0,
        ocr_needed_page_count=0,
        extraction_status="completed",
        metadata=DocumentMetadata(title="Notes"),
        created_at="2026-01-01T00:00:00Z",
        pages=[
            DocumentPage(page_number=1, text="Voltage divider bias VTH and RTH determine BJT collector current ICQ.", char_count=70, word_count=11),
            DocumentPage(page_number=2, text="Active region satisfies VCE greater than VCE(sat).", char_count=51, word_count=8),
        ],
        sections=[
            DocumentSection(id="sec_1", order_index=0, title="Biasing", level=1, page_start=1, page_end=2, source="toc")
        ],
    )

    thin_derivation = ClassroomScene(
        scene_id="sc_1",
        scene_type="derivation",
        order_index=0,
        title="Thin Derivation",
        learning_objective="Derive exact voltage-divider bias equation carefully.",
        explanation="We show base current derivation across two resistors.",
        source_refs=[SourceReference(document_id="doc_test", page_number=1)],
        narration=NarrationScriptSpec(spoken_text="Derivation narration"),
        content=DerivationSceneContent(
            goal_statement="Solve IB",
            steps=[DerivationStepBlock(id="step_1", step_number=1, title="Only one", latex="I_B = 1", justification="short")],
        ),
    )
    rep = validate_scene_quality(thin_derivation, document=doc)
    assert not rep.passed
    assert any("at least 2 intermediate" in e for e in rep.errors)
    assert any("must justify why" in e for e in rep.errors)

    offtopic_quiz = ClassroomScene(
        scene_id="sc_2",
        scene_type="quiz",
        order_index=1,
        title="Random Quiz",
        learning_objective="Assess understanding of BJT operating stability.",
        explanation="Check what happens in prior circuit slides.",
        source_refs=[SourceReference(document_id="doc_test", page_number=1)],
        narration=NarrationScriptSpec(spoken_text="Quiz time"),
        content=QuizSceneContent(
            question_id="q_off",
            question_type="single_choice",
            prompt="Which medieval treaty ended the War of the Roses?",
            options=[QuizOption(id="opt_a", text="Treaty A"), QuizOption(id="opt_b", text="Treaty B")],
            correct_option_id="opt_a",
            explanation="Unrelated historical trivia instead of circuit concepts.",
        ),
    )
    q_rep = validate_scene_quality(offtopic_quiz, document=doc, taught_concepts_so_far=["Thevenin Voltage", "Emitter Degeneration", "ICQ"])
    assert not q_rep.passed
    assert any("topical alignment" in e for e in q_rep.errors)

    dup_coherence = validate_deck_coherence(
        [thin_derivation, thin_derivation.model_copy(update={"scene_id": "sc_2", "order_index": 1})],
        teacher_plan=TeacherPreparationPlan(subject="Electronics", learning_objectives=["Master BJT Bias"]),
    )
    assert not dup_coherence.passed
    assert len(dup_coherence.duplicate_pairs) == 1

    # End-to-end single repair retry through ClassroomGenerationService
    storage_dir = tmp_path / "repair_storage"
    settings = Settings(
        storage_dir=storage_dir,
        database_path=storage_dir / "repair.db",
        max_upload_mb=4,
        rate_limit_enabled=False,
    )
    ai = _PedagogicalDay3AI(trigger_repair_once_for_derivation=True)
    app = create_app(settings=settings, ai_provider=ai)
    with TestClient(app) as client:
        doc_id = client.post(
            "/api/documents/upload",
            files={"file": ("repair_test.pdf", _make_bjt_test_pdf(), "application/pdf")},
        ).json()["document_id"]
        run_id = client.post("/api/classroom-runs", json={"document_id": doc_id, "max_scenes": 3}).json()["id"]
        outlined = _wait_for_run_terminal(client, run_id, {"awaiting_outline_confirmation"})
        # Replace outline with a single derivation item to test exact single-retry repair
        deriv_item = {
            **outlined["outline"][0],
            "title": "Exact Thevenin Bias Derivation",
            "scene_type": "derivation",
            "source_pages": [2],
        }
        client.post(f"/api/classroom-runs/{run_id}/outline/confirm", json={"outline": [deriv_item]})
        done = _wait_for_run_terminal(client, run_id, {"completed", "failed"})
        assert done["status"] == "completed", f"error={done.get('error_code')}: {done.get('error_message')}"
        # Verify the derivation prompted twice (initial + 1 repair retry with QUALITY_REPAIR_NOTICE)
        deriv_prompts = [p for p in ai.scene_prompts if p[0] == "derivation"]
        assert len(deriv_prompts) == 2
        assert "QUALITY_REPAIR_NOTICE" in deriv_prompts[1][2]


class _SlimOnlyAI(AIProvider):
    """Mock accepting ONLY slim per-scene draft models (no unified _DraftClassroomScenePayload)."""

    def __init__(self) -> None:
        self.prep_prompts: list[str] = []

    @property
    def provider_name(self) -> str:
        return "mock-slim-only"

    @property
    def model_name(self) -> str:
        return "mock-slim"

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[Any],
        temperature: float = 0.2,
        max_output_tokens: int | None = None,
    ) -> StructuredGenerationResult[Any]:
        usage = AIUsageMetadata(provider="mock", model="mock-slim", latency_ms=2)
        if response_model is _DraftTeacherPlan:
            self.prep_prompts.append(user_prompt)
            return StructuredGenerationResult(
                parsed=_DraftTeacherPlan(
                    subject="Analog Electronics",
                    learning_objectives=["Apply Voltage-Divider Bias cleanly"],
                    prerequisites=["KVL"],
                ),
                raw_text="{}",
                usage=usage,
            )
        if response_model is _DraftClassroomOutline:
            return StructuredGenerationResult(
                parsed=_DraftClassroomOutline(
                    title="Slim Schema BJT Flow",
                    subject="Electronics",
                    items=[
                        _DraftOutlineItem(
                            title="1. Load Line Diagram",
                            scene_type="diagram",
                            learning_objective="Inspect circuit topology and collector loop.",
                            key_concepts=["Voltage-Divider Bias", "Load Line"],
                            source_pages=[1, 3],
                        ),
                        _DraftOutlineItem(
                            title="2. Biasing Check",
                            scene_type="quiz",
                            learning_objective="Check active region inequality.",
                            key_concepts=["Voltage-Divider Bias", "VCEQ"],
                            source_pages=[3],
                        ),
                    ],
                ),
                raw_text="{}",
                usage=usage,
            )
        if response_model is _DraftDiagramScene:
            return StructuredGenerationResult(
                parsed=_DraftDiagramScene(
                    title="1. Load Line Diagram",
                    learning_objective="Inspect circuit topology and collector loop.",
                    # Long >320 char explanation verifying diagram.inspection_callout clips cleanly <= 280!
                    explanation=("X" * 340) + " Detailed Voltage-Divider Bias collector-emitter loop diagram.",
                    spoken_text="Let us trace the collector and base loops on this diagram.",
                    source_quotes=[_SlimQuoteRef(page_number=1, quote_snippet="VDB circuit")],
                    diagram_kind="flowchart",
                    diagram_nodes=[
                        _SlimDiagramNode(id="n1", label="Base Divider", description="Establishes VTH across R2"),
                        _SlimDiagramNode(id="n2", label="Collector Loop", description="Fixes ICQ and VCEQ"),
                    ],
                    diagram_edges=[_SlimDiagramEdge(source_id="n1", target_id="n2", label="drives")],
                ),
                raw_text="{}",
                usage=usage,
            )
        if response_model is _DraftQuizScene:
            return StructuredGenerationResult(
                parsed=_DraftQuizScene(
                    title="2. Biasing Check",
                    learning_objective="Check active region inequality.",
                    explanation="Assess Voltage-Divider Bias active region limits.",
                    spoken_text="Check which condition guarantees active mode.",
                    source_quotes=[_SlimQuoteRef(page_number=3, quote_snippet="VCE > 0.2 V")],
                    quiz_prompt="Which inequality keeps the BJT out of saturation on the Voltage-Divider Bias load line?",
                    # 1-char IDs verifying safe normalization ("a" -> "opt_a")
                    quiz_options=[
                        _SlimQuizOption(id="a", text="VCEQ remains above VCE(sat) = 0.2 V"),
                        _SlimQuizOption(id="b", text="VBE drops below 0 V"),
                    ],
                    correct_option_id="a",
                    quiz_hint="Check the load line active boundary.",
                    quiz_explanation="In forward active mode, collector-emitter voltage VCEQ exceeds VCE(sat).",
                ),
                raw_text="{}",
                usage=usage,
            )
        raise AssertionError(f"Unexpected schema {response_model}")


def test_day3_slim_schemas_and_knowledge_graph_flattening(tmp_path: Path):
    for st in (
        "lecture_slide",
        "whiteboard_explanation",
        "derivation",
        "diagram",
        "interactive_simulation",
        "worked_example",
        "discussion",
        "quiz",
        "project_activity",
    ):
        cls = draft_model_for_scene_type(st)
        raw_schema = json.dumps(cls.model_json_schema())
        assert len(raw_schema) < 4500, f"{st} schema too large: {len(raw_schema)}"

    # Verify all non-BJT diagram builders produce valid VisualComponentSpec payloads
    for diag_kind in ("flowchart", "concept_map", "comparison_diagram", "labelled_illustration"):
        draft_diag = _DraftClassroomScenePayload(
            title="Signal Flow",
            learning_objective="Inspect all branches cleanly.",
            explanation="Clean diagram explanation.",
            spoken_text="Diagram narration",
            diagram_kind=diag_kind,
            diagram_nodes=[
                _DraftDiagramNode(id="n1", label="Stage 1", description="Input stage"),
                _DraftDiagramNode(id="n2", label="Stage 2", description="Gain stage"),
            ],
            diagram_edges=[_DraftDiagramEdge(source_id="n1", target_id="n2", label="feeds")],
        )
        spec = build_visual_spec_from_draft(
            document_id="doc_diag",
            scene_index=0,
            title="Signal Flow",
            description="Diagram test",
            objective="Inspect stages",
            source_refs=[SourceReference(document_id="doc_diag", page_number=1)],
            draft=draft_diag,
            fallback_concepts=["Input", "Gain"],
        )
        assert spec.visual_type == diag_kind

    storage_dir = tmp_path / "slim_storage"
    settings = Settings(
        storage_dir=storage_dir,
        database_path=storage_dir / "slim.db",
        max_upload_mb=4,
        rate_limit_enabled=False,
    )
    ai = _SlimOnlyAI()
    app = create_app(settings=settings, ai_provider=ai)
    with TestClient(app) as client:
        doc_id = client.post(
            "/api/documents/upload",
            files={"file": ("bjt_kg.pdf", _make_bjt_test_pdf(), "application/pdf")},
        ).json()["document_id"]

        # Persist real Day 6 Knowledge Graph in SQLite to test _build_knowledge_summary_hint traversal
        kg_repo = KnowledgeRepository(settings.database_path)
        kg_repo.save_knowledge_structure(
            DocumentKnowledgeResponse(
                overview=DocumentOverview(
                    document_id=doc_id,
                    title="BJT Biasing",
                    subject="Analog Electronics",
                    document_type="problem_set",
                    short_description="DC BJT biasing analysis",
                    total_pages=4,
                    chapter_count=1,
                    topic_count=2,
                    equation_count=1,
                    dependency_count=1,
                ),
                chapters=[
                    KnowledgeChapter(
                        id="ch_1",
                        title="Biasing Methods",
                        description="VDB core",
                        order_index=0,
                        start_page=1,
                        end_page=4,
                        topics=[
                            KnowledgeTopic(
                                id="top_1",
                                title="Base Divider Fundamentals",
                                description="Open-circuit voltage VTH",
                                chapter_id="ch_1",
                                start_page=1,
                                end_page=2,
                                order_index=0,
                                source_pages=[1, 2],
                            ),
                            KnowledgeTopic(
                                id="top_2",
                                title="Exact Thevenin Loop",
                                description="Solves IB and ICQ",
                                chapter_id="ch_1",
                                start_page=2,
                                end_page=3,
                                order_index=1,
                                source_pages=[2, 3],
                                equations=[
                                    KnowledgeEquation(
                                        id="eq_vth",
                                        name="Thevenin Voltage",
                                        latex=r"V_{TH} = V_{CC}\frac{R_2}{R_1+R_2}",
                                        description="Base equivalent voltage",
                                        topic_id="top_2",
                                        source_pages=[2],
                                    )
                                ],
                            ),
                        ],
                    )
                ],
                prerequisites=[
                    PrerequisiteEdge(
                        source_topic_id="top_2",
                        prerequisite_topic_id="top_1",
                        relationship_reason="Thevenin reduction uses open-circuit divider VTH",
                    )
                ],
            )
        )

        run_id = client.post("/api/classroom-runs", json={"document_id": doc_id, "max_scenes": 2}).json()["id"]
        outlined = _wait_for_run_terminal(client, run_id, {"awaiting_outline_confirmation", "failed"})
        assert outlined["status"] == "awaiting_outline_confirmation", outlined
        assert ai.prep_prompts
        assert "Base Divider Fundamentals" in ai.prep_prompts[0]
        assert "Thevenin Voltage" in ai.prep_prompts[0]
        assert "Prereq: 'Base Divider Fundamentals' -> 'Exact Thevenin Loop'" in ai.prep_prompts[0]

        client.post(f"/api/classroom-runs/{run_id}/outline/confirm", json={"outline": outlined["outline"]})
        done = _wait_for_run_terminal(client, run_id, {"completed", "failed"})
        assert done["status"] == "completed", f"error={done.get('error_code')}: {done.get('error_message')}"
        scenes = client.get(f"/api/classroom-decks/{done['deck_id']}/scenes").json()["scenes"]
        assert len(scenes) == 2
        quiz_content = scenes[1]["content"]
        assert quiz_content["options"][0]["id"] == "opt_a"
        assert quiz_content["correct_option_id"] == "opt_a"

