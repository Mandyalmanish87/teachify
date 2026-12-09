# AI Learning Studio — Architecture & Implementation Plan

## 1. System Architecture

AI Learning Studio follows a decoupled client-server architecture with strict boundaries between document truth, AI generation, schema validation, and presentation:

```
┌─────────────────────────────────────────────────────────────────────────┐
│ Frontend (React + TypeScript + Vite + Tailwind CSS)                     │
│  Phase 1: UploadPanel · DocumentLibrary · DocumentOverview ·            │
│           SectionOutline · PageTextExplorer                             │
│  Phase 2+: LessonPlanView · InteractiveTutor · Whiteboard (tldraw +     │
│            KaTeX + Plotly) · LecturePlayer · Quiz & Progress Dashboard  │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │ REST JSON / Multipart (+ SSE/WS later)
                                ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ Backend API (FastAPI + Pydantic)                                        │
│  app/api/routes/       -> Thin HTTP route handlers & error mapping      │
│  app/models/           -> Strict Pydantic I/O & AI-output schemas       │
│  app/services/         -> PDF extraction, ingestion, lesson & tutor ops  │
│  app/providers/ (Ph 2) -> Replaceable AIProvider & TTSProvider adapters │
│  app/db/               -> SQLite repository & WAL-mode schema layer     │
└───────────────┬───────────────────────────────┬─────────────────────────┘
                │                               │
                ▼                               ▼
     SQLite (learning_studio.db)     Local Blob Storage (uploads/, audio/)
```

### Architectural Invariants
1. **PDF as Source of Truth**: Every page (`page_number >= 1`) and detected section (`page_start`, `page_end`) is anchored to the uploaded PDF. Future AI outputs must pass Pydantic validation verifying cited page numbers stay within `1..page_count`.
2. **Backend-Only Secrets**: `GEMINI_API_KEY` and any future provider keys stay strictly in backend environment variables (`pydantic-settings`).
3. **Provider Independence**: Business services interact only with abstract `AIProvider` and `TTSProvider` interfaces; `GeminiProvider` is an implementation detail selectable via `AI_PROVIDER`.
4. **Honest Incremental Delivery**: No mocked or placeholder interactive controls for unbuilt modules.

---

## 2. Folder Structure

```
ai-learning-studio/
├── .gitignore
├── README.md
├── docs/
│   └── architecture.md
├── backend/
│   ├── .env.example
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py                      # [Phase 1] App factory, lifespan, CORS, routers
│   │   ├── core/
│   │   │   ├── config.py                # [Phase 1] pydantic-settings env config
│   │   │   └── exceptions.py            # [Phase 1] Domain exceptions & JSON handlers
│   │   ├── db/
│   │   │   ├── database.py              # [Phase 1] SQLite connection & schema setup
│   │   │   └── document_repository.py   # [Phase 1] Parameterized document CRUD
│   │   ├── models/
│   │   │   ├── document.py              # [Phase 1] Document, page & section Pydantic schemas
│   │   │   ├── lesson.py                # [Phase 2] LessonPlan, Topic & TeachingStep schemas
│   │   │   ├── tutor.py                 # [Phase 3] TutorTurn, Hint & Adaptation schemas
│   │   │   ├── whiteboard.py            # [Phase 4] WhiteboardOp (KaTeX/tldraw/Plotly) schemas
│   │   │   ├── lecture.py               # [Phase 5] LectureScript & BoardCue schemas
│   │   │   └── exam.py                  # [Phase 6] Quiz, Attempt & RevisionNote schemas
│   │   ├── providers/                   # [Phase 2+]
│   │   │   ├── ai_base.py               # Abstract AIProvider protocol
│   │   │   ├── gemini_provider.py       # Gemini API structured-output adapter
│   │   │   └── tts_base.py              # [Phase 5] Abstract TTSProvider protocol
│   │   ├── services/
│   │   │   ├── pdf_extractor.py         # [Phase 1] PyMuPDF text, metadata & heading extraction
│   │   │   ├── document_service.py      # [Phase 1] Upload validation, hashing, storage, DB sync
│   │   │   ├── lesson_planner.py        # [Phase 2] Topic breakdown & teaching sequence builder
│   │   │   ├── tutor_service.py         # [Phase 3] Stepwise Socratic & adaptive tutoring
│   │   │   ├── lecture_service.py       # [Phase 5] Script + TTS + board sync timeline
│   │   │   └── exam_service.py          # [Phase 6] Quiz generation, grading & mastery tracking
│   │   └── api/
│   │       ├── dependencies.py          # [Phase 1] Request-scoped dependency accessors
│   │       └── routes/
│   │           ├── health.py            # [Phase 1] GET /api/health
│   │           ├── documents.py         # [Phase 1] Upload, list, detail, delete
│   │           ├── lessons.py           # [Phase 2] Generate & fetch lesson plans
│   │           ├── tutor.py             # [Phase 3] Interactive tutoring session turns
│   │           ├── lectures.py          # [Phase 5] Lecture scripts & synthesized audio
│   │           └── exams.py             # [Phase 6] Quizzes, revision notes & progress
│   └── tests/
│       ├── conftest.py                  # [Phase 1] Isolated temp SQLite/storage & synthetic PDFs
│       ├── test_pdf_extractor.py        # [Phase 1] Extraction & malformed PDF unit tests
│       └── test_documents_api.py        # [Phase 1] Upload/CRUD API integration tests
└── frontend/
    ├── index.html
    ├── package.json
    ├── tsconfig.json
    ├── vite.config.ts                   # [Phase 1] Tailwind v4 + /api proxy
    └── src/
        ├── main.tsx
        ├── index.css                    # [Phase 1] Tailwind theme & editorial typography
        ├── App.tsx                      # [Phase 1] Workspace shell
        ├── types/
        │   └── document.ts              # [Phase 1] Typed API DTOs
        ├── api/
        │   └── documents.ts             # [Phase 1] REST client
        └── components/
            ├── TopBar.tsx               # [Phase 1] Brand + live backend/SQLite pill
            ├── UploadPanel.tsx          # [Phase 1] Drag/drop & file-picker PDF upload
            ├── DocumentLibrary.tsx      # [Phase 1] Persisted SQLite document list
            ├── DocumentOverview.tsx     # [Phase 1] Metadata, stats & scanned-PDF warnings
            ├── SectionOutline.tsx       # [Phase 1] Clickable heading tree with page spans
            ├── PageTextExplorer.tsx     # [Phase 1] Paginated full-text viewer & search
            ├── LessonPlanner/           # [Phase 2] Lesson curriculum & topic sequencer
            ├── InteractiveTutor/        # [Phase 3] Step-by-step Q&A, hints & mastery state
            ├── Whiteboard/              # [Phase 4] tldraw canvas + KaTeX + Plotly renderer
            ├── LecturePlayer/           # [Phase 5] Audio narration synced with board timeline
            └── ExamPrep/                # [Phase 6] Quizzes, revision notes & progress view
```

---

## 3. SQLite Database Schema

### Phase 1 Tables (Implemented)
- **`documents`**: `id` (PK), `filename`, `stored_path`, `file_size_bytes`, `sha256`, `title`, `author`, `subject`, `creator`, `page_count`, `extracted_characters`, `has_selectable_text`, `heading_source` (`toc | typography | none`), `created_at`
- **`document_pages`**: `id` (PK), `document_id` (FK → `documents.id` `ON DELETE CASCADE`), `page_number` (1-indexed), `text`, `char_count`, `word_count`, `UNIQUE(document_id, page_number)`
- **`document_sections`**: `id` (PK), `document_id` (FK → `documents.id` `ON DELETE CASCADE`), `order_index`, `title`, `level`, `page_start`, `page_end`, `source` (`toc | typography`), `excerpt`

### Phase 2–6 Tables (Planned)
- **`lesson_plans`** (`id`, `document_id` FK, `title`, `overview`, `provider`, `model`, `created_at`)
- **`lesson_topics`** (`id`, `lesson_plan_id` FK, `parent_topic_id` nullable FK, `section_id` nullable FK, `order_index`, `title`, `summary`, `learning_objectives_json`, `page_start`, `page_end`)
- **`teaching_steps`** (`id`, `topic_id` FK, `step_index`, `step_type`, `explanation_md`, `question_prompt`, `expected_concepts_json`, `page_refs_json`, `whiteboard_instructions_json`)
- **`tutor_sessions`** (`id`, `document_id` FK, `topic_id` FK, `current_step_index`, `mastery_level`, `created_at`, `updated_at`)
- **`tutor_messages`** (`id`, `session_id` FK, `role`, `content`, `hint_level`, `is_correct`, `page_refs_json`, `created_at`)
- **`whiteboard_scenes`** (`id`, `topic_id` FK, `step_id` nullable FK, `tldraw_snapshot_json`, `katex_blocks_json`, `plotly_specs_json`, `timeline_json`)
- **`lectures`** (`id`, `topic_id` FK, `title`, `provider`, `voice`, `total_duration_ms`, `created_at`)
- **`lecture_segments`** (`id`, `lecture_id` FK, `segment_index`, `narration_text`, `audio_path`, `start_ms`, `end_ms`, `board_cues_json`, `page_refs_json`)
- **`quizzes`** (`id`, `document_id` FK, `topic_id` nullable FK, `title`, `created_at`)
- **`quiz_questions`** (`id`, `quiz_id` FK, `question_index`, `question_type`, `prompt`, `options_json`, `answer_key`, `explanation`, `page_refs_json`)
- **`quiz_attempts`** (`id`, `quiz_id` FK, `answers_json`, `score_pct`, `completed_at`)
- **`revision_notes`** (`id`, `document_id` FK, `topic_id` FK, `markdown_body`, `key_formulas_json`, `page_refs_json`, `created_at`)
- **`topic_progress`** (`id`, `document_id` FK, `topic_id` FK, `lesson_completed`, `tutor_mastery_pct`, `best_quiz_pct`, `updated_at`)

---

## 4. Phased Implementation Plan

1. **Phase 1 — Foundation, PDF Upload & Extraction (Current)**: Modular FastAPI + SQLite + PyMuPDF text/metadata/heading extraction + React/Tailwind Document Explorer + automated test suite.
2. **Phase 2 — AI Provider Abstraction & AI Lesson Planner**: Implement `AIProvider` + `GeminiProvider`, Pydantic validation of structured topic sequences with verified page spans, and Lesson Plan UI.
3. **Phase 3 — Interactive Teacher**: Stepwise concept explanation, comprehension checks, student answer evaluation, progressive hints, and adaptive explanation state persisted in SQLite.
4. **Phase 4 — Interactive Whiteboard**: Validated whiteboard instruction schema rendered onto `tldraw` canvas alongside `KaTeX` equations, `Plotly` charts, and animated step transitions.
5. **Phase 5 — Lecture Mode**: Script generation, replaceable `TTSProvider` audio synthesis, and synchronized audio-to-whiteboard timeline playback.
6. **Phase 6 — Exam Preparation & Mastery Tracking**: Page-referenced quiz generation, grading, revision notes synthesis, and per-topic progress analytics.
