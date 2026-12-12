# Existing Architecture Audit — AI Learning Studio (Days 1–20 Baseline)

> Audited directly from live repository sources on branch `main` at commit `8138f4b` (`Day 20: Final Integration, Testing and Release`), plus live read-only inspection of `backend/storage/learning_studio.db`.

---

## 1. Repository Overview & Technology Reality Check

| Layer | Technologies Actually Installed & Used | Location |
|---|---|---|
| **Backend Runtime** | Python `.venv`, FastAPI (`>=0.115`), Uvicorn (`>=0.30`), Pydantic v2 (`pydantic-settings >=2.4`) | `backend/app/`, `backend/requirements.txt` |
| **Database** | SQLite (`backend/storage/learning_studio.db`, WAL mode, 47 persisted tables) | `backend/app/db/` |
| **PDF Engine** | PyMuPDF (`pymupdf >=1.24`) | `backend/app/services/pdf_extractor.py` |
| **AI & Speech Providers** | Google Gen AI SDK (`google-genai >=1.0`), `edge-tts >=7.4.0`, optional Windows SAPI fallback | `backend/app/providers/` |
| **Frontend Runtime** | React `18.3.1`, TypeScript `5.6.3`, Vite `5.4.11`, Tailwind CSS `@tailwindcss/vite 4.3.5` | `frontend/package.json` |
| **Math & UI Rendering** | KaTeX `0.19.1` (`trust: false`), Lucide React `1.89.0`, custom SVG renderers + custom AST math parser (`safeMathExpr.ts`) | `frontend/src/components/` |
| **Test Runners** | `pytest` (`backend/tests/`, 21 test files), `vitest` + `@testing-library/react` + `jsdom` (`frontend/src/`, 19 test files) | `backend/tests/`, `frontend/src/*.test.tsx` |

*Audit Correction Note*: The original Day 0 brainstorming prompt mentioned `tldraw` and `plotly`, neither of which is installed in `frontend/package.json`. Days 10–12 deliberately replaced heavy canvas/chart libraries with custom deterministic SVG components (`WhiteboardCanvas.tsx`, `MathPlotRenderer.tsx`, `CircuitDiagramRenderer.tsx`, `FlowchartRenderer.tsx`, `ConceptMapRenderer.tsx`) paired with `safeMathExpr.ts` and `KaTeX`.

---

## 2. Backend Module Inventory (`backend/app/`)

### A. Entry Point, Middleware & Security (`main.py` — 317 lines, `core/`)
- `main.py`: Lifespan DB initialization (`init_db`), baseline health startup, middleware stack:
  - Security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, conditional CSP).
  - CORS allowlist driven by `Settings`.
  - JSON request body size cap middleware.
  - Safe access-logging middleware redacting secrets.
- `core/config.py` (126 lines): Centralized `Settings` for Gemini model fallback chains, timeouts (`AI_TIMEOUT_SECONDS`), TTS provider config, upload size caps, auth settings (`AUTH_REQUIRED`, secret signing), and rate limits.
- `core/exceptions.py` (539 lines): Structured HTTP error hierarchy (`AppError`, `DocumentNotFoundError`, `InvalidDocumentError`, `AIProviderError`, `AIInvalidResponseError`, etc.) with standardized `{detail, code}` error envelopes.
- `core/security.py` (116 lines): Password hashing (PBKDF2/scrypt/HMAC helpers) and signed bearer session tokens.

### B. API Routes (`backend/app/api/routes/` — 14 routers + `dependencies.py`)
1. `health.py` (117 lines) — Liveness/readiness & dependency checks.
2. `auth.py` (144 lines) — Registration, login, logout, current-user check, optional single-user local bypass when `AUTH_REQUIRED=false`.
3. `documents.py` (168 lines) — PDF upload (streaming with signature + PyMuPDF check), list, detail, deletion, page inspection.
4. `knowledge.py` (144 lines) — Trigger & read batched document understanding (`POST/GET /documents/{id}/understand`, topic details, graph).
5. `lessons.py` (69 lines) — Legacy/Day 1 lesson plan generation (`POST /lessons/generate`, `GET /lessons/{id}`, document lessons).
6. `curricula.py` (115 lines) — Prerequisite-aware curriculum generation & retrieval.
7. `ai.py` (70 lines) — `GET /api/ai/status`, `GET /api/ai/context`, stateless `POST /api/ai/ask`.
8. `conversations.py` (111 lines) — Persistent multi-turn tutor threads, rename, delete, mode selection, retry.
9. `whiteboard.py` (83 lines) — Progressive whiteboard scene retrieval/generation.
10. `lectures.py` (119 lines) — Sectioned lecture generation, listing, regeneration, progress persistence.
11. `audio.py` (208 lines) — Segment TTS generation, job status, HTTP Range streaming, voice catalog.
12. `timelines.py` (98 lines) — Synchronized `TeachingTimeline` generation & sync progress state.
13. `quizzes.py` (147 lines) — Quiz generation, attempt lifecycle (`start`, `save_answer`, `submit`, `retry`), grading breakdown.
14. `study_records.py` (155 lines) — Saved lessons (bookmarks), personal lesson notes CRUD, and lesson history.
- `dependencies.py` (313 lines): Centralized DI factories + token-bucket rate limiters + `AccessControlService` enforcement.

### C. Provider Abstraction (`backend/app/providers/`)
- `base.py` (140 lines): Abstract `AIProvider` (`generate_text`, `generate_structured`, `health_check`).
- `gemini.py` (478 lines): `GeminiProvider` with exponential backoff + jitter, `Retry-After` handling, model fallback cascade, temporary model cooldown, `max_output_tokens` explicit budgeting, structured JSON output, and error classification (`auth`, `rate_limit`, `unavailable`, `timeout`, `max_tokens`).
- `registry.py` (48 lines): Provider instantiation/lookup.
- `tts_base.py` (113 lines), `tts_registry.py` (78 lines): Provider-independent `TTSProvider` interface + `TTSBoundaryEvent`.
- `edge_tts_provider.py` (331 lines): Primary neural TTS (`edge_tts`) with real sentence boundary timestamps (`WordBoundary`/`SentenceBoundary` or documented approximation fallback).
- `windows_sapi_tts.py` (197 lines) & `gemini_tts_provider.py` (98 lines): Local SAPI offline fallback & experimental Gemini audio adapter.

### D. Core Services (`backend/app/services/` — 20 modules)
- **Extraction & Evidence**: `pdf_extractor.py` (480 lines), `document_service.py` (356 lines), `evidence_indexer.py` (247 lines), `document_context.py` (1345 lines — hybrid lexical/symbol/curriculum-aware evidence ranking).
- **Understanding & Planning**: `document_understanding.py` (1026 lines — 7-page / 9500-char batched checkpointing + DAG validation), `lesson_planner.py` (733 lines — staged chunked generation), `curriculum_planner.py` (823 lines — topological sort over topic DAG + AI lesson grouping).
- **Tutoring & Explanation**: `grounded_qa.py` (1154 lines — 4 teaching modes + claim/evidence citation check), `conversation_service.py` (396 lines).
- **Classroom Media & Visuals**: `whiteboard_service.py` (1258 lines), `visual_builders.py` (537 lines), `safe_math_expr.py` (265 lines — recursive-descent AST evaluator, no `eval`), `lecture_generator.py` (1663 lines), `narration_builder.py` (480 lines — LaTeX-to-spoken-English converter), `audio_service.py` (545 lines), `sync_timeline_service.py` (831 lines).
- **Assessment & Records**: `quiz_service.py` (1993 lines — 9 question types, deterministic + AI grading, zero answer leakage via `PublicQuizQuestionView`), `study_records_service.py` (157 lines), `access_service.py` (197 lines), `auth_service.py` (129 lines).

---

## 3. Database Schema & Persisted Data Audit (`learning_studio.db`)

Live inspection verified **47 SQLite tables** passing integrity checks, populated with verified real data from `BJT_Biasing_Problems.pdf` (plus sample secondary upload):

| Domain | Tables (Verified Live Row Counts) |
|---|---|
| **Auth & Ownership** | `users` (0), `user_sessions` (0) |
| **Documents & Evidence** | `documents` (2), `document_pages` (81), `document_sections` (51), `document_evidence_index_state` (2), `document_evidence_units` (882) |
| **Knowledge Graph** | `document_understandings` (1), `understanding_jobs` (1), `knowledge_chapters` (12), `knowledge_topics` (29), `knowledge_concepts` (39), `knowledge_equations` (20), `knowledge_variables` (76), `topic_dependencies` (14) |
| **Lessons & Curricula** | `lesson_plans` (1), `lesson_topics` (5), `lesson_checkpoints` (19), `lesson_generation_jobs` (2), `curricula` (1), `curriculum_jobs` (1), `curriculum_lessons` (7), `curriculum_lesson_topics` (29), `curriculum_lesson_concepts` (39), `curriculum_lesson_equations` (20) |
| **Tutor & Whiteboard** | `conversations` (2), `conversation_messages` (2), `whiteboard_scenes` (2) |
| **Lectures, Audio & Sync** | `lectures` (2), `lecture_sections` (7), `lecture_segments` (30), `lecture_progress` (1), `audio_assets` (26), `audio_generation_jobs` (1), `teaching_timelines` (30), `teaching_cues` (195), `timeline_generation_jobs` (3), `lecture_sync_progress` (1) |
| **Quizzes & Study Records** | `quizzes` (1), `quiz_questions` (5), `quiz_attempts` (5), `quiz_answers` (13), `quiz_generation_jobs` (0), `saved_lessons` (1), `lesson_notes` (1), `lesson_history` (1) |

---

## 4. Frontend Module Inventory (`frontend/src/`)

- **App Shell & Entry**: `App.tsx` (1150 lines — routes Home, Library, Classroom, Auth), `ClassroomNav.tsx` (264), `HomeView.tsx` (387), `QuestionComposer.tsx` (255), `LibraryView.tsx` (414), `UploadPanel.tsx` (345), `AuthPanel.tsx` (240).
- **Classroom Workspace**: `ClassroomView.tsx` (1423 lines) hosts 6 top-level classroom sub-tabs (`whiteboard`, `lecture`, `quiz`, `curriculum`, `knowledge`, `source`) alongside docked `TutorPanel.tsx` (1529 lines) and `LessonNotesPanel.tsx` (492 lines).
- **Whiteboard & Visual Engine**: `TeachingWhiteboard.tsx` (867), `WhiteboardCanvas.tsx` (770), `whiteboardSceneReducer.ts` (452), `whiteboardSteps.ts` (408), `VisualComponentRenderer.tsx` (138), `CircuitDiagramRenderer.tsx` (439), `MathPlotRenderer.tsx` (519), `FlowchartRenderer.tsx` (274), `ConceptMapRenderer.tsx` (270), `ComparisonIllustrationRenderer.tsx` (119), `safeMathExpr.ts` (314).
- **Math Typography**: `MathRenderer.tsx` (163 — `katex` wrapper with `trust: false`), `mathUtils.ts` (354), `RichMathText.tsx` (62).
- **Lecture, Audio & Timeline Sync**: `LecturePlayer.tsx` (1709), `LectureSegmentView.tsx` (681), `LectureAudioBar.tsx` (508), `LectureCheckpointCard.tsx` (249), `timelineSyncReducer.ts` (158).
- **Knowledge & Assessment**: `KnowledgeExplorer.tsx` (812), `CurriculumPanel.tsx` (618), `QuizWorkspace.tsx` (355), `QuizHubView.tsx` (736), `QuizPlayerView.tsx` (890), `QuizResultsReviewView.tsx` (532), `LibraryStudyRecordsSection.tsx` (497).

---

## 5. Honest Assessment: Verified Strengths vs. Architectural Bottlenecks

### What Already Works Well
1. **End-to-End Source Grounding**: Paragraph-level `evidence_units` (882 indexed spans in live DB) with hybrid citation verification ensures answers point to real pages and snippets.
2. **Safety by Construction**: Both backend (`assert_safe_latex`, `assert_safe_text`, `safe_math_expr.py`) and frontend (`MathRenderer` with `trust: false`, typed SVG primitives, `safeMathExpr.ts`) prevent arbitrary script or HTML execution.
3. **Production Hardening (Day 19–20)**: Ownership checks (`AccessControlService`), request-size caps, rate limiters, backup utility (`backup.py`), and Gemini retry/fallback resilience are already implemented and tested.

### Verified Limitations & Bottlenecks
1. **Fragmented Teaching Entities Instead of a Unified Scene Runtime**:
   - Four separate content representations (`LessonPlan`/`LessonTopic`, `CurriculumLesson`, `Lecture`/`LectureSegment`, `WhiteboardSceneSequence`) sit across separate Classroom tabs (`whiteboard`, `lecture`, `quiz`, `curriculum`, `knowledge`, `source`).
   - A student cannot press Play on one unified lesson that smoothly transitions from an overview slide -> progressive whiteboard derivation -> interactive circuit simulation -> teacher/classmate debate -> checkpoint quiz.
2. **Blocking Synchronous Generation Endpoints**:
   - While job tracking tables exist (`understanding_jobs`, `curriculum_jobs`, `lesson_generation_jobs`, `audio_generation_jobs`, `timeline_generation_jobs`), heavy endpoints like `understand`, `curriculum`, `lectures/generate`, and `quizzes/generate` still execute inline within a single HTTP request lifecycle without SSE progress streaming or a user-confirmable outline review gate.
3. **Plain-Text PDF Extraction Only (`pdf_extractor.py`)**:
   - Inspecting `pdf_extractor.py` lines 420–455 confirms `page.get_text("text")`, embedded TOC headings, typography headings, and scanned-page `needs_ocr` detection are implemented — **but** structured PDF tables, cropped embedded PDF diagrams/figures, and actual OCR fallback execution are NOT yet implemented.
4. **No Interactive Simulation Runtime**:
   - `MathPlotPayload` and `CircuitDiagramPayload` render static mathematical specifications. Learners cannot vary circuit resistor ratios, RC time constants, or boundary inputs via live sliders to observe dynamic responses.
5. **Strict 1-on-1 Tutor Model**:
   - `conversation_service.py` models strictly two roles (`user`, `assistant`). There is no multi-agent teacher/classmate turn scheduler or structured discussion scene that triggers curiosity-driven peer prompts during lecture playback.
6. **Monolithic Frontend & Service Files**:
   - Several modules (`quiz_service.py`: 1993 lines, `lecture_generator.py`: 1663 lines, `LecturePlayer.tsx`: 1709 lines, `TutorPanel.tsx`: 1529 lines, `ClassroomView.tsx`: 1423 lines) carry high UI + business state density and will benefit from clean modular scene extraction rather than adding more conditional tabs inside them.
