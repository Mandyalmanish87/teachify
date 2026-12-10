# Production Deployment Guide

This guide documents how to build, configure, persist, monitor, back up, and deploy AI Learning Studio safely in production.

## Architecture Overview

- **Frontend**: Static React + TypeScript + Vite SPA built into `frontend/dist/`. Configured to talk to `/api/*` on the same origin (recommended via reverse proxy) or an explicit `VITE_API_BASE_URL`.
- **Backend**: Python FastAPI application (`app.main:app`) served by Uvicorn (`--workers 1`).
- **Database**: SQLite with WAL journal mode (`PRAGMA journal_mode = WAL`), `PRAGMA foreign_keys = ON`, and `PRAGMA busy_timeout = 10000`.
- **Blob Storage**: Uploaded PDFs (`storage/uploads/`) and synthesized MP3 lecture narration (`storage/audio/`).

> **Important SQLite Hosting Note**: SQLite requires persistent local block/volume storage and cannot be deployed safely onto ephemeral container filesystems or horizontal multi-instance autoscaling groups sharing a network drive. Keep Uvicorn pinned to `--workers 1` and mount durable storage at `STORAGE_DIR`. For multi-node horizontal scaling, migrate repositories to PostgreSQL + shared object storage before scaling out replicas.

---

## 1. Environment Configuration

Copy templates before starting:

```bash
cp backend/.env.example backend/.env
```

Required production values in `backend/.env`:

- `ENVIRONMENT=production`
- `AUTH_REQUIRED=true`
- `CORS_ORIGINS=https://your-domain.example` (never `*` in production — enforced at startup)
- `GEMINI_API_KEY=<your-backend-gemini-key>`
- `SESSION_COOKIE_SECURE=true` (also set automatically behind HTTPS / `X-Forwarded-Proto: https`)
- `STORAGE_DIR=/var/lib/ai-learning-studio/storage` (persistent disk path)
- `DATABASE_PATH=/var/lib/ai-learning-studio/storage/learning_studio.db`

Optional frontend `.env.local` (only if frontend and backend use separate origins):

```bash
cp frontend/.env.example frontend/.env.local
```

Never place API keys inside `frontend/` or commit `.env` files.

---

## 2. Build Frontend Assets

```bash
cd frontend
npm ci
npm run build
```

Built static files are written to `frontend/dist/` with code-split vendor chunks (`react-vendor`, `katex-vendor`, `icons-vendor`).

---

## 3. Run Backend (systemd / Single Worker)

A reference unit is provided at `deploy/ai-learning-studio-backend.service.example`:

1. Create dedicated non-root system user `ai-learning-studio` owning `/opt/ai-learning-studio/backend/storage`.
2. Install Python dependencies into `/opt/ai-learning-studio/backend/.venv`:
   ```bash
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   ```
3. Run a single Uvicorn worker bound strictly to localhost behind Nginx:
   ```bash
   uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
   ```

---

## 4. HTTPS Reverse Proxy (Nginx)

A hardened Nginx template is provided at `deploy/nginx.conf.example`. Key invariants:

- Redirect HTTP (`80`) to HTTPS (`443`) with TLS 1.2/1.3 certificates.
- Never serve or alias `backend/storage/` or SQLite `.db` files directly over HTTP.
- Set `client_max_body_size 35M;` (matching `MAX_UPLOAD_MB=30` plus multipart framing).
- Set `proxy_read_timeout 180s;` so longer AI generation calls complete cleanly.
- Pass `X-Forwarded-Proto $scheme` and `X-Forwarded-For $proxy_add_x_forwarded_for` headers.

Containerized deployment references are also provided in `deploy/Dockerfile.backend` and `deploy/Dockerfile.frontend` (mount persistent storage at `/app/storage`).

---

## 5. Health & Readiness Monitoring

- **Liveness (`GET /api/health`)**: Fast database connectivity check (`{"status": "ok"}`). Suitable for process/container liveness probes.
- **Readiness (`GET /api/ready`)**: Separates core infrastructure readiness (`database` integrity check + writable `uploads`/`audio` directories; returns `503` if unavailable) from external `ai_provider` (Gemini config/availability) and `tts_provider` (Edge TTS availability) degraded status (`200` with detailed component states).

Structured JSON logs are written automatically to stdout/stderr when `ENVIRONMENT=production` with secrets redacted.

---

## 6. Backup & Restore Runbook

### Creating a Verified Online Hot Backup

Run against the live SQLite WAL database safely using SQLite's online `backup()` API and integrity verification:

```powershell
cd backend
.\.venv\Scripts\python.exe scripts\backup_db.py --label nightly
```

Output includes backup file path, byte size, SHA-256 digest, and `PRAGMA integrity_check` result (`"ok"`). Store encrypted copies alongside backed-up `storage/uploads/` files off-host.

### Restoring Safely

First verify restoration onto a temporary target path before replacing a live database:

```powershell
cd backend
.\.venv\Scripts\python.exe scripts\restore_db.py --backup storage\backups\learning_studio_YYYYMMDDTHHMMSSZ_nightly.db --target C:\temp\restore_test.db
```

To replace a stopped instance's live database after verification (automatically creates a `.pre_restore_<timestamp>.bak` safety snapshot before restoring):

```powershell
# Stop FastAPI/Uvicorn first, then restore:
.\.venv\Scripts\python.exe scripts\restore_db.py --backup storage\backups\learning_studio_YYYYMMDDTHHMMSSZ_nightly.db --force
```

---

## 7. Remaining Manual Steps Before Public Launch

- Provision target server/VM/container host with persistent storage volume.
- Register DNS domain and install TLS certificates (e.g., Let's Encrypt Certbot).
- Populate production `backend/.env` with live `GEMINI_API_KEY`, `ENVIRONMENT=production`, `AUTH_REQUIRED=true`, and explicit HTTPS `CORS_ORIGINS`.
- Configure scheduled cron/Task Scheduler backups via `scripts/backup_db.py` paired with `storage/uploads/` snapshots.
