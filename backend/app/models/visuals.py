"""Pydantic v2 schemas & strict validators for Day 12 Advanced Visual Learning Engine.

Covers mathematical plots, node-and-wire electrical circuit schematics, deterministic flowcharts,
concept maps, process/comparison diagrams, and labelled illustrations with strict source grounding.
"""

from __future__ import annotations

import math
import re
from typing import Annotated, Literal, Union

from pydantic import BaseModel, Field, model_validator

from app.models.lesson import SourceReference, assert_safe_latex, assert_safe_text
from app.services.safe_math_expr import validate_safe_math_expression

MAX_PLOT_SERIES = 8
MAX_POINTS_PER_SERIES = 250
MAX_PLOT_ANNOTATIONS = 16
MAX_CIRCUIT_NODES = 48
MAX_CIRCUIT_COMPONENTS = 36
MAX_CIRCUIT_WIRES = 64
MAX_FLOWCHART_NODES = 28
MAX_FLOWCHART_EDGES = 48
MAX_CONCEPT_NODES = 32
MAX_CONCEPT_EDGES = 64

VisualComponentType = Literal[
    "math_plot",
    "circuit_diagram",
    "flowchart",
    "concept_map",
    "process_diagram",
    "comparison_diagram",
    "labelled_illustration",
]

VisualGroundingMode = Literal[
    "source_derived",
    "mathematical_derivation",
    "conceptual_model",
]

_SAFE_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_:-]{1,63}$")
_UNSAFE_HTML_RE = re.compile(
    r"<\s*/?\s*(?:svg|path|foreignObject|script|iframe|object|embed|style|img|html|body|div)\b|javascript\s*:|on[a-z]+\s*=",
    re.IGNORECASE,
)


def _check_id(val: str, field_name: str) -> str:
    if not _SAFE_ID_RE.fullmatch(val):
        raise ValueError(
            f"Invalid visual ID '{val}' in {field_name}; must be 2-64 alphanumeric/_:- chars starting with a letter."
        )
    return val


def _check_safe(val: str | None, field_name: str, max_len: int = 400) -> str:
    if val is None:
        return ""
    assert_safe_text(val, field_name)
    if _UNSAFE_HTML_RE.search(val):
        raise ValueError(f"Field '{field_name}' contains disallowed HTML or SVG markup.")
    if len(val) > max_len:
        raise ValueError(f"Field '{field_name}' exceeds maximum length ({max_len}).")
    return val


# ==============================================================================
# 1. Mathematical Graph / Plot Engine
# ==============================================================================


class PlotPoint2D(BaseModel):
    x: float
    y: float
    label: str = Field(default="", max_length=80)

    @model_validator(mode="after")
    def validate_point(self) -> "PlotPoint2D":
        if not (math.isfinite(self.x) and math.isfinite(self.y)):
            raise ValueError("Plot coordinates must be finite numbers.")
        if abs(self.x) > 1e6 or abs(self.y) > 1e6:
            raise ValueError("Plot coordinates exceed allowed magnitude [-1e6, 1e6].")
        _check_safe(self.label, "plot_point.label", 80)
        return self


class PiecewiseSegment(BaseModel):
    x_min: float
    x_max: float
    expression: str = Field(min_length=1, max_length=160)

    @model_validator(mode="after")
    def validate_segment(self) -> "PiecewiseSegment":
        if not (math.isfinite(self.x_min) and math.isfinite(self.x_max)) or self.x_min >= self.x_max:
            raise ValueError("Piecewise segment requires finite x_min < x_max.")
        validate_safe_math_expression(self.expression, allowed_vars=("x",))
        return self


class MathPlotSeries(BaseModel):
    id: str
    label: str = Field(min_length=1, max_length=100)
    kind: Literal["function", "line", "scatter", "bar", "piecewise"] = "function"
    expression: str = Field(default="", max_length=160)
    latex: str = Field(default="", max_length=240)
    segments: list[PiecewiseSegment] = Field(default_factory=list, max_length=8)
    points: list[PlotPoint2D] = Field(default_factory=list, max_length=MAX_POINTS_PER_SERIES)
    color: Literal["pine", "terracotta", "amber", "slate", "ink"] = "pine"
    dashed: bool = False
    is_illustrative: bool = True

    @model_validator(mode="after")
    def validate_series(self) -> "MathPlotSeries":
        _check_id(self.id, "plot_series.id")
        _check_safe(self.label, "plot_series.label", 100)
        if self.latex:
            assert_safe_latex(self.latex, "plot_series.latex", max_length=240)
        if self.kind == "function":
            if not self.expression.strip():
                raise ValueError(f"Function series '{self.id}' requires an expression.")
            validate_safe_math_expression(self.expression, allowed_vars=("x",))
        elif self.kind == "piecewise":
            if not self.segments:
                raise ValueError(f"Piecewise series '{self.id}' requires at least one segment.")
        else:
            if not self.points:
                raise ValueError(f"{self.kind} series '{self.id}' requires at least one data point.")
        return self


class PlotAnnotation(BaseModel):
    id: str
    kind: Literal["point", "tangent", "intersection", "region", "callout"] = "point"
    x: float
    y: float
    x2: float | None = None
    y2: float | None = None
    slope: float | None = None
    label: str = Field(min_length=1, max_length=100)
    tone: Literal["pine", "terracotta", "amber", "ink"] = "terracotta"

    @model_validator(mode="after")
    def validate_annotation(self) -> "PlotAnnotation":
        _check_id(self.id, "plot_annotation.id")
        if not (math.isfinite(self.x) and math.isfinite(self.y)):
            raise ValueError("Plot annotation x/y must be finite.")
        if self.x2 is not None and not math.isfinite(self.x2):
            raise ValueError("Plot annotation x2 must be finite.")
        if self.y2 is not None and not math.isfinite(self.y2):
            raise ValueError("Plot annotation y2 must be finite.")
        if self.slope is not None and not math.isfinite(self.slope):
            raise ValueError("Tangent slope must be finite.")
        _check_safe(self.label, "plot_annotation.label", 100)
        return self


class MathPlotPayload(BaseModel):
    kind: Literal["math_plot"] = "math_plot"
    x_label: str = Field(default="x", max_length=80)
    y_label: str = Field(default="y", max_length=80)
    x_unit: str = Field(default="", max_length=32)
    y_unit: str = Field(default="", max_length=32)
    x_range: tuple[float, float] = (-5.0, 5.0)
    y_range: tuple[float, float] = (-5.0, 5.0)
    show_grid: bool = True
    show_legend: bool = True
    series: list[MathPlotSeries] = Field(min_length=1, max_length=MAX_PLOT_SERIES)
    annotations: list[PlotAnnotation] = Field(default_factory=list, max_length=MAX_PLOT_ANNOTATIONS)
    data_provenance_note: str = Field(default="", max_length=280)

    @model_validator(mode="after")
    def validate_plot(self) -> "MathPlotPayload":
        _check_safe(self.x_label, "math_plot.x_label", 80)
        _check_safe(self.y_label, "math_plot.y_label", 80)
        _check_safe(self.x_unit, "math_plot.x_unit", 32)
        _check_safe(self.y_unit, "math_plot.y_unit", 32)
        _check_safe(self.data_provenance_note, "math_plot.data_provenance_note", 280)
        x0, x1 = self.x_range
        y0, y1 = self.y_range
        if not (math.isfinite(x0) and math.isfinite(x1)) or x0 >= x1 or abs(x1 - x0) > 1e5:
            raise ValueError(f"Invalid x_range {self.x_range}; requires finite x_min < x_max and span <= 1e5.")
        if not (math.isfinite(y0) and math.isfinite(y1)) or y0 >= y1 or abs(y1 - y0) > 1e5:
            raise ValueError(f"Invalid y_range {self.y_range}; requires finite y_min < y_max and span <= 1e5.")
        seen_ids: set[str] = set()
        for s in self.series:
            if s.id in seen_ids:
                raise ValueError(f"Duplicate plot series ID '{s.id}'.")
            seen_ids.add(s.id)
        for a in self.annotations:
            if a.id in seen_ids:
                raise ValueError(f"Duplicate plot annotation ID '{a.id}'.")
            seen_ids.add(a.id)
        return self


# ==============================================================================
# 2. Structured Electrical Circuit Schematic Engine
# ==============================================================================

CircuitComponentType = Literal[
    "resistor",
    "capacitor",
    "inductor",
    "dc_source",
    "ac_source",
    "ground",
    "diode",
    "led",
    "npn_bjt",
    "pnp_bjt",
    "op_amp",
]


class CircuitNode(BaseModel):
    id: str
    x: float
    y: float
    label: str = Field(default="", max_length=60)
    is_junction: bool = False
    is_reference_ground: bool = False

    @model_validator(mode="after")
    def validate_node(self) -> "CircuitNode":
        _check_id(self.id, "circuit_node.id")
        if self.x < 0 or self.x > 800 or self.y < 0 or self.y > 460:
            raise ValueError(f"Circuit node '{self.id}' coordinate ({self.x}, {self.y}) out of [0..800, 0..460].")
        _check_safe(self.label, "circuit_node.label", 60)
        return self


class CircuitComponent(BaseModel):
    id: str
    component_type: CircuitComponentType
    label: str = Field(min_length=1, max_length=40)
    value: str = Field(default="", max_length=40)
    from_node_id: str
    to_node_id: str
    control_node_id: str | None = None
    orientation: Literal["horizontal", "vertical"] = "vertical"
    highlighted: bool = False

    @model_validator(mode="after")
    def validate_component(self) -> "CircuitComponent":
        _check_id(self.id, "circuit_component.id")
        _check_safe(self.label, "circuit_component.label", 40)
        _check_safe(self.value, "circuit_component.value", 40)
        _check_id(self.from_node_id, "circuit_component.from_node_id")
        _check_id(self.to_node_id, "circuit_component.to_node_id")
        if self.control_node_id is not None:
            _check_id(self.control_node_id, "circuit_component.control_node_id")
        if self.component_type in {"npn_bjt", "pnp_bjt", "op_amp"} and not self.control_node_id:
            raise ValueError(f"Three-terminal component '{self.id}' requires 'control_node_id' (Base / Non-inverting).")
        return self


class CircuitWire(BaseModel):
    id: str
    from_node_id: str
    to_node_id: str
    current_arrow: bool = False
    current_label: str = Field(default="", max_length=32)
    highlighted: bool = False

    @model_validator(mode="after")
    def validate_wire(self) -> "CircuitWire":
        _check_id(self.id, "circuit_wire.id")
        _check_id(self.from_node_id, "circuit_wire.from_node_id")
        _check_id(self.to_node_id, "circuit_wire.to_node_id")
        if self.from_node_id == self.to_node_id:
            raise ValueError(f"Wire '{self.id}' cannot connect node '{self.from_node_id}' to itself.")
        _check_safe(self.current_label, "circuit_wire.current_label", 32)
        return self


class CircuitVoltageMarker(BaseModel):
    id: str
    pos_node_id: str
    neg_node_id: str
    label: str = Field(min_length=1, max_length=48)
    polarity_note: str = Field(default="", max_length=80)

    @model_validator(mode="after")
    def validate_marker(self) -> "CircuitVoltageMarker":
        _check_id(self.id, "circuit_voltage.id")
        _check_id(self.pos_node_id, "circuit_voltage.pos_node_id")
        _check_id(self.neg_node_id, "circuit_voltage.neg_node_id")
        _check_safe(self.label, "circuit_voltage.label", 48)
        _check_safe(self.polarity_note, "circuit_voltage.polarity_note", 80)
        return self


class CircuitDiagramPayload(BaseModel):
    kind: Literal["circuit_diagram"] = "circuit_diagram"
    is_conceptual_schematic: bool = True
    schematic_note: str = Field(default="", max_length=240)
    nodes: list[CircuitNode] = Field(min_length=2, max_length=MAX_CIRCUIT_NODES)
    components: list[CircuitComponent] = Field(min_length=1, max_length=MAX_CIRCUIT_COMPONENTS)
    wires: list[CircuitWire] = Field(default_factory=list, max_length=MAX_CIRCUIT_WIRES)
    voltage_markers: list[CircuitVoltageMarker] = Field(default_factory=list, max_length=16)

    @model_validator(mode="after")
    def validate_connectivity(self) -> "CircuitDiagramPayload":
        _check_safe(self.schematic_note, "circuit_diagram.schematic_note", 240)
        node_ids: set[str] = set()
        for n in self.nodes:
            if n.id in node_ids:
                raise ValueError(f"Duplicate circuit node ID '{n.id}'.")
            node_ids.add(n.id)

        seen_ids: set[str] = set(node_ids)
        for comp in self.components:
            if comp.id in seen_ids:
                raise ValueError(f"Duplicate circuit component ID '{comp.id}'.")
            seen_ids.add(comp.id)
            if comp.from_node_id not in node_ids or comp.to_node_id not in node_ids:
                raise ValueError(
                    f"Component '{comp.id}' references missing node ({comp.from_node_id}, {comp.to_node_id})."
                )
            if comp.control_node_id is not None and comp.control_node_id not in node_ids:
                raise ValueError(
                    f"Component '{comp.id}' references missing control node '{comp.control_node_id}'."
                )

        for w in self.wires:
            if w.id in seen_ids:
                raise ValueError(f"Duplicate circuit wire ID '{w.id}'.")
            seen_ids.add(w.id)
            if w.from_node_id not in node_ids or w.to_node_id not in node_ids:
                raise ValueError(
                    f"Wire '{w.id}' connects dangling node ({w.from_node_id} -> {w.to_node_id})."
                )

        for vm in self.voltage_markers:
            if vm.pos_node_id not in node_ids or vm.neg_node_id not in node_ids:
                raise ValueError(
                    f"Voltage marker '{vm.id}' references missing node ({vm.pos_node_id}, {vm.neg_node_id})."
                )
        return self


# ==============================================================================
# 3. Deterministic Flowchart & Process Diagram Engine
# ==============================================================================


class FlowchartNode(BaseModel):
    id: str
    kind: Literal["start_end", "process", "decision", "input_output", "document", "stage"] = "process"
    label: str = Field(min_length=1, max_length=100)
    detail: str = Field(default="", max_length=180)
    stage_group: str = Field(default="", max_length=60)
    highlighted: bool = False

    @model_validator(mode="after")
    def validate_node(self) -> "FlowchartNode":
        _check_id(self.id, "flowchart_node.id")
        _check_safe(self.label, "flowchart_node.label", 100)
        _check_safe(self.detail, "flowchart_node.detail", 180)
        _check_safe(self.stage_group, "flowchart_node.stage_group", 60)
        return self


class FlowchartEdge(BaseModel):
    id: str
    from_id: str
    to_id: str
    label: str = Field(default="", max_length=48)
    is_feedback: bool = False

    @model_validator(mode="after")
    def validate_edge(self) -> "FlowchartEdge":
        _check_id(self.id, "flowchart_edge.id")
        _check_id(self.from_id, "flowchart_edge.from_id")
        _check_id(self.to_id, "flowchart_edge.to_id")
        _check_safe(self.label, "flowchart_edge.label", 48)
        return self


class FlowchartPayload(BaseModel):
    kind: Literal["flowchart", "process_diagram"] = "flowchart"
    direction: Literal["top_to_bottom", "left_to_right"] = "top_to_bottom"
    nodes: list[FlowchartNode] = Field(min_length=2, max_length=MAX_FLOWCHART_NODES)
    edges: list[FlowchartEdge] = Field(min_length=1, max_length=MAX_FLOWCHART_EDGES)

    @model_validator(mode="after")
    def validate_graph(self) -> "FlowchartPayload":
        node_ids: set[str] = set()
        for n in self.nodes:
            if n.id in node_ids:
                raise ValueError(f"Duplicate flowchart node ID '{n.id}'.")
            node_ids.add(n.id)
        seen_edges: set[str] = set()
        for e in self.edges:
            if e.id in seen_edges:
                raise ValueError(f"Duplicate flowchart edge ID '{e.id}'.")
            seen_edges.add(e.id)
            if e.from_id not in node_ids or e.to_id not in node_ids:
                raise ValueError(f"Flowchart edge '{e.id}' references unknown node ({e.from_id} -> {e.to_id}).")
        return self


# ==============================================================================
# 4. Concept Maps & Knowledge Relationship Diagrams
# ==============================================================================


class ConceptMapNode(BaseModel):
    id: str
    label: str = Field(min_length=1, max_length=100)
    group: str = Field(default="", max_length=60)
    topic_id: str | None = None
    source_pages: list[int] = Field(default_factory=list, max_length=12)
    equation_latex: str = Field(default="", max_length=240)
    highlighted: bool = False

    @model_validator(mode="after")
    def validate_node(self) -> "ConceptMapNode":
        _check_id(self.id, "concept_node.id")
        _check_safe(self.label, "concept_node.label", 100)
        _check_safe(self.group, "concept_node.group", 60)
        if self.equation_latex:
            assert_safe_latex(self.equation_latex, "concept_node.equation_latex", max_length=240)
        return self


class ConceptMapEdge(BaseModel):
    id: str
    from_id: str
    to_id: str
    label: str = Field(default="", max_length=80)
    directed: bool = True

    @model_validator(mode="after")
    def validate_edge(self) -> "ConceptMapEdge":
        _check_id(self.id, "concept_edge.id")
        _check_id(self.from_id, "concept_edge.from_id")
        _check_id(self.to_id, "concept_edge.to_id")
        _check_safe(self.label, "concept_edge.label", 80)
        return self


class ConceptMapPayload(BaseModel):
    kind: Literal["concept_map"] = "concept_map"
    layout: Literal["hierarchical", "radial"] = "hierarchical"
    nodes: list[ConceptMapNode] = Field(min_length=2, max_length=MAX_CONCEPT_NODES)
    edges: list[ConceptMapEdge] = Field(min_length=1, max_length=MAX_CONCEPT_EDGES)

    @model_validator(mode="after")
    def validate_map(self) -> "ConceptMapPayload":
        node_ids: set[str] = set()
        for n in self.nodes:
            if n.id in node_ids:
                raise ValueError(f"Duplicate concept map node ID '{n.id}'.")
            node_ids.add(n.id)
        seen_edges: set[str] = set()
        for e in self.edges:
            if e.id in seen_edges:
                raise ValueError(f"Duplicate concept map edge ID '{e.id}'.")
            seen_edges.add(e.id)
            if e.from_id not in node_ids or e.to_id not in node_ids:
                raise ValueError(f"Concept map edge '{e.id}' references unknown node ({e.from_id} -> {e.to_id}).")
        return self


# ==============================================================================
# 5. Comparison Diagrams & Labelled Illustrations
# ==============================================================================


class ComparisonColumn(BaseModel):
    id: str
    title: str = Field(min_length=1, max_length=80)
    badge: str = Field(default="", max_length=40)
    items: list[str] = Field(min_length=1, max_length=10)
    equation_latex: str = Field(default="", max_length=240)

    @model_validator(mode="after")
    def validate_col(self) -> "ComparisonColumn":
        _check_id(self.id, "comparison_column.id")
        _check_safe(self.title, "comparison_column.title", 80)
        _check_safe(self.badge, "comparison_column.badge", 40)
        for item in self.items:
            _check_safe(item, "comparison_column.item", 200)
        if self.equation_latex:
            assert_safe_latex(self.equation_latex, "comparison_column.equation_latex", max_length=240)
        return self


class ComparisonDiagramPayload(BaseModel):
    kind: Literal["comparison_diagram"] = "comparison_diagram"
    columns: list[ComparisonColumn] = Field(min_length=2, max_length=4)


class IllustrationCallout(BaseModel):
    id: str
    part_name: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=220)
    anchor_x: float = Field(ge=0.0, le=100.0)
    anchor_y: float = Field(ge=0.0, le=100.0)
    label_x: float = Field(ge=0.0, le=100.0)
    label_y: float = Field(ge=0.0, le=100.0)
    shape: Literal["box", "circle", "capsule", "diamond"] = "box"

    @model_validator(mode="after")
    def validate_callout(self) -> "IllustrationCallout":
        _check_id(self.id, "illustration_callout.id")
        _check_safe(self.part_name, "illustration_callout.part_name", 80)
        _check_safe(self.description, "illustration_callout.description", 220)
        return self


class LabelledIllustrationPayload(BaseModel):
    kind: Literal["labelled_illustration"] = "labelled_illustration"
    domain: str = Field(default="general", max_length=60)
    base_structure_title: str = Field(min_length=1, max_length=100)
    callouts: list[IllustrationCallout] = Field(min_length=2, max_length=16)

    @model_validator(mode="after")
    def validate_illustration(self) -> "LabelledIllustrationPayload":
        _check_safe(self.domain, "labelled_illustration.domain", 60)
        _check_safe(self.base_structure_title, "labelled_illustration.base_structure_title", 100)
        seen: set[str] = set()
        for c in self.callouts:
            if c.id in seen:
                raise ValueError(f"Duplicate callout ID '{c.id}'.")
            seen.add(c.id)
        return self


VisualPayload = Annotated[
    Union[
        MathPlotPayload,
        CircuitDiagramPayload,
        FlowchartPayload,
        ConceptMapPayload,
        ComparisonDiagramPayload,
        LabelledIllustrationPayload,
    ],
    Field(discriminator="kind"),
]


class VisualComponentSpec(BaseModel):
    """Typed Day 12 visual component hosted on the classroom whiteboard or standalone visual deck."""

    id: str
    visual_type: VisualComponentType
    title: str = Field(min_length=1, max_length=140)
    description: str = Field(default="", max_length=320)
    x: float = Field(default=20.0, ge=0.0, le=780.0)
    y: float = Field(default=20.0, ge=0.0, le=440.0)
    width: float = Field(default=760.0, ge=160.0, le=800.0)
    height: float = Field(default=410.0, ge=140.0, le=460.0)
    z_index: int = Field(default=4, ge=-10, le=100)
    grounding_mode: VisualGroundingMode = "source_derived"
    accessible_description: str = Field(min_length=1, max_length=320)
    source_refs: list[SourceReference] = Field(default_factory=list, max_length=12)
    payload: VisualPayload

    @model_validator(mode="after")
    def validate_component(self) -> "VisualComponentSpec":
        _check_id(self.id, "visual_component.id")
        _check_safe(self.title, "visual_component.title", 140)
        _check_safe(self.description, "visual_component.description", 320)
        _check_safe(self.accessible_description, "visual_component.accessible_description", 320)
        if self.x + self.width > 800.0 or self.y + self.height > 460.0:
            raise ValueError(
                f"VisualComponent '{self.id}' exceeds canvas bounds [0..800, 0..460]."
            )
        if self.payload.kind != self.visual_type:
            raise ValueError(
                f"VisualComponent '{self.id}' visual_type '{self.visual_type}' does not match payload.kind '{self.payload.kind}'."
            )
        if self.grounding_mode == "source_derived" and not self.source_refs:
            # Conceptual models & pure math derivations don't require source_refs,
            # while source_derived visuals must maintain explicit PDF provenance unless attached at frame/scene level.
            pass
        return self
