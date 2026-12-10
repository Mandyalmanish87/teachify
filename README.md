# AI Learning Studio

> **Any PDF. Any subject. Your personal AI classroom.**

AI Learning Studio transforms uploaded educational PDFs into interactive classroom experiences combining source-grounded whiteboards, KaTeX equations, diagrams and plots, narrated lectures with synchronized board cues, multi-turn AI tutoring, adaptive quizzes, personal notes, and persistent study history.

---

## Key Features

- **Secure PDF Ingestion & Extraction**: Streaming upload validation (extension, MIME, byte limits, `%PDF-` signature, PyMuPDF validation), page-indexed text preservation, and embedded TOC / typography heading extraction (`documents`, `document_pages`, `document_sections`, paragraph `evidence_units`).
- **Document Knowledge Graph & Curriculum Planner**: Extracts chapters, topics, key concepts, variables, equations, and prerequisite DAG edges, organizing them into dependency-ordered lessons with pedagogical rationale.
- **Interactive Teaching Whiteboard & Visual Engine**: Step-by-step validated SVG board scenes, KaTeX mathematical rendering (`trust: false`), interactive Cartesian function plots, circuit schematics, flowcharts, concept maps, comparison tables, and isolated student annotations.
- **Narrated Lecture Studio & Sync Engine**: Structured multi-section lectures paired with math-safe spoken narration, neural speech synthesis (`edge-tts` primary, `windows_sapi` local fallback) with HTTP byte-range streaming (`206 Partial Content`), and audio-to-whiteboard `TeachingTimeline` synchronization.
- **Persistent Multi-Turn Grounded Tutor**: Four teaching modes (`explain_simply`, `step_by_step`, `deep_dive`, `exam_prep`) grounded strictly in retrieved SQLite evidence passages with clickable PDF page citations.
- **Complete Quiz & Timed Assessment Engine**: Nine question formats, Practice Mode with instant feedback, confidential server-timed Assessment Mode with auto-expiration, deterministic + numerical unit-aware grading, breakdown analytics, retry filters, and Tutor handoff.
- **Saved Lessons, Notes & History**: Idempotent lesson bookmarking, autosaved personal lesson notes, search/sorting across notes and saved lessons, and deduplicated recent access history.
- **Production Security & Operations**: Optional single-user local mode (`AUTH_REQUIRED=false`) vs. multi-user isolated accounts (`AUTH_REQUIRED=true`, salted `scrypt` passwords, `HttpOnly`/`SameSite=Lax` sessions), sliding-window rate limits, structured secret-redacting JSON logs, readiness telemetry (`/api/ready`), and hot online SQLite backup/restore tools.

---

## Technology Stack

- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS v4, KaTeX, Lucide React
- **Backend**: Python 3.11, FastAPI, Uvicorn, Pydantic v2, pydantic-settings, PyMuPDF, SQLite (WAL mode)
- **AI & Voice**: Backend-only `AIProvider` (`google-genai` Gemini adapter with backoff/fallback/cooldowns) and `TTSProvider` (`edge-tts` + fallback)

---

## Installation & Configuration

### 1. Backend Setup

```powershell
cd backend
python -m venv --system-site-packages .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
# Optional dev/test dependencies:
pip install -r requirements-dev.txt
```

Copy `backend/.env.example` to `backend/.env` and configure values (never commit `.env` or API keys):

```ini
ENVIRONMENT=development
AUTH_REQUIRED=false
GEMINI_API_KEY=your-gemini-api-key
GEMINI_MODEL=gemini-3.7-flash
```

See [backend/.env.example](backend/.env.example) for all AI, TTS, upload, CORS, session, and rate-limit options.

### 2. Frontend Setup

```powershell
cd frontend
npm install
```

Copy `frontend/.env.example` to `frontend/.env.local` **only** if serving the backend at a different origin than the frontend.

---

## Starting the Application (Development)

### Start Backend (`127.0.0.1:8000`)

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

- Liveness check: `http://127.0.0.1:8000/api/health`
- Deep readiness telemetry: `http://127.0.0.1:8000/api/ready`
- Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`

### Start Frontend (`127.0.0.1:5173`)

```powershell
cd frontend
npm run dev
```

Open `http://127.0.0.1:5173`. Vite proxies `/api/*` requests directly to `http://127.0.0.1:8000`.

---

## Running Tests & Builds

### Backend Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
```

*(Mocked AI provider by default; live Gemini tests can be enabled explicitly with `RUN_LIVE_GEMINI_TESTS=1` and a valid `GEMINI_API_KEY`.)*

### Frontend Tests & Production Build

```powershell
cd frontend
npx vitest run --pool=forks --no-file-parallelism
npm run build
```

---

## Database Backup & Restore

AI Learning Studio uses SQLite WAL mode with online `sqlite3.Connection.backup()` snapshotting and `PRAGMA integrity_check` validation.

### Create a Verified Hot Backup

```powershell
cd backend
.\.venv\Scripts\python.exe scripts\backup_db.py --label manual
```

Snapshots write to `backend/storage/backups/` with SHA-256 verification and `integrity: ok`. Pair database backups with regular copies of `backend/storage/uploads/`.

### Restore Safely (Test on a Temporary Path First)

```powershell
cd backend
.\.venv\Scripts\python.exe scripts\restore_db.py --backup storage\backups\<backup-file>.db --target C:\temp\restore_verify.db
```

To replace an offline live database cleanly (automatically saves a `.pre_restore_<timestamp>.bak` snapshot first):

```powershell
# Stop FastAPI/Uvicorn before overwriting the live DB:
.\.venv\Scripts\python.exe scripts\restore_db.py --backup storage\backups\<backup-file>.db --force
```

---

## Production Deployment

Production requires explicit origin allowlists (`CORS_ORIGINS`), TLS termination, `ENVIRONMENT=production`, `AUTH_REQUIRED=true`, and single-worker Uvicorn execution (`--workers 1`) paired with persistent disk storage.

- [DEPLOYMENT.md](DEPLOYMENT.md) — systemd, Nginx TLS reverse proxy templates, Dockerfiles, SQLite persistence constraints, and manual launch checklist
- [SECURITY.md](SECURITY.md) — Password hashing, session management, resource ownership isolation, upload hardening, rate limiting, and dependency audit notes
- [docs/architecture.md](docs/architecture.md) — System architecture and module layout
