"""Pedagogical teacher preparation, scene-specific prompt architecture, and grounded visual/simulation helpers (Day 3)."""

from __future__ import annotations

import math
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models.classroom_run import ClassroomOutlineItem, TeacherPreparationPlan
from app.models.classroom_scene import (
    ClassroomSceneType,
    InteractiveSimulationContent,
    SimulationCurveSpec,
    SimulationMetricSpec,
    SimulationParameter,
    SimulationPreset,
)
from app.models.evidence import DocumentEvidenceUnit
from app.models.lesson import SourceReference
from app.models.visuals import (
    ComparisonColumn,
    ComparisonDiagramPayload,
    ConceptMapEdge,
    ConceptMapNode,
    ConceptMapPayload,
    FlowchartEdge,
    FlowchartNode,
    FlowchartPayload,
    IllustrationCallout,
    LabelledIllustrationPayload,
    VisualComponentSpec,
)
from app.services.visual_builders import build_bjt_voltage_divider_rich_visuals


# ==============================================================================
# Stage 1 Teacher Preparation & Outline Draft Models
# ==============================================================================


class _DraftTeacherPlan(BaseModel):
    subject: str = Field(min_length=1, max_length=120)
    learning_objectives: list[str] = Field(min_length=1, max_length=8)
    prerequisites: list[str] = Field(default_factory=list, max_length=6)
    concept_dependencies: list[str] = Field(default_factory=list, max_length=10)
    teaching_order: list[str] = Field(default_factory=list, max_length=10)
    difficult_concepts: list[str] = Field(default_factory=list, max_length=6)
    likely_misconceptions: list[str] = Field(default_factory=list, max_length=6)
    worked_examples_plan: list[str] = Field(default_factory=list, max_length=5)
    required_diagrams: list[str] = Field(default_factory=list, max_length=5)
    interactive_opportunities: list[str] = Field(default_factory=list, max_length=5)
    assessment_objectives: list[str] = Field(default_factory=list, max_length=6)
    source_limitations: list[str] = Field(default_factory=list, max_length=5)


class _DraftOutlineItem(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    scene_type: ClassroomSceneType = "lecture_slide"
    learning_objective: str = Field(min_length=1, max_length=400)
    key_concepts: list[str] = Field(default_factory=list, max_length=8)
    source_pages: list[int] = Field(default_factory=list, max_length=12)
    estimated_duration_seconds: int = Field(default=90, ge=15, le=900)
    teacher_guidance: str = Field(default="", max_length=320)


class _DraftClassroomOutline(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    description: str = Field(default="", max_length=500)
    subject: str = Field(default="", max_length=120)
    items: list[_DraftOutlineItem] = Field(min_length=1, max_length=10)


# ==============================================================================
# Scene Generation Draft Models (Gemini Grammar Safe & Richly Typed)
# ==============================================================================


class _DraftQuoteRef(BaseModel):
    page_number: int = Field(ge=1)
    quote_snippet: str = Field(default="", max_length=240)
    evidence_id: str | None = None


class _DraftGroundingClaim(BaseModel):
    claim: str = Field(min_length=1, max_length=360)
    basis: Literal["source_explicit", "domain_background", "illustrative_assumption"] = "source_explicit"
    source_pages: list[int] = Field(default_factory=list, max_length=6)


class _DraftSceneEquation(BaseModel):
    label: str = Field(min_length=1, max_length=100)
    latex: str = Field(min_length=1, max_length=400)
    meaning: str = Field(default="", max_length=320)


class _DraftSceneStep(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    explanation: str = Field(min_length=1, max_length=500)
    latex: str | None = None


class _DraftQuizOptionItem(BaseModel):
    id: str = Field(min_length=1, max_length=32)
    text: str = Field(min_length=1, max_length=300)


class _DraftDiscussionMessage(BaseModel):
    role: Literal["teacher", "classmate_curious", "classmate_pragmatic", "classmate_skeptic"] = (
        "classmate_curious"
    )
    speaker_name: str = Field(min_length=1, max_length=50)
    message: str = Field(min_length=1, max_length=600)


class _DraftSimParam(BaseModel):
    id: str = Field(min_length=1, max_length=20)
    label: str = Field(min_length=1, max_length=60)
    unit: str = Field(default="", max_length=20)
    min_value: float
    max_value: float
    step: float = 0.5
    default_value: float


class _DraftSimMetric(BaseModel):
    label: str = Field(min_length=1, max_length=60)
    expression: str = Field(min_length=1, max_length=140)
    unit: str = Field(default="", max_length=20)


class _DraftDiagramNode(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    label: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=200)


class _DraftDiagramEdge(BaseModel):
    source_id: str = Field(min_length=1, max_length=40)
    target_id: str = Field(min_length=1, max_length=40)
    label: str = Field(default="", max_length=60)


class _DraftProjectMilestone(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    deliverable: str = Field(min_length=1, max_length=320)
    guidance: str = Field(default="", max_length=360)


class _DraftClassroomScenePayload(BaseModel):
    """Unified Gemini-compatible draft schema enriched with Day 3 pedagogical & technical depth."""

    title: str = Field(min_length=1, max_length=180)
    learning_objective: str = Field(min_length=1, max_length=400)
    explanation: str = Field(min_length=1, max_length=1400)
    spoken_text: str = Field(min_length=1, max_length=2500)
    teacher_notes: str = Field(default="", max_length=600)
    misconception_watch: list[str] = Field(default_factory=list, max_length=5)
    prerequisite_concepts: list[str] = Field(default_factory=list, max_length=8)
    taught_concepts: list[str] = Field(default_factory=list, max_length=8)
    grounding_note: str = Field(default="", max_length=360)
    grounding_claims: list[_DraftGroundingClaim] = Field(default_factory=list, max_length=6)
    source_quotes: list[_DraftQuoteRef] = Field(default_factory=list, max_length=6)

    # Lecture slide fields
    subtitle: str = Field(default="", max_length=180)
    summary_bullets: list[str] = Field(default_factory=list, max_length=8)
    callout_label: str = Field(default="", max_length=80)
    callout_body: str = Field(default="", max_length=400)
    equations: list[_DraftSceneEquation] = Field(default_factory=list, max_length=4)

    # Whiteboard / Derivation / Worked Example shared step list
    steps: list[_DraftSceneStep] = Field(default_factory=list, max_length=8)
    approach: str = Field(default="", max_length=360)
    given_values: list[str] = Field(default_factory=list, max_length=10)
    final_answer: str = Field(default="", max_length=280)
    common_mistakes: list[str] = Field(default_factory=list, max_length=5)

    # Diagram structured specification
    diagram_kind: Literal["circuit_diagram", "flowchart", "concept_map", "comparison_diagram", "labelled_illustration"] = "concept_map"
    diagram_nodes: list[_DraftDiagramNode] = Field(default_factory=list, max_length=8)
    diagram_edges: list[_DraftDiagramEdge] = Field(default_factory=list, max_length=10)
    diagram_note: str = Field(default="", max_length=220)

    # Quiz fields
    quiz_prompt: str = Field(default="", max_length=600)
    quiz_options: list[_DraftQuizOptionItem] = Field(default_factory=list, max_length=6)
    correct_option_id: str = Field(default="", max_length=32)
    quiz_hint: str = Field(default="", max_length=300)
    quiz_explanation: str = Field(default="", max_length=800)
    common_misconception: str = Field(default="", max_length=400)

    # Interactive Simulation fields (legacy flat + rich multi-parameter array)
    simulation_kind: Literal["parametric_curve", "circuit_operating_point", "step_response", "harmonic_wave"] = "parametric_curve"
    simulation_prediction_prompt: str = Field(default="", max_length=300)
    simulation_params: list[_DraftSimParam] = Field(default_factory=list, max_length=6)
    simulation_param_id: str = Field(default="k", max_length=16)
    simulation_param_label: str = Field(default="Scale Factor k", max_length=60)
    simulation_param_unit: str = Field(default="", max_length=16)
    simulation_min: float = 1.0
    simulation_max: float = 10.0
    simulation_default: float = 3.0
    simulation_expression: str = Field(default="k * x", max_length=140)
    simulation_metric_expression: str = Field(default="k * 2", max_length=140)
    simulation_metrics: list[_DraftSimMetric] = Field(default_factory=list, max_length=5)
    simulation_x_label: str = Field(default="Input x", max_length=60)
    simulation_y_label: str = Field(default="Response y", max_length=60)
    simulation_x_unit: str = Field(default="", max_length=20)
    simulation_y_unit: str = Field(default="", max_length=20)
    simulation_x_min: float = 0.0
    simulation_x_max: float = 10.0
    simulation_y_min: float = 0.0
    simulation_y_max: float = 20.0
    simulation_assumptions: list[str] = Field(default_factory=list, max_length=6)

    # Discussion fields
    discussion_turns: list[_DraftDiscussionMessage] = Field(default_factory=list, max_length=6)
    discussion_hint_before_reveal: str = Field(default="", max_length=360)
    discussion_resolution_summary: str = Field(default="", max_length=500)

    # Project Activity fields
    project_objectives: list[str] = Field(default_factory=list, max_length=5)
    project_constraints: list[str] = Field(default_factory=list, max_length=5)
    project_expected_output: str = Field(default="", max_length=360)
    project_milestones: list[_DraftProjectMilestone] = Field(default_factory=list, max_length=6)
    project_rubric: list[str] = Field(default_factory=list, max_length=6)


# ==============================================================================
# Teacher Preparation & Dedicated Per-Scene Prompt Architecture
# ==============================================================================

TEACHER_PREP_SYSTEM_PROMPT = """You are a Master Subject Teacher preparing a structured lesson blueprint before entering the classroom.
Analyze the retrieved PDF passages and optional Knowledge Graph:
1. Identify measurable learning objectives and required student prerequisites.
2. Map concept dependencies into a strict cumulative teaching sequence (fundamentals -> models -> examples -> experiments -> checks).
3. Anticipate difficult concepts and specific learner misconceptions shown or implied by the material.
4. Select concrete worked examples, helpful visual diagrams, and candidate interactive simulations.
5. Explicitly record source_limitations whenever the uploaded pages lack numerical data, derivations, or diagrams so downstream scenes never fabricate claims.
Return structured JSON only."""


OUTLINE_FROM_PLAN_SYSTEM_PROMPT = """You are AI Learning Studio's Classroom Curriculum Architect.
Using the Teacher Preparation Plan and verified document pages, compose an ordered sequence of diverse classroom scenes (`ClassroomOutlineItem[]`) up to MAX_SCENES:
- Progress logically: foundation (`lecture_slide`) -> visual intuition (`whiteboard_explanation` or `diagram`) -> mathematical rigor (`derivation`) -> interactive intuition (`interactive_simulation`) -> application (`worked_example`) -> peer inquiry (`discussion`) -> synthesis/check (`quiz` or `project_activity`).
- Ensure EVERY item has a distinct conceptual focus (no repetitive/duplicate topics) and valid 1-based `source_pages` strictly inside the provided document context.
- Worked examples and quizzes MUST appear after the concepts/equations they rely on have been introduced."""


SCENE_TYPE_SYSTEM_INSTRUCTIONS: dict[ClassroomSceneType, str] = {
    "lecture_slide": (
        "SCENE ROLE: LECTURE SLIDE. Teach ONE coherent foundational idea crisply.\n"
        "- Provide a sharp subtitle and 3–5 concise summary bullets (no long paragraphs).\n"
        "- Include 1–2 essential equations with explicit variable meanings and units, plus 1 key insight or common pitfall callout.\n"
        "- Cite supporting PDF pages directly and distinguish PDF facts from background framing."
    ),
    "whiteboard_explanation": (
        "SCENE ROLE: PROGRESSIVE WHITEBOARD WALKTHROUGH. Reveal visual reasoning step by step.\n"
        "- Supply 2–5 ordered `steps[]`, each representing a distinct progressive board state.\n"
        "- Each step must name what is drawn/revealed and explain WHY it matters before moving to the next step.\n"
        "- Synchronize spoken narration with the progressive board steps and attach core equations where derived."
    ),
    "derivation": (
        "SCENE ROLE: MATHEMATICAL DERIVATION. Never skip algebraic or physical transformations.\n"
        "- Supply 3–6 explicit intermediate `steps[]` with valid LaTeX (`latex`) and non-trivial `explanation` justifying each transformation (e.g., KVL loop, Thevenin equivalence, substitution).\n"
        "- Define every variable symbol and engineering unit (`V`, `mA`, `kOhm`, `Ohm`) cleanly in `equations[]` or step justifications."
    ),
    "diagram": (
        "SCENE ROLE: STRUCTURED DIAGRAM / SCHEMATIC. Build visual structure and relationships.\n"
        "- Select `diagram_kind` (`circuit_diagram`, `flowchart`, `concept_map`, `comparison_diagram`, or `labelled_illustration`).\n"
        "- Provide clear `diagram_nodes` (labeled concepts/stages/components with concise descriptions) and `diagram_edges` showing relationship/signal/process direction.\n"
        "- Never invent specific experimental data or circuit schematics unsupported by the source; mark conceptual illustrations clearly in `grounding_note`."
    ),
    "interactive_simulation": (
        "SCENE ROLE: INTERACTIVE PARAMETERIZED SIMULATION LAB.\n"
        "- Formulate a genuine, dimensionally consistent mathematical/physical model over 1–5 named parameters (`simulation_params[]`) with realistic physical `min_value`, `max_value`, `step`, `default_value`, and engineering `unit`.\n"
        "- Use ONLY pure safe algebraic expressions over parameter IDs, `x`, and (`+`, `-`, `*`, `/`, `^`, `sin`, `cos`, `tan`, `exp`, `ln`, `log10`, `sqrt`, `abs`, `min`, `max`). NO HTML, NO JavaScript.\n"
        "- Provide `simulation_prediction_prompt` asking students to predict before adjusting controls, `simulation_metrics[]`, and explicit `simulation_assumptions[]` stating idealized assumptions (e.g., Silicon VBE = 0.7 V)."
    ),
    "worked_example": (
        "SCENE ROLE: WORKED NUMERICAL EXAMPLE.\n"
        "- State the concrete problem grounded in the PDF (`explanation`), itemize every given quantity with units in `given_values[]`, explain the chosen method in `approach`, walk cleanly through numbered `steps[]` (with LaTeX substitutions & units), state `final_answer` with exact units, and warn of `common_mistakes[]`.\n"
        "- Explicitly build upon concepts introduced in earlier scenes rather than repeating basic definitions."
    ),
    "discussion": (
        "SCENE ROLE: CLASSROOM PEER DISCUSSION.\n"
        "- Pose an open conceptual question (`quiz_prompt`) probing deep understanding or a likely misconception.\n"
        "- Author 2–4 natural turns (`discussion_turns[]`) between `classmate_curious` / `classmate_skeptic` voicing plausible misconceptions and `teacher` probing/clarifying.\n"
        "- Provide `discussion_hint_before_reveal` so learners think first before seeing `discussion_resolution_summary`."
    ),
    "quiz": (
        "SCENE ROLE: FORMATIVE ASSESSMENT CHECKPOINT.\n"
        "- Test an objective explicitly taught in earlier scenes (never ask untested trivia!).\n"
        "- Provide a clear stem (`quiz_prompt`), 3–4 non-overlapping choices (`quiz_options[]`), exact `correct_option_id`, helpful `quiz_hint`, complete `quiz_explanation` citing the source page, and `common_misconception` addressing tempting distractors."
    ),
    "project_activity": (
        "SCENE ROLE: APPLIED PROJECT / DESIGN ACTIVITY.\n"
        "- Define a realistic mini-engineering or analytical task grounded in the document (`title`, `explanation`).\n"
        "- Specify `project_objectives[]`, practical `project_constraints[]`, `project_expected_output`, 2–4 concrete `project_milestones[]`, and an explicit `project_rubric[]` for evaluation."
    ),
}


def build_teacher_prep_prompt(
    *,
    doc_title: str,
    total_pages: int,
    learning_goal: str,
    target_depth: str,
    knowledge_summary: str,
    context_rendered: str,
) -> str:
    return (
        f"DOCUMENT_TITLE: {doc_title}\n"
        f"TOTAL_PAGES: {total_pages}\n"
        f"TARGET_DEPTH: {target_depth}\n"
        f"LEARNER_GOAL: {learning_goal or 'Develop deep conceptual mastery and problem-solving fluency'}\n\n"
        f"{f'KNOWLEDGE_GRAPH_INDEX:{chr(10)}{knowledge_summary}{chr(10)}{chr(10)}' if knowledge_summary else ''}"
        f"RETRIEVED_SOURCE_PASSAGES:\n{context_rendered}"
    )


def build_scene_generation_prompt(
    *,
    item: ClassroomOutlineItem,
    total_scenes: int,
    teacher_plan: TeacherPreparationPlan | None,
    taught_concepts_so_far: list[str],
    introduced_equations_so_far: list[str],
    prior_scene_summaries: list[str],
    evidence_units: list[DocumentEvidenceUnit],
    allowed_pages: list[int],
    topic_context_rendered: str,
    repair_feedback: str = "",
) -> str:
    plan_block = ""
    if teacher_plan is not None:
        plan_block = (
            "TEACHER_PREPARATION_BLUEPRINT:\n"
            f"- Subject: {teacher_plan.subject}\n"
            f"- Core Objectives: {'; '.join(teacher_plan.learning_objectives[:5])}\n"
            f"- Difficult Concepts: {'; '.join(teacher_plan.difficult_concepts[:4])}\n"
            f"- Likely Misconceptions: {'; '.join(teacher_plan.likely_misconceptions[:4])}\n"
            f"- Source Limitations to Respect: {'; '.join(teacher_plan.source_limitations[:3]) or 'None noted'}\n\n"
        )

    continuity_block = (
        "PRIOR_CLASSROOM_CONTINUITY:\n"
        f"- Concepts Already Taught (DO NOT redefine verbatim; build on them): "
        f"{', '.join(taught_concepts_so_far[-10:]) or 'None yet (this is an introductory scene)'}\n"
        f"- Equations Already Introduced: {', '.join(introduced_equations_so_far[-6:]) or 'None yet'}\n"
        f"- Prior Scenes Covered: {' -> '.join(prior_scene_summaries[-4:]) or 'None yet'}\n\n"
    )

    ev_lines = []
    for u in evidence_units[:8]:
        ev_lines.append(f"- [{u.evidence_id} | p.{u.page_number}] {u.text[:220]}")
    evidence_block = (
        "RANKED_SOURCE_EVIDENCE_PASSAGES:\n" + ("\n".join(ev_lines) if ev_lines else "- Use only verified pages below.") + "\n\n"
    )

    repair_block = (
        f"QUALITY_REPAIR_NOTICE (Fix these defects from previous attempt):\n{repair_feedback}\n\n"
        if repair_feedback
        else ""
    )

    return (
        f"{repair_block}"
        f"SCENE_POSITION: {item.position + 1} of {total_scenes}\n"
        f"SCENE_TYPE: {item.scene_type}\n"
        f"TITLE: {item.title}\n"
        f"LEARNING_OBJECTIVE: {item.learning_objective}\n"
        f"KEY_CONCEPTS: {', '.join(item.key_concepts) or 'Use verified concepts from source pages'}\n"
        f"TEACHER_GUIDANCE: {item.teacher_guidance or 'Clear progressive pedagogy'}\n"
        f"ALLOWED_SOURCE_PAGES: {allowed_pages}\n\n"
        f"{plan_block}"
        f"{continuity_block}"
        f"{evidence_block}"
        f"EPISTEMIC_GROUNDING_REQUIREMENTS:\n"
        f"- Populate `source_quotes[]` with verified page numbers from {allowed_pages} and exact short excerpts.\n"
        f"- Populate `grounding_claims[]` tagging claims as 'source_explicit', 'domain_background', or 'illustrative_assumption'.\n"
        f"- Populate `prerequisite_concepts[]` and `taught_concepts[]` concisely so later scenes stay cohesive.\n\n"
        f"TOPIC_SOURCE_PAGES:\n{topic_context_rendered}"
    )


# ==============================================================================
# Domain-Authentic BJT Physics Model & Structured Diagram Helpers
# ==============================================================================


def is_bjt_biasing_context(*texts: str) -> bool:
    joined = " ".join(texts).lower()
    return any(tok in joined for tok in ("bjt", "voltage-divider bias", "q-point", "base-emitter", "thevenin", "vce", "icq"))


def build_bjt_operating_point_simulation(
    *,
    document_id: str,
    source_refs: list[SourceReference],
) -> InteractiveSimulationContent:
    """Verified active/saturation-clamped Thevenin Voltage-Divider Bias BJT simulator.

    Physical Equations (Standard Silicon npn CE Stage, grounded in PDF pp. 5, 17-18):
      VTH = VCC * R2 / (R1 + R2)  [V]
      RTH = (R1 * R2) / (R1 + R2) [kOhm]
      IB  = max(0, (VTH - 0.7) / (RTH + (beta + 1) * RE)) [mA]
      IC_active = beta * IB [mA]
      IC_sat    = max(0, (VCC - 0.2) / (RC + RE)) [mA]
      ICQ = min(IC_sat, IC_active) [mA]
      VCEQ = max(0.2, VCC - ICQ * (RC + RE)) [V]
      DC Load Line: IC(VCE) = max(0, (VCC - x) / (RC + RE)) [mA]
    """
    rich = build_bjt_voltage_divider_rich_visuals(
        document_id=document_id,
        refs_p5=[r for r in source_refs if r.page_number <= 10] or source_refs[:1],
        refs_p17=[r for r in source_refs if r.page_number >= 11] or source_refs[:1],
    )
    circuit_spec = rich[0]

    vth_expr = "VCC*R2/(R1+R2)"
    rth_expr = "R1*R2/(R1+R2)"
    ib_expr = f"max(0,({vth_expr}-0.7)/({rth_expr}+(beta+1)*RE))"
    icsat_expr = "max(0,VCC-0.2)/(RC+RE)"
    icq_expr = f"min({icsat_expr},beta*{ib_expr})"
    vceq_expr = f"max(0.2,VCC-beta*{ib_expr}*(RC+RE))"

    return InteractiveSimulationContent(
        simulation_kind="circuit_operating_point",
        prediction_prompt=(
            "Predict before sliding: Starting from Problem V1 (VCC = 18 V, R1 = 39 kOhm, R2 = 8.2 kOhm), "
            "if R2 is doubled toward 16 kOhm, does VCEQ rise toward cutoff or fall toward saturation?"
        ),
        parameters=[
            SimulationParameter(id="VCC", label="Supply VCC", unit="V", min_value=6.0, max_value=24.0, step=0.5, default_value=18.0),
            SimulationParameter(id="R1", label="Upper Divider R1", unit="kOhm", min_value=10.0, max_value=82.0, step=1.0, default_value=39.0),
            SimulationParameter(id="R2", label="Lower Divider R2", unit="kOhm", min_value=2.0, max_value=33.0, step=0.2, default_value=8.2),
            SimulationParameter(id="RC", label="Collector Resistor RC", unit="kOhm", min_value=0.5, max_value=6.8, step=0.1, default_value=3.3),
            SimulationParameter(id="RE", label="Emitter Resistor RE", unit="kOhm", min_value=0.2, max_value=3.3, step=0.1, default_value=1.0),
            SimulationParameter(id="beta", label="Current Gain beta (hFE)", unit="", min_value=40.0, max_value=250.0, step=10.0, default_value=120.0),
        ],
        presets=[
            SimulationPreset(
                id="preset_v1_exact",
                label="Problem V1/V3 (beta=120)",
                description="Source circuit defaults from PDF pp. 17-18",
                values={"VCC": 18.0, "R1": 39.0, "R2": 8.2, "RC": 3.3, "RE": 1.0, "beta": 120.0},
            ),
            SimulationPreset(
                id="preset_v3_low_beta",
                label="Problem V3(d) (beta=60)",
                description="Halving beta demonstrates Q-point stability",
                values={"VCC": 18.0, "R1": 39.0, "R2": 8.2, "RC": 3.3, "RE": 1.0, "beta": 60.0},
            ),
            SimulationPreset(
                id="preset_near_sat",
                label="High R2 (Near Saturation)",
                description="Raises VTH and pushes VCEQ toward VCE(sat) = 0.2 V",
                values={"VCC": 18.0, "R1": 39.0, "R2": 22.0, "RC": 3.3, "RE": 1.0, "beta": 120.0},
            ),
        ],
        x_axis_label="Collector-Emitter Voltage VCE",
        y_axis_label="Collector Current IC",
        x_unit="V",
        y_unit="mA",
        x_range=(0.0, 24.0),
        y_range=(0.0, 8.0),
        curves=[
            SimulationCurveSpec(
                id="curve_dc_load_line",
                label="DC Load Line IC = (VCC - VCE) / (RC + RE)",
                expression="max(0, (VCC - x) / (RC + RE))",
                color="pine",
            )
        ],
        metrics=[
            SimulationMetricSpec(id="m_vth", label="Thevenin VTH", expression=vth_expr, unit="V", format_precision=2),
            SimulationMetricSpec(id="m_icq", label="Collector ICQ", expression=icq_expr, unit="mA", format_precision=2),
            SimulationMetricSpec(id="m_vceq", label="Operating VCEQ", expression=vceq_expr, unit="V", format_precision=2),
        ],
        operating_point_expr=(vceq_expr, icq_expr),
        diagram_visual=circuit_spec,
        model_assumptions=[
            "Illustrative active/saturation DC Thevenin operating-point model for Silicon npn BJT (VBE = 0.7 V when conducting, VCE(sat) = 0.2 V).",
            "Capacitors treated as open circuits and Early effect (VA -> infinity) neglected per PDF Page 1 conventions.",
            "Currents evaluate cleanly in mA when resistors are entered in kOhm and voltages in Volts.",
        ],
        insight_rules=[
            "With V1 values (VCC=18 V, R1=39 kOhm, R2=8.2 kOhm, RC=3.3 kOhm, RE=1 kOhm, beta=120), exact Thevenin gives VTH = 3.13 V, ICQ ~ 2.27 mA, and VCEQ ~ 8.23 V.",
            "Switching preset from beta = 120 to beta = 60 causes only a slight ICQ drop because (beta+1)*RE >> RTH stabilizes the base bias.",
            "Raising R2 pushes VTH upward, driving ICQ up along the DC load line until clamped at VCE(sat) = 0.2 V.",
        ],
    )


def build_visual_spec_from_draft(
    *,
    document_id: str,
    scene_index: int,
    title: str,
    description: str,
    objective: str,
    source_refs: list[SourceReference],
    draft: _DraftClassroomScenePayload,
    fallback_concepts: list[str],
) -> VisualComponentSpec:
    """Convert draft diagram fields into a validated Day 12 VisualComponentSpec cleanly."""
    if is_bjt_biasing_context(title, description, " ".join(fallback_concepts)) and draft.diagram_kind == "circuit_diagram":
        rich = build_bjt_voltage_divider_rich_visuals(
            document_id=document_id,
            refs_p5=[r for r in source_refs if r.page_number <= 10] or source_refs[:1],
            refs_p17=[r for r in source_refs if r.page_number >= 11] or source_refs[:1],
        )
        return rich[0]

    raw_nodes = draft.diagram_nodes or [
        _DraftDiagramNode(id=f"n_{idx + 1}", label=c[:60], description=description[:120])
        for idx, c in enumerate((fallback_concepts or ["Input", "Mechanism", "Output"])[:5])
    ]
    if len(raw_nodes) < 2:
        raw_nodes.append(_DraftDiagramNode(id="n_outcome", label="Result / Application", description=objective[:120]))

    safe_nodes: list[tuple[str, str, str]] = []
    seen_ids: set[str] = set()
    for idx, n in enumerate(raw_nodes[:8]):
        nid = f"diag_{scene_index + 1}_n{idx + 1}"
        if n.id not in seen_ids:
            seen_ids.add(n.id)
        safe_nodes.append((nid, n.label[:70], (n.description or description)[:180]))

    old_to_safe = {raw.id: safe_nodes[idx][0] for idx, raw in enumerate(raw_nodes[: len(safe_nodes)])}
    edges_pairs: list[tuple[str, str, str]] = []
    for e in draft.diagram_edges[:10]:
        s = old_to_safe.get(e.source_id)
        t = old_to_safe.get(e.target_id)
        if s and t and s != t:
            edges_pairs.append((s, t, (e.label or "relates to")[:50]))
    if not edges_pairs:
        for idx in range(len(safe_nodes) - 1):
            edges_pairs.append((safe_nodes[idx][0], safe_nodes[idx + 1][0], "leads to"))

    kind = draft.diagram_kind
    if kind == "circuit_diagram":
        # Without explicit domain circuit builder, downgrade cleanly to explanatory flowchart of stages
        kind = "flowchart"

    if kind == "flowchart":
        fc_nodes = [
            FlowchartNode(
                id=nid,
                kind="start_end" if (idx == 0 or idx == len(safe_nodes) - 1) else "process",
                label=lbl[:95],
                detail=desc[:175],
            )
            for idx, (nid, lbl, desc) in enumerate(safe_nodes)
        ]
        fc_edges = [
            FlowchartEdge(
                id=f"fe_{scene_index + 1}_{idx + 1}",
                from_id=s,
                to_id=t,
                label=lbl[:45],
            )
            for idx, (s, t, lbl) in enumerate(edges_pairs)
        ]
        return VisualComponentSpec(
            id=f"vis_fc_{scene_index + 1}",
            visual_type="flowchart",
            title=title[:130],
            description=description[:300],
            grounding_mode="source_derived" if source_refs else "conceptual_model",
            accessible_description=objective[:300],
            source_refs=source_refs[:4],
            payload=FlowchartPayload(nodes=fc_nodes, edges=fc_edges),
        )

    if kind == "comparison_diagram":
        cols = [
            ComparisonColumn(
                id=nid,
                title=lbl[:75],
                badge=f"Option {idx + 1}",
                items=[desc[:195]] if desc else [lbl[:195]],
            )
            for idx, (nid, lbl, desc) in enumerate(safe_nodes[:4])
        ]
        if len(cols) < 2:
            cols.append(
                ComparisonColumn(
                    id=f"col_b_{scene_index+1}",
                    title="Alternative",
                    items=[objective[:195] or "Alternative configuration"],
                )
            )
        return VisualComponentSpec(
            id=f"vis_cmp_{scene_index + 1}",
            visual_type="comparison_diagram",
            title=title[:130],
            description=description[:300],
            grounding_mode="conceptual_model",
            accessible_description=objective[:300],
            source_refs=source_refs[:4],
            payload=ComparisonDiagramPayload(columns=cols),
        )

    if kind == "labelled_illustration":
        callouts = [
            IllustrationCallout(
                id=nid,
                part_name=lbl[:70],
                description=(desc or lbl)[:215],
                anchor_x=20.0 + ((idx * 18.0) % 60.0),
                anchor_y=25.0 + ((idx * 16.0) % 50.0),
                label_x=22.0 + ((idx * 18.0) % 60.0),
                label_y=15.0 + ((idx * 18.0) % 65.0),
            )
            for idx, (nid, lbl, desc) in enumerate(safe_nodes[:6])
        ]
        return VisualComponentSpec(
            id=f"vis_ill_{scene_index + 1}",
            visual_type="labelled_illustration",
            title=title[:130],
            description=description[:300],
            grounding_mode="conceptual_model",
            accessible_description=objective[:300],
            source_refs=source_refs[:4],
            payload=LabelledIllustrationPayload(
                domain="engineering",
                base_structure_title=title[:90],
                callouts=callouts,
            ),
        )

    # Default clean concept map
    cm_nodes = [
        ConceptMapNode(
            id=nid,
            label=lbl[:95],
            group="Core" if idx == 0 else "Related",
            source_pages=[r.page_number for r in source_refs[:4]],
        )
        for idx, (nid, lbl, _desc) in enumerate(safe_nodes)
    ]
    cm_edges = [
        ConceptMapEdge(
            id=f"ce_{scene_index + 1}_{idx + 1}",
            from_id=s,
            to_id=t,
            label=lbl[:75],
        )
        for idx, (s, t, lbl) in enumerate(edges_pairs)
    ]
    return VisualComponentSpec(
        id=f"vis_cm_{scene_index + 1}",
        visual_type="concept_map",
        title=title[:130],
        description=description[:300],
        grounding_mode="source_derived" if source_refs else "conceptual_model",
        accessible_description=objective[:300],
        source_refs=source_refs[:4],
        payload=ConceptMapPayload(nodes=cm_nodes, edges=cm_edges),
    )
