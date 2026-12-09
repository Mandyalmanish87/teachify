"""Automated tests for Day 14 Voice Generation Engine, Narration Builder, Streaming, and Cache."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.exceptions import InvalidAudioStorageKeyError, TTSRateLimitError, TTSTimeoutError
from app.db.audio_repository import resolve_safe_audio_path
from app.db.database import get_connection, init_db
from app.main import create_app
from app.providers.base import AIProvider
from app.providers.gemini_tts_provider import GeminiTTSProvider
from app.providers.tts_base import (
    TTSCapabilities,
    TTSHealthStatus,
    TTSProvider,
    TTSSynthesisRequest,
    TTSSynthesisResult,
    TTSVoiceInfo,
)
from app.providers.tts_registry import create_tts_provider, register_tts_provider
from app.services.narration_builder import latex_to_spoken, prepare_segment_narration


def _fake_mp3_bytes(payload_seed: bytes = b"TESTMP3") -> bytes:
    # Minimal valid ID3 header + padding > 32 bytes
    return b"ID3\x03\x00\x00\x00\x00\x00\x00" + (payload_seed * 24)


class _DummyAIProvider(AIProvider):
    provider_name = "dummy"
    model_name = "mock-model"

    def health_status(self) -> dict:
        return {"provider": "dummy", "configured": True}

    def generate_text(self, *, system_prompt: str, user_prompt: str, temperature: float = 0.2):
        raise NotImplementedError

    def generate_structured(self, *, system_prompt: str, user_prompt: str, response_model, temperature: float = 0.2, max_output_tokens=None):
        raise NotImplementedError


class _MockTTSProvider(TTSProvider):
    provider_name = "mock_tts"

    def __init__(self, *, available: bool = True, fail_on_substring: str | None = None, raise_exc: Exception | None = None) -> None:
        self.available = available
        self.fail_on_substring = fail_on_substring
        self.raise_exc = raise_exc
        self.calls: list[TTSSynthesisRequest] = []

    def get_capabilities(self) -> TTSCapabilities:
        return TTSCapabilities(
            provider=self.provider_name,
            available=self.available,
            supports_styles=True,
            supports_speed=True,
            supported_formats=["mp3"],
            default_voice="en-US-AriaNeural",
            max_text_chars=4000,
            voices=[
                TTSVoiceInfo(
                    voice_id="en-US-AriaNeural",
                    label="Aria — Mock Teacher",
                    language="en-US",
                    gender="female",
                    provider=self.provider_name,
                    description="Deterministic test neural voice",
                ),
                TTSVoiceInfo(
                    voice_id="en-US-GuyNeural",
                    label="Guy — Mock Technical",
                    language="en-US",
                    gender="male",
                    provider=self.provider_name,
                    description="Deterministic male test voice",
                ),
            ],
            status_message="Mock TTS ready" if self.available else "Mock TTS offline",
        )

    async def health_check(self) -> TTSHealthStatus:
        return TTSHealthStatus(
            provider=self.provider_name,
            available=self.available,
            default_voice="en-US-AriaNeural",
            status_message="OK" if self.available else "Offline",
        )

    async def generate_audio(self, request: TTSSynthesisRequest) -> TTSSynthesisResult:
        self.calls.append(request)
        if self.raise_exc is not None:
            raise self.raise_exc
        if self.fail_on_substring and self.fail_on_substring in request.text:
            raise TTSRateLimitError("Simulated segment rate limit")
        audio = _fake_mp3_bytes(request.voice.encode("utf-8")[:6])
        return TTSSynthesisResult(
            audio_bytes=audio,
            mime_type="audio/mpeg",
            audio_format="mp3",
            duration_seconds=3.5,
            byte_size=len(audio),
            provider=self.provider_name,
            voice=request.voice,
            style=request.style,
            speaking_rate=request.speaking_rate,
        )


def _seed_sample_lecture(db_path: Path) -> tuple[str, str, str, str, str]:
    init_db(db_path)
    doc_id = "doc_day14_test"
    lec_id = "lec_day14_test"
    sec_id = "sec_day14_01"
    seg1_id = "seg_day14_01"
    seg2_id = "seg_day14_02"
    seg3_id = "seg_day14_03"
    now = "2026-12-09T20:00:00+00:00"

    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO documents (
                id, filename, stored_path, file_size_bytes, sha256,
                page_count, extracted_characters, has_selectable_text,
                extraction_status, extractor_version, created_at
            ) VALUES (?, 'test.pdf', 'uploads/test.pdf', 1024, 'sha_test', 5, 1000, 1, 'completed', '2.0', ?)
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
            ) VALUES (?, ?, 'Voltage Divider Bias', 'BJT Biasing Lecture', 'Test', 'Electronics',
                      'completed', 'sig123', 1, 270, '["Analyze KVL"]', '[]', '["Check stability"]', '[]',
                      'mock', 'gemini-3.7-flash', 1, 1, ?, ?)
            """,
            (lec_id, doc_id, now, now),
        )
        conn.execute(
            """
            INSERT INTO lecture_sections (
                id, lecture_id, order_index, title, description,
                learning_objective_refs_json, estimated_duration_seconds, source_refs_json
            ) VALUES (?, ?, 0, 'Core Equations', 'Base-emitter loop', '[]', 270, '[]')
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
                related_concept_ids_json, related_equation_ids_json
            ) VALUES (?, ?, ?, 0, 'equation', 'Base Loop and $V_{BE}$',
                      'Apply KVL with a 10 kΩ resistor and $I_C = \\frac{V}{R}$.',
                      90, '["Beta sensitivity stays low"]', '[]', '[]', ?, NULL, NULL, NULL, '[]', '[]', '[]')
            """,
            (
                seg1_id,
                sec_id,
                lec_id,
                json.dumps(
                    [
                        {
                            "equation_id": "eq1",
                            "number": "1",
                            "label": "Ohm Relationship",
                            "latex": r"I = \frac{V}{R}",
                            "assumptions": [],
                            "variables": [],
                            "interpretation": "Keep V_BE near 0.7 V.",
                            "source_refs": [],
                        }
                    ]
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
            ) VALUES (?, ?, ?, 1, 'checkpoint', 'Quick BJT Stability Check',
                      'PAUSE_MARKER Pause and evaluate before continuing.',
                      60, '[]', '[]', '[]', '[]', NULL, NULL, ?, '[]', '[]', '[]')
            """,
            (
                seg2_id,
                sec_id,
                lec_id,
                json.dumps(
                    {
                        "checkpoint_id": "cp_day14_1",
                        "prompt_type": "conceptual",
                        "question": "Why does emitter resistance R_E stabilize the Q-point?",
                        "choices": ["Negative feedback reduces I_C drift", "It increases beta"],
                        "expected_answer": "SECRET_ANSWER_NEGATIVE_FEEDBACK",
                        "explanation": "SECRET_EXPLANATION_EMITTER_DEGENERATION raises V_E when I_C tries to rise.",
                        "hint": "Track V_B - V_BE.",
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
            ) VALUES (?, ?, ?, 2, 'summary', 'Final Recap',
                      'Summarize BJT stability in DC biasing.',
                      45, '[]', '[]', '[]', '[]', NULL, NULL, NULL, '[]', '[]', '[]')
            """,
            (seg3_id, sec_id, lec_id),
        )
        conn.commit()
    return doc_id, lec_id, seg1_id, seg2_id, seg3_id


def test_narration_builder_converts_math_and_protects_checkpoint_answers():
    assert "divided by" in latex_to_spoken(r"I = \frac{V}{R}")
    assert "\\" not in latex_to_spoken(r"V_{BE} = 0.7\text{ V} + \frac{I_E R_E}{1}")
    assert "V B E" in latex_to_spoken(r"V_{BE} = 0.7\text{ V}")
    assert "beta plus 1 R E" in latex_to_spoken(r"(\beta + 1)R_E")

    from app.models.lecture import LectureCheckpointData, LectureSegment

    cp_seg = LectureSegment(
        id="seg_cp",
        section_id="sec1",
        lecture_id="lec1",
        order_index=0,
        segment_type="checkpoint",
        heading="Checkpoint on $V_{BE}$",
        body="Consider the base loop carefully.",
        checkpoint=LectureCheckpointData(
            checkpoint_id="cp1",
            question="What happens if $R_E$ doubles with 10 kΩ base resistors?",
            choices=["$I_C$ decreases", "$I_C$ triples"],
            expected_answer="TOP_SECRET_ANSWER",
            explanation="TOP_SECRET_EXPLANATION_DETAILS",
        ),
    )
    main_nar = prepare_segment_narration(cp_seg, part="main")
    assert "10 kilo-ohms" in main_nar.narration_text
    assert "TOP_SECRET_ANSWER" not in main_nar.narration_text
    assert "TOP_SECRET_EXPLANATION_DETAILS" not in main_nar.narration_text

    expl_nar = prepare_segment_narration(cp_seg, part="explanation")
    assert "TOP_SECRET_ANSWER" in expl_nar.narration_text
    assert "TOP_SECRET_EXPLANATION_DETAILS" in expl_nar.narration_text


def test_audio_path_confinement_and_tts_registry(test_settings: Settings):
    root = test_settings.resolve_audio_dir()
    root.mkdir(parents=True, exist_ok=True)

    safe = resolve_safe_audio_path(root, "doc1/lec1/seg1/main_abc.mp3")
    assert safe.is_relative_to(root.resolve())

    for bad_key in ("../escape.mp3", "doc/../../etc/passwd", "/abs.mp3", "C:\\win.mp3", "a\\b.mp3"):
        with pytest.raises(InvalidAudioStorageKeyError):
            resolve_safe_audio_path(root, bad_key)

    gemini_tts = GeminiTTSProvider(api_key="fake-key", model="gemini-3.7-flash")
    assert gemini_tts.get_capabilities().available is False

    register_tts_provider("test_custom_mock", lambda _s: _MockTTSProvider())
    custom = create_tts_provider(test_settings, provider_name="test_custom_mock")
    assert custom.provider_name == "mock_tts"


def test_segment_generation_caching_corruption_recovery_streaming_and_delete(test_settings: Settings):
    _doc_id, lec_id, seg1_id, seg2_id, _seg3_id = _seed_sample_lecture(test_settings.resolve_database_path())
    mock_tts = _MockTTSProvider()
    app = create_app(settings=test_settings, ai_provider=_DummyAIProvider(), tts_provider=mock_tts)

    with TestClient(app) as client:
        # 1. Capabilities endpoint hides secrets and lists voices
        caps_resp = client.get("/api/audio/capabilities")
        assert caps_resp.status_code == 200
        caps = caps_resp.json()
        assert caps["available"] is True
        assert caps["provider"] == "mock_tts"
        assert "gemini_api_key" not in json.dumps(caps)

        # 2. First generation synthesizes once and persists under storage/audio
        gen1 = client.post(
            f"/api/lectures/{lec_id}/segments/{seg1_id}/audio/generate",
            json={"part": "main", "voice": "en-US-AriaNeural", "style": "calm_teacher", "speaking_rate": 1.0},
        )
        assert gen1.status_code == 200
        payload1 = gen1.json()
        assert payload1["cached"] is False
        assert payload1["byte_size"] > 32
        assert "storage_path" not in payload1
        assert "Kirchhoff" in payload1["narration_text"]
        assert "10 kilo-ohms" in payload1["narration_text"]
        assert "\\frac" not in payload1["narration_text"]
        assert len(mock_tts.calls) == 1

        # 3. Repeated identical request hits cache with zero extra TTS provider calls
        gen2 = client.post(
            f"/api/lectures/{lec_id}/segments/{seg1_id}/audio/generate",
            json={"part": "main", "voice": "en-US-AriaNeural", "style": "calm_teacher", "speaking_rate": 1.0},
        )
        assert gen2.status_code == 200
        assert gen2.json()["cached"] is True
        assert gen2.json()["audio_id"] == payload1["audio_id"]
        assert len(mock_tts.calls) == 1

        # 4. Stream endpoint supports full GET + HTTP Range partial content
        stream_full = client.get(payload1["audio_url"])
        assert stream_full.status_code == 200
        assert stream_full.headers["accept-ranges"] == "bytes"
        assert stream_full.headers["content-type"].startswith("audio/mpeg")
        assert stream_full.content == _fake_mp3_bytes(b"en-US-")

        stream_partial = client.get(payload1["audio_url"], headers={"Range": "bytes=0-9"})
        assert stream_partial.status_code == 206
        assert stream_partial.headers["content-range"].startswith("bytes 0-9/")
        assert len(stream_partial.content) == 10

        bad_range = client.get(payload1["audio_url"], headers={"Range": "bytes=999999-1000000"})
        assert bad_range.status_code == 416

        # 5. Checkpoint main audio excludes expected answer; explanation requires part="explanation"
        cp_main = client.post(
            f"/api/lectures/{lec_id}/segments/{seg2_id}/audio/generate",
            json={"part": "main"},
        )
        assert cp_main.status_code == 200
        assert "SECRET_ANSWER" not in cp_main.json()["narration_text"]
        assert "SECRET_EXPLANATION" not in cp_main.json()["narration_text"]

        cp_expl = client.post(
            f"/api/lectures/{lec_id}/segments/{seg2_id}/audio/generate",
            json={"part": "explanation"},
        )
        assert cp_expl.status_code == 200
        assert "SECRET_ANSWER_NEGATIVE_FEEDBACK" in cp_expl.json()["narration_text"]

        # Reject explanation part for non-checkpoint segment cleanly
        bad_part = client.post(
            f"/api/lectures/{lec_id}/segments/{seg1_id}/audio/generate",
            json={"part": "explanation"},
        )
        assert bad_part.status_code == 400

        # 6. Simulate corrupt/deleted file on disk -> safely regenerates cleanly
        audio_files = list(test_settings.resolve_audio_dir().rglob("*.mp3"))
        assert len(audio_files) >= 1
        for f in audio_files:
            if seg1_id in str(f):
                f.write_bytes(b"")  # Truncate to 0 bytes (corrupt)

        regen = client.post(
            f"/api/lectures/{lec_id}/segments/{seg1_id}/audio/generate",
            json={"part": "main", "voice": "en-US-AriaNeural", "style": "calm_teacher", "speaking_rate": 1.0},
        )
        assert regen.status_code == 200
        assert regen.json()["cached"] is False

        # 7. Delete lecture audio safely cleans up DB + files
        deleted = client.delete(f"/api/lectures/{lec_id}/audio")
        assert deleted.status_code == 200
        assert deleted.json()["status"] == "deleted"
        assert deleted.json()["deleted_records"] >= 3
        manifest_after = client.get(f"/api/lectures/{lec_id}/audio")
        assert manifest_after.status_code == 200
        assert manifest_after.json()["ready_main_segments"] == 0


def test_whole_lecture_batch_partial_failure_and_timeout_error_mapping(test_settings: Settings):
    _doc_id, lec_id, seg1_id, _seg2_id, _seg3_id = _seed_sample_lecture(test_settings.resolve_database_path())
    partial_tts = _MockTTSProvider(fail_on_substring="PAUSE_MARKER")
    app = create_app(settings=test_settings, ai_provider=_DummyAIProvider(), tts_provider=partial_tts)

    with TestClient(app) as client:
        job_resp = client.post(
            f"/api/lectures/{lec_id}/audio/generate?wait=true",
            json={"voice": "en-US-GuyNeural"},
        )
        assert job_resp.status_code == 200
        job = job_resp.json()
        assert job["status"] == "partially_completed"
        assert job["total_segments"] == 3
        assert job["completed_segments"] == 2
        assert job["failed_segments"] == 1

        # Poll job endpoint directly
        polled = client.get(f"/api/audio/jobs/{job['job_id']}")
        assert polled.status_code == 200
        assert polled.json()["completed_segments"] == 2

    # Timeout / Rate-limit error mapping verification
    timeout_tts = _MockTTSProvider(raise_exc=TTSTimeoutError("Simulated timeout"))
    app_timeout = create_app(settings=test_settings, ai_provider=_DummyAIProvider(), tts_provider=timeout_tts)
    with TestClient(app_timeout) as client2:
        resp = client2.post(
            f"/api/lectures/{lec_id}/segments/{seg1_id}/audio/generate",
            json={"force_regenerate": True},
        )
        assert resp.status_code == 504
        assert resp.json()["code"] == "tts_timeout"


def test_concurrent_segment_audio_requests_coalesce_via_lock(test_settings: Settings):
    _doc_id, lec_id, seg1_id, _seg2_id, _seg3_id = _seed_sample_lecture(test_settings.resolve_database_path())

    class _SlowMockTTS(_MockTTSProvider):
        async def generate_audio(self, request: TTSSynthesisRequest) -> TTSSynthesisResult:
            await asyncio.sleep(0.08)
            return await super().generate_audio(request)

    slow_tts = _SlowMockTTS()
    app = create_app(settings=test_settings, ai_provider=_DummyAIProvider(), tts_provider=slow_tts)

    from app.models.audio import SegmentAudioGenerateRequest

    async def _run_concurrent():
        async with app.router.lifespan_context(app):
            svc = app.state.audio_service
            req = SegmentAudioGenerateRequest(part="main", voice="en-US-AriaNeural")
            res1, res2 = await asyncio.gather(
                svc.generate_segment_audio(lecture_id=lec_id, segment_id=seg1_id, request=req),
                svc.generate_segment_audio(lecture_id=lec_id, segment_id=seg1_id, request=req),
            )
            return res1, res2

    r1, r2 = asyncio.run(_run_concurrent())
    assert len(slow_tts.calls) == 1
    assert r1.audio_id == r2.audio_id
    assert {r1.cached, r2.cached} == {False, True}
