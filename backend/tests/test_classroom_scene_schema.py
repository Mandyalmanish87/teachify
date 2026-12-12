"""Validation tests for Day 1 Interactive ClassroomScene v1.0 contract & safe parametric math."""

from pathlib import Path
import json
import math
import re

import pytest
from pydantic import ValidationError

from app.models.classroom_scene import (
    CLASSROOM_SCENE_SCHEMA_VERSION,
    ClassroomDeck,
    ClassroomScene,
)
from app.services.safe_math_expr import compile_safe_parametric_expression

SCHEMA_DOC_PATH = (
    Path(__file__).resolve().parents[2] / "docs" / "CLASSROOM_SCENE_SCHEMA.md"
)


def _extract_doc_json_examples() -> list[dict]:
    text = SCHEMA_DOC_PATH.read_text(encoding="utf-8")
    blocks = re.findall(r"```json\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    return [json.loads(block) for block in blocks]


def test_schema_doc_contains_four_valid_classroom_scenes():
    raw_examples = _extract_doc_json_examples()
    assert len(raw_examples) == 4, f"Expected 4 JSON scene examples in spec doc, got {len(raw_examples)}"

    scenes = [ClassroomScene.model_validate(raw) for raw in raw_examples]
    assert [s.scene_type for s in scenes] == [
        "lecture_slide",
        "whiteboard_explanation",
        "interactive_simulation",
        "quiz",
    ]
    assert all(s.schema_version == CLASSROOM_SCENE_SCHEMA_VERSION for s in scenes)

    deck = ClassroomDeck(
        deck_id="deck_bjt_vd_01",
        document_id="6eb24171-230f-40de-ad1d-5e4c975a077e",
        curriculum_id="cur_712d4a6ff6bb7eaa",
        title="BJT Voltage-Divider Biasing Interactive Class",
        subject="Analog Electronics",
        scenes=scenes,
    )
    assert len(deck.scenes) == 4


def test_simulation_parametric_expressions_compute_accurate_values():
    raw_examples = _extract_doc_json_examples()
    sim_scene = ClassroomScene.model_validate(raw_examples[2])
    assert sim_scene.content.kind == "interactive_simulation"

    env = {p.id: p.default_value for p in sim_scene.content.parameters}
    vb_fn = compile_safe_parametric_expression(
        sim_scene.content.metrics[0].expression,
        allowed_vars=tuple(env.keys()),
    )
    vb = vb_fn(env)
    expected_vb = 12.0 * 8.2 / (39.0 + 8.2)
    assert math.isclose(vb, expected_vb, rel_tol=1e-6)

    load_fn = compile_safe_parametric_expression(
        sim_scene.content.curves[0].expression,
        allowed_vars=tuple(env.keys()) + ("x",),
    )
    ic_at_6v = load_fn({**env, "x": 6.0})
    assert math.isclose(ic_at_6v, (12.0 - 6.0) / (2.2 + 1.0), rel_tol=1e-6)


def test_rejects_discriminant_mismatch_and_unsafe_markup():
    raw_examples = _extract_doc_json_examples()

    bad_discriminant = dict(raw_examples[0])
    bad_discriminant["scene_type"] = "quiz"
    with pytest.raises(ValidationError, match="does not match content.kind"):
        ClassroomScene.model_validate(bad_discriminant)

    bad_script = json.loads(json.dumps(raw_examples[0]))
    bad_script["content"]["summary_bullets"][0] = "<script>alert(1)</script>"
    with pytest.raises(ValidationError, match="disallowed HTML or script"):
        ClassroomScene.model_validate(bad_script)

    bad_latex = json.loads(json.dumps(raw_examples[0]))
    bad_latex["content"]["key_equations"][0]["latex"] = r"\write18{calc}"
    with pytest.raises(ValidationError, match="disallowed LaTeX"):
        ClassroomScene.model_validate(bad_latex)


def test_rejects_unsafe_simulation_expression_or_dangling_focus_cue():
    raw_examples = _extract_doc_json_examples()

    bad_sim = json.loads(json.dumps(raw_examples[2]))
    bad_sim["content"]["curves"][0]["expression"] = "__import__('os').system('echo pwn')"
    with pytest.raises(ValidationError):
        ClassroomScene.model_validate(bad_sim)

    bad_cue = json.loads(json.dumps(raw_examples[1]))
    bad_cue["content"]["focus_cues"][0]["target_object_id"] = "nonexistent_box"
    with pytest.raises(ValidationError, match="not active on frame"):
        ClassroomScene.model_validate(bad_cue)
