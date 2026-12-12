"""Comprehensive Day 2 tests: Classroom Generation Engine, DB Migrations, State Machine, SSE, Recovery & Isolation."""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.exceptions import InvalidRunTransitionError
from app.db.database import init_db
from app.main import create_app
from app.models.classroom_run import (
    assert_valid_run_transition,
    sanitize_event_payload,
)
from app.models.classroom_scene import ClassroomScene
from app.providers.base import (
    AIProvider,
    AIUsageMetadata,
    StructuredGenerationResult,
)
from app.services.classroom_generation_service import (
    _DraftClassroomOutline,
    _DraftClassroomScenePayload,
    _DraftDiscussionMessage,
    _DraftOutlineItem,
    _DraftQuizOptionItem,
    _DraftQuoteRef,
    _DraftSceneEquation,
    _DraftSceneStep,
)
from tests.conftest import make_toc_pdf


class _DeterministicClassroomAI(AIProvider):
    """Configurable deterministic AIProvider simulating outlines, scenes, delays, and failures."""

    def __init__(self) -> None:
        self.outline_calls = 0
        self.scene_calls: list[str] = []
        self.fail_on_scene_title: str | None = None
        self.inject_unsafe_scene_title: str | None = None
        self.slow_scene_seconds: float = 0.0

    @property
    def provider_name(self) -> str:
        return "mock-classroom-ai"

    @property
    def model_name(self) -> str:
        return "mock-flash-day2"

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[Any],
        temperature: float = 0.2,
        max_output_tokens: int | None = None,
    ) -> StructuredGenerationResult[Any]:
        usage = AIUsageMetadata(provider="mock", model="mock-flash-day2", latency_ms=5)

        if response_model is _DraftClassroomOutline:
            self.outline_calls += 1
            parsed = _DraftClassroomOutline(
                title="Calculus Foundations Interactive Class",
                description="Structured walkthrough of derivatives, continuity, and integration.",
                subject="Mathematics",
                items=[
                    _DraftOutlineItem(
                        title="Instantaneous Rate of Change",
                        scene_type="lecture_slide",
                        learning_objective="Interpret derivatives as instantaneous rates.",
                        key_concepts=["Derivative", "Slope", "Tangent"],
                        source_pages=[1],
                        estimated_duration_seconds=90,
                    ),
                    _DraftOutlineItem(
                        title="Tangent Slope Lab",
                        scene_type="interactive_simulation",
                        learning_objective="Explore linear scaling dynamically.",
                        key_concepts=["Slope", "Rate of change"],
                        source_pages=[1, 2],
                        estimated_duration_seconds=120,
                    ),
                    _DraftOutlineItem(
                        title="Continuity Check",
                        scene_type="quiz",
                        learning_objective="Verify limit definition of continuity.",
                        key_concepts=["Continuity", "Limit"],
                        source_pages=[2],
                        estimated_duration_seconds=75,
                    ),
                    _DraftOutlineItem(
                        title="Integral Accumulation",
                        scene_type="whiteboard_explanation",
                        learning_objective="Visualize definite integrals as signed area.",
                        key_concepts=["Integral", "Area"],
                        source_pages=[3],
                        estimated_duration_seconds=105,
                    ),
                ],
            )
            return StructuredGenerationResult(parsed=parsed, raw_text="{}", usage=usage)

        if response_model is _DraftClassroomScenePayload:
            if self.slow_scene_seconds > 0:
                import asyncio

                await asyncio.sleep(self.slow_scene_seconds)

            title = "Scene"
            for line in user_prompt.splitlines():
                if line.startswith("TITLE: "):
                    title = line[len("TITLE: ") :].strip()
                    break
            scene_type = "lecture_slide"
            for line in user_prompt.splitlines():
                if line.startswith("SCENE_TYPE: "):
                    scene_type = line[len("SCENE_TYPE: ") :].strip()
                    break

            self.scene_calls.append(title)

            if self.fail_on_scene_title and self.fail_on_scene_title in title:
                raise RuntimeError("Simulated upstream scene failure")

            if self.inject_unsafe_scene_title and self.inject_unsafe_scene_title in title:
                bad_payload = _DraftClassroomScenePayload(
                    title=title,
                    learning_objective="Unsafe objective",
                    explanation="<script>alert(1)</script> malicious payload",
                    spoken_text="Blocked speech",
                )
                return StructuredGenerationResult(parsed=bad_payload, raw_text="{}", usage=usage)

            parsed = _DraftClassroomScenePayload(
                title=title,
                learning_objective=f"Master {title} cleanly from source text.",
                explanation=f"Grounded teaching walkthrough of {title}.",
                spoken_text=f"Let's examine {title} grounded in the textbook.",
                teacher_notes="Emphasize geometric meaning.",
                misconception_watch=["Watch boundary conditions closely."],
                source_quotes=[
                    _DraftQuoteRef(
                        page_number=1,
                        quote_snippet="Derivatives measure instantaneous rate of change.",
                    )
                ],
                subtitle=f"Core Ideas: {title}",
                summary_bullets=[
                    f"Key takeaway 1 for {title}",
                    f"Key takeaway 2 for {title}",
                ],
                callout_label="Core Insight",
                callout_body="Verify limit behavior before computing integrals.",
                equations=[
                    _DraftSceneEquation(
                        label="Rate Definition",
                        latex=r"f'(x) = \lim_{h \to 0} \frac{f(x+h)-f(x)}{h}",
                        meaning="Instantaneous rate of change.",
                    )
                ],
                steps=[
                    _DraftSceneStep(
                        title="Setup Region",
                        explanation="Partition the interval under the curve.",
                        latex=r"\Delta x = \frac{b-a}{n}",
                    ),
                    _DraftSceneStep(
                        title="Take Limit",
                        explanation="Sum infinitely thin slices to yield signed area.",
                        latex=r"\int_a^b f(x)\,dx",
                    ),
                ],
                quiz_prompt=f"Which condition defines continuity in {title}?",
                quiz_options=[
                    _DraftQuizOptionItem(id="opt_a", text="Limit exists and equals f(a)"),
                    _DraftQuizOptionItem(id="opt_b", text="Derivative is always zero"),
                ],
                correct_option_id="opt_a",
                quiz_hint="Check the three-part limit condition.",
                quiz_explanation="Continuity requires limit existence and value match.",
                common_misconception="Differentiability is stronger than continuity.",
                simulation_prediction_prompt="Predict how changing slope k alters output slope.",
                simulation_param_id="k",
                simulation_param_label="Slope k",
                simulation_param_unit="",
                simulation_min=1.0,
                simulation_max=6.0,
                simulation_default=2.0,
                simulation_expression="k * x",
                simulation_metric_expression="k * 5",
                discussion_turns=[
                    _DraftDiscussionMessage(
                        role="classmate_curious",
                        speaker_name="Maya",
                        message="Can a continuous corner point fail differentiability?",
                    )
                ],
            )
            if scene_type == "quiz" and not parsed.quiz_options:
                raise AssertionError("Expected quiz options")
            return StructuredGenerationResult(parsed=parsed, raw_text="{}", usage=usage)

        raise NotImplementedError(f"Unsupported model {response_model}")


def _wait_until_status(
    client: TestClient,
    run_id: str,
    target_statuses: set[str],
    timeout_s: float = 4.0,
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout_s
    last: dict[str, Any] = {}
    while time.monotonic() < deadline:
        resp = client.get(f"/api/classroom-runs/{run_id}")
        assert resp.status_code == 200
        last = resp.json()
        if last["status"] in target_statuses:
            return last
        time.sleep(0.03)
    raise AssertionError(f"Timed out waiting for {target_statuses}; last run state: {last}")


def _upload_sample_pdf(client: TestClient, filename: str = "calculus.pdf") -> str:
    res = client.post(
        "/api/documents/upload",
        files={"file": (filename, make_toc_pdf(), "application/pdf")},
    )
    assert res.status_code == 201
    return str(res.json()["document_id"])


def test_day2_database_migration_and_secret_scrubbing(tmp_path: Path):
    storage_dir = tmp_path / "storage"
    db_path = storage_dir / "legacy_like.db"
    init_db(db_path)

    with sqlite3.connect(db_path) as conn:
        tables = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        assert {
            "classroom_decks",
            "classroom_scenes",
            "classroom_generation_runs",
            "generation_run_events",
        }.issubset(tables)

        # Ensure idempotency unique index + FK cascade work cleanly
        indexes = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index'"
            ).fetchall()
        }
        assert "idx_classroom_runs_owner_idemp" in indexes
        assert "idx_run_events_run_seq" in indexes

    # Re-running init_db is strictly idempotent
    init_db(db_path)

    scrubbed = sanitize_event_payload(
        {
            "message": "ok",
            "api_key": "AIzaSecretValue",
            "nested": {"authorization": "Bearer 123", "scene": "slide_1"},
        }
    )
    assert "api_key" not in scrubbed
    assert "authorization" not in scrubbed["nested"]
    assert scrubbed["nested"]["scene"] == "slide_1"


def test_day2_state_machine_transition_guards():
    assert_valid_run_transition("queued", "analyzing")
    assert_valid_run_transition("analyzing", "outlining")
    assert_valid_run_transition("outlining", "awaiting_outline_confirmation")
    assert_valid_run_transition("awaiting_outline_confirmation", "generating")
    assert_valid_run_transition("generating", "completed")
    assert_valid_run_transition("generating", "paused")
    assert_valid_run_transition("paused", "generating")

    with pytest.raises(InvalidRunTransitionError):
        assert_valid_run_transition("completed", "generating")
    with pytest.raises(InvalidRunTransitionError):
        assert_valid_run_transition("cancelled", "paused")
    with pytest.raises(InvalidRunTransitionError):
        assert_valid_run_transition("queued", "completed")


def test_day2_full_end_to_end_outline_edit_confirm_stream_and_deck(tmp_path: Path):
    storage_dir = tmp_path / "storage"
    settings = Settings(
        storage_dir=storage_dir,
        database_path=storage_dir / "e2e.db",
        rate_limit_enabled=False,
    )
    mock_ai = _DeterministicClassroomAI()
    app = create_app(settings=settings, ai_provider=mock_ai)

    with TestClient(app) as client:
        doc_id = _upload_sample_pdf(client)

        # 1. Start generation with Idempotency-Key
        create_res = client.post(
            "/api/classroom-runs",
            headers={"Idempotency-Key": "idem-day2-e2e-1"},
            json={
                "document_id": doc_id,
                "learning_goal": "Understand derivatives and integrals",
                "target_depth": "balanced",
                "max_scenes": 4,
            },
        )
        assert create_res.status_code == 202
        run = create_res.json()
        run_id = run["id"]
        deck_id = run["deck_id"]
        assert run["deduplicated"] is False

        # 2. Idempotent repeat + automatic in-flight deduplication without header
        dup_idemp = client.post(
            "/api/classroom-runs",
            headers={"Idempotency-Key": "idem-day2-e2e-1"},
            json={
                "document_id": doc_id,
                "learning_goal": "Understand derivatives and integrals",
                "target_depth": "balanced",
                "max_scenes": 4,
            },
        )
        assert dup_idemp.status_code == 202
        assert dup_idemp.json()["id"] == run_id
        assert dup_idemp.json()["deduplicated"] is True

        # Wait for outline confirmation pause
        awaiting = _wait_until_status(client, run_id, {"awaiting_outline_confirmation"})
        assert len(awaiting["outline"]) == 4

        dup_no_key = client.post(
            "/api/classroom-runs",
            json={
                "document_id": doc_id,
                "learning_goal": "Understand derivatives and integrals",
                "target_depth": "balanced",
                "max_scenes": 4,
            },
        )
        assert dup_no_key.json()["id"] == run_id
        assert dup_no_key.json()["deduplicated"] is True

        # 3. Illegal transition check while awaiting_outline_confirmation
        illegal_resume = client.post(f"/api/classroom-runs/{run_id}/resume")
        assert illegal_resume.status_code == 409
        assert illegal_resume.json()["code"] == "invalid_run_transition"

        # 4. Edit outline (rename scene, drop simulation item to test edited length=3, reorder)
        edited_outline = [
            {**awaiting["outline"][0], "title": "Edited Rate of Change Intro"},
            awaiting["outline"][3],
            awaiting["outline"][2],
        ]
        confirm_res = client.post(
            f"/api/classroom-runs/{run_id}/outline/confirm",
            json={
                "title": "Edited Calculus Deck",
                "outline": edited_outline,
            },
        )
        assert confirm_res.status_code == 200
        assert confirm_res.json()["status"] == "generating"
        assert confirm_res.json()["total_scenes"] == 3

        # 5. Wait for completion & inspect deck + validated scenes
        completed = _wait_until_status(client, run_id, {"completed"})
        assert completed["progress"] == 100
        assert completed["completed_scenes"] == 3
        assert completed["failed_scenes"] == 0

        deck_res = client.get(f"/api/classroom-decks/{deck_id}")
        assert deck_res.status_code == 200
        deck_json = deck_res.json()
        assert deck_json["title"] == "Edited Calculus Deck"
        assert deck_json["status"] == "completed"
        assert deck_json["completed_scenes"] == 3

        scenes_res = client.get(f"/api/classroom-decks/{deck_id}/scenes")
        assert scenes_res.status_code == 200
        scenes_json = scenes_res.json()
        assert len(scenes_json["scenes"]) == 3
        assert scenes_json["scenes"][0]["title"] == "Edited Rate of Change Intro"
        assert [s["scene_type"] for s in scenes_json["scenes"]] == [
            "lecture_slide",
            "whiteboard_explanation",
            "quiz",
        ]
        for raw_scene in scenes_json["scenes"]:
            validated = ClassroomScene.model_validate(raw_scene)
            assert validated.source_refs[0].document_id == doc_id

        # 6. Event history ordering + SSE reconnection replay with Last-Event-ID
        events_res = client.get(f"/api/classroom-runs/{run_id}/events")
        assert events_res.status_code == 200
        seqs = [e["sequence_number"] for e in events_res.json()["events"]]
        assert seqs == list(range(1, len(seqs) + 1))

        cutoff = seqs[2]
        sse_res = client.get(
            f"/api/classroom-runs/{run_id}/stream",
            headers={"Last-Event-ID": str(cutoff)},
        )
        assert sse_res.status_code == 200
        assert "text/event-stream" in sse_res.headers.get("content-type", "")
        sse_ids = [
            int(line.split("id: ", 1)[1])
            for line in sse_res.text.splitlines()
            if line.startswith("id: ")
        ]
        assert sse_ids == seqs[cutoff:]


def test_day2_failed_scene_checkpoint_preservation_and_resume(tmp_path: Path):
    storage_dir = tmp_path / "storage"
    settings = Settings(
        storage_dir=storage_dir,
        database_path=storage_dir / "partial_retry.db",
        rate_limit_enabled=False,
    )
    mock_ai = _DeterministicClassroomAI()
    app = create_app(settings=settings, ai_provider=mock_ai)

    with TestClient(app) as client:
        doc_id = _upload_sample_pdf(client)
        create_res = client.post("/api/classroom-runs", json={"document_id": doc_id, "max_scenes": 3})
        run_id = create_res.json()["id"]
        deck_id = create_res.json()["deck_id"]

        awaiting = _wait_until_status(client, run_id, {"awaiting_outline_confirmation"})
        # Inject failure specifically on 3rd item (position 2: "Continuity Check")
        mock_ai.inject_unsafe_scene_title = "Continuity Check"
        client.post(
            f"/api/classroom-runs/{run_id}/outline/confirm",
            json={"outline": awaiting["outline"][:3]},
        )

        failed_run = _wait_until_status(client, run_id, {"failed"})
        assert failed_run["completed_scenes"] == 2
        assert failed_run["failed_scenes"] == 1
        assert failed_run["resumable"] is True
        assert mock_ai.scene_calls == [
            "Instantaneous Rate of Change",
            "Tangent Slope Lab",
            "Continuity Check",
        ]

        # Deck MUST report partial with 2 already-saved valid scenes, never complete
        partial_deck = client.get(f"/api/classroom-decks/{deck_id}").json()
        assert partial_deck["status"] == "partial"
        partial_scenes = client.get(f"/api/classroom-decks/{deck_id}/scenes").json()
        assert len(partial_scenes["scenes"]) == 2
        assert partial_scenes["scene_records"][2]["generation_status"] == "failed"

        # Fix upstream failure and resume — scenes 0 & 1 MUST NOT regenerate!
        mock_ai.inject_unsafe_scene_title = None
        mock_ai.scene_calls.clear()

        resume_res = client.post(f"/api/classroom-runs/{run_id}/resume")
        assert resume_res.status_code == 200
        assert resume_res.json()["retry_count"] == 1

        completed = _wait_until_status(client, run_id, {"completed"})
        assert completed["completed_scenes"] == 3
        assert completed["failed_scenes"] == 0
        assert mock_ai.scene_calls == ["Continuity Check"]


def test_day2_restart_recovery_and_cancellation(tmp_path: Path):
    storage_dir = tmp_path / "storage"
    db_path = storage_dir / "restart.db"
    settings = Settings(
        storage_dir=storage_dir,
        database_path=db_path,
        rate_limit_enabled=False,
    )
    mock_ai_1 = _DeterministicClassroomAI()
    app1 = create_app(settings=settings, ai_provider=mock_ai_1)

    with TestClient(app1) as client1:
        doc_id = _upload_sample_pdf(client1)
        run = client1.post("/api/classroom-runs", json={"document_id": doc_id, "max_scenes": 3}).json()
        run_id = run["id"]
        deck_id = run["deck_id"]
        awaiting = _wait_until_status(client1, run_id, {"awaiting_outline_confirmation"})
        client1.post(
            f"/api/classroom-runs/{run_id}/outline/confirm",
            json={"outline": awaiting["outline"][:2]},
        )
        _wait_until_status(client1, run_id, {"completed"})

        # Simulate server crash mid-generation on a newly queued/paused state: force status back to 'generating'
        # with position 1 deleted to emulate crash right after scene 0 persisted!
        with sqlite3.connect(db_path) as conn:
            conn.execute(
                "DELETE FROM classroom_scenes WHERE deck_id = ? AND position = 1",
                (deck_id,),
            )
            conn.execute(
                """
                UPDATE classroom_generation_runs
                SET status = 'generating', current_stage = 'generating', resume_stage = 'generating',
                    completed_scenes = 1, completed_at = NULL
                WHERE id = ?
                """,
                (run_id,),
            )
            conn.commit()

    # Boot fresh FastAPI app (recover_on_startup runs automatically inside lifespan!)
    mock_ai_2 = _DeterministicClassroomAI()
    app2 = create_app(settings=settings, ai_provider=mock_ai_2)
    with TestClient(app2) as client2:
        recovered = client2.get(f"/api/classroom-runs/{run_id}").json()
        assert recovered["status"] == "paused"
        assert recovered["resume_stage"] == "generating"
        assert recovered["error_code"] == "interrupted_by_restart"
        assert recovered["completed_scenes"] == 1

        # Resume after restart completes ONLY scene index 1 ("Tangent Slope Lab")
        client2.post(f"/api/classroom-runs/{run_id}/resume")
        finished = _wait_until_status(client2, run_id, {"completed"})
        assert finished["completed_scenes"] == 2
        assert mock_ai_2.scene_calls == ["Tangent Slope Lab"]

        # Cancel flow on a new run
        run2 = client2.post("/api/classroom-runs", json={"document_id": doc_id, "learning_goal": "Cancel test"}).json()
        run2_id = run2["id"]
        _wait_until_status(client2, run2_id, {"awaiting_outline_confirmation"})
        cancel_res = client2.post(f"/api/classroom-runs/{run2_id}/cancel")
        assert cancel_res.status_code == 200
        assert cancel_res.json()["status"] == "cancelled"
        assert client2.post(f"/api/classroom-runs/{run2_id}/resume").status_code == 409


def test_day2_owner_isolation_enforced_across_all_run_and_deck_endpoints(tmp_path: Path):
    storage_dir = tmp_path / "storage"
    settings = Settings(
        environment="production",
        auth_required=True,
        session_secret="test-secret-key-classroom-day2-001",
        cors_origins="https://studio.example.edu",
        storage_dir=storage_dir,
        database_path=storage_dir / "isolated_day2.db",
        rate_limit_enabled=False,
    )
    mock_ai = _DeterministicClassroomAI()
    app = create_app(settings=settings, ai_provider=mock_ai)

    with TestClient(app) as alice, TestClient(app) as bob:
        reg_a = alice.post(
            "/api/auth/register",
            json={"email": "alice@example.edu", "password": "AlicePassword123!"},
        )
        assert reg_a.status_code == 201
        reg_b = bob.post(
            "/api/auth/register",
            json={"email": "bob@example.edu", "password": "BobPassword123!"},
        )
        assert reg_b.status_code == 201

        doc_a = _upload_sample_pdf(alice, "alice_calc.pdf")
        run_a = alice.post("/api/classroom-runs", json={"document_id": doc_a}).json()
        run_id = run_a["id"]
        deck_id = run_a["deck_id"]
        awaiting = _wait_until_status(alice, run_id, {"awaiting_outline_confirmation"})
        alice.post(
            f"/api/classroom-runs/{run_id}/outline/confirm",
            json={"outline": awaiting["outline"][:2]},
        )
        _wait_until_status(alice, run_id, {"completed"})

        # Bob cannot view, create on, confirm, pause, resume, cancel, stream, or read Alice's decks
        assert bob.get("/api/classroom-runs").json() == []
        assert bob.post("/api/classroom-runs", json={"document_id": doc_a}).status_code == 403
        assert bob.get(f"/api/classroom-runs/{run_id}").status_code == 403
        assert bob.get(f"/api/classroom-runs/{run_id}/events").status_code == 403
        assert bob.get(f"/api/classroom-runs/{run_id}/stream").status_code == 403
        assert (
            bob.post(
                f"/api/classroom-runs/{run_id}/outline/confirm",
                json={"outline": awaiting["outline"][:1]},
            ).status_code
            == 403
        )
        assert bob.post(f"/api/classroom-runs/{run_id}/pause").status_code == 403
        assert bob.post(f"/api/classroom-runs/{run_id}/resume").status_code == 403
        assert bob.post(f"/api/classroom-runs/{run_id}/cancel").status_code == 403
        assert bob.get(f"/api/classroom-decks/{deck_id}").status_code == 403
        assert bob.get(f"/api/classroom-decks/{deck_id}/scenes").status_code == 403


def test_day2_live_pause_and_resume_checkpoint(tmp_path: Path):
    storage_dir = tmp_path / "storage"
    settings = Settings(
        storage_dir=storage_dir,
        database_path=storage_dir / "pause_resume.db",
        rate_limit_enabled=False,
    )
    mock_ai = _DeterministicClassroomAI()
    app = create_app(settings=settings, ai_provider=mock_ai)

    with TestClient(app) as client:
        doc_id = _upload_sample_pdf(client)
        run = client.post("/api/classroom-runs", json={"document_id": doc_id, "max_scenes": 3}).json()
        run_id = run["id"]
        awaiting = _wait_until_status(client, run_id, {"awaiting_outline_confirmation"})

        # Slow down scene generation slightly so client pauses deterministically mid-run
        mock_ai.slow_scene_seconds = 0.25
        client.post(
            f"/api/classroom-runs/{run_id}/outline/confirm",
            json={"outline": awaiting["outline"][:2]},
        )
        time.sleep(0.08)
        paused = client.post(f"/api/classroom-runs/{run_id}/pause")
        assert paused.status_code == 200
        assert paused.json()["status"] == "paused"

        mock_ai.slow_scene_seconds = 0.0
        resumed = client.post(f"/api/classroom-runs/{run_id}/resume")
        assert resumed.status_code == 200
        completed = _wait_until_status(client, run_id, {"completed"})
        assert completed["completed_scenes"] == 2

