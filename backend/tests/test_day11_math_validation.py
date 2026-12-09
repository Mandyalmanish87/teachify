"""Day 11 tests for backend LaTeX payload safety, length limits, and schema compatibility."""

from pydantic import ValidationError
import pytest

from app.models.knowledge import KnowledgeEquation, KnowledgeVariable
from app.models.lesson import Equation, MAX_LATEX_LENGTH, SourceReference, assert_safe_latex
from app.models.qa import GroundedAnswerResponse, GroundedEquation, RetrievalDiagnostics
from app.models.whiteboard import EquationObject


def _ref(page: int = 5) -> SourceReference:
    return SourceReference(document_id="doc_bjt", page_number=page)


def test_day11_valid_bjt_latex_preserved_verbatim() -> None:
    expressions = [
        r"I_C = \beta I_B",
        r"V_{TH} = V_{CC} \frac{R_2}{R_1 + R_2}",
        r"I_B = \frac{V_{TH} - V_{BE}}{R_{TH} + (\beta + 1)R_E}",
        r"\begin{aligned} V_{TH} &= \frac{R_2}{R_1 + R_2} V_{CC} \\ I_B &= \frac{V_{TH} - V_{BE}}{R_{TH} + (\beta + 1)R_E} \end{aligned}",
        r"\int_0^T i_C(t)\,dt",
    ]
    for expr in expressions:
        eq = Equation(label="BJT Relation", latex=expr, meaning="Circuit relation", source_refs=[_ref()])
        assert eq.latex == expr

        gq = GroundedEquation(label="Grounded Relation", latex=expr, meaning="Verified formula", source_refs=[_ref()])
        assert gq.latex == expr

        ke = KnowledgeEquation(
            id="eq_bjt_test",
            name="BJT Relation",
            latex=expr,
            description="PDF equation",
            variables=[KnowledgeVariable(symbol=r"\beta", name="Current gain", meaning="DC beta")],
            topic_id="top_1",
            source_pages=[5],
        )
        assert ke.latex == expr


def test_day11_latex_length_limits_and_unsafe_commands_rejected() -> None:
    too_long = "x + " * (MAX_LATEX_LENGTH // 4 + 10)
    with pytest.raises(ValidationError):
        GroundedEquation(
            label="Oversized",
            latex=too_long,
            meaning="Too long",
            source_refs=[_ref()],
        )

    with pytest.raises(ValidationError):
        KnowledgeEquation(
            id="eq_over",
            name="Oversized",
            latex=too_long,
            description="Too long",
            topic_id="top_1",
            source_pages=[1],
        )

    # Empty LaTeX rejected
    with pytest.raises(ValidationError):
        GroundedEquation(label="Empty", latex="   ", meaning="Invalid", source_refs=[_ref()])

    # Unsafe TeX extensions & script/HTML commands rejected
    unsafe_samples = [
        r"\href{javascript:alert(1)}{click}",
        r"\url{https://evil.example}",
        r"\includegraphics{x.png}",
        r"\htmlClass{evil}{x}",
        r"\write18{calc}",
        r"x + <script>alert(1)</script>",
        r"<svg onload=alert(1)>",
    ]
    for bad in unsafe_samples:
        with pytest.raises(ValidationError):
            GroundedEquation(label="Unsafe", latex=bad, meaning="Bad", source_refs=[_ref()])
        with pytest.raises(ValueError):
            assert_safe_latex(bad, "test.latex")

    # Excessive brace nesting (> 20) rejected while normal nested fractions allowed
    deep = ("{" * 25) + "x" + ("}" * 25)
    with pytest.raises(ValidationError):
        Equation(label="Deep", latex=deep, meaning="Too deep", source_refs=[_ref()])

    # Whiteboard EquationObject respects tighter 400-char card cap
    with pytest.raises(ValidationError):
        EquationObject(
            id="eq_wb_over",
            x=20,
            y=20,
            label="Too Long",
            latex="a + " * 120,
        )


def test_day11_tutor_response_backward_compatibility() -> None:
    payload = GroundedAnswerResponse(
        document_id="doc_bjt",
        document_title="BJT_Biasing_Problems.pdf",
        question="Explain collector current",
        teaching_mode="step_by_step",
        grounding_status="grounded",
        main_explanation=r"Collector current follows \( I_C = \beta I_B \) on page 5.",
        steps=[r"Find base current \( I_B \)", r"Multiply by \( \beta \)"],
        equations=[
            GroundedEquation(
                label="Collector Current",
                latex=r"I_C = \beta I_B",
                meaning="Active region gain relationship",
                source_refs=[_ref(5)],
            )
        ],
        key_concepts=[],
        examples=[],
        key_takeaways=[r"Recall \( I_E = I_C + I_B \)"],
        source_refs=[_ref(5)],
        retrieval=RetrievalDiagnostics(
            total_pages=10,
            text_pages_searched=10,
            pages_retrieved=[5],
            has_relevant_matches=True,
        ),
        provider="mock",
        model="mock-v1",
    )
    assert payload.equations[0].latex == r"I_C = \beta I_B"
    assert r"\( I_C = \beta I_B \)" in payload.main_explanation
