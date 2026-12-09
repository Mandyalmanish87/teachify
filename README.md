# AI Learning Studio

A local-first AI learning environment that turns uploaded educational PDFs into structured explanations, interactive whiteboards, narrated lectures, and adaptive quizzes.

## Technology Stack
- **Frontend**: React, TypeScript, Vite, Tailwind CSS *(tldraw, KaTeX, Plotly planned in Phase 4+)*
- **Backend**: Python, FastAPI, PyMuPDF, Pydantic, SQLite
- **AI & Voice**: Replaceable `AIProvider` adapter (`google-genai` Gemini adapter implemented in Phase 2; `TTSProvider` planned in Phase 5)

## Current Milestones

### Phase 1: Document Ingestion & Explorer (Implemented)
- Modular FastAPI backend (`core`, `db`, `models`, `services`, `api`) with Pydantic validation and `pydantic-settings` configuration
- SQLite persistence (`documents`, `document_pages`, `document_sections`)
- PyMuPDF text, metadata, and two-tier heading/section extraction (embedded PDF outline with typography fallback) preserving 1-indexed page ranges
- Robust validation and error handling for non-PDF, empty, oversized, spoofed, encrypted, malformed, and scanned/image-only PDFs
- Modular React + TypeScript + Tailwind CSS frontend with drag-and-drop upload, persistent document library, interactive heading outline, and full-text page explorer

### Phase 2: AI Provider Layer & Intelligent Lesson Planner (Implemented)
- Replaceable `AIProvider` interface (`app/providers/base.py`), `ProviderRegistry` (`app/providers/registry.py`), and hardened `GeminiProvider` (`app/providers/gemini.py`) powered by `google-genai` with `HttpRetryOptions(attempts=1)` (preventing hidden SDK retry amplification), `Retry-After` parsing, jittered exponential backoff, model output-token clamping, and cooldown-aware fallback across `GEMINI_FALLBACK_MODELS`
- Staged lesson generation (`LessonPlannerService`): Stage 1 creates and validates a pedagogical outline; Stage 2 expands individual topics using compact page-scoped context (`DocumentContextBuilder.build_topic_context`); Stage 3–5 verify Pydantic schemas and source page citations and checkpoint partial progress in `lesson_generation_jobs` so interrupted runs resume cleanly
- Strict Pydantic schemas (`LessonPlan`, `LessonTopic`, `LearningObjective`, `TeachingStrategy`, `KeyConcept`, `Equation`, `VisualSuggestion`, `Example`, `QuizQuestion`, `SourceReference`, `LessonGenerationStatus`) with unsafe markup rejection and strict source citation validation against stored pages/sections
- Idempotent SQLite persistence (`lesson_plans`, `lesson_topics`, `lesson_generation_jobs`) preventing duplicate plans on retried requests
- Frontend Learning Path workflow (`LessonGeneratorCard`, `LessonPlanPanel`, `TopicAccordionItem`, `SourceRefList`) polling real SQLite stage progress, supporting partial resume, displaying categorized error guidance, and linking clickable page citations directly to the source page

See [docs/architecture.md](docs/architecture.md) for the complete system architecture, target folder structure, full SQLite schema, and phased implementation plan.

## Run Backend
```powershell
cd backend
python -m venv --system-site-packages .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

## Run Frontend
```powershell
cd frontend
npm install
npm run dev
```

Open http://127.0.0.1:5173 (or http://localhost:5173). Vite proxies `/api/*` requests to `http://127.0.0.1:8000`.
Backend health endpoint: http://127.0.0.1:8000/api/health

## Run Tests & Build Checks
Backend tests (uses mocked AI provider; no paid API calls required):
```powershell
cd backend
.\.venv\Scripts\pytest.exe -v
```
Optional manual live Gemini integration test (requires a valid key):
```powershell
$env:GEMINI_API_KEY="your-key"
$env:RUN_LIVE_GEMINI_TESTS="1"
.\.venv\Scripts\pytest.exe tests\test_ai_providers.py -k live -v
```
Frontend tests and production build:
```powershell
cd frontend
npm test
npm run build
```

## Environment Variables
Copy `backend/.env.example` to `backend/.env` and set `GEMINI_API_KEY` on the backend before generating live AI lesson plans. Do not commit `.env` or API keys, and never place API keys in frontend code.

## API Endpoints
- `GET /api/health` — API and SQLite health check
- `POST /api/documents/upload` — Multipart PDF upload, extraction, and SQLite persistence
- `GET /api/documents` — List stored documents
- `GET /api/documents/{document_id}` — Fetch full extracted document, pages, and sections
- `DELETE /api/documents/{document_id}` — Delete document and cascaded lessons from SQLite and storage
- `POST /api/lessons/generate` — Generate (or resume/reuse idempotently) a validated, page-grounded lesson plan
- `GET /api/lessons/{lesson_id}` — Fetch a persisted lesson plan by ID
- `GET /api/documents/{document_id}/lessons` — List saved lesson plans for a document
- `GET /api/documents/{document_id}/lesson-status` — Inspect real SQLite stage and partial-recovery progress
