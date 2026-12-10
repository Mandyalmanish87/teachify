# Security Policy & Architecture

AI Learning Studio follows defense-in-depth security practices across authentication, user workspace isolation, secret hygiene, PDF ingestion, HTTP transport headers, and AI output validation.

## Authentication & Workspace Isolation

- **Password Storage**: Account passwords are hashed using Python `hashlib.scrypt` (`N=16384, r=8, p=1`) with unique 16-byte cryptographic random salts (`secrets.token_bytes`) and verified via constant-time `hmac.compare_digest`. Plaintext passwords and raw password hashes are never returned in API responses or logs.
- **Session Management**: Authenticated sessions generate 32-byte `secrets.token_urlsafe` opaque tokens. Only SHA-256 digests (`hash_session_token`) are persisted in `user_sessions`, delivered to browsers via `HttpOnly; SameSite=Lax` cookies (`Secure` enforced automatically over HTTPS / `X-Forwarded-Proto: https` or `SESSION_COOKIE_SECURE=true`).
- **Workspace Isolation**: Every uploaded document records `owner_id`. `AccessControlService` validates ownership across documents, knowledge topics, curricula, lesson plans, whiteboard scenes, lectures, audio streams, synchronized timelines, conversations, quizzes, quiz attempts, saved lessons, personal notes, and lesson history. Cross-user access fails with `403 Forbidden`; unauthenticated requests fail with `401 Unauthorized` when `AUTH_REQUIRED=true`.
- **Single-User Local Mode**: When `ENVIRONMENT=development` and `AUTH_REQUIRED=false`, local usage operates cleanly under the isolated `local` workspace without blocking quick local workflows. Authenticated users remain isolated from the `local` workspace.

## Secrets & Environment Handling

- **Backend-Only Credentials**: `GEMINI_API_KEY` and TTS credentials live exclusively in backend environment variables (`backend/.env`, excluded from Git via `.gitignore`). Frontend code (`frontend/src/**`) never embeds API keys or calls AI vendors directly.
- **Startup Production Guard**: In `ENVIRONMENT=production`, `Settings.validate_production_config()` refuses to start if `AUTH_REQUIRED=false` or if `CORS_ORIGINS` contains `*`.
- **Log Redaction**: `SecretRedactionFilter` scrubs `AIza...` keys, `Bearer ...` tokens, passwords, and cookie values from structured logs. Unexpected exceptions return generic `500` JSON errors (`code="internal_server_error"`) without leaking stack traces to HTTP callers.

## File Upload & Payload Validation

- **PDF Verification**: `/api/documents/upload` sanitizes display/storage filenames to prevent path traversal, checks file extension and MIME types conservatively, enforces server-side byte limits (`MAX_UPLOAD_MB` via bounded streaming reads), verifies `%PDF-` signatures, and validates parseability with PyMuPDF (`fitz`). Empty, spoofed, malformed, encrypted, and zero-page PDFs are rejected cleanly.
- **Safe Storage & Deletion**: Stored blobs live under unique `<uuid>_<sanitized_name>` paths verified via `Path.is_relative_to(uploads_dir)`. Deletes strictly validate path containment before unlinking.
- **Non-Multipart Size Cap**: JSON requests exceeding `MAX_JSON_BODY_MB` (default `2 MB`) are rejected with `413 Payload Too Large`.

## API Abuse Protection & HTTP Hardening

- **Sliding-Window Rate Limiting**: `InMemoryRateLimiter` protects authentication endpoints (`/api/auth/register`, `/api/auth/login`) and expensive AI/TTS/PDF generation endpoints (`/api/documents/upload`, `/api/documents/{id}/extract`, `/api/documents/{id}/understand`, `/api/documents/{id}/curriculum`, `/api/lessons/generate`, `/api/ai/ask`, `/api/conversations/*/messages`, `/api/lectures/generate`, `/api/lectures/*/audio/generate`, `/api/quizzes/generate`), returning `429` with `Retry-After`.
- **Security Headers**: All HTTP responses set `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, and `Permissions-Policy`. Auth routes include `Cache-Control: no-store`.
- **CORS Restrictions**: Allowed methods are scoped explicitly to `GET, POST, PUT, PATCH, DELETE, OPTIONS` and allowed headers to `Content-Type, Authorization, X-Requested-With`.
- **Math & SVG Safety**: LaTeX is validated structurally on the backend and rendered via KaTeX with `trust: false` (no raw HTML injection). Whiteboard drawings use strict typed Pydantic SVG primitives rather than arbitrary HTML/JS/SVG markup.

## Dependency Audit Notes

- **Frontend Production Dependencies**: `react`, `react-dom`, and `katex` reported **0** runtime production advisories in `npm audit`. Development-only advisories reported by `npm audit` live inside the Vitest/Vite dev toolchain (`vitest`, `@vitest/mocker`, `tinypool`, `vite`, `esbuild`) requiring breaking major bumps (`vite` v8 / `vitest` v5) and are not shipped in built static assets (`frontend/dist/`).
- **Backend Python Environment**: Managed in isolated `backend/.venv`. Regularly review and test compatible updates against `pytest`.

## Reporting Security Issues

If you discover a security concern in your deployment, rotate exposed API keys immediately, revoke active sessions in `user_sessions`, verify backups via `backend/scripts/backup_db.py`, and report privately to your repository maintainer.
