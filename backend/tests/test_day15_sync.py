"""Automated tests for Day 15 Synchronized Teaching Timelines, Validation, and Sync Progress."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.exceptions import TimelineValidationError
from app.db.database import get_connection, init_db
from app.main import create_app
from app.models.lecture import LectureSegment
from app.models.timeline import (
    CueContentReference,
    TeachingCue,
    TeachingTimeline,
)
from app.providers.base import AIProvider
from app.providers.tts_base import (
    TTSBoundaryEvent,
    TTSCapabilities,
    TTSHealthStatus,
    TTSProvider,
    TTSSynthesisRequest,
    TTSSynthesisResult,
    TTSVoiceInfo,
)
from app.services.sync_timeline_service import _validate_content_references


def _fake_mp3_bytes() -> bytes:
    return b"ID3\x03\x00\x00\x00\x00\x00\x00" + (b"SYNCMP3" * 24)


class _DummyAIProvider(AIProvider):
    provider_name = "dummy"
    model_name = "mock-model"

    def health_status(self) -> dict:
        return {"provider": "dummy", "configured": True}

    def generate_text(self, *, system_prompt: str, user_prompt: str, temperature: float = 0.2):
        raise NotImplementedError

    def generate_structured(self, *, system_prompt: str, user_prompt: str, response_model, temperature: float = 0.2, max_output_tokens=None):
        raise NotImplementedError


class _BoundaryMockTTS(TTSProvider):
    provider_name = "boundary_mock"

    def __init__(self, *, emit_boundaries: bool = True) -> None:
        self.emit_boundaries = emit_boundaries

    def get_capabilities(self) -> TTSCapabilities:
        return TTSCapabilities(
            provider=self.provider_name,
            available=True,
            supports_styles=True,
            supports_speed=True,
            supported_formats=["mp3"],
            default_voice="en-US-AriaNeural",
            max_text_chars=4000,
            voices=[
                TTSVoiceInfo(
                    voice_id="en-US-AriaNeural",
                    label="Aria",
                    language="en-US",
                    gender="female",
                    provider=self.provider_name,
                )
            ],
        )

    async def health_check(self) -> TTSHealthStatus:
        return TTSHealthStatus(
            provider=self.provider_name,
            available=True,
            default_voice="en-US-AriaNeural",
        )

    async def generate_audio(self, request: TTSSynthesisRequest) -> TTSSynthesisResult:
        audio = _fake_mp3_bytes()
        bounds = (
            [
                TTSBoundaryEvent(
                    kind="sentence",
                    start_ms=100,
                    end_ms=2600,
                    text="Introduces R1 voltage divider bias across the base.",
                ),
                TTSBoundaryEvent(
                    kind="sentence",
                    start_ms=2700,
                    end_ms=5400,
                    text="Notice emitter resistor RE stabilizes transistor Q1.",
                ),
            ]
            if self.emit_boundaries
            else []
        )
        return TTSSynthesisResult(
            audio_bytes=audio,
            mime_type="audio/mpeg",
            audio_format="mp3",
            duration_seconds=6.0,
            byte_size=len(audio),
            provider=self.provider_name,
            voice=request.voice,
            style=request.style,
            speaking_rate=request.speaking_rate,
            boundaries=bounds,
        )


def _seed_sync_lecture(db_path: Path) -> tuple[str, str, str, str, str]:
    init_db(db_path)
    doc_id = "doc_day15_sync"
    lec_id = "lec_day15_sync"
    sec_id = "sec_day15_01"
    seg1_id = "seg_day15_01"
    seg2_id = "seg_day15_02"
    now = "2026-12-10T01:00:00+00:00"

    circuit_spec = {
        "id": "vis_bjt_test_circ",
        "visual_type": "circuit_diagram",
        "title": "BJT Divider Schematic",
        "description": "R1, R2 and Q1 bias network",
        "grounding_mode": "source_derived",
        "accessible_description": "BJT voltage divider schematic",
        "source_refs": [],
        "payload": {
            "kind": "circuit_diagram",
            "nodes": [
                {"id": "n_vcc", "x": 160, "y": 50, "label": "VCC"},
                {"id": "n_b", "x": 280, "y": 200, "label": "B"},
                {"id": "n_e", "x": 380, "y": 290, "label": "E"},
                {"id": "n_gnd", "x": 160, "y": 380, "label": "GND", "is_reference_ground": True},
            ],
            "components": [
                {"id": "c_r1", "component_type": "resistor", "label": "R1", "value": "39 kΩ", "from_node_id": "n_vcc", "to_node_id": "n_b", "orientation": "vertical"},
                {"id": "c_re", "component_type": "resistor", "label": "RE", "value": "1 kΩ", "from_node_id": "n_e", "to_node_id": "n_gnd", "orientation": "vertical"},
                {"id": "c_q1", "component_type": "npn_bjt", "label": "Q1", "value": "beta=100", "from_node_id": "n_vcc", "to_node_id": "n_e", "control_node_id": "n_b", "orientation": "vertical"},
            ],
            "wires": [
                {"id": "w_gnd", "from_node_id": "n_gnd", "to_node_id": "n_e"},
            ],
            "voltage_markers": [],
            "is_conceptual_schematic": True,
        },
    }

    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO documents (
                id, filename, stored_path, file_size_bytes, sha256,
                page_count, extracted_characters, has_selectable_text,
                extraction_status, extractor_version, created_at
            ) VALUES (?, 'bjt.pdf', 'uploads/bjt.pdf', 1024, 'sha15', 5, 1000, 1, 'completed', '2.0', ?)
            """,
            (doc_id, now),
        )
        conn.execute(
            """
            INSERT INTO lectures (
                id, document_id, topic_title, title, description, subject, status,
                request_signature, version_number, estimated_duration_seconds,
                learning_objectives_json, prerequisites_json, key_takeaways_json,
                suggested_follow_ups_json, provider, model, completed_sections,
                total_sections, created_at, updated_at
            ) VALUES (?, ?, 'Voltage Divider Bias', 'Sync BJT Lecture', 'Test', 'Electronics',
                      'completed', 'sig15', 1, 180, '["Analyze KVL"]', '[]', '[]', '[]',
                      'mock', 'gemini-3.7-flash', 1, 1, ?, ?)
            """,
            (lec_id, doc_id, now, now),
        )
        conn.execute(
            """
            INSERT INTO lecture_sections (
                id, lecture_id, order_index, title, description,
                learning_objective_refs_json, estimated_duration_seconds, source_refs_json
            ) VALUES (?, ?, 0, 'Divider Circuit & Stabilization', 'Core circuit', '[]', 180, '[]')
            """,
            (sec_id, lec_id),
        )
        conn.execute(
            """
            INSERT INTO lecture_segments (
                id, section_id, lecture_id, order_index, segment_type, heading, body,
                estimated_duration_seconds, key_points_json, common_misunderstandings_json,
                derivation_steps_json, equations_json, worked_example_json,
                visual_demo_json, checkpoint_json, source_refs_json,
                related_concept_ids_json, related_equation_ids_json, visual_id
            ) VALUES (?, ?, ?, 0, 'derivation', 'Circuit & Base Equation',
                      'First inspect R1 dividing VCC.\n\nNext verify base loop current stability.',
                      45, '["Emitter feedback lowers drift"]', '[]', ?, ?, NULL, ?, NULL, '[]', '[]', '["eq_vth"]', 'vis_bjt_test_circ')
            """,
            (
                seg1_id,
                sec_id,
                lec_id,
                json.dumps(
                    [
                        {
                            "step_number": 1,
                            "title": "Write Thevenin base voltage",
                            "latex": r"V_{TH} = V_{CC} \frac{R_2}{R_1 + R_2}",
                            "explanation": "Reduce divider network.",
                            "transformation_or_assumption": "Open-circuit base",
                            "source_refs": [],
                        }
                    ]
                ),
                json.dumps(
                    [
                        {
                            "equation_id": "eq_vth",
                            "number": "1",
                            "label": "Thevenin Base Source",
                            "latex": r"V_{TH} = V_{CC} \frac{R_2}{R_1 + R_2}",
                            "assumptions": [],
                            "variables": [],
                            "interpretation": "Drives base divider.",
                            "source_refs": [],
                        }
                    ]
                ),
                json.dumps(
                    {
                        "visual_id": "vis_bjt_test_circ",
                        "visual_type": "circuit_diagram",
                        "title": "BJT Divider Schematic",
                        "what_to_observe": "Observe R1, Q1, and RE in emitter feedback.",
                        "key_points": ["R1 sets base voltage divider."],
                        "whiteboard_scene_id": None,
                        "visual_spec": circuit_spec,
                        "source_refs": [],
                    }
                ),
            ),
        )
        conn.execute(
            """
            INSERT INTO lecture_segments (
                id, section_id, lecture_id, order_index, segment_type, heading, body,
                estimated_duration_seconds, key_points_json, common_misunderstandings_json,
                derivation_steps_json, equations_json, worked_example_json,
                visual_demo_json, checkpoint_json, source_refs_json,
                related_concept_ids_json, related_equation_ids_json
            ) VALUES (?, ?, ?, 1, 'checkpoint', 'Check Emitter Stabilization',
                      'Reflect before continuing.',
                      45, '[]', '[]', '[]', '[]', NULL, NULL, ?, '[]', '[]', '[]')
            """,
            (
                seg2_id,
                sec_id,
                lec_id,
                json.dumps(
                    {
                        "checkpoint_id": "cp_day15_1",
                        "prompt_type": "conceptual",
                        "question": "Why does RE stabilize IC?",
                        "choices": ["Negative feedback", "Zero resistance"],
                        "expected_answer": "Negative feedback reduces VBE when IE rises.",
                        "explanation": "Voltage drop across RE opposes increases in IB.",
                        "hint": "Track VE.",
                        "source_refs": [],
                    }
                ),
            ),
        )
        conn.commit()
    return doc_id, lec_id, sec_id, seg1_id, seg2_id


def test_timeline_cue_validation_rejects_bad_timestamps_and_invalid_references():
    # Negative start_ms / end_ms <= start_ms rejected
    with pytest.raises(ValueError):
        TeachingCue(
            cue_id="c1",
            segment_id="seg1",
            sequence_number=0,
            start_ms=-10,
            end_ms=500,
            cue_type="narration",
            content_ref=CueContentReference(target_kind="segment", target_id="seg1"),
        )
    with pytest.raises(ValueError):
        TeachingCue(
            cue_id="c1",
            segment_id="seg1",
            sequence_number=0,
            start_ms=500,
            end_ms=500,
            cue_type="narration",
            content_ref=CueContentReference(target_kind="segment", target_id="seg1"),
        )

    # Cue exceeding audio duration rejected
    with pytest.raises(ValueError):
        TeachingTimeline(
            timeline_id="tl1",
            lecture_id="lec1",
            segment_id="seg1",
            duration_ms=1000,
            alignment_method="estimated_proportional",
            alignment_confidence="estimated",
            source_signature="sig123456",
            ordered_cues=[
                TeachingCue(
                    cue_id="c1",
                    segment_id="seg1",
                    sequence_number=0,
                    start_ms=0,
                    end_ms=1500,
                    cue_type="narration",
                    content_ref=CueContentReference(target_kind="segment", target_id="seg1"),
                )
            ],
        )

    # Content ref validator rejects nonexistent component ID
    seg = LectureSegment(
        id="seg1",
        section_id="sec1",
        lecture_id="lec1",
        order_index=0,
        segment_type="explanation",
        heading="Test",
        body="Plain explanation.",
    )
    bad_cue = TeachingCue(
        cue_id="c_bad",
        segment_id="seg1",
        sequence_number=0,
        start_ms=0,
        end_ms=1000,
        cue_type="focus_component",
        content_ref=CueContentReference(
            target_kind="visual_component",
            visual_id="nonexistent_vis",
            component_ids=["c_does_not_exist"],
        ),
    )
    with pytest.raises(TimelineValidationError):
        _validate_content_references(seg, [bad_cue])


def test_day15_boundary_sync_estimated_fallback_idempotency_and_progress(test_settings: Settings):
    _doc_id, lec_id, _sec_id, seg1_id, seg2_id = _seed_sync_lecture(test_settings.resolve_database_path())

    # 1. Provider with SentenceBoundary metadata produces high-confidence boundary timeline + component highlights
    app = create_app(
        settings=test_settings,
        ai_provider=_DummyAIProvider(),
        tts_provider=_BoundaryMockTTS(emit_boundaries=True),
    )
    with TestClient(app) as client:
        # Missing audio initially returns missing_audio static fallback without crashing
        missing_tl = client.get(f"/api/lectures/{lec_id}/segments/{seg1_id}/timeline")
        assert missing_tl.status_code == 200
        assert missing_tl.json()["synchronization_status"] == "missing_audio"

        # Generate Day 14 audio with sentence boundaries
        gen_audio = client.post(
            f"/api/lectures/{lec_id}/segments/{seg1_id}/audio/generate",
            json={"part": "main", "voice": "en-US-AriaNeural"},
        )
        assert gen_audio.status_code == 200
        assert len(gen_audio.json()["boundaries"]) == 2

        # Generate Day 15 timeline -> uses real sentence boundaries & component cues
        tl1_resp = client.post(f"/api/lectures/{lec_id}/segments/{seg1_id}/timeline/generate", json={})
        assert tl1_resp.status_code == 200
        tl1 = tl1_resp.json()
        assert tl1["alignment_method"] == "provider_sentence_boundary"
        assert tl1["alignment_confidence"] == "high"
        assert tl1["synchronization_status"] == "synced"
        assert tl1["cached"] is False
        cue_types = {c["cue_type"] for c in tl1["ordered_cues"]}
        assert {"show_equation", "highlight_equation", "show_visual", "focus_component", "reveal_derivation_step"} <= cue_types

        # Second identical call is idempotent (cached=True, same timeline_id)
        tl1_cached = client.post(f"/api/lectures/{lec_id}/segments/{seg1_id}/timeline/generate", json={})
        assert tl1_cached.status_code == 200
        assert tl1_cached.json()["cached"] is True
        assert tl1_cached.json()["timeline_id"] == tl1["timeline_id"]

        # Checkpoint segment gets checkpoint_pause cue at end after generating audio
        client.post(f"/api/lectures/{lec_id}/segments/{seg2_id}/audio/generate", json={"part": "main"})
        cp_tl = client.get(f"/api/lectures/{lec_id}/segments/{seg2_id}/timeline").json()
        assert any(c["cue_type"] == "checkpoint_pause" for c in cp_tl["ordered_cues"])

        # Whole-lecture regenerate + sync-progress persistence
        regen = client.post(f"/api/lectures/{lec_id}/timeline/regenerate", json={"force_regenerate": True})
        assert regen.status_code == 200
        assert len(regen.json()["timelines"]) == 2

        patched = client.patch(
            f"/api/lectures/{lec_id}/sync-progress",
            json={
                "current_segment_id": seg1_id,
                "playback_position_ms": 2400,
                "active_cue_id": tl1["ordered_cues"][0]["cue_id"],
                "sync_mode": "manual",
            },
        )
        assert patched.status_code == 200
        assert patched.json()["playback_position_ms"] == 2400
        assert patched.json()["sync_mode"] == "manual"

    # 2. Provider without word/sentence boundaries truthfully reports estimated_proportional
    db2 = test_settings.resolve_storage_dir().parent / "storage2" / "est.db"
    s2 = test_settings.model_copy(
        update={
            "storage_dir": test_settings.resolve_storage_dir().parent / "storage2",
            "database_path": db2,
        }
    )
    _d2, l2, _sec2, seg_est, _ = _seed_sync_lecture(db2)
    app_est = create_app(
        settings=s2,
        ai_provider=_DummyAIProvider(),
        tts_provider=_BoundaryMockTTS(emit_boundaries=False),
    )
    with TestClient(app_est) as client2:
        client2.post(f"/api/lectures/{l2}/segments/{seg_est}/audio/generate", json={"part": "main"})
        est_tl = client2.post(f"/api/lectures/{l2}/segments/{seg_est}/timeline/generate", json={}).json()
        assert est_tl["alignment_method"] == "estimated_proportional"
        assert est_tl["alignment_confidence"] == "estimated"
        assert est_tl["synchronization_status"] == "estimated"
