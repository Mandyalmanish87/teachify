"""Beyond-Pydantic Pedagogical, Grounding, and Technical Quality Validator (Day 3)."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
import re

from app.models.classroom_run import TeacherPreparationPlan
from app.models.classroom_scene import (
    ClassroomScene,
    DerivationSceneContent,
    DiagramSceneContent,
    DiscussionSceneContent,
    InteractiveSimulationContent,
    ProjectActivitySceneContent,
    QuizSceneContent,
    SlideSceneContent,
    WhiteboardExplanationContent,
    WorkedExampleSceneContent,
)
from app.models.document import DocumentDetail
from app.models.lesson import assert_safe_latex
from app.services.safe_math_expr import compile_safe_parametric_expression

_TOKEN_RE = re.compile(r"[a-z0-9]{3,}", re.IGNORECASE)
_STOP_WORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "into",
        "what",
        "when",
        "how",
        "why",
        "which",
        "are",
        "was",
        "were",
        "can",
        "will",
        "understand",
        "learn",
        "scene",
        "explain",
        "study",
    }
)


def _content_tokens(text: str) -> set[str]:
    return {t.lower() for t in _TOKEN_RE.findall(text or "") if t.lower() not in _STOP_WORDS}


@dataclass(frozen=True)
class SceneQualityReport:
    """Result of validating pedagogical quality, technical coherence, and grounding."""

    passed: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class DeckCoherenceReport:
    """Cross-scene coherence check verifying progression, deduplication, and objective alignment."""

    passed: bool
    duplicate_pairs: list[tuple[int, int, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def validate_scene_quality(
    scene: ClassroomScene,
    *,
    document: DocumentDetail,
    taught_concepts_so_far: list[str] | None = None,
) -> SceneQualityReport:
    """Enforce pedagogical, safety, mathematical, and source-grounding quality gates."""
    errors: list[str] = []
    warnings: list[str] = []

    # 1. Objective & explanation depth check
    if len(scene.learning_objective.strip()) < 10:
        errors.append("Learning objective is too short or generic.")
    if scene.learning_objective.strip().lower() == scene.title.strip().lower():
        errors.append("Learning objective merely repeats the scene title.")
    if len(scene.explanation.strip()) < 18:
        errors.append("Scene explanation lacks substantive teaching prose.")

    # 2. Source citation validity
    if document.has_selectable_text and not scene.source_refs:
        errors.append("Scene must include at least one verified SourceReference from the document.")
    for ref in scene.source_refs:
        if ref.page_number < 1 or ref.page_number > document.page_count:
            errors.append(
                f"SourceReference page {ref.page_number} is out of document bounds (1..{document.page_count})."
            )
        if ref.quote_snippet.strip():
            page_obj = next((p for p in document.pages if p.page_number == ref.page_number), None)
            if page_obj and page_obj.text.strip():
                q_toks = _content_tokens(ref.quote_snippet)
                p_toks = _content_tokens(page_obj.text)
                if q_toks and not (q_toks & p_toks):
                    warnings.append(
                        f"Quote snippet '{ref.quote_snippet[:50]}' has low lexical overlap with PDF page {ref.page_number}."
                    )

    # 3. Content-specific pedagogical & technical invariants
    content = scene.content

    if isinstance(content, SlideSceneContent):
        if len(content.summary_bullets) == 0:
            errors.append("Lecture slide requires summary bullets.")
        if any(len(b.strip()) < 6 for b in content.summary_bullets):
            errors.append("Lecture slide contains trivially short bullet items.")
        for eq in content.key_equations or []:
            try:
                assert_safe_latex(eq.latex, "slide.equation")
            except ValueError as exc:
                errors.append(str(exc))

    elif isinstance(content, WhiteboardExplanationContent):
        frames = content.whiteboard_scene.frames
        if not frames:
            errors.append("Whiteboard explanation must contain at least one progressive frame.")
        for fr in frames:
            if len(fr.explanation.strip()) < 8:
                errors.append(f"Whiteboard frame {fr.step_number} lacks meaningful explanation.")

    elif isinstance(content, DerivationSceneContent):
        if len(content.steps) < 2:
            errors.append("Mathematical derivation requires at least 2 intermediate transformation steps.")
        for st in content.steps:
            if len(st.justification.strip()) < 10:
                errors.append(f"Derivation step {st.step_number} must justify why the transformation holds.")
            try:
                assert_safe_latex(st.latex, f"derivation.step_{st.step_number}")
            except ValueError as exc:
                errors.append(str(exc))

    elif isinstance(content, DiagramSceneContent):
        vis = content.visual_component
        if not vis.accessible_description.strip():
            errors.append("Diagram requires an accessible description.")
        if vis.visual_type == "concept_map" and len(vis.payload.nodes) < 2:
            errors.append("Concept map diagram must contain at least 2 nodes.")

    elif isinstance(content, InteractiveSimulationContent):
        if not content.model_assumptions:
            warnings.append("Interactive simulation does not list explicit stated model assumptions.")
        param_env = {p.id: p.default_value for p in content.parameters}
        allowed_curve_vars = tuple(param_env.keys()) + ("x",)
        for curve in content.curves:
            try:
                fn = compile_safe_parametric_expression(curve.expression, allowed_vars=allowed_curve_vars)
                mid_x = 0.5 * (content.x_range[0] + content.x_range[1])
                y_mid = fn({**param_env, "x": mid_x})
                if not math.isfinite(y_mid):
                    errors.append(f"Simulation curve '{curve.label}' evaluated to non-finite y at midpoint.")
            except Exception as exc:
                errors.append(f"Simulation curve '{curve.label}' unsafe/invalid: {exc}")
        for metric in content.metrics or []:
            try:
                fn_m = compile_safe_parametric_expression(metric.expression, allowed_vars=tuple(param_env.keys()))
                val_m = fn_m(param_env)
                if not math.isfinite(val_m):
                    errors.append(f"Simulation metric '{metric.label}' returned non-finite value.")
            except Exception as exc:
                errors.append(f"Simulation metric '{metric.label}' unsafe/invalid: {exc}")
        if content.operating_point_expr is not None:
            for axis_idx, expr in enumerate(content.operating_point_expr):
                try:
                    fn_op = compile_safe_parametric_expression(expr, allowed_vars=tuple(param_env.keys()))
                    val_op = fn_op(param_env)
                    if not math.isfinite(val_op):
                        errors.append(f"Operating point coordinate[{axis_idx}] returned non-finite value.")
                except Exception as exc:
                    errors.append(f"Operating point expression invalid: {exc}")

    elif isinstance(content, WorkedExampleSceneContent):
        if len(content.solution_steps) < 1:
            errors.append("Worked example must provide explicit solution steps.")
        if not content.given_values:
            warnings.append("Worked example lacks itemized given_values.")
        if len(content.final_answer.strip()) < 3:
            errors.append("Worked example requires a non-empty final_answer.")

    elif isinstance(content, DiscussionSceneContent):
        if len(content.turns) < 1:
            errors.append("Discussion scene must include at least one classroom turn.")
        if not content.hint_before_reveal:
            warnings.append("Discussion scene has no pre-reveal thinking hint.")

    elif isinstance(content, QuizSceneContent):
        if content.question_type in {"single_choice", "multiple_choice"}:
            norm_texts = [o.text.strip().lower() for o in content.options]
            if len(norm_texts) < 2:
                errors.append("Quiz requires at least 2 distinct answer options.")
            if len(set(norm_texts)) != len(norm_texts):
                errors.append("Quiz options contain duplicate choice text.")
        if len(content.explanation.strip()) < 10:
            errors.append("Quiz explanation is too thin to teach from mistakes.")
        if taught_concepts_so_far:
            taught_tokens = _content_tokens(" ".join(taught_concepts_so_far))
            opts_text = " ".join(o.text for o in content.options)
            quiz_tokens = _content_tokens(
                f"{scene.title} {scene.learning_objective} {content.prompt} {opts_text} {content.explanation}"
            )
            if taught_tokens and quiz_tokens and not (taught_tokens & quiz_tokens):
                errors.append(
                    "Quiz checkpoint lacks topical alignment with concepts introduced in earlier scenes."
                )

    elif isinstance(content, ProjectActivitySceneContent):
        if len(content.milestones) < 2:
            errors.append("Project activity should define at least 2 progressive milestones.")
        if not content.evaluation_rubric:
            warnings.append("Project activity lacks an explicit evaluation_rubric.")

    return SceneQualityReport(passed=len(errors) == 0, errors=errors, warnings=warnings)


def validate_deck_coherence(
    scenes: list[ClassroomScene],
    teacher_plan: TeacherPreparationPlan | None = None,
) -> DeckCoherenceReport:
    """Detect duplicate/repetitive scenes and check pedagogical ordering across a deck."""
    duplicates: list[tuple[int, int, str]] = []
    warnings: list[str] = []

    for i in range(len(scenes)):
        toks_i = _content_tokens(scenes[i].title)
        for j in range(i + 1, len(scenes)):
            toks_j = _content_tokens(scenes[j].title)
            if not toks_i or not toks_j:
                continue
            overlap = len(toks_i & toks_j) / max(1, len(toks_i | toks_j))
            if overlap >= 0.8:
                duplicates.append((i, j, f"Near-duplicate scene titles: '{scenes[i].title}' and '{scenes[j].title}'"))

    if len(scenes) >= 3:
        quiz_positions = [s.order_index for s in scenes if s.scene_type == "quiz"]
        if quiz_positions and quiz_positions[0] == 0:
            warnings.append("Deck opens with a quiz scene at position 0 before teaching material.")

    if teacher_plan and teacher_plan.learning_objectives:
        deck_tokens = _content_tokens(" ".join(f"{s.title} {s.learning_objective}" for s in scenes))
        obj_tokens = _content_tokens(" ".join(teacher_plan.learning_objectives))
        if obj_tokens and deck_tokens and not (obj_tokens & deck_tokens):
            warnings.append("Generated scenes have weak overlap with planned learning objectives.")

    return DeckCoherenceReport(
        passed=len(duplicates) == 0,
        duplicate_pairs=duplicates,
        warnings=warnings,
    )
