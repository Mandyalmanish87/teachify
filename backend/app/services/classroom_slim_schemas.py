"""Compact per-scene Pydantic draft schemas & verified BJT simulator builder (Day 3)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models.classroom_scene import (
    ClassroomSceneType,
    InteractiveSimulationContent,
    SimulationCurveSpec,
    SimulationMetricSpec,
    SimulationParameter,
    SimulationPreset,
)
from app.models.lesson import SourceReference
from app.services.classroom_pedagogy import (
    _DraftClassroomScenePayload,
    _DraftDiagramEdge,
    _DraftDiagramNode,
    _DraftDiscussionMessage,
    _DraftGroundingClaim,
    _DraftProjectMilestone,
    _DraftQuizOptionItem,
    _DraftQuoteRef,
    _DraftSceneEquation,
    _DraftSceneStep,
    _DraftSimMetric,
    _DraftSimParam,
)
from app.services.visual_builders import build_bjt_voltage_divider_rich_visuals


def _clip(text: str | None, max_len: int, default: str = "") -> str:
    cleaned = str(text or "").strip()
    if not cleaned:
        return default
    return cleaned[:max_len]


def _normalize_basis(
    raw: str | None,
) -> Literal["source_explicit", "domain_background", "illustrative_assumption"]:
    val = str(raw or "").strip().lower()
    if val in {"source_explicit", "domain_background", "illustrative_assumption"}:
        return val  # type: ignore[return-value]
    if "assum" in val or "illustrat" in val:
        return "illustrative_assumption"
    if "domain" in val or "background" in val:
        return "domain_background"
    return "source_explicit"


def _normalize_role(
    raw: str | None,
) -> Literal["teacher", "classmate_curious", "classmate_pragmatic", "classmate_skeptic"]:
    val = str(raw or "").strip().lower()
    if val in {"teacher", "classmate_curious", "classmate_pragmatic", "classmate_skeptic"}:
        return val  # type: ignore[return-value]
    if "teach" in val:
        return "teacher"
    if "skep" in val:
        return "classmate_skeptic"
    if "prag" in val:
        return "classmate_pragmatic"
    return "classmate_curious"


def _normalize_diagram_kind(
    raw: str | None,
) -> Literal["circuit_diagram", "flowchart", "concept_map", "comparison_diagram", "labelled_illustration"]:
    val = str(raw or "").strip().lower()
    if val in {"circuit_diagram", "flowchart", "concept_map", "comparison_diagram", "labelled_illustration"}:
        return val  # type: ignore[return-value]
    if "circuit" in val:
        return "circuit_diagram"
    if "flow" in val:
        return "flowchart"
    if "compar" in val:
        return "comparison_diagram"
    if "label" in val or "illust" in val:
        return "labelled_illustration"
    return "concept_map"


def _normalize_sim_kind(
    raw: str | None,
) -> Literal["parametric_curve", "circuit_operating_point", "step_response", "harmonic_wave"]:
    val = str(raw or "").strip().lower()
    if val in {"parametric_curve", "circuit_operating_point", "step_response", "harmonic_wave"}:
        return val  # type: ignore[return-value]
    if "circuit" in val or "operating" in val:
        return "circuit_operating_point"
    return "parametric_curve"


class _SlimQuoteRef(BaseModel):
    page_number: int = 1
    quote_snippet: str = ""


class _SlimGroundingClaim(BaseModel):
    claim: str
    basis: str = "source_explicit"
    source_pages: list[int] = Field(default_factory=list)


class _SlimSceneEquation(BaseModel):
    label: str
    latex: str
    meaning: str = ""


class _SlimSceneStep(BaseModel):
    title: str
    explanation: str
    latex: str = ""


class _SlimDiagramNode(BaseModel):
    id: str
    label: str
    description: str = ""


class _SlimDiagramEdge(BaseModel):
    source_id: str
    target_id: str
    label: str = ""


class _SlimQuizOption(BaseModel):
    id: str
    text: str


class _SlimDiscussionMessage(BaseModel):
    role: str = "classmate_curious"
    speaker_name: str
    message: str


class _SlimSimParam(BaseModel):
    id: str
    label: str
    unit: str = ""
    min_value: float = 0.0
    max_value: float = 10.0
    step: float = 0.5
    default_value: float = 5.0


class _SlimSimMetric(BaseModel):
    label: str
    expression: str
    unit: str = ""


class _SlimProjectMilestone(BaseModel):
    title: str
    deliverable: str
    guidance: str = ""


class _SlimSceneBase(BaseModel):
    title: str
    learning_objective: str
    explanation: str
    spoken_text: str
    teacher_notes: str = ""
    prerequisite_concepts: list[str] = Field(default_factory=list)
    taught_concepts: list[str] = Field(default_factory=list)
    grounding_note: str = ""
    grounding_claims: list[_SlimGroundingClaim] = Field(default_factory=list)
    source_quotes: list[_SlimQuoteRef] = Field(default_factory=list)

    def _base_kwargs(self) -> dict[str, Any]:
        return {
            "title": _clip(self.title, 180, "Classroom Scene"),
            "learning_objective": _clip(self.learning_objective, 400, "Understand the core idea"),
            "explanation": _clip(self.explanation, 1400, "Teacher explanation grounded in the source."),
            "spoken_text": _clip(self.spoken_text, 2500, "Let us inspect this concept carefully."),
            "teacher_notes": _clip(self.teacher_notes, 600),
            "prerequisite_concepts": [_clip(c, 80) for c in self.prerequisite_concepts[:8] if _clip(c, 80)],
            "taught_concepts": [_clip(c, 80) for c in self.taught_concepts[:8] if _clip(c, 80)],
            "grounding_note": _clip(self.grounding_note, 360),
            "grounding_claims": [
                _DraftGroundingClaim(
                    claim=_clip(c.claim, 360, "Source-supported point"),
                    basis=_normalize_basis(c.basis),
                    source_pages=[max(1, int(p)) for p in c.source_pages[:6]],
                )
                for c in self.grounding_claims[:6]
                if _clip(c.claim, 360)
            ],
            "source_quotes": [
                _DraftQuoteRef(
                    page_number=max(1, int(q.page_number or 1)),
                    quote_snippet=_clip(q.quote_snippet, 240),
                )
                for q in self.source_quotes[:6]
            ],
        }

    def to_unified_draft(self) -> _DraftClassroomScenePayload:
        return _DraftClassroomScenePayload(**self._base_kwargs())


def _convert_equations(items: list[_SlimSceneEquation]) -> list[_DraftSceneEquation]:
    out: list[_DraftSceneEquation] = []
    for eq in items[:4]:
        lbl = _clip(eq.label, 100)
        ltx = _clip(eq.latex, 400)
        if lbl and ltx:
            out.append(_DraftSceneEquation(label=lbl, latex=ltx, meaning=_clip(eq.meaning, 320)))
    return out


def _convert_steps(items: list[_SlimSceneStep]) -> list[_DraftSceneStep]:
    out: list[_DraftSceneStep] = []
    for st in items[:8]:
        t = _clip(st.title, 120)
        ex = _clip(st.explanation, 500)
        ltx = _clip(st.latex, 500) if st.latex and _clip(st.latex, 500) else None
        if t and ex:
            out.append(_DraftSceneStep(title=t, explanation=ex, latex=ltx))
    return out


class _DraftSlideScene(_SlimSceneBase):
    subtitle: str = ""
    summary_bullets: list[str] = Field(default_factory=list)
    callout_label: str = ""
    callout_body: str = ""
    equations: list[_SlimSceneEquation] = Field(default_factory=list)

    def to_unified_draft(self) -> _DraftClassroomScenePayload:
        return _DraftClassroomScenePayload(
            **self._base_kwargs(),
            subtitle=_clip(self.subtitle, 180),
            summary_bullets=[_clip(b, 260) for b in self.summary_bullets[:8] if _clip(b, 260)],
            callout_label=_clip(self.callout_label, 80),
            callout_body=_clip(self.callout_body, 400),
            equations=_convert_equations(self.equations),
        )


class _DraftWhiteboardScene(_SlimSceneBase):
    steps: list[_SlimSceneStep] = Field(default_factory=list)
    equations: list[_SlimSceneEquation] = Field(default_factory=list)

    def to_unified_draft(self) -> _DraftClassroomScenePayload:
        return _DraftClassroomScenePayload(
            **self._base_kwargs(),
            steps=_convert_steps(self.steps),
            equations=_convert_equations(self.equations),
        )


class _DraftDerivationScene(_SlimSceneBase):
    steps: list[_SlimSceneStep] = Field(default_factory=list)
    equations: list[_SlimSceneEquation] = Field(default_factory=list)

    def to_unified_draft(self) -> _DraftClassroomScenePayload:
        return _DraftClassroomScenePayload(
            **self._base_kwargs(),
            steps=_convert_steps(self.steps),
            equations=_convert_equations(self.equations),
        )


class _DraftDiagramScene(_SlimSceneBase):
    diagram_kind: str = "concept_map"
    diagram_nodes: list[_SlimDiagramNode] = Field(default_factory=list)
    diagram_edges: list[_SlimDiagramEdge] = Field(default_factory=list)
    diagram_note: str = ""

    def to_unified_draft(self) -> _DraftClassroomScenePayload:
        return _DraftClassroomScenePayload(
            **self._base_kwargs(),
            diagram_kind=_normalize_diagram_kind(self.diagram_kind),
            diagram_nodes=[
                _DraftDiagramNode(
                    id=_clip(n.id, 40, f"n_{i+1}"),
                    label=_clip(n.label, 80, "Element"),
                    description=_clip(n.description, 200),
                )
                for i, n in enumerate(self.diagram_nodes[:8])
                if _clip(n.label, 80)
            ],
            diagram_edges=[
                _DraftDiagramEdge(
                    source_id=_clip(e.source_id, 40, "n_1"),
                    target_id=_clip(e.target_id, 40, "n_2"),
                    label=_clip(e.label, 60),
                )
                for e in self.diagram_edges[:10]
                if _clip(e.source_id, 40) and _clip(e.target_id, 40)
            ],
            diagram_note=_clip(self.diagram_note, 220),
        )


class _DraftSimulationScene(_SlimSceneBase):
    simulation_kind: str = "parametric_curve"
    simulation_prediction_prompt: str = ""
    simulation_params: list[_SlimSimParam] = Field(default_factory=list)
    simulation_metrics: list[_SlimSimMetric] = Field(default_factory=list)
    simulation_expression: str = "k * x"
    simulation_x_label: str = "Input x"
    simulation_y_label: str = "Response y"
    simulation_x_unit: str = ""
    simulation_y_unit: str = ""
    simulation_x_min: float = 0.0
    simulation_x_max: float = 10.0
    simulation_y_min: float = 0.0
    simulation_y_max: float = 20.0
    simulation_assumptions: list[str] = Field(default_factory=list)

    def to_unified_draft(self) -> _DraftClassroomScenePayload:
        return _DraftClassroomScenePayload(
            **self._base_kwargs(),
            simulation_kind=_normalize_sim_kind(self.simulation_kind),
            simulation_prediction_prompt=_clip(self.simulation_prediction_prompt, 300),
            simulation_params=[
                _DraftSimParam(
                    id=_clip(p.id, 20, f"p{i+1}"),
                    label=_clip(p.label, 60, "Parameter"),
                    unit=_clip(p.unit, 20),
                    min_value=float(p.min_value),
                    max_value=float(p.max_value if p.max_value > p.min_value else p.min_value + 1.0),
                    step=max(1e-4, float(p.step or 0.5)),
                    default_value=float(p.default_value),
                )
                for i, p in enumerate(self.simulation_params[:6])
                if _clip(p.id, 20) and _clip(p.label, 60)
            ],
            simulation_metrics=[
                _DraftSimMetric(
                    label=_clip(m.label, 60, "Metric"),
                    expression=_clip(m.expression, 140, "x"),
                    unit=_clip(m.unit, 20),
                )
                for m in self.simulation_metrics[:5]
                if _clip(m.label, 60) and _clip(m.expression, 140)
            ],
            simulation_expression=_clip(self.simulation_expression, 140, "k * x"),
            simulation_x_label=_clip(self.simulation_x_label, 60, "Input x"),
            simulation_y_label=_clip(self.simulation_y_label, 60, "Response y"),
            simulation_x_unit=_clip(self.simulation_x_unit, 20),
            simulation_y_unit=_clip(self.simulation_y_unit, 20),
            simulation_x_min=float(self.simulation_x_min),
            simulation_x_max=float(self.simulation_x_max),
            simulation_y_min=float(self.simulation_y_min),
            simulation_y_max=float(self.simulation_y_max),
            simulation_assumptions=[
                _clip(a, 240) for a in self.simulation_assumptions[:6] if _clip(a, 240)
            ],
        )


class _DraftWorkedExampleScene(_SlimSceneBase):
    approach: str = ""
    given_values: list[str] = Field(default_factory=list)
    steps: list[_SlimSceneStep] = Field(default_factory=list)
    final_answer: str = ""
    common_mistakes: list[str] = Field(default_factory=list)

    def to_unified_draft(self) -> _DraftClassroomScenePayload:
        return _DraftClassroomScenePayload(
            **self._base_kwargs(),
            approach=_clip(self.approach, 360),
            given_values=[_clip(g, 120) for g in self.given_values[:10] if _clip(g, 120)],
            steps=_convert_steps(self.steps),
            final_answer=_clip(self.final_answer, 280),
            common_mistakes=[_clip(m, 220) for m in self.common_mistakes[:5] if _clip(m, 220)],
        )


class _DraftDiscussionScene(_SlimSceneBase):
    quiz_prompt: str = ""
    discussion_turns: list[_SlimDiscussionMessage] = Field(default_factory=list)
    discussion_hint_before_reveal: str = ""
    discussion_resolution_summary: str = ""

    def to_unified_draft(self) -> _DraftClassroomScenePayload:
        return _DraftClassroomScenePayload(
            **self._base_kwargs(),
            quiz_prompt=_clip(self.quiz_prompt, 600),
            discussion_turns=[
                _DraftDiscussionMessage(
                    role=_normalize_role(t.role),
                    speaker_name=_clip(t.speaker_name, 50, "Student"),
                    message=_clip(t.message, 600, "Question on concept"),
                )
                for t in self.discussion_turns[:6]
                if _clip(t.message, 600)
            ],
            discussion_hint_before_reveal=_clip(self.discussion_hint_before_reveal, 360),
            discussion_resolution_summary=_clip(self.discussion_resolution_summary, 500),
        )


class _DraftQuizScene(_SlimSceneBase):
    quiz_prompt: str = ""
    quiz_options: list[_SlimQuizOption] = Field(default_factory=list)
    correct_option_id: str = ""
    quiz_hint: str = ""
    quiz_explanation: str = ""
    common_misconception: str = ""

    def to_unified_draft(self) -> _DraftClassroomScenePayload:
        return _DraftClassroomScenePayload(
            **self._base_kwargs(),
            quiz_prompt=_clip(self.quiz_prompt, 600),
            quiz_options=[
                _DraftQuizOptionItem(
                    id=_clip(opt.id, 32, f"opt_{i+1}"),
                    text=_clip(opt.text, 300, f"Option {i+1}"),
                )
                for i, opt in enumerate(self.quiz_options[:6])
                if _clip(opt.text, 300)
            ],
            correct_option_id=_clip(self.correct_option_id, 32),
            quiz_hint=_clip(self.quiz_hint, 300),
            quiz_explanation=_clip(self.quiz_explanation, 800),
            common_misconception=_clip(self.common_misconception, 400),
        )


class _DraftProjectScene(_SlimSceneBase):
    subtitle: str = ""
    project_objectives: list[str] = Field(default_factory=list)
    project_constraints: list[str] = Field(default_factory=list)
    project_expected_output: str = ""
    project_milestones: list[_SlimProjectMilestone] = Field(default_factory=list)
    project_rubric: list[str] = Field(default_factory=list)

    def to_unified_draft(self) -> _DraftClassroomScenePayload:
        return _DraftClassroomScenePayload(
            **self._base_kwargs(),
            subtitle=_clip(self.subtitle, 180),
            project_objectives=[_clip(x, 220) for x in self.project_objectives[:5] if _clip(x, 220)],
            project_constraints=[_clip(x, 220) for x in self.project_constraints[:5] if _clip(x, 220)],
            project_expected_output=_clip(self.project_expected_output, 360),
            project_milestones=[
                _DraftProjectMilestone(
                    title=_clip(ms.title, 100, "Milestone"),
                    deliverable=_clip(ms.deliverable, 320, "Submit analysis"),
                    guidance=_clip(ms.guidance, 360),
                )
                for ms in self.project_milestones[:6]
                if _clip(ms.title, 100) and _clip(ms.deliverable, 320)
            ],
            project_rubric=[_clip(x, 220) for x in self.project_rubric[:6] if _clip(x, 220)],
        )


_SCENE_TYPE_TO_DRAFT_MODEL: dict[ClassroomSceneType, type[_SlimSceneBase]] = {
    "lecture_slide": _DraftSlideScene,
    "whiteboard_explanation": _DraftWhiteboardScene,
    "derivation": _DraftDerivationScene,
    "diagram": _DraftDiagramScene,
    "interactive_simulation": _DraftSimulationScene,
    "worked_example": _DraftWorkedExampleScene,
    "discussion": _DraftDiscussionScene,
    "quiz": _DraftQuizScene,
    "project_activity": _DraftProjectScene,
}


def draft_model_for_scene_type(scene_type: ClassroomSceneType) -> type[_SlimSceneBase]:
    """Return a compact single-role Pydantic schema avoiding Gemini grammar state bloat."""
    return _SCENE_TYPE_TO_DRAFT_MODEL.get(scene_type, _DraftSlideScene)


def build_bjt_operating_point_simulation_compact(
    *,
    document_id: str,
    source_refs: list[SourceReference],
) -> InteractiveSimulationContent:
    """Verified compact active/saturation-clamped BJT Voltage-Divider operating-point simulator."""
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
