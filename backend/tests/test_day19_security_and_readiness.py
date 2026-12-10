"""Day 19 security, authentication, resource isolation, rate-limit, readiness, and DB backup tests."""

from __future__ import annotations

import logging
from pathlib import Path
import sqlite3
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.logging import SecretRedactionFilter, redact_secrets
from app.core.security import hash_password, verify_password
from app.db.backup import create_sqlite_backup, restore_sqlite_backup, verify_sqlite_integrity
from app.main import create_app
from app.providers.base import AIProvider
from tests.conftest import make_toc_pdf


class _DummyProvider(AIProvider):
    @property
    def provider_name(self) -> str:
        return "mock"

    @property
    def model_name(self) -> str:
        return "mock-flash"

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model,
        temperature: float = 0.2,
        max_output_tokens=None,
    ):
        raise NotImplementedError


def test_production_config_validation_blocks_insecure_defaults(tmp_path: Path):
    storage_dir = tmp_path / "storage"
    bad_no_auth = Settings(
        environment="production",
        auth_required=False,
        cors_origins="https://learning.example.com",
        storage_dir=storage_dir,
        database_path=storage_dir / "prod.db",
    )
    with pytest.raises(ValueError, match="AUTH_REQUIRED=true"):
        bad_no_auth.validate_production_config()

    bad_wildcard_cors = Settings(
        environment="production",
        auth_required=True,
        cors_origins="*",
        storage_dir=storage_dir,
        database_path=storage_dir / "prod.db",
    )
    with pytest.raises(ValueError, match="CORS_ORIGINS"):
        bad_wildcard_cors.validate_production_config()

    valid_prod = Settings(
        environment="production",
        auth_required=True,
        cors_origins="https://learning.example.com",
        storage_dir=storage_dir,
        database_path=storage_dir / "prod.db",
    )
    valid_prod.validate_production_config()


def test_password_hashing_uses_unique_salts_and_constant_time_check():
    h1 = hash_password("CorrectHorseBattery1!")
    h2 = hash_password("CorrectHorseBattery1!")
    assert h1.startswith("scrypt$")
    assert h1 != h2
    assert verify_password("CorrectHorseBattery1!", h1) is True
    assert verify_password("WrongPassword!", h1) is False
    assert verify_password("", h1) is False


def test_secret_redaction_strips_api_keys_and_bearer_tokens():
    sample = "Failed with Bearer abcdef1234567890 and GEMINI_API_KEY=AIzaSyDummyKeyValue1234567890123"
    redacted = redact_secrets(sample)
    assert "AIzaSyDummyKeyValue" not in redacted
    assert "abcdef1234567890" not in redacted

    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="token=secret_value_12345",
        args=(),
        exc_info=None,
    )
    SecretRedactionFilter().filter(record)
    assert "secret_value_12345" not in str(record.msg)


def test_auth_lifecycle_and_strict_cross_user_resource_isolation(tmp_path: Path):
    storage_dir = tmp_path / "storage"
    settings = Settings(
        environment="production",
        auth_required=True,
        cors_origins="https://learning.example.com",
        storage_dir=storage_dir,
        database_path=storage_dir / "isolated.db",
        rate_limit_enabled=True,
    )
    app = create_app(settings=settings, ai_provider=_DummyProvider())

    with (
        TestClient(app) as anon,
        TestClient(app) as alice,
        TestClient(app) as bob,
    ):
        # Health & readiness remain available cleanly
        assert anon.get("/api/health").status_code == 200
        ready = anon.get("/api/ready")
        assert ready.status_code == 200
        assert ready.json()["database"]["status"] == "ok"

        # Unauthenticated private routes are rejected cleanly with 401
        unauth_docs = anon.get("/api/documents")
        assert unauth_docs.status_code == 401
        assert unauth_docs.json()["code"] == "authentication_required"

        # Register Alice & verify HttpOnly cookie + no password hash leak
        reg_alice = alice.post(
            "/api/auth/register",
            json={
                "email": "alice@example.edu",
                "password": "AlicePassword123!",
                "display_name": "Alice",
            },
        )
        assert reg_alice.status_code == 201
        assert "password_hash" not in reg_alice.text
        assert "no-store" in reg_alice.headers.get("cache-control", "").lower()
        assert reg_alice.headers.get("x-content-type-options") == "nosniff"
        assert reg_alice.headers.get("x-frame-options") == "DENY"

        # Verify HTTPS / X-Forwarded-Proto triggers Secure attribute cleanly
        assert "httponly" in reg_alice.headers.get("set-cookie", "").lower()
        https_reg = anon.post(
            "/api/auth/register",
            headers={"X-Forwarded-Proto": "https"},
            json={
                "email": "tlsuser@example.edu",
                "password": "TlsUserPass123!",
                "display_name": "TLS User",
            },
        )
        assert https_reg.status_code == 201
        assert "secure" in https_reg.headers.get("set-cookie", "").lower()

        # Duplicate email returns 409
        dup_alice = bob.post(
            "/api/auth/register",
            json={"email": "ALICE@example.edu", "password": "OtherPassword123!"},
        )
        assert dup_alice.status_code == 409

        # Register Bob
        reg_bob = bob.post(
            "/api/auth/register",
            json={
                "email": "bob@example.edu",
                "password": "BobPassword123!",
                "display_name": "Bob",
            },
        )
        assert reg_bob.status_code == 201

        # Alice uploads a PDF cleanly
        up = alice.post(
            "/api/documents/upload",
            files={"file": ("alice-notes.pdf", make_toc_pdf(), "application/pdf")},
        )
        assert up.status_code == 201
        alice_doc_id = up.json()["document_id"]

        # Seed a lesson plan owned by Alice's doc so bookmarks/notes/history can be verified too
        with sqlite3.connect(str(settings.resolve_database_path())) as conn:
            conn.execute(
                """
                INSERT INTO lesson_plans (
                    id, document_id, request_signature, selected_section_id,
                    document_title, document_type, subject, overview,
                    teaching_sequence_rationale, source_refs_json, generation_metadata_json, created_at
                ) VALUES (
                    'lp_alice_1', ?, 'sig_a', NULL, 'Calculus Primer', 'textbook',
                    'Calculus', 'Overview', 'Rationale', '[]', '{}', '2026-12-10T00:00:00Z'
                )
                """,
                (alice_doc_id,),
            )
            conn.commit()

        sav = alice.post(
            "/api/saved-lessons",
            json={"lesson_id": "lp_alice_1", "document_id": alice_doc_id},
        )
        assert sav.status_code == 200
        sav_id = sav.json()["id"]

        note = alice.post(
            "/api/lessons/lp_alice_1/notes",
            json={"title": "Alice Secret Note", "body": "Derivative formula"},
        )
        assert note.status_code == 200
        note_id = note.json()["id"]

        hist = alice.post(
            "/api/lesson-history",
            json={"lesson_id": "lp_alice_1", "document_id": alice_doc_id, "sub_tab": "whiteboard"},
        )
        assert hist.status_code == 200

        # Bob's list endpoints stay strictly isolated (empty)
        assert bob.get("/api/documents").json() == []
        assert bob.get("/api/saved-lessons").json() == []
        assert bob.get("/api/notes").json() == []
        assert bob.get("/api/lesson-history").json() == []

        # Bob is explicitly forbidden (403) from reading or mutating Alice's resources
        assert bob.get(f"/api/documents/{alice_doc_id}").status_code == 403
        assert bob.delete(f"/api/documents/{alice_doc_id}").status_code == 403
        assert bob.post(
            "/api/lessons/generate",
            json={"document_id": alice_doc_id},
        ).status_code == 403
        assert bob.get(f"/api/notes?lesson_id=lp_alice_1").status_code == 403
        assert bob.patch(f"/api/notes/{note_id}", json={"title": "Hacked"}).status_code == 403
        assert bob.delete(f"/api/saved-lessons/{sav_id}").status_code == 403

        # Logout revokes Alice's session token so subsequent access returns 401
        out = alice.post("/api/auth/logout")
        assert out.status_code == 200
        assert alice.get("/api/auth/me").status_code == 401
        assert alice.get(f"/api/documents/{alice_doc_id}").status_code == 401


def test_rate_limiting_and_payload_cap_and_error_non_leakage(tmp_path: Path):
    storage_dir = tmp_path / "storage"
    settings = Settings(
        storage_dir=storage_dir,
        database_path=storage_dir / "sec.db",
        max_json_body_mb=1,
        rate_limit_enabled=True,
        rate_limit_auth_per_minute=2,
        rate_limit_generation_per_minute=2,
    )
    app = create_app(settings=settings, ai_provider=_DummyProvider())

    @app.get("/api/_boom_test")
    def _boom():
        raise RuntimeError("secret internal DB string: /var/private/token=xyz")

    with TestClient(app, raise_server_exceptions=False) as client:
        # 1. Oversized Content-Length JSON request returns 413
        oversize = client.post(
            "/api/lessons/generate",
            content=b"x" * (1024 * 1024 + 50),
            headers={"Content-Type": "application/json"},
        )
        assert oversize.status_code == 413
        assert oversize.json()["code"] == "request_too_large"

        # 2. Unexpected internal error does not leak traceback/details
        err = client.get("/api/_boom_test")
        assert err.status_code == 500
        assert "Traceback" not in err.text
        assert "secret internal DB" not in err.text
        assert err.json()["code"] == "internal_server_error"

        # 3. Rate limit on expensive AI/upload endpoint returns 429 + Retry-After
        pdf = make_toc_pdf()
        assert (
            client.post("/api/documents/upload", files={"file": ("a.pdf", pdf, "application/pdf")}).status_code
            == 201
        )
        assert (
            client.post("/api/documents/upload", files={"file": ("b.pdf", pdf, "application/pdf")}).status_code
            == 201
        )
        limited = client.post(
            "/api/documents/upload",
            files={"file": ("c.pdf", pdf, "application/pdf")},
        )
        assert limited.status_code == 429
        assert limited.json()["code"] == "rate_limit_exceeded"
        assert int(limited.headers["retry-after"]) >= 1


def test_online_sqlite_backup_integrity_and_safe_temp_restore(tmp_path: Path):
    storage_dir = tmp_path / "storage"
    live_db = storage_dir / "live.db"
    settings = Settings(storage_dir=storage_dir, database_path=live_db)
    app = create_app(settings=settings, ai_provider=_DummyProvider())

    with TestClient(app) as client:
        up = client.post(
            "/api/documents/upload",
            files={"file": ("backup-test.pdf", make_toc_pdf(), "application/pdf")},
        )
        assert up.status_code == 201
        doc_id = up.json()["document_id"]

    # Create online hot backup + verify checksum/integrity
    backup_info = create_sqlite_backup(
        source_db=live_db,
        backup_dir=tmp_path / "backups",
        label="day19-ci",
    )
    backup_file = Path(backup_info.backup_path)
    assert backup_file.is_file()
    assert backup_info.integrity == "ok"
    assert backup_info.byte_size > 0
    assert len(backup_info.sha256) == 64

    # Safe restore into a fresh temporary copy preserves 100% of records
    restored_db = tmp_path / "restored" / "restored.db"
    restore_info = restore_sqlite_backup(backup_file=backup_file, target_db=restored_db)
    assert restore_info.integrity == "ok"
    assert verify_sqlite_integrity(restored_db) == "ok"

    # Refusing overwrite without force=True protects live databases
    with pytest.raises(FileExistsError):
        restore_sqlite_backup(backup_file=backup_file, target_db=restored_db, force_overwrite=False)

    # Forced overwrite creates a pre-restore safety snapshot before restoring
    forced = restore_sqlite_backup(backup_file=backup_file, target_db=restored_db, force_overwrite=True)
    assert forced.safety_snapshot_path is not None
    assert Path(forced.safety_snapshot_path).is_file()

    # Verify restored SQLite database contains original document intact
    conn = sqlite3.connect(str(restored_db))
    row = conn.execute("SELECT filename, page_count FROM documents WHERE id = ?", (doc_id,)).fetchone()
    conn.close()
    assert row == ("backup-test.pdf", 3)
