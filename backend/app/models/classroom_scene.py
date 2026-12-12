"""Typed, versioned Pydantic v2 contract for Interactive AI Classroom Scenes (v1.0).

Unifies lecture slides, progressive whiteboards, mathematical derivations, diagrams,
controlled parametric simulations, worked examples, multi-persona discussions,
inline quizzes, and guided project activities while strictly reusing SourceReference,
VisualComponentSpec, WhiteboardSceneSequence, and QuizOption primitives.

Arbitrary executable HTML/JS/SVG is intentionally forbidden across every scene payload.
"""

from __future__ import annotations

import math
import re
from typing import Annotated, Literal, Union

from pydantic import BaseModel, Field, model_validator

from app.models.lesson import SourceReference, assert_safe_latex, assert_safe_strings, assert_safe_text
from app.models.quiz import QuizOption
from app.models.visuals import VisualComponentSpec
from app.models.whiteboard import WhiteboardSceneSequence
from app.services.safe_math_expr import (
    _RESERVED_MATH_SYMBOLS,
    validate_safe_parametric_math_expression,
)

CLASSROOM_SCENE_SCHEMA_VERSION = "1.0"

ClassroomSceneType = Literal[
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

ClassroomParticipantRole = Literal[
    "teacher",
    "classmate_curious",
    "classmate_pragmatic",
    "classmate_skeptic",
]

InteractionControlType = Literal[
    "interrupt_tutor",
    "ask_question",
    "re_explain_simpler",
    "step_whiteboard",
    "run_simulation",
    "submit_quiz",
    "inspect_source",
]

_SAFE_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_:-]{1,63}$")
_SAFE_PARAM_ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,23}$")
_UNSAFE_HTML_RE = re.compile(
    r"<\s*/?\s*(?:svg|path|foreignObject|script|iframe|object|embed|style|img|html|body|div)\b|javascript\s*:|on[a-z]+\s*=",
    re.IGNORECASE,
)


def _check_id(val: str, field_name: str) -> str:
    if not _SAFE_ID_RE.fullmatch(val):
        raise ValueError(
            f"Invalid classroom ID '{val}' in {field_name}; must be 2-64 chars starting with a letter."
        )
    return val


def _check_safe_str(val: str | None, field_name: str, max_len: int = 1200) -> str:
    if val is None:
        return ""
    assert_safe_text(val, field_name)
    if _UNSAFE_HTML_RE.search(val):
        raise ValueError(f"Field '{field_name}' contains disallowed HTML or SVG markup.")
    if len(val) > max_len:
        raise ValueError(f"Field '{field_name}' exceeds maximum length ({max_len}).")
    return val


# ==============================================================================
# Shared Classroom Envelope Primitives (Narration, Discussion, Controls)
# ==============================================================================


class NarrationBeat(BaseModel):
    """Atomic speech beat optionally anchored to a scene visual or callout element."""

    beat_id: str = Field(min_length=2, max_length=64)
    order_index: int = Field(ge=0)
    spoken_text: str = Field(min_length=1, max_length=1200)
    focus_target_id: str | None = Field(default=None, max_length=64)
    estimated_duration_ms: int = Field(default=4000, ge=400, le=120_000)

    @model_validator(mode="after")
    def validate_fields(self) -> "NarrationBeat":
        _check_id(self.beat_id, "narration_beat.beat_id")
        _check_safe_str(self.spoken_text, "narration_beat.spoken_text", 1200)
        if self.focus_target_id is not None:
            _check_id(self.focus_target_id, "narration_beat.focus_target_id")
        return self


class NarrationScriptSpec(BaseModel):
    """Structured narration & pedagogical preparation attached to a ClassroomScene."""

    spoken_text: str = Field(min_length=1, max_length=4000)
    teacher_notes: str = Field(default="", max_length=1000)
    misconception_watch: list[str] = Field(default_factory=list, max_length=8)
    beats: list[NarrationBeat] = Field(default_factory=list, max_length=24)
    audio_asset_id: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def validate_fields(self) -> "NarrationScriptSpec":
        _check_safe_str(self.spoken_text, "narration.spoken_text", 4000)
        _check_safe_str(self.teacher_notes, "narration.teacher_notes", 1000)
        assert_safe_strings(self.misconception_watch, "narration.misconception_watch")
        for idx, beat in enumerate(self.beats):
            if beat.order_index != idx:
                raise ValueError(
                    f"NarrationBeat order_index must be sequential 0..N-1; got {beat.order_index} at {idx}."
                )
        return self


class ClassroomParticipant(BaseModel):
    """Teacher or AI classmate persona participating in classroom exchanges."""

    id: str = Field(min_length=2, max_length=64)
    role: ClassroomParticipantRole
    display_name: str = Field(min_length=1, max_length=60)
    voice_hint: str = Field(default="", max_length=80)

    @model_validator(mode="after")
    def validate_fields(self) -> "ClassroomParticipant":
        _check_id(self.id, "participant.id")
        _check_safe_str(self.display_name, "participant.display_name", 60)
        _check_safe_str(self.voice_hint, "participant.voice_hint", 80)
        return self


class DiscussionTurn(BaseModel):
    """Single role-tagged classroom speaker turn."""

    turn_id: str = Field(min_length=2, max_length=64)
    role: ClassroomParticipantRole
    speaker_name: str = Field(min_length=1, max_length=60)
    message: str = Field(min_length=1, max_length=1500)
    target_element_id: str | None = Field(default=None, max_length=64)

    @model_validator(mode="after")
    def validate_fields(self) -> "DiscussionTurn":
        _check_id(self.turn_id, "discussion_turn.turn_id")
        _check_safe_str(self.speaker_name, "discussion_turn.speaker_name", 60)
        _check_safe_str(self.message, "discussion_turn.message", 1500)
        if self.target_element_id is not None:
            _check_id(self.target_element_id, "discussion_turn.target_element_id")
        return self


class InteractionControl(BaseModel):
    """Declared learner affordance available on the active ClassroomScene."""

    control_id: str = Field(min_length=2, max_length=64)
    control_type: InteractionControlType
    label: str = Field(min_length=1, max_length=80)
    enabled: bool = True

    @model_validator(mode="after")
    def validate_fields(self) -> "InteractionControl":
        _check_id(self.control_id, "interaction_control.control_id")
        _check_safe_str(self.label, "interaction_control.label", 80)
        return self


# ==============================================================================
# Discriminated Scene Content Payloads (9 Scene Types)
# ==============================================================================


class SlideCalloutBlock(BaseModel):
    """Structured callout box rendered cleanly on lecture slides."""

    id: str = Field(min_length=2, max_length=64)
    label: str = Field(min_length=1, max_length=80)
    body: str = Field(min_length=1, max_length=600)
    tone: Literal["note", "definition", "pitfall", "key_insight"] = "note"
    equation_latex: str | None = None

    @model_validator(mode="after")
    def validate_fields(self) -> "SlideCalloutBlock":
        _check_id(self.id, "callout.id")
        _check_safe_str(self.label, "callout.label", 80)
        _check_safe_str(self.body, "callout.body", 600)
        if self.equation_latex and self.equation_latex.strip():
            assert_safe_latex(self.equation_latex, "callout.equation_latex", max_length=400)
        return self


class SceneEquationBlock(BaseModel):
    """Annotated equation card rendered via KaTeX."""

    id: str = Field(min_length=2, max_length=64)
    label: str = Field(min_length=1, max_length=100)
    latex: str = Field(min_length=1, max_length=500)
    meaning: str = Field(default="", max_length=400)

    @model_validator(mode="after")
    def validate_fields(self) -> "SceneEquationBlock":
        _check_id(self.id, "equation_block.id")
        _check_safe_str(self.label, "equation_block.label", 100)
        assert_safe_latex(self.latex, "equation_block.latex", max_length=500)
        _check_safe_str(self.meaning, "equation_block.meaning", 400)
        return self


class SlideSceneContent(BaseModel):
    kind: Literal["lecture_slide"] = "lecture_slide"
    subtitle: str = Field(default="", max_length=200)
    summary_bullets: list[str] = Field(min_length=1, max_length=8)
    callout_blocks: list[SlideCalloutBlock] = Field(default_factory=list, max_length=4)
    key_equations: list[SceneEquationBlock] = Field(default_factory=list, max_length=4)
    visual_component: VisualComponentSpec | None = None

    @model_validator(mode="after")
    def validate_fields(self) -> "SlideSceneContent":
        _check_safe_str(self.subtitle, "slide.subtitle", 200)
        for item in self.summary_bullets:
            _check_safe_str(item, "slide.summary_bullet", 400)
        return self


class SpotlightFocusCue(BaseModel):
    """Non-blocking visual focus cue pointing at a named whiteboard object."""

    id: str = Field(min_length=2, max_length=64)
    step_number: int = Field(ge=1)
    target_object_id: str = Field(min_length=2, max_length=64)
    cue_kind: Literal["spotlight", "laser", "highlight"] = "spotlight"
    caption: str = Field(default="", max_length=200)

    @model_validator(mode="after")
    def validate_fields(self) -> "SpotlightFocusCue":
        _check_id(self.id, "focus_cue.id")
        _check_id(self.target_object_id, "focus_cue.target_object_id")
        _check_safe_str(self.caption, "focus_cue.caption", 200)
        return self


class WhiteboardExplanationContent(BaseModel):
    kind: Literal["whiteboard_explanation"] = "whiteboard_explanation"
    board_summary: str = Field(default="", max_length=400)
    whiteboard_scene: WhiteboardSceneSequence
    focus_cues: list[SpotlightFocusCue] = Field(default_factory=list, max_length=24)

    @model_validator(mode="after")
    def validate_focus_targets(self) -> "WhiteboardExplanationContent":
        _check_safe_str(self.board_summary, "whiteboard.board_summary", 400)
        max_step = len(self.whiteboard_scene.frames)
        active_at_step: dict[int, set[str]] = {}
        running_ids: set[str] = set()
        for frame in self.whiteboard_scene.frames:
            for ev in frame.events:
                if ev.object is not None and ev.event_type in {
                    "add_object",
                    "draw_connection",
                    "reveal_equation",
                    "show_label",
                }:
                    running_ids.add(ev.object.id)
                elif ev.event_type == "remove_object" and ev.target_id:
                    running_ids.discard(ev.target_id)
            active_at_step[frame.step_number] = set(running_ids)

        for cue in self.focus_cues:
            if cue.step_number > max_step:
                raise ValueError(
                    f"SpotlightFocusCue '{cue.id}' references step_number={cue.step_number} > {max_step}."
                )
            if cue.target_object_id not in active_at_step.get(cue.step_number, set()):
                raise ValueError(
                    f"SpotlightFocusCue '{cue.id}' targets '{cue.target_object_id}' which is not active on frame {cue.step_number}."
                )
        return self


class DerivationStepBlock(BaseModel):
    step_number: int = Field(ge=1)
    id: str = Field(min_length=2, max_length=64)
    title: str = Field(min_length=1, max_length=120)
    latex: str = Field(min_length=1, max_length=600)
    justification: str = Field(min_length=1, max_length=500)
    source_refs: list[SourceReference] = Field(default_factory=list, max_length=6)

    @model_validator(mode="after")
    def validate_fields(self) -> "DerivationStepBlock":
        _check_id(self.id, "derivation_step.id")
        _check_safe_str(self.title, "derivation_step.title", 120)
        assert_safe_latex(self.latex, "derivation_step.latex", max_length=600)
        _check_safe_str(self.justification, "derivation_step.justification", 500)
        return self


class DerivationSceneContent(BaseModel):
    kind: Literal["derivation"] = "derivation"
    goal_statement: str = Field(min_length=1, max_length=320)
    steps: list[DerivationStepBlock] = Field(min_length=1, max_length=12)

    @model_validator(mode="after")
    def validate_steps(self) -> "DerivationSceneContent":
        _check_safe_str(self.goal_statement, "derivation.goal_statement", 320)
        for idx, step in enumerate(self.steps, start=1):
            if step.step_number != idx:
                raise ValueError(
                    f"Derivation steps must be numbered 1..N; got {step.step_number} at {idx - 1}."
                )
        return self


class DiagramSceneContent(BaseModel):
    kind: Literal["diagram"] = "diagram"
    visual_component: VisualComponentSpec
    inspection_callouts: list[str] = Field(default_factory=list, max_length=8)

    @model_validator(mode="after")
    def validate_fields(self) -> "DiagramSceneContent":
        for note in self.inspection_callouts:
            _check_safe_str(note, "diagram.inspection_callout", 280)
        return self


class SimulationParameter(BaseModel):
    """Typed slider parameter bound to mathematical/physical simulation equations."""

    id: str = Field(min_length=1, max_length=24)
    label: str = Field(min_length=1, max_length=80)
    unit: str = Field(default="", max_length=24)
    min_value: float
    max_value: float
    step: float = Field(gt=0.0)
    default_value: float

    @model_validator(mode="after")
    def validate_param(self) -> "SimulationParameter":
        if not _SAFE_PARAM_ID_RE.fullmatch(self.id) or self.id in _RESERVED_MATH_SYMBOLS:
            raise ValueError(
                f"SimulationParameter id '{self.id}' must be a valid non-reserved math identifier."
            )
        _check_safe_str(self.label, "simulation_param.label", 80)
        _check_safe_str(self.unit, "simulation_param.unit", 24)
        vals = (self.min_value, self.max_value, self.step, self.default_value)
        if not all(math.isfinite(v) for v in vals):
            raise ValueError(f"SimulationParameter '{self.id}' contains non-finite numeric bounds.")
        if self.min_value >= self.max_value:
            raise ValueError(f"SimulationParameter '{self.id}' requires min_value < max_value.")
        if not (self.min_value <= self.default_value <= self.max_value):
            raise ValueError(
                f"SimulationParameter '{self.id}' default_value ({self.default_value}) outside [{self.min_value}, {self.max_value}]."
            )
        return self


class SimulationPreset(BaseModel):
    id: str = Field(min_length=2, max_length=64)
    label: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=220)
    values: dict[str, float] = Field(min_length=1, max_length=12)

    @model_validator(mode="after")
    def validate_fields(self) -> "SimulationPreset":
        _check_id(self.id, "simulation_preset.id")
        _check_safe_str(self.label, "simulation_preset.label", 80)
        _check_safe_str(self.description, "simulation_preset.description", 220)
        return self


class SimulationCurveSpec(BaseModel):
    id: str = Field(min_length=2, max_length=64)
    label: str = Field(min_length=1, max_length=80)
    expression: str = Field(min_length=1, max_length=160)
    color: Literal["pine", "terracotta", "amber", "slate", "ink"] = "pine"
    dashed: bool = False

    @model_validator(mode="after")
    def validate_fields(self) -> "SimulationCurveSpec":
        _check_id(self.id, "simulation_curve.id")
        _check_safe_str(self.label, "simulation_curve.label", 80)
        _check_safe_str(self.expression, "simulation_curve.expression", 160)
        return self


class SimulationMetricSpec(BaseModel):
    id: str = Field(min_length=2, max_length=64)
    label: str = Field(min_length=1, max_length=80)
    expression: str = Field(min_length=1, max_length=160)
    unit: str = Field(default="", max_length=24)
    format_precision: int = Field(default=2, ge=0, le=6)

    @model_validator(mode="after")
    def validate_fields(self) -> "SimulationMetricSpec":
        _check_id(self.id, "simulation_metric.id")
        _check_safe_str(self.label, "simulation_metric.label", 80)
        _check_safe_str(self.expression, "simulation_metric.expression", 160)
        _check_safe_str(self.unit, "simulation_metric.unit", 24)
        return self


class InteractiveSimulationContent(BaseModel):
    """Controlled parametric mathematical/physical simulation with zero arbitrary JS/HTML."""

    kind: Literal["interactive_simulation"] = "interactive_simulation"
    simulation_kind: Literal[
        "parametric_curve",
        "circuit_operating_point",
        "step_response",
        "harmonic_wave",
    ]
    prediction_prompt: str = Field(min_length=1, max_length=320)
    parameters: list[SimulationParameter] = Field(min_length=1, max_length=8)
    presets: list[SimulationPreset] = Field(default_factory=list, max_length=6)
    x_axis_label: str = Field(min_length=1, max_length=80)
    y_axis_label: str = Field(min_length=1, max_length=80)
    x_unit: str = Field(default="", max_length=24)
    y_unit: str = Field(default="", max_length=24)
    x_range: tuple[float, float]
    y_range: tuple[float, float]
    curves: list[SimulationCurveSpec] = Field(min_length=1, max_length=4)
    metrics: list[SimulationMetricSpec] = Field(default_factory=list, max_length=6)
    insight_rules: list[str] = Field(default_factory=list, max_length=6)
    model_assumptions: list[str] = Field(default_factory=list, max_length=8)
    operating_point_expr: tuple[str, str] | None = None
    diagram_visual: VisualComponentSpec | None = None

    @model_validator(mode="after")
    def validate_simulation(self) -> "InteractiveSimulationContent":
        _check_safe_str(self.prediction_prompt, "simulation.prediction_prompt", 320)
        _check_safe_str(self.x_axis_label, "simulation.x_axis_label", 80)
        _check_safe_str(self.y_axis_label, "simulation.y_axis_label", 80)
        _check_safe_str(self.x_unit, "simulation.x_unit", 24)
        _check_safe_str(self.y_unit, "simulation.y_unit", 24)
        assert_safe_strings(self.insight_rules, "simulation.insight_rules")
        assert_safe_strings(self.model_assumptions, "simulation.model_assumptions")

        if self.x_range[0] >= self.x_range[1] or self.y_range[0] >= self.y_range[1]:
            raise ValueError("Simulation x_range and y_range must have min < max.")

        param_map: dict[str, SimulationParameter] = {}
        for p in self.parameters:
            if p.id in param_map:
                raise ValueError(f"Duplicate simulation parameter id '{p.id}'.")
            param_map[p.id] = p

        default_env = {p.id: p.default_value for p in self.parameters}

        for preset in self.presets:
            for key, val in preset.values.items():
                if key not in param_map:
                    raise ValueError(
                        f"SimulationPreset '{preset.id}' references unknown parameter '{key}'."
                    )
                p = param_map[key]
                if not math.isfinite(val) or not (p.min_value <= val <= p.max_value):
                    raise ValueError(
                        f"SimulationPreset '{preset.id}' value {val} for '{key}' outside [{p.min_value}, {p.max_value}]."
                    )

        mid_x = 0.5 * (self.x_range[0] + self.x_range[1])
        x_probes = (self.x_range[0], mid_x, self.x_range[1])
        for curve in self.curves:
            validate_safe_parametric_math_expression(
                curve.expression,
                probe_env=default_env,
                x_probes=x_probes,
            )

        for metric in self.metrics:
            validate_safe_parametric_math_expression(
                metric.expression,
                probe_env=default_env,
                x_probes=None,
            )
        if self.operating_point_expr is not None:
            validate_safe_parametric_math_expression(
                self.operating_point_expr[0],
                probe_env=default_env,
                x_probes=None,
            )
            validate_safe_parametric_math_expression(
                self.operating_point_expr[1],
                probe_env=default_env,
                x_probes=None,
            )
        return self


class WorkedExampleStep(BaseModel):
    step_number: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=120)
    explanation: str = Field(min_length=1, max_length=500)
    equation_latex: str | None = None

    @model_validator(mode="after")
    def validate_fields(self) -> "WorkedExampleStep":
        _check_safe_str(self.title, "example_step.title", 120)
        _check_safe_str(self.explanation, "example_step.explanation", 500)
        if self.equation_latex and self.equation_latex.strip():
            assert_safe_latex(self.equation_latex, "example_step.equation_latex", max_length=500)
        return self


class WorkedExampleSceneContent(BaseModel):
    kind: Literal["worked_example"] = "worked_example"
    problem_statement: str = Field(min_length=1, max_length=800)
    approach: str = Field(default="", max_length=400)
    given_values: list[str] = Field(default_factory=list, max_length=10)
    solution_steps: list[WorkedExampleStep] = Field(min_length=1, max_length=12)
    final_answer: str = Field(min_length=1, max_length=320)
    common_mistakes: list[str] = Field(default_factory=list, max_length=6)

    @model_validator(mode="after")
    def validate_fields(self) -> "WorkedExampleSceneContent":
        _check_safe_str(self.problem_statement, "worked_example.problem_statement", 800)
        _check_safe_str(self.approach, "worked_example.approach", 400)
        assert_safe_strings(self.given_values, "worked_example.given_values")
        _check_safe_str(self.final_answer, "worked_example.final_answer", 320)
        assert_safe_strings(self.common_mistakes, "worked_example.common_mistakes")
        return self


class DiscussionSceneContent(BaseModel):
    kind: Literal["discussion"] = "discussion"
    prompt_question: str = Field(min_length=1, max_length=500)
    participant_roles: list[ClassroomParticipant] = Field(min_length=1, max_length=6)
    turns: list[DiscussionTurn] = Field(min_length=1, max_length=16)
    student_prompt_hint: str = Field(default="", max_length=300)
    hint_before_reveal: str = Field(default="", max_length=400)
    resolution_summary: str = Field(default="", max_length=600)

    @model_validator(mode="after")
    def validate_fields(self) -> "DiscussionSceneContent":
        _check_safe_str(self.prompt_question, "discussion.prompt_question", 500)
        _check_safe_str(self.student_prompt_hint, "discussion.student_prompt_hint", 300)
        _check_safe_str(self.hint_before_reveal, "discussion.hint_before_reveal", 400)
        _check_safe_str(self.resolution_summary, "discussion.resolution_summary", 600)
        return self


class QuizSceneContent(BaseModel):
    """Inline formative classroom quiz scene reusing QuizOption semantics safely."""

    kind: Literal["quiz"] = "quiz"
    question_id: str = Field(min_length=2, max_length=64)
    question_type: Literal["single_choice", "multiple_choice", "true_false", "numerical", "short_answer"]
    prompt: str = Field(min_length=1, max_length=1000)
    prompt_latex: str | None = None
    options: list[QuizOption] = Field(default_factory=list, max_length=8)
    correct_option_id: str | None = None
    correct_option_ids: list[str] = Field(default_factory=list, max_length=8)
    expected_value: float | None = None
    tolerance: float | None = Field(default=None, ge=0.0)
    hint: str = Field(default="", max_length=400)
    explanation: str = Field(min_length=1, max_length=1200)
    common_misconception: str = Field(default="", max_length=600)
    classmate_reaction: DiscussionTurn | None = None

    @model_validator(mode="after")
    def validate_quiz_scene(self) -> "QuizSceneContent":
        _check_id(self.question_id, "quiz_scene.question_id")
        _check_safe_str(self.prompt, "quiz_scene.prompt", 1000)
        _check_safe_str(self.hint, "quiz_scene.hint", 400)
        _check_safe_str(self.explanation, "quiz_scene.explanation", 1200)
        _check_safe_str(self.common_misconception, "quiz_scene.common_misconception", 600)
        if self.prompt_latex and self.prompt_latex.strip():
            assert_safe_latex(self.prompt_latex, "quiz_scene.prompt_latex", max_length=600)

        opt_ids = {opt.id for opt in self.options}
        if self.question_type == "single_choice":
            if len(self.options) < 2 or not self.correct_option_id or self.correct_option_id not in opt_ids:
                raise ValueError(
                    "single_choice quiz scene requires >= 2 options and a valid correct_option_id."
                )
        elif self.question_type == "multiple_choice":
            if len(self.options) < 2 or not self.correct_option_ids or any(
                oid not in opt_ids for oid in self.correct_option_ids
            ):
                raise ValueError(
                    "multiple_choice quiz scene requires >= 2 options and valid correct_option_ids."
                )
        elif self.question_type == "true_false":
            if not self.options:
                self.options = [QuizOption(id="true", text="True"), QuizOption(id="false", text="False")]
                opt_ids = {"true", "false"}
            if not self.correct_option_id or self.correct_option_id not in opt_ids:
                raise ValueError("true_false quiz scene requires valid correct_option_id.")
        elif self.question_type == "numerical":
            if self.expected_value is None or not math.isfinite(self.expected_value):
                raise ValueError("numerical quiz scene requires finite expected_value.")
        return self


class ProjectMilestoneItem(BaseModel):
    id: str = Field(min_length=2, max_length=64)
    title: str = Field(min_length=1, max_length=120)
    deliverable: str = Field(min_length=1, max_length=400)
    guidance: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def validate_fields(self) -> "ProjectMilestoneItem":
        _check_id(self.id, "project_milestone.id")
        _check_safe_str(self.title, "project_milestone.title", 120)
        _check_safe_str(self.deliverable, "project_milestone.deliverable", 400)
        _check_safe_str(self.guidance, "project_milestone.guidance", 500)
        return self


class ProjectActivitySceneContent(BaseModel):
    kind: Literal["project_activity"] = "project_activity"
    scenario_title: str = Field(min_length=1, max_length=160)
    brief: str = Field(min_length=1, max_length=1000)
    objectives: list[str] = Field(default_factory=list, max_length=6)
    constraints: list[str] = Field(default_factory=list, max_length=6)
    expected_output: str = Field(default="", max_length=400)
    milestones: list[ProjectMilestoneItem] = Field(min_length=1, max_length=8)
    evaluation_rubric: list[str] = Field(default_factory=list, max_length=8)

    @model_validator(mode="after")
    def validate_fields(self) -> "ProjectActivitySceneContent":
        _check_safe_str(self.scenario_title, "project.scenario_title", 160)
        _check_safe_str(self.brief, "project.brief", 1000)
        assert_safe_strings(self.objectives, "project.objectives")
        assert_safe_strings(self.constraints, "project.constraints")
        _check_safe_str(self.expected_output, "project.expected_output", 400)
        assert_safe_strings(self.evaluation_rubric, "project.evaluation_rubric")
        return self


class SceneGroundingClaim(BaseModel):
    """Explicit epistemic distinction between PDF facts, domain background, and illustrative assumptions."""

    claim: str = Field(min_length=1, max_length=400)
    basis: Literal["source_explicit", "domain_background", "illustrative_assumption"]
    source_pages: list[int] = Field(default_factory=list, max_length=12)
    evidence_id: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def validate_fields(self) -> "SceneGroundingClaim":
        _check_safe_str(self.claim, "grounding_claim.claim", 400)
        return self


ClassroomSceneContent = Annotated[
    Union[
        SlideSceneContent,
        WhiteboardExplanationContent,
        DerivationSceneContent,
        DiagramSceneContent,
        InteractiveSimulationContent,
        WorkedExampleSceneContent,
        DiscussionSceneContent,
        QuizSceneContent,
        ProjectActivitySceneContent,
    ],
    Field(discriminator="kind"),
]


# ==============================================================================
# Unified Classroom Scene & Deck Contracts
# ==============================================================================


class ClassroomScene(BaseModel):
    """Unified, typed classroom scene combining teaching content, narration, discussions, and citations."""

    scene_id: str = Field(min_length=2, max_length=64)
    schema_version: Literal["1.0"] = CLASSROOM_SCENE_SCHEMA_VERSION
    scene_type: ClassroomSceneType
    order_index: int = Field(ge=0)
    title: str = Field(min_length=1, max_length=180)
    learning_objective: str = Field(min_length=1, max_length=400)
    explanation: str = Field(min_length=1, max_length=1500)
    estimated_duration_seconds: int = Field(default=90, ge=10, le=3600)
    prerequisite_concepts: list[str] = Field(default_factory=list, max_length=10)
    taught_concepts: list[str] = Field(default_factory=list, max_length=10)
    grounding_note: str = Field(default="", max_length=400)
    grounding_claims: list[SceneGroundingClaim] = Field(default_factory=list, max_length=8)
    source_refs: list[SourceReference] = Field(default_factory=list, max_length=16)
    related_topic_ids: list[str] = Field(default_factory=list, max_length=12)
    related_concept_ids: list[str] = Field(default_factory=list, max_length=16)
    related_equation_ids: list[str] = Field(default_factory=list, max_length=12)
    narration: NarrationScriptSpec
    discussion_turns: list[DiscussionTurn] = Field(default_factory=list, max_length=12)
    interaction_controls: list[InteractionControl] = Field(default_factory=list, max_length=8)
    content: ClassroomSceneContent

    @model_validator(mode="after")
    def validate_scene(self) -> "ClassroomScene":
        _check_id(self.scene_id, "scene.scene_id")
        _check_safe_str(self.title, "scene.title", 180)
        _check_safe_str(self.learning_objective, "scene.learning_objective", 400)
        _check_safe_str(self.explanation, "scene.explanation", 1500)
        assert_safe_strings(self.prerequisite_concepts, "scene.prerequisite_concepts")
        assert_safe_strings(self.taught_concepts, "scene.taught_concepts")
        _check_safe_str(self.grounding_note, "scene.grounding_note", 400)
        if self.content.kind != self.scene_type:
            raise ValueError(
                f"Scene '{self.scene_id}' scene_type '{self.scene_type}' does not match content.kind '{self.content.kind}'."
            )
        return self


class ClassroomDeck(BaseModel):
    """Complete ordered sequence of interactive scenes for a document lesson or study topic."""

    deck_id: str = Field(min_length=2, max_length=64)
    schema_version: Literal["1.0"] = CLASSROOM_SCENE_SCHEMA_VERSION
    document_id: str = Field(min_length=1)
    curriculum_id: str | None = None
    lesson_id: str | None = None
    title: str = Field(min_length=1, max_length=180)
    subject: str = Field(default="", max_length=120)
    target_depth: Literal["intuitive", "balanced", "rigorous", "exam_prep"] = "balanced"
    participants: list[ClassroomParticipant] = Field(default_factory=list, max_length=6)
    scenes: list[ClassroomScene] = Field(min_length=1, max_length=32)
    generation_status: Literal["draft", "outlined", "ready"] = "ready"
    created_at: str = ""
    updated_at: str = ""

    @model_validator(mode="after")
    def validate_deck(self) -> "ClassroomDeck":
        _check_id(self.deck_id, "deck.deck_id")
        _check_safe_str(self.title, "deck.title", 180)
        _check_safe_str(self.subject, "deck.subject", 120)
        seen_ids: set[str] = set()
        for expected_idx, scene in enumerate(self.scenes):
            if scene.order_index != expected_idx:
                raise ValueError(
                    f"Deck scene '{scene.scene_id}' has order_index={scene.order_index}; expected {expected_idx}."
                )
            if scene.scene_id in seen_ids:
                raise ValueError(f"Duplicate scene_id '{scene.scene_id}' in ClassroomDeck.")
            seen_ids.add(scene.scene_id)
        return self
