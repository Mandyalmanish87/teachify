"""Day 12 tests for visual schemas, AST math validation, circuit/flowchart rules, and bounded AI retry."""

from typing import Any
from fastapi.testclient import TestClient
from pydantic import BaseModel, ValidationError
import pytest

from app.core.config import Settings
from app.main import create_app
from app.models.visuals import (
    CircuitComponent,
    CircuitDiagramPayload,
    CircuitNode,
    CircuitVoltageMarker,
    CircuitWire,
    FlowchartEdge,
    FlowchartNode,
    FlowchartPayload,
    MathPlotPayload,
    MathPlotSeries,
    PlotAnnotation,
)
from app.models.whiteboard import WhiteboardContextSnapshot
from app.providers.base import AIProvider, AIUsageMetadata, StructuredGenerationResult, TextGenerationResult
from app.services.grounded_qa import _format_whiteboard_note
from app.services.safe_math_expr import compile_safe_math_expression, validate_safe_math_expression
from tests.conftest import make_toc_pdf


def test_day12_safe_math_expr_validation_and_eval() -> None:
    fn = compile_safe_math_expression("2*x^2 + sin(pi*x/2) - 1")
    assert abs(fn(0.0) - (-1.0)) < 1e-9
    assert abs(fn(1.0) - 2.0) < 1e-9
    assert validate_safe_math_expression("100 * x + exp(-x)") == "100 * x + exp(-x)"

    # Disallow unsafe Python code, arbitrary symbols, assignment, and excessive nesting
    for bad in (
        "__import__('os').system('calc')",
        "eval('1+1')",
        "x = 5",
        "alert(x)",
        "unknown_fn(x)",
        "x + " * 60,
        "(" * 14 + "x" + ")" * 14,
        "1 / 0",
    ):
        with pytest.raises(ValueError):
            validate_safe_math_expression(bad)


def test_day12_graph_circuit_and_flowchart_validation() -> None:
    # 1. Valid math_plot with annotations & tangent
    plot = MathPlotPayload(
        x_label="x",
        y_label="y",
        x_range=(-4.0, 4.0),
        y_range=(-2.0, 16.0),
        series=[
            MathPlotSeries(id="s_quad", label="Quadratic", kind="function", expression="x^2", latex="y=x^2")
        ],
        annotations=[
            PlotAnnotation(id="a_tan", kind="tangent", x=2.0, y=4.0, slope=4.0, label="Slope 4"),
        ],
    )
    assert plot.series[0].id == "s_quad"

    # Reject inverted axis ranges, duplicate IDs, too many series, and invalid expression
    with pytest.raises(ValidationError):
        MathPlotPayload(x_range=(5.0, 2.0), y_range=(0.0, 5.0), series=plot.series)
    with pytest.raises(ValidationError):
        MathPlotPayload(
            series=[
                MathPlotSeries(id="dup", label="A", kind="function", expression="x"),
                MathPlotSeries(id="dup", label="B", kind="function", expression="2*x"),
            ]
        )
    with pytest.raises(ValidationError):
        MathPlotSeries(id="s_bad", label="Bad", kind="function", expression="foo(x)")

    # 2. Valid circuit schematic & dangling wire / missing BJT control node rejection
    nodes = [
        CircuitNode(id="n1", x=100, y=100, label="+VCC"),
        CircuitNode(id="n2", x=100, y=200, label="Base"),
        CircuitNode(id="n3", x=250, y=150, label="Col"),
        CircuitNode(id="n4", x=250, y=280, label="Emit", is_reference_ground=True),
    ]
    circuit = CircuitDiagramPayload(
        nodes=nodes,
        components=[
            CircuitComponent(id="c_r1", component_type="resistor", label="R1", from_node_id="n1", to_node_id="n2"),
            CircuitComponent(id="c_q1", component_type="npn_bjt", label="Q1", from_node_id="n3", to_node_id="n4", control_node_id="n2"),
        ],
        wires=[CircuitWire(id="w1", from_node_id="n2", to_node_id="n3", current_arrow=True, current_label="IB")],
        voltage_markers=[CircuitVoltageMarker(id="vm1", pos_node_id="n2", neg_node_id="n4", label="VBE = 0.7 V")],
    )
    assert circuit.components[1].control_node_id == "n2"

    # Reject dangling wire node reference
    with pytest.raises(ValidationError):
        CircuitDiagramPayload(
            nodes=nodes,
            components=circuit.components,
            wires=[CircuitWire(id="w_bad", from_node_id="n1", to_node_id="n_missing")],
        )
    # Reject BJT missing control_node_id
    with pytest.raises(ValidationError):
        CircuitComponent(id="c_bjt_bad", component_type="npn_bjt", label="Q1", from_node_id="n3", to_node_id="n4")

    # 3. Flowchart dangling edge & duplicate IDs rejected
    fc = FlowchartPayload(
        nodes=[
            FlowchartNode(id="fn_1", kind="start_end", label="Start"),
            FlowchartNode(id="fn_2", kind="process", label="Compute"),
        ],
        edges=[FlowchartEdge(id="fe_1", from_id="fn_1", to_id="fn_2", label="Next")],
    )
    assert len(fc.nodes) == 2
    with pytest.raises(ValidationError):
        FlowchartPayload(
            nodes=fc.nodes,
            edges=[FlowchartEdge(id="fe_bad", from_id="fn_1", to_id="fn_unknown")],
        )


def test_day12_ai_visual_generation_bounded_retry_and_tutor_context(test_settings: Settings) -> None:
    class _MockVisualAIProvider(AIProvider):
        def __init__(self) -> None:
            self.calls: list[str] = []

        @property
        def provider_name(self) -> str:
            return "mock"

        @property
        def model_name(self) -> str:
            return "mock-vis-v1"

        async def generate_text(
            self,
            *,
            system_prompt: str,
            user_prompt: str,
            temperature: float = 0.2,
            max_output_tokens: int | None = None,
        ) -> TextGenerationResult:
            return TextGenerationResult(text="", usage=AIUsageMetadata(provider="mock", model="mock-vis-v1", latency_ms=1))

        async def generate_structured(
            self,
            *,
            system_prompt: str,
            user_prompt: str,
            response_model: type[BaseModel],
            temperature: float = 0.2,
            max_output_tokens: int | None = None,
        ) -> StructuredGenerationResult[Any]:
            self.calls.append(user_prompt)
            if "ALWAYS_BAD" in user_prompt:
                raw = {
                    "title": "Bad Plot",
                    "subject": "Math",
                    "visual_type": "math_plot",
                    "explanation": "Bad expr",
                    "x_range": [10.0, 2.0],
                    "y_range": [0.0, 5.0],
                    "series": [{"id": "s1", "label": "Broken", "kind": "function", "expression": "eval(x)"}],
                    "page_numbers": [1],
                }
            elif len(self.calls) == 1:
                # 1st attempt intentionally cites missing page 99 -> triggers 1 bounded correction retry
                raw = {
                    "title": "Derivative Rate Growth",
                    "subject": "Calculus",
                    "visual_type": "math_plot",
                    "explanation": "Plots y = x^2 from page 1.",
                    "x_label": "x",
                    "y_label": "y",
                    "x_range": [-3.0, 3.0],
                    "y_range": [-1.0, 9.0],
                    "series": [{"id": "s_quad", "label": "Quadratic", "kind": "function", "expression": "x^2", "latex": "y=x^2"}],
                    "page_numbers": [99],
                }
            else:
                raw = {
                    "title": "Derivative Rate Growth",
                    "subject": "Calculus",
                    "visual_type": "math_plot",
                    "explanation": "Plots y = x^2 from page 1.",
                    "x_label": "x",
                    "y_label": "y",
                    "x_range": [-3.0, 3.0],
                    "y_range": [-1.0, 9.0],
                    "series": [{"id": "s_quad", "label": "Quadratic", "kind": "function", "expression": "x^2", "latex": "y=x^2"}],
                    "page_numbers": [1],
                }
            parsed = response_model.model_validate(raw)
            return StructuredGenerationResult(
                parsed=parsed,
                raw_text="{}",
                usage=AIUsageMetadata(provider="mock", model="mock-vis-v1", latency_ms=1),
            )

    provider = _MockVisualAIProvider()
    test_app = create_app(settings=test_settings, ai_provider=provider)
    with TestClient(test_app) as client:
        doc_id = client.post(
            "/api/documents/upload",
            files={"file": ("calc.pdf", make_toc_pdf(), "application/pdf")},
        ).json()["document_id"]

        # 1st attempt fails page 99 validation -> bounded retry succeeds with valid math_plot scene
        res = client.post(
            "/api/visuals/generate",
            json={
                "document_id": doc_id,
                "focus_prompt": "Derivatives curve y = x^2",
                "visual_type": "math_plot",
            },
        )
        assert res.status_code == 200, res.text
        data = res.json()
        assert len(provider.calls) == 2
        assert data["frames"][0]["events"][0]["object"]["type"] == "visual_component"
        assert data["source_pages"] == [1]

        # Cached reuse returns immediately without extra AI calls
        res_cached = client.post(
            "/api/visuals/generate",
            json={
                "document_id": doc_id,
                "focus_prompt": "Derivatives curve y = x^2",
                "visual_type": "math_plot",
            },
        )
        assert res_cached.status_code == 200
        assert res_cached.json()["reused_cached"] is True
        assert len(provider.calls) == 2

        # Persistent invalid expression/range returns 502 after 1 bounded retry (no silent substitution)
        bad_res = client.post(
            "/api/visuals/generate",
            json={
                "document_id": doc_id,
                "focus_prompt": "ALWAYS_BAD curve",
                "visual_type": "math_plot",
            },
        )
        assert bad_res.status_code == 502
        assert bad_res.json()["code"] == "ai_invalid_response"
        assert len(provider.calls) == 4

    # Check bounded Tutor context formatting for Day 12 visuals
    ctx_note = _format_whiteboard_note(
        WhiteboardContextSnapshot(
            scene_title="Quadratic Curve",
            step_number=1,
            total_steps=3,
            step_title="Parabola",
            visual_type="math_plot",
            active_component_title="Quadratic Growth",
            grounding_mode="mathematical_derivation",
            visual_details=["Plot axes: x [-3..3] vs y [-1..9]", "Series 'Quadratic': x^2"],
        )
    )
    assert "VISUAL_LENS (math_plot, grounding=mathematical_derivation)" in ctx_note
    assert "Series 'Quadratic': x^2" in ctx_note
