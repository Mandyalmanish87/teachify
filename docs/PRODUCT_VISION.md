# AI Learning Studio — Product Vision & Target Experience

> **"Any PDF. Any subject. Your personal AI classroom."**
>
> Transform static textbooks, lecture notes, problem sets, and technical papers into structured, interactive, multi-sensory teaching experiences inspired by [Ahaboard.ai](https://ahaboard.ai/) and [THU-MAIC/OpenMAIC](https://github.com/THU-MAIC/OpenMAIC) — grounded strictly in the learner's uploaded source documents.

---

## 1. Core Thesis: Beyond Chatbots, Summaries, and Static Slides

Traditional AI study tools turn dense PDFs into passive summaries or stateless Q&A threads. **AI Learning Studio** is engineered around a fundamentally different premise: **teaching is progressive, visual, multimodal, and conversational.**

Our product combines six tightly coupled classroom capabilities inside one warm, editorial study workspace:

1. **Source-Grounded Personal AI Tutor** — Explains concepts step-by-step at the learner's chosen depth (`beginner` / `intuitive` / `exam_prep` / `rigorous`), answers interruptions naturally, and links every claim back to exact PDF pages and evidence passages.
2. **Animated Interactive Teaching Whiteboard** — Reveals derivations, circuit schematics, plots, flowcharts, and conceptual diagrams progressively rather than dumping walls of text at once.
3. **Structured Virtual Classroom Deck (`Scene` Runtime)** — Organizes teaching into a coherent multi-modal playlist uniting lecture slides, whiteboard derivations, interactive simulations, AI-classmate discussions, and embedded formative checkpoints.
4. **Synchronized Spoken Lecture System** — Synthesizes math-aware natural narration (`edge_tts` / extensible `TTSProvider`) paired with millisecond-level cue choreography (`TeachingTimeline`) that highlights formulas and diagram regions as the teacher speaks.
5. **Interactive Simulation Laboratory (Controlled & Safe)** — Lets students manipulate circuit resistances, physical constants, differential parameters, and boundary conditions through validated sliders, presets, and real-time graphs — **without** executing untrusted LLM-generated HTML or JavaScript.
6. **Adaptive Practice & Mastery Workspace** — Delivers formative inline checkpoints plus full post-lecture exams (`single_choice`, `multiple_choice`, `numerical`, `fill_blank`, `equation_interpretation`, `sequence_ordering`, `conceptual_reasoning`), misconception diagnostics, personal notes, and study history.

---

## 2. Target Workflow: From PDF Upload to Immersive Classroom

```
[1. Upload PDF / Learning Material]
        │
        ▼
[2. Multi-Layer Extraction]
   Pages (1-based) • Metadata • Embedded TOC & Typography Headings
   Evidence Units (882+ paragraph spans) • (Planned) Tables, Cropped Figures & OCR
        │
        ▼
[3. Document Knowledge Graph]
   DocumentOverview → Chapters → Topics → Concepts → Equations & Variables → Prerequisite DAG
        │
        ▼
[4. Curriculum & Pedagogical Planning]
   Topological Learning Sequence • Learning Objectives • Learner Preferences
   (Planned: User-confirmable Outline Hold/Edit before full scene generation)
        │
        ▼
[5. Typed Scene Deck Compilation (ClassroomScene v1.0)]
   lecture_slide • whiteboard_explanation • derivation • diagram
   interactive_simulation • discussion • quiz • project_activity
        │
        ▼
[6. Interactive Classroom Runtime]
   Unified Stage + Narration & Choreography + Live Hand-Raise Interruptions + PDF Inspector
```

### Non-Negotiable Grounding & Safety Principles
- **PDF as Source of Truth**: Every scene, equation, derivation, quiz item, and spoken explanation distinguishes verbatim/extracted document evidence (`SourceReference`: `document_id`, `page_number`, `section_id`, `evidence_id`, `quote_snippet`) from supplementary pedagogical elaboration. Unsupported facts trigger transparent insufficient-source warnings.
- **No Arbitrary LLM HTML/JS Execution**: Unlike OpenMAIC's `InteractiveIframeHost` (which injects generated `html` strings via iframe `srcDoc`), AI Learning Studio strictly validates all scenes through **Pydantic v2** on the backend and renders them through controlled React components (`KaTeX` with `trust: false`, `safeMathExpr` recursive-descent evaluator, SVG geometry primitives).

---

## 3. Target End-to-End User Journey & Day 1 UI/UX Design Specification

The interface preserves our existing warm paper editorial design aesthetic (`#fbf8f2` / `#fcfbf8` surfaces, `#1f241d` serif headings, `#2d3b31` pine accents, `#b85d38` terracotta highlights, monospace metadata tags).

### Screen 1: Home Dashboard (`HomeView.tsx`)
- **Primary Focus ("Question-First + Material-First Entry")**: Centered minimalist brand header, warm editorial headline (*"What would you like to master today?"*), natural-language goal composer (`QuestionComposer.tsx`), direct **Upload PDF** drop target, and subject quick-starts.
- **Continue Classroom**: Resume strip displaying active/saved lessons (`saved_lessons`, `lesson_history`, lecture resume position) with one-click deep re-entry into the exact paused scene/segment.
- **Library Preview**: Compact shelf of indexed PDFs showing readiness pills (Pages Indexed, Knowledge Graph Ready, Curriculum Count, Available Scenes).

### Screen 2: PDF Upload Flow (`UploadPanel.tsx` + `LibraryView.tsx`)
- **States**: Empty drag-and-drop -> Selected metadata/size preview -> Real HTTP upload progress -> Automatic page extraction & TOC/heading status summary.
- **Error Transparency**: Encrypted, empty, malformed, oversized, or zero-selectable-text PDFs surface clear remediation hints instead of silent failures.

### Screen 3: Document Explorer & Topic Selection (`KnowledgeExplorer.tsx` + `CurriculumPanel.tsx`)
- **Before Entering Classroom**: Students inspect what the AI understood:
  - Interactive Concept Map & Prerequisite DAG (`ConceptMapRenderer.tsx`).
  - Verified Table of Contents / detected chapters with page ranges.
  - Equation & Variable glossary rendered in crisp KaTeX.
  - Prerequisite-ordered Curriculum Lessons showing topic coverage %, estimated duration, and **One-Click Classroom Launch** or **Customize Plan**.

### Screen 4: Learning Preference & Generation Control *(Target Extension on Existing Preferences)*
- **Controls Before Generating**:
  - **Teaching Depth**: `Intuitive Overview`, `Balanced Course`, `Deep Mathematical Rigor`, `Exam Sprint`.
  - **Voice & Speed Profile**: Selectable neural voice (`TTSProvider`) + speech rate (`0.75x–1.5x`).
  - **Classroom Mode**: `Solo Tutor` vs `Multi-Persona Classroom` (Teacher + Curious Classmate + Pragmatic Peer).
  - **Interactive Lab Toggle**: Enable parametric interactive simulations where mathematical/circuit models apply.
  - **Outline Preview & Hold (OpenMAIC Pattern)**: Preview ordered scene outline and reorder/add/skip scenes before committing full media/TTS generation.

### Screen 5: Interactive Classroom Workspace (`ClassroomView.tsx` + Scene Stage)
- **Desktop Composition**:
  - **Top Utility Bar**: Breadcrumb (`Document -> Curriculum Lesson -> Scene 3 / 8`), Play/Pause synchronized timeline toggle, Mode switch (`Scene Stage`, `Tutor`, `Quiz`, `Notes`, `Source PDF`), Bookmark & Export actions.
  - **Primary Stage (Left/Center ~65% Desktop Width)**: Renders the active typed `ClassroomScene` inside a clean paper-canvas frame:
    - *Slide Scene*: Structured callouts, KaTeX equations, bullet hierarchy, key visual widget.
    - *Whiteboard Scene*: Progressive frame-by-frame SVG primitives (`WhiteboardCanvas`) with spotlight focus & laser indicator + step timeline scrubber.
    - *Interactive Simulation Scene*: Live sliders, discrete preset selector buttons, real-time SVG curve/gauge readout computed safely by `safeMathExpr`, and guided "Predict before you slide" question.
    - *Checkpoint / Quiz Scene*: Inline interactive question + hint reveal + immediate grounded feedback + misconception explanation.
  - **Docked Classroom Rail (Right ~35% Desktop / Bottom Sheet on Mobile)**:
    - *Live Narration Bar + Transcript Cue Highlighting*: Shows active spoken sentence & timing status (`exact` vs `estimated`).
    - *AI Tutor & Classmate Stream*: Hand-raise **Interrupt / Ask About This Board** sends active scene context (`WhiteboardContextSnapshot` / active simulation parameters) directly to `POST /api/conversations/{id}/messages`.
    - *Collapsible PDF Page Drawer*: Clicking any `p. X` badge opens the verified source page & highlighted evidence passage without losing classroom playback state.

### Screen 6: Library, Study Records & Exam Hub (`LibraryView.tsx`, `QuizHubView.tsx`, `LessonNotesPanel.tsx`)
- Dedicated workspace filters for **Study Materials**, **Saved Bookmarks**, **Recent Lesson History**, **Personal Lesson Notes**, and **Quiz Performance & Retry Weak/Wrong Questions**.

---

## 4. Component Reuse vs. New Architecture Mapping

| Capability Area | Existing Assets to **Preserve & Reuse** | New Additions Needed (Phased Days 1–20) |
|---|---|---|
| **Auth, Isolation & Security** | `AccessControlService`, `security.py`, `users`/`user_sessions`, `safe_math_expr.py`, `assert_safe_latex` | Per-scene ownership scoping reusing `AccessControlService` |
| **PDF Ingestion & Grounding** | `pdf_extractor.py`, `evidence_indexer.py`, `document_context.py`, `SourceRefList.tsx`, `PageTextExplorer.tsx` | Table extraction, cropped diagram extraction + figure caption linking, optional OCR fallback |
| **Knowledge & Curriculum** | `document_understanding.py`, `curriculum_planner.py`, `KnowledgeExplorer.tsx`, `CurriculumPanel.tsx` | Unified `GenerationRun` queue + SSE streaming + outline confirmation step |
| **Whiteboard & Visuals** | `TeachingWhiteboard.tsx`, `WhiteboardCanvas.tsx`, `VisualComponentRenderer.tsx`, `CircuitDiagramRenderer.tsx`, `MathPlotRenderer.tsx`, `FlowchartRenderer.tsx`, `ConceptMapRenderer.tsx`, `MathRenderer.tsx` | Parametric `InteractiveSimulationScene` widget wrapping `safeMathExpr` + live parameter controls + scene choreography spotlight overlay |
| **Lecture, Audio & Sync** | `LecturePlayer.tsx`, `LectureAudioBar.tsx`, `audio_service.py`, `edge_tts_provider.py`, `sync_timeline_service.py`, `timelineSyncReducer.ts` | Unified `ClassroomScene` playlist adapter uniting slides, whiteboard scenes, simulations, discussions & quizzes |
| **Tutor & Multi-Agent** | `grounded_qa.py`, `conversation_service.py`, `TutorPanel.tsx` | Multi-persona `DiscussionTurn` support (`teacher`, `classmate_curious`, `classmate_skeptic`) + live interruption resume |
| **Quizzes & Study Records** | `QuizHubView.tsx`, `QuizPlayerView.tsx`, `QuizResultsReviewView.tsx`, `quiz_service.py`, `LessonNotesPanel.tsx`, `LibraryStudyRecordsSection.tsx` | Embeddable `QuizSceneCard` reusing existing question/option/explanation semantics cleanly |
