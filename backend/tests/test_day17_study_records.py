"""Automated tests for Day 17 Saved Lessons, Personal Notes, and Lesson History."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.db.database import get_connection, init_db
from app.main import create_app
from app.providers.base import AIProvider


class _MockProvider(AIProvider):
    @property
    def provider_name(self) -> str:
        return "mock"

    @property
    def model_name(self) -> str:
        return "mock-flash"

    async def generate_structured(self, *, system_prompt: str, user_prompt: str, response_model, temperature: float = 0.2, max_output_tokens=None):
        raise NotImplementedError


def _seed_lessons_fixture(db_path: Path) -> tuple[str, str, str]:
    init_db(db_path)
    doc_id = "doc_day17_seed"
    lp_id = "lp_day17_01"
    cur_id = "cur_day17_01"
    cl_id = "les_day17_cur_01"
    now = "2026-12-10T01:00:00+00:00"

    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO documents (
                id, filename, stored_path, file_size_bytes, sha256, title,
                page_count, extracted_characters, has_selectable_text,
                extraction_status, extractor_version, created_at
            ) VALUES (?, 'Electronics.pdf', 'uploads/elec.pdf', 1024, 'sha17', 'Electronic Devices', 5, 500, 1, 'completed', '2.0', ?)
            """,
            (doc_id, now),
        )
        gen_meta = json.dumps({
            "provider": "mock",
            "model": "mock-flash",
            "latency_ms": 100,
            "context_strategy": "full_document",
            "pages_used": [1],
            "context_truncated": False,
        })
        conn.execute(
            """
            INSERT INTO lesson_plans (
                id, document_id, request_signature, selected_section_id,
                document_title, document_type, subject, overview,
                teaching_sequence_rationale, source_refs_json, generation_metadata_json, created_at
            ) VALUES (?, ?, 'sig_17', NULL, 'Electronic Devices', 'textbook', 'BJT Fixed Bias', 'Overview text', 'Rationale', '[]', ?, ?)
            """,
            (lp_id, doc_id, gen_meta, now),
        )
        conn.execute(
            """
            INSERT INTO lesson_topics (
                id, lesson_plan_id, order_index, title, summary, estimated_minutes, payload_json
            ) VALUES ('top_lp_1', ?, 0, 'Fixed Bias Loop', 'Summary', 10, '{}')
            """,
            (lp_id,),
        )
        conn.execute(
            """
            INSERT INTO curricula (
                id, document_id, request_signature, title, description, subject, learning_level,
                total_lessons, estimated_total_minutes, learning_objectives_json, sequence_rationale,
                preferences_json, status, planner_version, knowledge_version,
                provider, model, created_at, updated_at
            ) VALUES (?, ?, 'csig_17', 'BJT Curriculum', 'Desc', 'Analog Circuits', 'intermediate', 1, 20, '[]', 'Foundational order', '{}', 'ready', '1.0', '1.0', 'mock', 'mock-flash', ?, ?)
            """,
            (cur_id, doc_id, now, now),
        )
        conn.execute(
            """
            INSERT INTO curriculum_lessons (
                id, curriculum_id, order_index, title, short_description, detailed_description,
                difficulty, estimated_minutes, chapter_ids_json,
                learning_objectives_json, prerequisites_json, source_pages_json, teaching_strategy_json
            ) VALUES (?, ?, 0, 'Voltage-Divider Bias', 'Short', 'Detailed', 'medium', 20, '[]', '[]', '[]', '[1,2]', '{}')
            """,
            (cl_id, cur_id),
        )
        conn.execute(
            """
            INSERT INTO knowledge_chapters (id, document_id, order_index, title, description, start_page, end_page, source_type)
            VALUES ('ch_17', ?, 0, 'Ch 1', 'D', 1, 5, 'toc')
            """,
            (doc_id,),
        )
        for idx, tid in enumerate(["t1", "t2"]):
            conn.execute(
                """
                INSERT INTO knowledge_topics (id, document_id, chapter_id, order_index, title, description, start_page, end_page, source_type, source_pages_json)
                VALUES (?, ?, 'ch_17', ?, ?, 'D', 1, 2, 'toc', '[1]')
                """,
                (tid, doc_id, idx, f"Topic {idx+1}"),
            )
            conn.execute(
                """
                INSERT INTO curriculum_lesson_topics (curriculum_id, lesson_id, topic_id, order_index)
                VALUES (?, ?, ?, ?)
                """,
                (cur_id, cl_id, tid, idx),
            )
    return doc_id, lp_id, cl_id


def _client_for(tmp_path: Path, db_path: Path) -> TestClient:
    settings = Settings(
        storage_dir=tmp_path / "storage",
        audio_storage_dir=tmp_path / "audio",
        database_path=db_path,
        gemini_api_key="test-key",
    )
    app = create_app(settings=settings, ai_provider=_MockProvider())
    return TestClient(app)


def test_day17_saved_lessons_notes_and_history_lifecycle(tmp_path: Path) -> None:
    db_path = tmp_path / "day17.db"
    doc_id, lp_id, cl_id = _seed_lessons_fixture(db_path)

    with _client_for(tmp_path, db_path) as client:
        # 1. Invalid lesson references must fail 404 cleanly
        assert (
            client.post("/api/saved-lessons", json={"lesson_id": "nonexistent_les"}).status_code
            == 404
        )
        assert (
            client.post(
                "/api/lessons/nonexistent_les/notes",
                json={"title": "Test", "body": "Body"},
            ).status_code
            == 404
        )
        assert (
            client.post("/api/lesson-history", json={"lesson_id": "nonexistent_les"}).status_code
            == 404
        )

        # 2. Save both a Whiteboard lesson_plan AND a Curriculum lesson
        s1 = client.post("/api/saved-lessons", json={"lesson_id": lp_id})
        assert s1.status_code == 200
        d1 = s1.json()
        assert d1["already_saved"] is False
        assert d1["lesson_title"] == "BJT Fixed Bias"
        assert d1["document_title"] == "Electronic Devices"

        # Duplicate bookmark prevention: second save returns already_saved=True & keeps 1 row
        s1_dup = client.post("/api/saved-lessons", json={"lesson_id": lp_id})
        assert s1_dup.status_code == 200
        assert s1_dup.json()["already_saved"] is True
        assert s1_dup.json()["id"] == d1["id"]

        s2 = client.post("/api/saved-lessons", json={"lesson_id": cl_id})
        assert s2.status_code == 200
        d2 = s2.json()
        assert d2["lesson_source"] == "curriculum_lesson"
        assert d2["curriculum_id"] == "cur_day17_01"

        listed = client.get("/api/saved-lessons?sort=title").json()
        assert len(listed) == 2
        assert [row["lesson_title"] for row in listed] == [
            "BJT Fixed Bias",
            "Voltage-Divider Bias",
        ]

        filtered = client.get("/api/saved-lessons?search=divider").json()
        assert len(filtered) == 1
        assert filtered[0]["lesson_id"] == cl_id

        # Delete saved bookmark + 404 on second delete
        assert client.delete(f"/api/saved-lessons/{d1['id']}").status_code == 200
        assert client.delete(f"/api/saved-lessons/{d1['id']}").status_code == 404
        assert len(client.get("/api/saved-lessons").json()) == 1

        # 3. Personal Notes CRUD + Multiple Notes + Search
        n1 = client.post(
            f"/api/lessons/{cl_id}/notes",
            json={"title": "Thevenin Formula", "body": "VTH = VCC * R2 / (R1 + R2)"},
        )
        assert n1.status_code == 200
        n1_data = n1.json()

        n2 = client.post(
            f"/api/lessons/{cl_id}/notes",
            json={"title": "Stiff Divider Check", "body": "Ensure (beta+1)*RE >= 10*R2"},
        )
        assert n2.status_code == 200
        assert len(client.get(f"/api/lessons/{cl_id}/notes").json()) == 2

        patched = client.patch(
            f"/api/notes/{n1_data['id']}",
            json={"body": "VTH = VCC * R2 / (R1 + R2) and RTH = R1 || R2"},
        )
        assert patched.status_code == 200
        assert "R1 || R2" in patched.json()["body"]

        search_notes = client.get("/api/notes?search=R1%20%7C%7C%20R2").json()
        assert len(search_notes) == 1
        assert search_notes[0]["id"] == n1_data["id"]

        assert client.delete(f"/api/notes/{n2.json()['id']}").status_code == 200
        assert client.delete(f"/api/notes/{n2.json()['id']}").status_code == 404

        # 4. Lesson History creation, deduplication, and clear
        h1 = client.post(
            "/api/lesson-history",
            json={"lesson_id": lp_id, "topic_title": "Fixed Bias Loop", "sub_tab": "whiteboard"},
        )
        assert h1.status_code == 200
        assert h1.json()["open_count"] == 1

        # Re-opening same lesson updates existing history entry (no duplicate row!)
        h1_again = client.post(
            "/api/lesson-history",
            json={"lesson_id": lp_id, "topic_title": "Fixed Bias Loop", "sub_tab": "lecture"},
        )
        assert h1_again.status_code == 200
        assert h1_again.json()["open_count"] == 2
        assert h1_again.json()["sub_tab"] == "lecture"

        client.post(
            "/api/lesson-history",
            json={"lesson_id": cl_id, "topic_title": "Voltage-Divider", "sub_tab": "whiteboard"},
        )
        hist_rows = client.get("/api/lesson-history").json()
        assert len(hist_rows) == 2
        assert hist_rows[0]["lesson_id"] == cl_id

    # 5. Persistence & existing DB data preservation across app restart
    with _client_for(tmp_path, db_path) as restarted_client:
        assert len(restarted_client.get("/api/saved-lessons").json()) == 1
        persisted_notes = restarted_client.get(f"/api/lessons/{cl_id}/notes").json()
        assert len(persisted_notes) == 1
        assert "R1 || R2" in persisted_notes[0]["body"]
        assert len(restarted_client.get("/api/lesson-history").json()) == 2

        # Existing document & lesson still intact
        assert len(restarted_client.get("/api/documents").json()) == 1
        assert len(restarted_client.get(f"/api/documents/{doc_id}/lessons").json()) == 1

        # Clear history
        clr = restarted_client.delete("/api/lesson-history")
        assert clr.status_code == 200
        assert clr.json()["deleted_count"] == 2
        assert restarted_client.get("/api/lesson-history").json() == []
