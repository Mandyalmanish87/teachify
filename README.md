# Teachify

> **Any PDF. Any subject. Your personal AI classroom.**

**Teachify** (built on the AI Learning Studio foundation) transforms uploaded educational PDFs into interactive, source-grounded learning experiences featuring structured explanations, interactive whiteboards, KaTeX derivations, circuit and math diagrams, narrated lectures, grounded AI tutoring, and adaptive quizzes.

---

## Project Overview

Teachify is designed as a focused AI classroom rather than a generic PDF wrapper or chat box:

- **PDF as Source of Truth**: Uploaded documents are indexed page-by-page into SQLite with 1-based page numbers, section headings, and paragraph-level evidence units (`document_pages`, `document_sections`, `evidence_units`).
- **Backend-Only AI Credentials**: Provider keys stay strictly in backend environment configuration behind a provider-independent `AIProvider` / `TTSProvider` abstraction.
- **Validated Structured Outputs**: Lesson plans, knowledge graphs, whiteboard instructions, mathematical expressions, visual diagrams, and classroom scenes pass strict Pydantic schema and expression-safety checks before reaching the UI.

---

## Features Implemented

### Core Foundation & Classroom Experience (Phases 1–2 & Classroom Architecture Foundation)

- **Document Upload & Persistent Extraction**: Streaming PDF upload validation (extension, MIME type, byte size cap, `%PDF-` signature, PyMuPDF verification), full page-by-page extraction, metadata parsing, and embedded TOC / typography heading detection.
- **Document Knowledge Graph & Curriculum Planner**: Analyzes document structure into chapters, topics, concepts, equations, variables, and prerequisite dependencies; generates dependency-ordered lesson curricula with learning objectives.
- **Interactive Teaching Whiteboard & Visual Engine**: Stepwise validated SVG whiteboard scenes, KaTeX mathematical typesetting (`trust: false`), interactive Cartesian function plots, circuit schematics, flowcharts, concept maps, comparison diagrams, and student annotations.
- **AI Lecture Studio & Audio Synchronization**: Structured multi-section lectures with math-safe spoken narration scripts, neural speech synthesis (`edge-tts` primary, `windows_sapi` fallback) streamed over HTTP byte ranges (`206 Partial Content`), and `TeachingTimeline` cue synchronization.
- **Persistent Multi-Turn Grounded Tutor**: Four teaching modes (`explain_simply`, `step_by_step`, `deep_dive`, `exam_prep`) backed by retrieved SQLite evidence passages and clickable PDF page citations.
- **Practice & Assessment Quiz Engine**: Nine question formats, instant feedback in Practice Mode, server-timed confidential Assessment Mode, unit-aware numerical grading, breakdown analytics, and Tutor handoff.
- **Saved Lessons, Notes & History**: Idempotent lesson bookmarking, autosaved personal lesson notes, search/sorting across study records, and recent access history.
- **Classroom Scene Engine (Architecture Days 1–3)**:
  - Typed v1.0 `ClassroomScene` contract across nine pedagogical scene roles (`lecture_slide`, `whiteboard_explanation`, `derivation`, `diagram`, `interactive_simulation`, `worked_example`, `discussion`, `quiz`, `project_activity`).
  - Persistent `classroom_decks`, `classroom_scenes`, `classroom_generation_runs`, and ordered `generation_run_events` with SSE streaming, outline confirmation/editing, pause/resume/cancel recovery, and `TeacherPreparationPlan` blueprints.
  - Compact per-scene draft schemas, cross-scene concept continuity, epistemic claim tagging (`source_explicit`, `domain_background`, `illustrative_assumption`), and beyond-Pydantic scene quality validation.
- **Production Operations & Security**: Optional local dev mode (`AUTH_REQUIRED=false`) vs. multi-user isolated mode (`AUTH_REQUIRED=true` with salted `scrypt` passwords and `HttpOnly`/`SameSite=Lax` sessions), sliding-window rate limits, structured secret-redacting JSON logs, `/api/ready` telemetry, and hot online SQLite backup/restore scripts.

### Current Status & Upcoming Phases

- **Implemented**: Core PDF/Knowledge/Curriculum/Whiteboard/Lecture/TTS/Tutor/Quiz/Study-Records/Auth workflows (Days 1–20 baseline) and Interactive Classroom Scene Schema + Resumable Outline/Run Engine + Pedagogical Scene Generation (Interactive Classroom Phase 1 Days 1–3).
- **Upcoming**:
  - Structural PDF table & cropped-figure asset extraction and OCR fallback enhancements.
  - Synchronized classroom playback director across full scene decks (unified narration-led/self-paced beat controller, live spotlight/laser choreography, and contextual mid-lecture tutor interruption/resume).
  - Project-based learning runtime, adaptive remediation loops, deck editing, and portable study packet exports.

---

## Technology Stack

- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS v4, KaTeX, Lucide React
- **Backend**: Python 3.11, FastAPI, Uvicorn, Pydantic v2, pydantic-settings, PyMuPDF (`pymupdf`), SQLite (WAL mode)
- **AI & Voice Providers**: Backend-only `AIProvider` (`google-genai` Gemini adapter with backoff, cooldowns, and fallback models) and `TTSProvider` (`edge-tts` + `windows_sapi` fallback)

---

## Architecture Overview

```text
teachify (ai-learning-studio)/
├── backend/
│   ├── app/
│   │   ├── api/routes/      # FastAPI REST & SSE endpoints + OpenAPI docs
│   │   ├── core/            # Settings (pydantic-settings), config, domain exceptions
│   │   ├── db/              # SQLite WAL schema, migrations & repositories
│   │   ├── models/          # Pydantic v2 schemas (documents, lessons, visuals, scenes, quizzes)
│   │   ├── providers/       # Replaceable AIProvider & TTSProvider implementations
│   │   └── services/        # PDF extraction, context builder, lesson/classroom/tutor/quiz services
│   ├── scripts/             # Hot SQLite backup & verified restore utilities
│   ├── tests/               # Pytest suite (mocked AI by default)
│   └── .env.example         # Backend environment template
├── frontend/
│   ├── src/
│   │   ├── api/             # Typed REST & SSE API clients
│   │   ├── components/      # Classroom, Whiteboard, Visuals, Lecture, Quiz, Tutor, Scenes, Library UI
│   │   ├── types/           # TypeScript contracts mirroring backend Pydantic schemas
│   │   └── *.test.*         # Vitest + Testing Library suites
│   └── .env.example         # Frontend optional origin template
├── docs/
│   ├── architecture.md      # Core architecture, schema & phased implementation plan
│   ├── CLASSROOM_SCENE_SCHEMA.md
│   └── 20_DAY_PRODUCT_ROADMAP.md
├── DEPLOYMENT.md            # Nginx TLS, systemd, Docker & persistence guide
└── SECURITY.md              # Auth, ownership isolation, upload & rate-limit security notes
```

---

## Installation Instructions

### Prerequisites

- **Python** 3.11+
- **Node.js** 18+ (with `npm`)

### 1. Backend Setup

```powershell
cd backend
python -m venv --system-site-packages .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
# Optional development & test dependencies:
pip install -r requirements-dev.txt
```

### 2. Frontend Setup

```powershell
cd frontend
npm install
```

---

## Environment Variable Setup

Never commit `.env`, `.env.local`, local SQLite `.db` files, or API keys.

1. Copy `backend/.env.example` to `backend/.env`:

   ```ini
   ENVIRONMENT=development
   AUTH_REQUIRED=false
   GEMINI_API_KEY=your-gemini-api-key
   GEMINI_MODEL=gemini-3.7-flash
   ```

   See [backend/.env.example](backend/.env.example) for storage paths, upload limits, CORS, session cookies, rate limits, fallback models, and TTS settings.

2. *(Optional)* Copy `frontend/.env.example` to `frontend/.env.local` only if hosting the API on a different origin than Vite (`VITE_API_BASE_URL`). Leave unset during local Vite development so `/api/*` proxies cleanly to the backend.

---

## Startup Instructions

### Quick Start (Recommended — One Command)

From the project root (`ai-learning-studio/`), run:

**Start both servers:**
```powershell
.\start-dev.ps1
```

**Stop both servers:**
```powershell
.\stop-dev.ps1
```

Running `.\start-dev.ps1` validates prerequisites and opens **two separate PowerShell terminal windows**—one for the FastAPI backend (`http://127.0.0.1:8000/`) and one for the React/Vite frontend (`http://localhost:5173/`)—so server logs and errors remain clearly visible. Run `.\stop-dev.ps1` from the project root to safely shut down only the processes started by the launcher without affecting unrelated Python or Node.js processes.

### Manual Startup

#### Start the Backend (`http://127.0.0.1:8000`)

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Start the Frontend (`http://127.0.0.1:5173`)

```powershell
cd frontend
npm run dev
```

Open `http://127.0.0.1:5173` in your browser. Vite proxies `/api/*` requests to `http://127.0.0.1:8000`.

---

## API Documentation

With the backend running:

- **Swagger / Interactive OpenAPI Docs**: `http://127.0.0.1:8000/docs`
- **ReDoc**: `http://127.0.0.1:8000/redoc`
- **Health Check**: `http://127.0.0.1:8000/api/health`
- **Readiness Telemetry**: `http://127.0.0.1:8000/api/ready`

---

## Running Tests & Builds

### Backend Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
```

*(Uses deterministic mocked AI providers by default; live Gemini integration checks require setting `RUN_LIVE_GEMINI_TESTS=1` and a valid `GEMINI_API_KEY`.)*

### Frontend Tests & Production Build

```powershell
cd frontend
npx vitest run --pool=forks --no-file-parallelism
npm run build
```

---

## Further Documentation

- [docs/architecture.md](docs/architecture.md) — System architecture & module structure
- [DEPLOYMENT.md](DEPLOYMENT.md) — Production single-worker Uvicorn, TLS Nginx & SQLite persistence checklist
- [SECURITY.md](SECURITY.md) — Authentication, owner isolation & input validation details
