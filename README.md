# AI Learning Studio

A local-first AI learning environment that turns PDFs into interactive lessons and narrated lectures.

## Stack
- Frontend: React + TypeScript + Vite
- Backend: FastAPI + PyMuPDF + Pydantic
- Database: SQLite (planned)
- AI: provider adapter (planned; Gemini first)
- Whiteboard: tldraw + custom renderers (planned)
- Equations: KaTeX (planned)
- Voice: TTS adapter (planned)

## Current milestone
Day 1 foundation: frontend/backend skeleton and a PDF upload + text extraction vertical slice.

## Requirements
- Node.js 20+
- Python 3.11+

## Run backend
```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

## Run frontend
In another terminal:
```bash
cd frontend
npm install
npm run dev
```

Open the Vite URL (normally http://localhost:5173). Backend health: http://localhost:8000/api/health

## Environment
Copy `backend/.env.example` to `backend/.env`. Do not commit API keys.
No AI key is needed for the initial upload/extraction milestone.

## Current API
- `GET /api/health`
- `POST /api/documents/upload` (multipart PDF upload; returns extracted page text)

## Project principles
1. The uploaded document is the source of truth.
2. Preserve page references.
3. Never pretend unsupported features work.
4. Validate AI output before rendering it.
5. Keep AI providers replaceable.
6. Build and test one vertical slice at a time.
