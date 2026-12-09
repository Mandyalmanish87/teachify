"""Day 12 domain visual builders & validated AI rich-visual generation (circuits, plots, flowcharts, concept maps)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from app.core.exceptions import AIConfigurationError, AIInvalidResponseError
from app.models.document import DocumentDetail
from app.models.evidence import DocumentEvidenceUnit
from app.models.lesson import SourceReference
from app.models.visuals import (
    CircuitComponent,
    CircuitDiagramPayload,
    CircuitNode,
    CircuitVoltageMarker,
    CircuitWire,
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
    MathPlotPayload,
    MathPlotSeries,
    PlotAnnotation,
    PlotPoint2D,
    VisualComponentSpec,
    VisualComponentType,
)
from app.models.whiteboard import (
    CURRENT_WHITEBOARD_SCENE_VERSION,
    VisualComponentObject,
    WhiteboardEvent,
    WhiteboardFrame,
    WhiteboardSceneSequence,
)
from app.providers.base import AIProvider
from app.services.document_context import QuestionContext


def build_bjt_voltage_divider_rich_visuals(
    *,
    document_id: str,
    refs_p5: Sequence[SourceReference],
    refs_p17: Sequence[SourceReference],
) -> list[VisualComponentSpec]:
    """Build verified Day 12 Circuit Schematic, Illustrative Curve Plot, and Analysis Flowchart for BJT VDB."""
    src_refs: list[SourceReference] = []
    seen_ref_keys: set[tuple[int, str]] = set()
    for r in [*refs_p5, *refs_p17]:
        key = (r.page_number, r.evidence_id or "")
        if key not in seen_ref_keys:
            seen_ref_keys.add(key)
            src_refs.append(r)
        if len(src_refs) >= 4:
            break
    if not src_refs:
        src_refs = [SourceReference(document_id=document_id, page_number=5)]

    circuit_spec = VisualComponentSpec(
        id="vis_bjt_vdb_circuit",
        visual_type="circuit_diagram",
        title="Circuit Engine: Voltage-Divider Bias Schematic",
        description=(
            "Explicit node-and-wire schematic of the npn BJT voltage-divider topology grounded in PDF pp. 5, 6, 17–18. "
            "No component ohm/volt values are fabricated."
        ),
        x=12,
        y=10,
        width=776,
        height=438,
        grounding_mode="source_derived",
        accessible_description="Node-and-wire BJT voltage-divider bias schematic with R1, R2, RC, RE, +VCC, ground reference, and IB/IC/IE current paths.",
        source_refs=src_refs,
        payload=CircuitDiagramPayload(
            kind="circuit_diagram",
            is_conceptual_schematic=True,
            schematic_note="Conceptual schematic grounded to PDF topology (pp. 5, 6, 17–18); resistor values vary by textbook problem.",
            nodes=[
                CircuitNode(id="n_vcc", x=420, y=54, label="+VCC", is_junction=True),
                CircuitNode(id="n_r1_top", x=180, y=54, label="R1 Top"),
                CircuitNode(id="n_base", x=180, y=210, label="Base (VB=VTH)", is_junction=True),
                CircuitNode(id="n_bjt_base", x=370, y=210, label="B"),
                CircuitNode(id="n_col", x=420, y=172, label="Collector (VC)"),
                CircuitNode(id="n_emit", x=420, y=252, label="Emitter (VE)"),
                CircuitNode(id="n_gnd_left", x=180, y=386, label="0 V"),
                CircuitNode(id="n_gnd", x=420, y=386, label="GND", is_reference_ground=True, is_junction=True),
                CircuitNode(id="n_sup_src", x=620, y=54, label="VCC Rail"),
                CircuitNode(id="n_sup_gnd", x=620, y=386, label="Return"),
            ],
            components=[
                CircuitComponent(id="c_vcc", component_type="dc_source", label="VCC", value="DC Supply", from_node_id="n_sup_src", to_node_id="n_sup_gnd"),
                CircuitComponent(id="c_r1", component_type="resistor", label="R1", from_node_id="n_r1_top", to_node_id="n_base"),
                CircuitComponent(id="c_r2", component_type="resistor", label="R2", from_node_id="n_base", to_node_id="n_gnd_left"),
                CircuitComponent(id="c_rc", component_type="resistor", label="RC", from_node_id="n_vcc", to_node_id="n_col"),
                CircuitComponent(id="c_re", component_type="resistor", label="RE", from_node_id="n_emit", to_node_id="n_gnd", highlighted=True),
                CircuitComponent(id="c_q1", component_type="npn_bjt", label="Q1", value="Silicon npn", from_node_id="n_col", to_node_id="n_emit", control_node_id="n_bjt_base"),
                CircuitComponent(id="c_gnd", component_type="ground", label="GND", from_node_id="n_gnd", to_node_id="n_gnd"),
            ],
            wires=[
                CircuitWire(id="w_top_l", from_node_id="n_vcc", to_node_id="n_r1_top"),
                CircuitWire(id="w_top_r", from_node_id="n_vcc", to_node_id="n_sup_src"),
                CircuitWire(id="w_base", from_node_id="n_base", to_node_id="n_bjt_base", current_arrow=True, current_label="IB", highlighted=True),
                CircuitWire(id="w_bot_l", from_node_id="n_gnd_left", to_node_id="n_gnd"),
                CircuitWire(id="w_bot_r", from_node_id="n_gnd", to_node_id="n_sup_gnd"),
            ],
            voltage_markers=[
                CircuitVoltageMarker(
                    id="vm_vbe",
                    pos_node_id="n_bjt_base",
                    neg_node_id="n_emit",
                    label="VBE = 0.7 V",
                    polarity_note="Forward-biased Silicon Base-Emitter junction",
                )
            ],
        ),
    )

    plot_spec = VisualComponentSpec(
        id="vis_bjt_iv_curve",
        visual_type="math_plot",
        title="Math Plot: Illustrative IC vs IB Beta Sensitivity",
        description=(
            "Compares collector current slopes IC = beta * IB for illustrative values beta = 100 and beta = 150, "
            "demonstrating why emitter feedback RE is needed when beta varies."
        ),
        x=12,
        y=10,
        width=776,
        height=438,
        grounding_mode="conceptual_model",
        accessible_description="Mathematical plot showing IC = 100*IB and IC = 150*IB linear transfer lines from IB = 0 to 0.1 mA.",
        source_refs=src_refs,
        payload=MathPlotPayload(
            kind="math_plot",
            x_label="Base Current IB",
            x_unit="mA",
            y_label="Collector Current IC",
            y_unit="mA",
            x_range=(0.0, 0.1),
            y_range=(0.0, 16.0),
            show_grid=True,
            show_legend=True,
            data_provenance_note="Illustrative mathematical curves modeling IC = beta * IB (beta=100 vs 150); not measured lab data from PDF.",
            series=[
                MathPlotSeries(
                    id="ser_b100",
                    label="Active Gain (beta = 100)",
                    kind="function",
                    expression="100 * x",
                    latex=r"I_C = 100\,I_B",
                    color="pine",
                    is_illustrative=True,
                ),
                MathPlotSeries(
                    id="ser_b150",
                    label="Higher Gain (beta = 150)",
                    kind="function",
                    expression="150 * x",
                    latex=r"I_C = 150\,I_B",
                    color="terracotta",
                    dashed=True,
                    is_illustrative=True,
                ),
            ],
            annotations=[
                PlotAnnotation(
                    id="ann_op_100",
                    kind="point",
                    x=0.05,
                    y=5.0,
                    label="(0.05 mA, 5.0 mA)",
                    tone="pine",
                ),
                PlotAnnotation(
                    id="ann_op_150",
                    kind="point",
                    x=0.05,
                    y=7.5,
                    label="Unstabilized shift (7.5 mA)",
                    tone="terracotta",
                ),
                PlotAnnotation(
                    id="ann_reg_active",
                    kind="region",
                    x=0.035,
                    y=2.5,
                    x2=0.065,
                    y2=9.0,
                    label="Q-point drift without RE",
                    tone="amber",
                ),
            ],
        ),
    )

    flow_spec = VisualComponentSpec(
        id="vis_bjt_vdb_flow",
        visual_type="flowchart",
        title="Analysis Flowchart: Voltage-Divider Q-Point Method",
        description="Deterministic step-by-step solving sequence matching stiff-divider & exact Thévenin methods in BJT_Biasing_Problems.pdf.",
        x=12,
        y=10,
        width=776,
        height=438,
        grounding_mode="source_derived",
        accessible_description="Flowchart deciding between approximate stiff-divider method and exact Thevenin equivalent before verifying VCE > 0.2 V.",
        source_refs=src_refs,
        payload=FlowchartPayload(
            kind="flowchart",
            direction="top_to_bottom",
            nodes=[
                FlowchartNode(id="fn_start", kind="start_end", label="Given VCC, R1, R2, RC, RE, beta"),
                FlowchartNode(
                    id="fn_stiff",
                    kind="decision",
                    label="(beta+1)RE >= 10 R2?",
                    detail="Boylestad approximate criterion separating direct VB divider vs full Thévenin reduction.",
                    highlighted=True,
                ),
                FlowchartNode(
                    id="fn_approx",
                    kind="process",
                    label="VB = VCC * R2/(R1+R2)",
                    detail="Stiff divider holds base voltage nearly independent of IB.",
                ),
                FlowchartNode(
                    id="fn_exact",
                    kind="process",
                    label="Find VTH & RTH = R1 || R2",
                    detail="Compute Thévenin equivalent looking back from transistor base.",
                ),
                FlowchartNode(
                    id="fn_currents",
                    kind="process",
                    label="Solve IE, IB, IC = beta*IB",
                    detail="Apply base-emitter KVL loop with VBE = 0.7 V.",
                ),
                FlowchartNode(
                    id="fn_active",
                    kind="start_end",
                    label="Check VCE >= 0.2 V (Active Mode)",
                    detail="Verify collector-emitter headroom exceeds Silicon saturation voltage.",
                ),
            ],
            edges=[
                FlowchartEdge(id="fe_1", from_id="fn_start", to_id="fn_stiff"),
                FlowchartEdge(id="fe_2", from_id="fn_stiff", to_id="fn_approx", label="Yes (Stiff)"),
                FlowchartEdge(id="fe_3", from_id="fn_stiff", to_id="fn_exact", label="No (Exact)"),
                FlowchartEdge(id="fe_4", from_id="fn_approx", to_id="fn_currents"),
                FlowchartEdge(id="fe_5", from_id="fn_exact", to_id="fn_currents"),
                FlowchartEdge(id="fe_6", from_id="fn_currents", to_id="fn_active"),
            ],
        ),
    )

    return [circuit_spec, plot_spec, flow_spec]


# ==============================================================================
# AI Structured Visual Scene Generation (with 1 Bounded Correction Retry)
# ==============================================================================


class _DraftRichPlotSeries(BaseModel):
    id: str = "ser_1"
    label: str
    kind: Literal["function", "line", "scatter", "bar"] = "function"
    expression: str = ""
    latex: str = ""
    points: list[PlotPoint2D] = Field(default_factory=list)


class _DraftRichFlowNode(BaseModel):
    id: str
    kind: Literal["start_end", "process", "decision", "input_output", "document", "stage"] = "process"
    label: str
    detail: str = ""


class _DraftRichFlowEdge(BaseModel):
    id: str
    from_id: str
    to_id: str
    label: str = ""


class _DraftVisualSpecPlan(BaseModel):
    title: str
    subject: str = ""
    visual_type: VisualComponentType = "math_plot"
    grounding_mode: Literal["source_derived", "mathematical_derivation", "conceptual_model"] = "mathematical_derivation"
    explanation: str
    # Plot fields
    x_label: str = "x"
    y_label: str = "y"
    x_range: list[float] = Field(default_factory=lambda: [-5.0, 5.0])
    y_range: list[float] = Field(default_factory=lambda: [-5.0, 5.0])
    series: list[_DraftRichPlotSeries] = Field(default_factory=list)
    # Flowchart / concept map fields
    flow_nodes: list[_DraftRichFlowNode] = Field(default_factory=list)
    flow_edges: list[_DraftRichFlowEdge] = Field(default_factory=list)
    # Comparison fields
    comparison_columns: list[ComparisonColumn] = Field(default_factory=list)
    page_numbers: list[int] = Field(default_factory=list)


_AI_RICH_VISUAL_SYSTEM_PROMPT = """You are AI Learning Studio's scientific & mathematical visual designer.
Generate structured data ONLY (never HTML, SVG, Python, or JavaScript) for the requested visual_type.
Rules:
1. If visual_type='math_plot': supply x_range [min, max], y_range [min, max] with min < max, and >=1 series. For 'function' series, use safe math expressions over variable 'x' (+, -, *, /, ^, sin, cos, tan, exp, ln, log10, sqrt, abs, pi, e) without '=' or semicolons.
2. If visual_type in ('flowchart', 'process_diagram', 'concept_map'): supply >=2 flow_nodes and >=1 flow_edges referencing valid node IDs.
3. If visual_type='comparison_diagram': supply 2-4 comparison_columns.
4. Cite ONLY integer page numbers present in AVAILABLE_SOURCE_PAGES_FOR_CITATION."""


def build_deterministic_math_plot_fallback(
    *,
    scene_id: str,
    document: DocumentDetail,
    curriculum_id: str | None,
    lesson_id: str | None,
    topic_id: str | None,
    title: str,
    subject: str,
    refs: list[SourceReference],
) -> WhiteboardSceneSequence:
    """Guarantee a clean deterministic Cartesian math plot demonstration when offline."""
    spec = VisualComponentSpec(
        id="vis_math_demo",
        visual_type="math_plot",
        title=title or "Quadratic & Linear Function Exploration",
        description="Illustrative coordinate plot comparing y = x^2 and its tangent line at x = 1.",
        x=12,
        y=10,
        width=776,
        height=438,
        grounding_mode="mathematical_derivation",
        accessible_description="Plot of f(x) = x^2 with tangent g(x) = 2x - 1 intersecting at (1, 1).",
        source_refs=refs[:3],
        payload=MathPlotPayload(
            kind="math_plot",
            x_label="x",
            y_label="y",
            x_range=(-3.0, 3.5),
            y_range=(-2.0, 9.0),
            data_provenance_note="Mathematical demonstration curves: f(x) = x^2 and tangent y = 2x - 1 at x = 1.",
            series=[
                MathPlotSeries(id="ser_quad", label="Quadratic", kind="function", expression="x^2", latex=r"f(x) = x^2", color="pine"),
                MathPlotSeries(id="ser_tan", label="Tangent at x=1", kind="function", expression="2*x - 1", latex=r"y = 2x - 1", color="terracotta", dashed=True),
            ],
            annotations=[
                PlotAnnotation(id="ann_tan_pt", kind="tangent", x=1.0, y=1.0, slope=2.0, label="Tangent (1, 1), slope = 2", tone="terracotta"),
                PlotAnnotation(id="ann_zero", kind="point", x=0.0, y=0.0, label="Vertex (0, 0)", tone="pine"),
            ],
        ),
    )

    frame1 = WhiteboardFrame(
        id="wb_vis_1",
        step_number=1,
        title=spec.title,
        explanation="Inspect the interactive Cartesian graph, zoom/pan viewport, and marked tangent point (1, 1).",
        evidence_refs=refs[:2],
        events=[
            WhiteboardEvent(
                event_type="add_object",
                object=VisualComponentObject(id="obj_vis_1", z_index=4, visual=spec),
            )
        ],
    )
    return WhiteboardSceneSequence(
        id=scene_id,
        document_id=document.document_id,
        curriculum_id=curriculum_id,
        lesson_id=lesson_id,
        topic_id=topic_id,
        title=spec.title,
        subject=subject or "Mathematics",
        frames=[frame1],
        source_pages=sorted({r.page_number for r in refs}),
        evidence_ids=[r.evidence_id for r in refs if r.evidence_id],
        provider="deterministic-visual-engine",
        model="math-plot-v1",
        scene_version=CURRENT_WHITEBOARD_SCENE_VERSION,
        rich_visuals=[spec],
    )


async def generate_rich_visual_scene(
    *,
    ai_provider: AIProvider,
    document: DocumentDetail,
    scene_id: str,
    curriculum_id: str | None,
    lesson_id: str | None,
    topic_id: str | None,
    title: str,
    subject: str,
    requested_type: VisualComponentType,
    ctx: QuestionContext,
    evidence_units: Sequence[DocumentEvidenceUnit],
    refs_fallback: list[SourceReference],
) -> WhiteboardSceneSequence:
    """Generate and strictly validate a Day 12 domain visual scene with 1 bounded correction retry."""
    allowed_pages = set(ctx.page_numbers)
    correction_hint = ""
    last_err: Exception | None = None

    for attempt in range(2):
        result = await ai_provider.generate_structured(
            system_prompt=_AI_RICH_VISUAL_SYSTEM_PROMPT + correction_hint,
            user_prompt=(
                f"{ctx.rendered_context}\n\n"
                f"REQUESTED_VISUAL_TYPE: {requested_type}\n"
                f"TOPIC: {title}\n"
            ),
            response_model=_DraftVisualSpecPlan,
            temperature=0.2 if attempt == 0 else 0.1,
            max_output_tokens=2600,
        )
        draft: _DraftVisualSpecPlan = result.parsed
        try:
            for pg in draft.page_numbers:
                if allowed_pages and pg not in allowed_pages:
                    raise ValueError(f"Cited invalid page {pg}; allowed={sorted(allowed_pages)}.")

            target_pages = draft.page_numbers or (ctx.page_numbers[:2] if ctx.page_numbers else [])
            ev_map = {u.page_number: u for u in evidence_units}
            src_refs = [
                SourceReference(
                    document_id=document.document_id,
                    page_number=p,
                    evidence_id=ev_map[p].evidence_id if p in ev_map else None,
                )
                for p in target_pages
            ] or refs_fallback

            vtype = draft.visual_type if attempt == 0 else requested_type
            if vtype == "math_plot":
                if len(draft.x_range) != 2 or len(draft.y_range) != 2:
                    raise ValueError("math_plot requires 2-element x_range and y_range.")
                payload = MathPlotPayload(
                    kind="math_plot",
                    x_label=draft.x_label,
                    y_label=draft.y_label,
                    x_range=(float(draft.x_range[0]), float(draft.x_range[1])),
                    y_range=(float(draft.y_range[0]), float(draft.y_range[1])),
                    series=[
                        MathPlotSeries(
                            id=s.id,
                            label=s.label,
                            kind=s.kind,
                            expression=s.expression,
                            latex=s.latex,
                            points=s.points,
                        )
                        for s in draft.series
                    ],
                )
            elif vtype in ("flowchart", "process_diagram"):
                payload = FlowchartPayload(
                    kind=vtype,
                    nodes=[FlowchartNode(**n.model_dump()) for n in draft.flow_nodes],
                    edges=[FlowchartEdge(**e.model_dump()) for e in draft.flow_edges],
                )
            elif vtype == "concept_map":
                payload = ConceptMapPayload(
                    kind="concept_map",
                    nodes=[ConceptMapNode(id=n.id, label=n.label, source_pages=target_pages) for n in draft.flow_nodes],
                    edges=[ConceptMapEdge(**e.model_dump()) for e in draft.flow_edges],
                )
            elif vtype == "comparison_diagram":
                payload = ComparisonDiagramPayload(kind="comparison_diagram", columns=draft.comparison_columns)
            else:
                raise ValueError(f"AI visual plan requested unsupported inline payload for {vtype}.")

            spec = VisualComponentSpec(
                id="vis_ai_1",
                visual_type=payload.kind,
                title=draft.title or title,
                description=draft.explanation[:300],
                x=12,
                y=10,
                width=776,
                height=438,
                grounding_mode=draft.grounding_mode,
                accessible_description=draft.explanation[:300],
                source_refs=src_refs[:4],
                payload=payload,
            )

            frame1 = WhiteboardFrame(
                id="wb_ai_vis_1",
                step_number=1,
                title=spec.title,
                explanation=draft.explanation or spec.title,
                evidence_refs=src_refs[:2],
                events=[
                    WhiteboardEvent(
                        event_type="add_object",
                        object=VisualComponentObject(id="obj_ai_vis_1", z_index=4, visual=spec),
                    )
                ],
            )
            return WhiteboardSceneSequence(
                id=scene_id,
                document_id=document.document_id,
                curriculum_id=curriculum_id,
                lesson_id=lesson_id,
                topic_id=topic_id,
                title=spec.title,
                subject=draft.subject or subject,
                frames=[frame1],
                source_pages=sorted({r.page_number for r in src_refs}),
                evidence_ids=[r.evidence_id for r in src_refs if r.evidence_id],
                provider=result.usage.provider,
                model=result.usage.model,
                scene_version=CURRENT_WHITEBOARD_SCENE_VERSION,
                rich_visuals=[spec],
            )
        except (ValidationError, ValueError) as exc:
            last_err = exc
            correction_hint = (
                f"\n\nCORRECTION: Validation failed ({exc}). Ensure safe math expression syntax over 'x', valid page_numbers subset of {sorted(allowed_pages)}, and valid connected node IDs."
            )

    raise AIInvalidResponseError(
        f"AI rich visual generation failed validation after bounded retry: {last_err}"
    )
