# AI Learning Studio

A local-first AI learning environment that turns uploaded educational PDFs into structured explanations, interactive whiteboards, narrated lectures, and adaptive quizzes.

## Technology Stack
- **Frontend**: React, TypeScript, Vite, Tailwind CSS *(tldraw, KaTeX, Plotly planned in Phase 4+)*
- **Backend**: Python, FastAPI, PyMuPDF, Pydantic, SQLite
- **AI & Voice**: Provider-independent adapter layer *(Gemini API + TTS planned in Phase 2+)*

## Current Milestone: Phase 1 (Document Ingestion & Explorer)
Implemented and verified in Phase 1:
- Modular FastAPI backend (`core`, `db`, `models`, `services`, `api`) with Pydantic validation and `pydantic-settings` configuration
- SQLite persistence (`documents`, `document_pages`, `document_sections`)
- PyMuPDF text, metadata, and two-tier heading/section extraction (embedded PDF outline with typography fallback) preserving 1-indexed page ranges
- Robust validation and error handling for non-PDF, empty, oversized, spoofed, encrypted, malformed, and scanned/image-only PDFs
- Modular React + TypeScript + Tailwind CSS frontend with drag-and-drop upload, persistent document library, interactive heading outline, and full-text page explorer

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
Backend tests:
```powershell
cd backend
.\.venv\Scripts\pytest.exe -v
```
Frontend typecheck & production build:
```powershell
cd frontend
npm run build
```

## Environment Variables
Copy `backend/.env.example` to `backend/.env` if customizing storage paths, upload limits, or CORS origins. Do not commit `.env` or API keys. Phase 1 runs fully locally without any AI API key.

## Phase 1 API Endpoints
- `GET /api/health` — API and SQLite health check
- `POST /api/documents/upload` — Multipart PDF upload, extraction, and SQLite persistence
- `GET /api/documents` — List stored documents
- `GET /api/documents/{document_id}` — Fetch full extracted document, pages, and sections
- `DELETE /api/documents/{document_id}` — Delete document from SQLite and local storage
