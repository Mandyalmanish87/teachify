# Changelog

All notable milestones implemented for **AI Learning Studio**.

## [0.2.0] - 2026-12-10

### Day 20 — Final Integration, QA, Performance & Release Documentation
- End-to-end verification across authenticated workspaces, PDF validation edge cases, live Gemini knowledge/curriculum/lecture/tutor/quiz generation, Edge Neural TTS audio synthesis/streaming, Quiz Practice & Assessment workflows, Saved Lessons/Notes/History, and SQLite hot backup/restore.
- Multi-viewport headless Chromium verification across `1440x900`, `1280x800`, `768x1024`, and `390x844`.
- Complete release documentation (`README.md`, `DEPLOYMENT.md`, `SECURITY.md`, `CHANGELOG.md`).

### Day 19 — Production Readiness, Security & Reliability
- Added `users` and `user_sessions` tables with salted `scrypt` password hashing (`hashlib.scrypt`), SHA-256 hashed opaque session tokens, `HttpOnly; SameSite=Lax` cookies (`Secure` over HTTPS / `X-Forwarded-Proto`), and `AUTH_REQUIRED` local-dev compatibility.
- Enforced centralized `AccessControlService` resource ownership across documents, knowledge graphs, curricula, lesson plans, whiteboard scenes, lectures, audio streams, timelines, conversations, quizzes, attempts, saved lessons, personal notes, and lesson history.
- Added sliding-window `InMemoryRateLimiter` protecting auth and expensive generation/upload routes (`429 Retry-After`), HTTP security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `Cache-Control: no-store` on `/api/auth`), non-multipart JSON body cap (`MAX_JSON_BODY_MB`), and generic `500` error masking.
- Added secret-redacting structured JSON logging (`app/core/logging.py`), `GET /api/ready` readiness telemetry separating core DB/storage from external AI/TTS availability, SQLite `PRAGMA busy_timeout = 10000` + WAL configuration, and online hot backup/restore CLI utilities (`scripts/backup_db.py`, `scripts/restore_db.py`).
- Added frontend authentication flow (`AuthPanel.tsx`, `api/auth.ts`, navbar account controls, `withCredentials` upload transport) and deployment templates (`deploy/`).

### Day 18 — Responsive UI Refinement & Optimization
- Configured Vite vendor bundle chunk splitting (`react-vendor`, `katex-vendor`, `icons-vendor`), cutting the entry JS bundle cleanly below Rollup size warning thresholds.
- Added global keyboard `:focus-visible` focus rings, mobile math horizontal scroll guards, and full `prefers-reduced-motion` support across CSS transitions and animations.
- Added keyboard `Escape` and backdrop dismissal, initial search autofocus, and mobile drawer sizing in `LessonNotesPanel`, plus KaTeX rendering for student follow-up prompts inside `TutorPanel`.

### Day 17 — Saved Lessons, Personal Notes & Lesson History
- Added persistent bookmarks (`saved_lessons`), per-lesson markdown/plain-text study notes with debounced autosave (`lesson_notes`), and deduplicated access history (`lesson_history`) supporting both Phase 2 lesson plans and Day 7 curriculum lessons.
- Integrated Classroom bookmark/notes triggers, Explore `Recently viewed` resume cards, and Library 4-tab workspace (`Documents & PDFs`, `Saved Lessons`, `Personal Notes`, `Lesson History`).

### Days 13–16 — Lecture Studio, Edge Neural TTS, Synchronized Whiteboard & Complete Quiz Engine
- **Day 16**: Full 9-question-type quiz engine (`single_choice`, `multiple_choice`, `true_false`, `short_answer`, `numerical` with unit conversion, `fill_blank`, `conceptual_reasoning`, `equation_interpretation`, `sequence_ordering`) with Practice instant check, Timed Confidential Assessment, deterministic grading + optional AI written evaluation, results review, retry filters, and Tutor handoff.
- **Day 15**: Synchronized `TeachingTimeline` engine coordinating audio sentence boundary / duration cues with progressive lecture highlights, whiteboard equations/visuals, checkpoint pauses, and Synchronized vs. Manual toggle.
- **Day 14**: Replaceable `TTSProvider` (`EdgeTTSProvider` + `WindowsSAPITTSProvider` fallback), math-aware narration builder, HTTP `206` byte-range MP3 streaming, and caching.
- **Day 13**: Structured multi-section `Lecture` generator with derivations, worked examples, visual demonstrations, checkpoints, and reading progress persistence.

### Days 6–12 — Knowledge Graph, Curriculum, Multi-Turn Tutor, Evidence & Visual Whiteboard
- **Days 10–12**: Progressive typed SVG `WhiteboardCanvas`, interactive student annotations, `KaTeX` math typesetting (`trust: false`), and domain visual renderers (math plots, circuits, flowcharts, concept maps, labeled diagrams).
- **Days 6–9**: Document understanding pipeline (`chapters`, `topics`, `concepts`, `equations`, prerequisite DAG), dependency-aware `Curriculum` planner, persistent multi-turn Tutor conversations with 4 teaching modes, and deterministic paragraph-level `evidence_units` source grounding.

### Days 1–5 — Foundation, Redesign, Secure Upload, Page-Aware Extraction & Grounded QA
- Streaming PDF upload validation (`%PDF-`, MIME/extension, size cap, PyMuPDF verification), persistent page/outline extraction, Ahaboard-inspired editorial classroom UI, hardened `GeminiProvider` with retries/fallbacks/cooldowns, and grounded QA (`POST /api/ai/ask`).
