# 20-Day Interactive AI Classroom Roadmap (Built on Existing Baseline)

> Realistic incremental roadmap upgrading AI Learning Studio (`commit 8138f4b`, already equipped with FastAPI, SQLite 47-table store, Gemini/Edge-TTS providers, PDF evidence grounding, KaTeX, SVG whiteboard, quiz engine, and ownership isolation) into a full OpenMAIC-inspired Interactive AI Classroom — **without rebuilding from scratch**.

---

## Phase 1: Foundation, Audit, Scene Contract & Outline Engine (Days 1–5)

### Day 1 — Architecture Audit, OpenMAIC Study, Typed Scene Contract & Vertical Slice *(This Milestone)*
- Audit live codebase, SQLite schema, dependencies, and OpenMAIC patterns (`PRODUCT_VISION.md`, `EXISTING_ARCHITECTURE_AUDIT.md`, `OPENMAIC_ARCHITECTURE_STUDY.md`, `ARCHITECTURE_GAP_ANALYSIS.md`).
- Finalize `ClassroomScene` v1.0 schema (`backend/app/models/classroom_scene.py`, `docs/CLASSROOM_SCENE_SCHEMA.md`, `frontend/src/types/classroomScene.ts`) + 4 verified JSON examples + Pydantic & safe AST validation tests.
- Ship controlled React `ClassroomSceneRenderer.tsx` vertical slice + Vitest interactive simulation/quiz/whiteboard/slide tests.

### Day 2 — Classroom Deck Persistence & Background `GenerationRun` State Machine
- Add SQLite tables (`classroom_decks`, `classroom_scenes`, `classroom_generation_runs`, `generation_run_events`) cleanly without touching existing lesson/lecture tables.
- Implement FastAPI async worker + SSE event endpoint (`POST /api/classroom-runs`, `GET /api/classroom-runs/{id}/events`) with `preparing -> outlining -> awaiting_outline_confirmation -> generating -> paused/completed` lifecycle.

### Day 3 — Interactive Outline Review & Pedagogical Preferences UI
- Add `hold-outline`, `confirm-outline`, scene reordering, scene-type toggle (e.g., insert simulation / classmate discussion), depth selector, and voice picker in Frontend before committing full scene & TTS generation.

### Day 4 — Structural PDF Extraction Upgrade (Tables, Cropped Diagrams & OCR Fallback)
- Upgrade `pdf_extractor.py` to extract structured PDF tables (`page.find_tables()`), crop embedded figure/circuit/graph regions as indexed visual assets paired with nearby caption text, and wire clean OCR fallback for `needs_ocr` pages.

### Day 5 — Scene Compiler Service (Knowledge Graph -> Typed `ClassroomDeck`)
- Build `ClassroomSceneGenerator` reusing `document_understanding.py`, `curriculum_planner.py`, and `whiteboard_service.py` to compile grounded `lecture_slide`, `whiteboard_explanation`, `derivation`, `diagram`, and `quiz` scenes using chunked Gemini structured calls + strict `SourceReference` checks.

---

## Phase 2: Synchronized Classroom Stage, Simulations & Multi-Agent Interaction (Days 6–12)

### Day 6 — Parametric Simulation Generator & Domain Templates
- Implement backend generators + validators for `InteractiveSimulationContent` (`circuit_operating_point`, `step_response`, `parametric_curve`, `harmonic_wave`) bound strictly to `safe_math_expr` parametric expressions.
- Add domain-specific interactive visual labs (e.g., live DC load-line Q-point shift overlay on circuit diagrams, RC charge/discharge waveform, damped oscillator / function tangent explorer).

### Day 7 — Unified Classroom Stage Container & Deck Adapter
- Introduce a `Classroom Stage` mode inside `ClassroomView.tsx` that plays a `ClassroomDeck` end-to-end while keeping `TeachingWhiteboard`, `LecturePlayer`, and `QuizWorkspace` seamlessly accessible via fallback or direct tabs.
- Adapt existing Day 13 `Lecture` + Day 15 `TeachingTimeline` payloads into `ClassroomScene` views so existing persisted BJT lessons play inside the new stage cleanly.

### Day 8 — Live Action Choreography & Spotlight/Laser Canvas Layer
- Extend `WhiteboardCanvas.tsx` and `VisualComponentRenderer.tsx` with non-blocking `spotlight` dimming and timed `laser` focal highlights driven by `TeachingCue` / `SpotlightFocusCue` timestamps.

### Day 9 — Multi-Persona Teacher & Classmate Roster (`Teacher + Curious/Skeptic Peers`)
- Add configurable classroom personas (including optional generated subject-tailored teacher + classmate roles) persisting in deck config and linked to `TTSProvider` distinct voices where supported.

### Day 10 — Multi-Agent Classroom Director & Conversational Interruption
- Upgrade `conversation_service.py` + `grounded_qa.py` with a Director loop (`call_persona`, transient active-scene/simulation-slider state injection, `cue_user` prompt back to the student) so students can hit **Raise Hand / Interrupt** mid-lecture, ask about live slider values or highlighted equations, hear multi-persona replies, and resume audio seamlessly.

### Day 11 — Embedded Classmate Discussions & Worked-Example Stepping
- Implement generative + choreographed `discussion` and `worked_example` scenes with sequential reveal of steps, formulas, and peer misconception challenges.

### Day 12 — Cropped PDF Figure Integration inside Slides & Whiteboard Scenes
- Allow `DiagramSceneContent` and `SlideSceneContent` to display verified cropped figures from the source PDF side-by-side with KaTeX annotations and direct source-page jump buttons.

---

## Phase 3: PBL Activities, Adaptive Mastery, Export & Production Polish (Days 13–20)

### Day 13 — Project-Based Learning (`project_activity`) Scene Runtime
- Build milestone-based guided mini-project scenes (`milestones[]`, hint reveals, rubric evaluation against PDF concepts, persona mentor feedback).

### Day 14 — Inline Formative Checkpoints -> Longitudinal Mastery Analytics
- Bridge scene-level `quiz` checkpoints with `quiz_service.py` attempts and topic mastery tracking so struggle concepts trigger targeted remediation scenes ("Revisit Derivation" / "Open Simpler Walkthrough").

### Day 15 — Unified Audio Pre-Warming, Caching & Graceful Fallback
- Streamline `edge_tts_provider.py` + browser SpeechSynthesis fallback across multi-persona `NarrationScriptSpec` beats without blocking classroom entry.

### Day 16 — Classroom Deck Editor (Learner & Instructor Customization)
- Enable editing scene titles, reordering deck scenes, adding custom notes/prompts per scene, and regenerating a single scene without regenerating the entire deck.

### Day 17 — Study Packet & Portable Classroom Export
- Add safe server exporters for Markdown + printable/KaTeX study notes, scene outlines, and portable `ClassroomDeck` JSON archives (strictly scoped by `AccessControlService`).

### Day 18 — Responsive Split-Stage Polish & Accessibility Audit
- Full keyboard navigation (`Space` play/pause, arrow scene navigation, `H` hand-raise), reduced-motion compliance, screen-reader landmarks across Desktop (1440px), Laptop (1280px), Tablet (768px), and Mobile (390px).

### Day 19 — End-to-End Performance, Provider Cost Guardrails & Chaos Testing
- Optimize SSE reconnects, SQLite query indices, rate limiting across run endpoints, malformed PDF/timeout fault injection tests, and zero-leakage security verification.

### Day 20 — Full Integration Suite, Real-PDF Live Verification & Release Readiness
- Run full pytest + Vitest + Playwright/Chromium real-document classroom walkthrough (`Upload PDF -> Outline Hold/Confirm -> Play Slide/Whiteboard/Simulation/Quiz Deck -> Interrupt Multi-Persona Tutor -> Export Study Notes`), update release verification record, and tag release.
