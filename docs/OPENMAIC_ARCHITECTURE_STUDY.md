# OpenMAIC Architecture Study & Comparison (`THU-MAIC/OpenMAIC`)

> Grounded directly in inspection of `github.com/THU-MAIC/OpenMAIC` (`main` branch, `4,680` source blobs), including `package.json`, `AGENTS.md`, `packages/@openmaic/dsl/*`, `components/stage/scene-renderer.tsx`, `components/scene-renderers/*`, `components/whiteboard/whiteboard-canvas.tsx`, `lib/choreography/timeline.ts`, `lib/chat/pi/director-loop.ts`, `lib/chat/pi/README.md`, and `lib/server/generation/run/*`.

---

## 1. Repository & Monorepo Architecture

OpenMAIC is a Next.js App Router + TypeScript pnpm monorepo backed by PostgreSQL (`docker-compose.db.yml`), organizing shared lesson contracts and rendering engines into workspace packages:

- `@openmaic/dsl` (`packages/@openmaic/dsl/src/`): Zero-dependency core lesson contract (`stage.ts`, `slides.ts`, `interactive.ts`, `pbl.ts`, `action.ts`, `guards.ts`, `validate.ts`, `normalize.ts`), plus build-time JSON Schema generation (`scripts/gen-schema.mjs`).
- `@openmaic/renderer`: Pure slide/element rendering runtime.
- `@openmaic/generation`, `@openmaic/editor`, `@openmaic/importer`, `@openmaic/exporter` (`pptxgenjs` / standalone HTML export), `@openmaic/storage` (`pg`).

---

## 2. Scene & Lesson Skeleton Contract (`@openmaic/dsl/src/stage.ts`)

OpenMAIC separates **what a lesson looks like** from **how it plays back**:

1. **`Stage`**: Course-level container holding `id`, `name`, `languageDirective`, shared `whiteboard[]`, `videoManifest`, `agentIds`, and optional server-generated `generatedAgentConfigs` (including 3-layer `VoiceDesign` and bound `AgentVoiceConfig`).
2. **`Scene<TAction, TContent>`**: A strongly bound discriminated union keyed on `SceneType`:
   - `type: 'slide'` -> `SlideContent` (PPTist slide canvas + optional nested `whiteboards[]`)
   - `type: 'quiz'` -> `QuizContent` (`single | multiple | short_answer` questions with analysis & grading prompts)
   - `type: 'interactive'` -> `InteractiveContent` (`url` or full HTML document `html`, plus optional `widgetType`: `'simulation' | 'diagram' | 'code' | 'game' | 'visualization3d' | 'procedural-skill'` and `widgetConfig`)
   - `type: 'pbl'` -> `PBLContent` (Milestones, microtasks, markdown briefing docs, scenario characters with personas/opening lines, roles `user | instructor | evaluator | mentor | collaborator | simulator | system`)
3. **Unified Dispatcher (`components/stage/scene-renderer.tsx`)**: Dispatches solely on `scene.type` into dedicated specialized React renderers (`SlideRenderer`, `QuizRenderer`, `InteractiveRenderer`, `PBLRenderer`), rather than hardcoding mode tabs around separate data models.

---

## 3. Unified Playback Choreography (`@openmaic/dsl/src/action.ts` & `lib/choreography/timeline.ts`)

Every agent action during class playback uses one typed `Action` verb contract partitioned cleanly into two runtime execution classes:

- **Fire-and-Forget Overlays (`FIRE_AND_FORGET_ACTIONS`)**: `spotlight` (dim rest of slide around `elementId`) and `laser` (highlight target element briefly before auto-clearing at `EFFECT_AUTO_CLEAR_MS`). They run concurrently without blocking speech.
- **Blocking Synchronous Actions (`SYNC_ACTIONS`)**: Hold the `(sceneIndex, actionIndex)` cursor until completion:
  - `speech` (`text`, `audioId`, `voice`, `speed`)
  - Whiteboard mutations (`wb_open`, `wb_draw_text`, `wb_draw_shape`, `wb_draw_chart`, `wb_draw_latex`, `wb_draw_table`, `wb_draw_line`, `wb_draw_code`, `wb_edit_code`, `wb_delete`, `wb_clear`, `wb_close`)
  - `play_video`, `discussion` (multi-agent peer prompt), and `widget_highlight` / `widget_set_state` / `widget_annotation` / `widget_reveal`.
- **Wall-Clock Timeline Expansion (`resolveActionTimeline`)**: Converts index-domain actions into wall-clock milliseconds using real TTS durations (or `estimateSpeechDurationMs`) plus implicit `wb_open` transitions so live classroom playback and offline video/HTML export follow identical choreography.

---

## 4. Multi-Agent Director Runtime (`lib/chat/pi/director-loop.ts` & `lib/chat/pi/README.md`)

Rather than a flat user-to-assistant chatbox, OpenMAIC implements a **Pi Agent Director Loop** (`@earendil-works/pi-agent-core`):

- **Director & Child Agents**: A director LLM orchestrates teacher and AI classmate agents via explicit server tools:
  - `call_agent`: Delegates a speaking/board turn to a specific persona within a `maxNativeDelegations` budget (default 8).
  - `read_scene` & transient tail state: Before every model round, Director and Child independently read current board/scene state as a transient tail message (not polluted into long-term chat history), optionally accompanied by a single rendered board preview PNG when `RENDER_SERVICE_URL` and a vision model are active.
  - `cue_user` & `close_session`: Explicitly prompts the human student to respond or concludes the side discussion back to lecture flow.
  - Whiteboard visibility & mutation tools: Coordinated so AI explanations point at or draw directly on the active board (`elementId`).

---

## 5. Server-Side Generation Run Pipeline (`lib/server/generation/run/engine.ts` & `types.ts`)

OpenMAIC avoids long blocking HTTP calls through a persistent checkpointed state machine:

```
preparing (material analysis & images)
   │
   ▼
outlining (streaming scene outline items)
   │
   ▼
awaiting_outline_confirmation  ◄── supports 'wait' | 'countdown' (2.5s auto) | 'auto', plus hold/confirm APIs
   │
   ▼
generating (bounded concurrent scene content + sequential action scripts + server TTS narration + background media)
   │
   ├──► paused (step retries exhausted; resumable via POST /retry without losing finished scenes)
   ▼
completed  (or ended cleanly if course deleted mid-run)
```

Key operational patterns:
- **Lease-fenced commits**: Workers hold DB leases and checkpoint every step so server restarts or transient API errors never duplicate or corrupt partial generations.
- **SSE Event Stream (`GET /api/generation-runs/[id]/events`)**: Browsers reconnect idempotently to an ordered event log rather than relying on one fragile HTTP request.
- **Per-Owner Concurrency Limits**: Distinguishes active executing workers (`LIMITED_RUN_STATES`: `preparing`, `outlining`, `generating`) from paused/awaiting runs so outline confirmation doesn't exhaust quota.

---

## 6. Interactive Scenes & PBL Workbenches (`InteractiveIframeHost.tsx`)

OpenMAIC renders `interactive` scenes via an **iframe keep-alive pool (`InteractiveIframeHost.tsx`)**:
- `InteractiveContent.html` holds an entire self-contained HTML+CSS+JS micro-app rendered in `iframe.srcDoc`, kept alive across scene switches so interactive widget state isn't lost, communicating via `postMessage` observation & element-picking bridges (`__maicInteractive`).
- **Security Tradeoff**: Supporting arbitrary generated HTML documents requires complex CSP/origin/sandbox isolation and still makes strict citation verification, accessible keyboard navigation, unified typography, and deterministic validation very hard.

---

## 7. Adopt / Adapt / Reject Decision Matrix for AI Learning Studio

| OpenMAIC Mechanism | Decision | Architectural Rationale for AI Learning Studio |
|---|---|---|
| **Typed Discriminated `Scene` Union (`Stage` -> `Scene[]`)** | **ADOPT & ADAPT** | Unify slides, animated whiteboard, simulations, discussions, and quizzes into one ordered playlist while binding our `SourceReference` and `TeachingTimeline` fields directly into every scene. |
| **Server-Side `GenerationRun` State Machine + Outline Hold/Confirm + SSE** | **ADOPT** | Replaces our blocking FastAPI generation HTTP endpoints, dramatically improves Gemini latency UX, and lets students inspect/edit the AI's syllabus outline before full scene/TTS synthesis runs. |
| **Index-to-Timeline Action Choreography (`spotlight` / blocking `SYNC` actions)** | **ADOPT & EXTEND** | Complements our existing Day 15 `TeachingCue` (`reveal_derivation_step`, `focus_component`, `highlight_equation`) with explicit fire-and-forget laser/spotlight hints and whiteboard open/focus semantics. |
| **Multi-Agent Director (`teacher` + AI classmates + `cue_user` + transient board tail)** | **ADAPT** | Extend `TutorPanel` & `conversations` with persona-tagged `DiscussionTurn`s and board/simulation context snapshots (`WhiteboardContextSnapshot`), backed by FastAPI instead of Node Pi-agent runtime. |
| **Arbitrary LLM `<iframe srcDoc>` HTML/JS Execution (`InteractiveIframeHost`)** | **REJECT** | Violates our strict no-untrusted-HTML/JS security & accessibility invariant and breaks warm paper design consistency. **Replace with typed parametric Simulation Schemas** evaluated via `safe_math_expr.py` / `safeMathExpr.ts` + controlled React labs! |
| **Next.js + pnpm + PostgreSQL Rewrite** | **REJECT** | Our React + Vite + FastAPI + SQLite + PyMuPDF + KaTeX + `edge-tts` stack already covers 47 tables, auth isolation, PDF evidence indexing, and 75+ passing backend tests cleanly. Extend in place. |
| **PPTist Full-Featured Slide Clone (`PPTElement` editor)** | **SIMPLIFY / ADAPT** | Focus on clean editorial structured slide blocks (headings, KaTeX equations, key points, callouts, embedded `VisualComponentSpec`) rather than building a full PowerPoint clone. |
