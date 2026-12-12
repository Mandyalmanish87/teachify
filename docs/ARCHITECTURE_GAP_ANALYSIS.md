# Architecture Gap Analysis: Current Studio vs. Interactive AI Classroom

> Compares AI Learning Studio (`commit 8138f4b`, Days 1–20 baseline) against Ahaboard-style UX and `THU-MAIC/OpenMAIC` (`Stage`/`Scene`/`Action` + `GenerationRun` + Pi Director), proposing an incremental target architecture on our existing FastAPI + React + Vite + SQLite stack.

---

## 1. Side-by-Side Architecture Comparison

| Architectural Dimension | Current AI Learning Studio (`8138f4b`) | OpenMAIC / Ahaboard Reference | Target AI Classroom Architecture |
|---|---|---|---|
| **Primary Teaching Abstraction** | Split across `LessonPlan`, `CurriculumLesson`, `Lecture`, `WhiteboardSceneSequence`, and `Quiz` | Unified `Stage` containing ordered `Scene` (`slide`, `quiz`, `interactive`, `pbl`) + per-scene `Action[]` | **`ClassroomDeck` + ordered `ClassroomScene` v1.0** uniting slides, whiteboard, derivations, diagrams, simulations, discussions, quizzes, and projects |
| **Classroom Navigation & UX** | 6 separate sub-tabs in `ClassroomView.tsx` (`whiteboard`, `lecture`, `quiz`, `curriculum`, `knowledge`, `source`) | Continuous scene carousel/stage with overlaid synchronized whiteboard & tutor rail | Unified Scene Stage player with one-click jump/progress + collapsible side/drawer access to Knowledge Graph, Quiz Hub, Notes, and PDF Inspector |
| **Generation Lifecycle** | Synchronous blocking HTTP POST requests (`/understand`, `/curriculum`, `/lectures/generate`, `/quizzes/generate`) | Persistent `GenerationRun` state machine (`preparing → outlining → awaiting_outline_confirmation → generating → paused/completed`) + SSE events | SQLite-backed `classroom_generation_runs` + background async worker + SSE event log + editable outline confirmation before media generation |
| **Whiteboard & Choreography** | Frame-stepped `WhiteboardSceneSequence` + Day 15 `TeachingTimeline` (`reveal_derivation_step`, `highlight_equation`, `focus_component`) | `Action` verbs partitioned into non-blocking overlays (`spotlight`, `laser`) and blocking actions (`speech`, `wb_*`, `discussion`, `widget_*`) | Keep `WhiteboardSceneSequence` & `TeachingTimeline`, add explicit non-blocking `SpotlightFocusCue` overlays & playback cursor across any `ClassroomScene` |
| **Interactive Simulations** | Static `VisualComponentSpec` (`MathPlotPayload`, `CircuitDiagramPayload`, etc.) — no user sliders/live recalculation | Arbitrary self-contained HTML+JS rendered in keep-alive `InteractiveIframeHost` (`iframe.srcDoc`) | **Controlled Parametric Simulation Spec** (`InteractiveSimulationContent`) with validated sliders, presets, safe AST math (`safe_math_expr` / `safeMathExpr`), and React SVG labs — **zero raw HTML/JS execution** |
| **Tutor & Multi-Agent Dynamics** | Strict 1-on-1 `user` / `assistant` thread (`conversation_service.py`), aware of `WhiteboardContextSnapshot` | Director loop orchestrating `teacher` + AI `classmate` personas (`call_agent`, `read_scene`, `cue_user`) | Role-tagged `DiscussionTurn` + Teacher/Classmate Personas (`teacher`, `classmate_curious`, `classmate_skeptic`) triggered inline or via live hand-raise interruption |
| **PDF Ingestion Depth** | PyMuPDF `page.get_text("text")`, embedded TOC, typography headings, `needs_ocr` detection, 882 evidence spans | Material analysis extracts markdown + embedded material images with placement hints | Add PDF table parsing (`find_tables()`), cropped embedded figure extraction + caption association, and opt-in OCR path for `needs_ocr` pages |
| **Grounding & Citation Safety** | Strict `SourceReference` validation against DB pages + `evidence_units` + Day 11 KaTeX `trust: false` | Minimal inline source-page citations in generated scenes | **Mandatory PDF grounding retained everywhere**, separating verbatim PDF facts from supplementary derivations |

---

## 2. Deep-Dive on the Six Critical Gaps

### Gap 1: Unified Scene Abstraction vs. Disconnected Feature Tabs
- **Current State**: `ClassroomView.tsx` treats the whiteboard (`TeachingWhiteboard`), the lecture (`LecturePlayer`), and quizzes (`QuizWorkspace`) as separate worlds with independent fetch hooks, API shapes, and progress states. A student watching a lecture cannot smoothly advance to an interactive experiment on the next beat and then answer an inline misconception check within the same timeline.
- **Target Fix**: Introduce `ClassroomDeck` and `ClassroomScene` (`scene_type` discriminated union) as the canonical runtime contract. Existing `WhiteboardSceneSequence`, `VisualComponentSpec`, `SourceReference`, and `TeachingCue` plug directly inside `ClassroomScene` rather than being rewritten.

### Gap 2: Blocking Generation Endpoints vs. Resumable Outline-First Pipeline
- **Current State**: Large Gemini generations hold HTTP connections open (requiring 180s timeouts, fallback retries, and `MAX_TOKENS` recovery). If the student wants to drop two chapters or adjust emphasis before generating 8 segments + TTS audio, there is no pre-generation outline pause.
- **Target Fix**: Adopt OpenMAIC's `GenerationRun` lifecycle in FastAPI (`POST /api/classroom-runs`, `GET /api/classroom-runs/{id}/events` SSE, `POST /confirm-outline`, `POST /retry`), backed by SQLite state checkpoints and our existing `GeminiProvider` retry/fallback layer.

### Gap 3: Static Diagrams vs. Interactive Parameterized Laboratories
- **Current State**: `safe_math_expr.py` and `safeMathExpr.ts` only evaluate functions of a single independent variable `x`. BJT operating point shifts (varying $R_1, R_2, V_{CC}$) or $RC$ transient step responses ($v_C(t) = V_{\text{in}}(1 - e^{-t/RC})$) can only be drawn as fixed static plots.
- **Target Fix**: Extend our safe AST math engine to support bound named parameter dictionaries (`compile_safe_parametric_expression`) and render controlled interactive React simulation controls (sliders, discrete preset buttons, live SVG waveforms/load lines, computed metric gauges, and "Predict before sliding" prompts).

### Gap 4: Single-Turn Chatbot vs. Multi-Persona Classroom Interruption
- **Current State**: `TutorPanel.tsx` supports four helpful modes (`explain`, `hint`, `deep_dive`, `quiz_me`), yet lectures feel solitary and tutors do not proactively invoke contrasting viewpoints ("Wait — what happens if $R_E$ is removed?").
- **Target Fix**: Embed optional `DiscussionTurn[]` beats inside scenes and extend `TutorPanel` with a Director step that captures active `ClassroomScene` + slider/whiteboard state, coordinates brief teacher + AI-classmate replies, and resumes classroom audio cleanly afterward.

### Gap 5: Plain-Text PDF Extraction (`pdf_extractor.py`)
- **Current State**: `pdf_extractor.py` extracts page text (`get_text("text")`), TOC outlines, and typography headings accurately, and flags `needs_ocr` pages cleanly, **but** discards tables, graphical circuit figures, plots, and image-only PDFs.
- **Target Fix**: Enhance extraction incrementally: parse tables to structured markdown/records, crop high-value embedded raster/vector figure regions with bounding-box caption matching into local storage assets, and wire an explicit OCR adapter for `needs_ocr` pages.

### Gap 6: Classroom Export & Portable Artifacts
- **Current State**: Students can bookmark lessons and save personal notes, but cannot export a generated classroom deck, formula sheet, or study packet for offline revision.
- **Target Fix**: Add server-side Markdown/PDF study-packet & deck JSON exporters built cleanly from persisted `ClassroomDeck`, `KnowledgeEquation`, and `LessonNote` records.

---

## 3. Clean Target Architecture & Backward-Compatibility Boundary

```
                 ┌────────────────────────────────────────┐
                 │        React Classroom Runtime         │
                 │  HomeView • Library • KnowledgeExplorer │
                 │  ClassroomStage (ClassroomSceneRenderer)│
                 └───────────┬───────────────┬────────────┘
                             │ SSE / REST    │ Interactive Audio & Sync
                 ┌───────────▼───────────────▼────────────┐
                 │         FastAPI Backend Layer           │
                 │  Existing Days 1–20 APIs (Preserved)   │
                 │  + Classroom Runs, Scene Engine & Labs  │
                 └───────────┬───────────────┬────────────┘
                             │               │
         ┌───────────────────▼──┐        ┌───▼─────────────────────────┐
         │  Providers (Abstract) │        │  SQLite + Local Storage     │
         │  AIProvider (Gemini)  │        │  47 existing tables intact  │
         │  TTSProvider (Edge)   │        │  + generation_runs & decks  │
         └───────────────────────┘        └─────────────────────────────┘
```

### Preservation Contract
1. **Zero Destructive SQLite Changes**: Existing tables (`documents`, `document_pages`, `document_evidence_units`, `knowledge_*`, `curricula`, `lectures`, `teaching_timelines`, `quizzes`, `conversations`, `saved_lessons`, `lesson_notes`, `lesson_history`) remain intact with additive migrations only when later roadmap days introduce persisted scene decks and runs.
2. **Reuse Before Reinvent**: New `ClassroomScene` objects embed `SourceReference`, `WhiteboardSceneSequence`, `VisualComponentSpec`, and `QuizOption` directly.
3. **Hard Security Line**: Untrusted HTML/JS/SVG execution stays forbidden (`trust: false`, AST math evaluator only, Pydantic schema rejection of `<script>` / `<iframe>` / `javascript:` / `\\write18`).
