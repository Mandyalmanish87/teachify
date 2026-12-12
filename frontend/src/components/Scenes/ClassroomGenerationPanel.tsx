import { useCallback, useEffect, useRef, useState } from 'react'
import {
  AlertCircle,
  ArrowDown,
  ArrowUp,
  CheckCircle2,
  Loader2,
  Pause,
  Play,
  RefreshCw,
  RotateCcw,
  Sparkles,
  Trash2,
  XCircle,
} from 'lucide-react'
import {
  cancelClassroomRun,
  confirmClassroomOutline,
  createClassroomRun,
  getClassroomDeck,
  getClassroomDeckScenes,
  getClassroomRun,
  listClassroomRunEvents,
  listClassroomRuns,
  pauseClassroomRun,
  resumeClassroomRun,
  subscribeClassroomRunStream,
} from '../../api/classroomRuns'
import { listDocuments } from '../../api/documents'
import type { ClassroomSceneType } from '../../types/classroomScene'
import type {
  ClassroomDeckDetailResponse,
  ClassroomDeckScenesResponse,
  ClassroomOutlineItem,
  ClassroomRunEvent,
  ClassroomRunResponse,
  ClassroomTargetDepth,
} from '../../types/classroomRun'
import type { DocumentSection, DocumentSummary } from '../../types/document'
import type { CitationInspectionTarget } from '../../types/qa'
import { ClassroomDeckStage } from './ClassroomDeckStage'

interface ClassroomGenerationPanelProps {
  initialDocumentId?: string
  documents?: DocumentSummary[]
  sections?: DocumentSection[]
  onInspectPage?: (pageNumber: number, target?: CitationInspectionTarget) => void
}

const SCENE_TYPE_OPTIONS: Array<{ value: ClassroomSceneType; label: string }> = [
  { value: 'lecture_slide', label: 'Lecture Slide' },
  { value: 'whiteboard_explanation', label: 'Whiteboard Walkthrough' },
  { value: 'derivation', label: 'Derivation' },
  { value: 'diagram', label: 'Diagram / Concept Map' },
  { value: 'interactive_simulation', label: 'Interactive Simulation' },
  { value: 'worked_example', label: 'Worked Example' },
  { value: 'discussion', label: 'Classmate Discussion' },
  { value: 'quiz', label: 'Formative Quiz' },
]

function statusBadgeStyle(status: string): string {
  if (status === 'completed') return 'border-[#b9d9bc] bg-[#eef7ee] text-[#1f4723]'
  if (status === 'failed') return 'border-[#e6c4b5] bg-[#fdf4ef] text-[#7a351c]'
  if (status === 'paused' || status === 'cancelled') return 'border-[#ded8ca] bg-[#f4efe4] text-[#5c5345]'
  if (status === 'awaiting_outline_confirmation') return 'border-[#e3d2b6] bg-[#faf3e6] text-[#7a4b19]'
  return 'border-[#c5d9c7] bg-[#eef3ee] text-[#2d3b31]'
}

function makeClientIdempotencyKey(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `ui_${crypto.randomUUID()}`
  }
  return `ui_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`
}

export function ClassroomGenerationPanel({
  initialDocumentId = '',
  documents: propDocuments,
  sections = [],
  onInspectPage,
}: ClassroomGenerationPanelProps) {
  const [docs, setDocs] = useState<DocumentSummary[]>(propDocuments ?? [])
  const [selectedDocId, setSelectedDocId] = useState(initialDocumentId)
  const [learningGoal, setLearningGoal] = useState('')
  const [targetDepth, setTargetDepth] = useState<ClassroomTargetDepth>('balanced')
  const [maxScenes, setMaxScenes] = useState(5)

  const [activeRun, setActiveRun] = useState<ClassroomRunResponse | null>(null)
  const [editableOutline, setEditableOutline] = useState<ClassroomOutlineItem[]>([])
  const [editableTitle, setEditableTitle] = useState('')
  const [events, setEvents] = useState<ClassroomRunEvent[]>([])
  const [streamState, setStreamState] = useState<'idle' | 'connected' | 'reconnecting' | 'closed' | 'auth_expired'>('idle')
  const [busyAction, setBusyAction] = useState<string>('')
  const [errorMsg, setErrorMsg] = useState('')

  const [loadedDeck, setLoadedDeck] = useState<ClassroomDeckDetailResponse | null>(null)
  const [loadedScenes, setLoadedScenes] = useState<ClassroomDeckScenesResponse | null>(null)
  const [viewingStage, setViewingStage] = useState(false)

  const submitKeyRef = useRef<string>(makeClientIdempotencyKey())
  const populatedOutlineRunRef = useRef<string>('')

  useEffect(() => {
    if (propDocuments && propDocuments.length > 0) {
      setDocs(propDocuments)
      if (!selectedDocId && initialDocumentId) setSelectedDocId(initialDocumentId)
      else if (!selectedDocId) setSelectedDocId(propDocuments[0].document_id)
      return
    }
    let cancelled = false
    void listDocuments()
      .then((loaded) => {
        if (cancelled) return
        setDocs(loaded)
        if (initialDocumentId) setSelectedDocId(initialDocumentId)
        else if (loaded[0]) setSelectedDocId(loaded[0].document_id)
      })
      .catch(() => {
        // Ignore if user hasn't opened library yet
      })
    return () => {
      cancelled = true
    }
  }, [propDocuments, initialDocumentId, selectedDocId])

  useEffect(() => {
    if (initialDocumentId) {
      setSelectedDocId(initialDocumentId)
    }
  }, [initialDocumentId])

  const loadDeckSnapshot = useCallback(async (deckId: string) => {
    try {
      const [deck, scenes] = await Promise.all([
        getClassroomDeck(deckId),
        getClassroomDeckScenes(deckId),
      ])
      setLoadedDeck(deck)
      setLoadedScenes(scenes)
    } catch {
      // Non-fatal if deck has no finalized scenes yet
    }
  }, [])

  // Restore latest persisted run cleanly on mount / document change (survives hard browser refresh!)
  const restoreRunsForDocument = useCallback(
    async (docId: string) => {
      if (!docId) return
      try {
        const runs = await listClassroomRuns(docId)
        const latest = runs[0] ?? null
        setActiveRun(latest)
        if (latest) {
          setEditableTitle(latest.deck_title)
          setEditableOutline(latest.outline)
          populatedOutlineRunRef.current =
            latest.status === 'awaiting_outline_confirmation' ? latest.id : ''
          const evRes = await listClassroomRunEvents(latest.id, 0)
          setEvents(evRes.events)
          if (latest.completed_scenes > 0 || latest.status === 'completed') {
            await loadDeckSnapshot(latest.deck_id)
          } else {
            setLoadedDeck(null)
            setLoadedScenes(null)
          }
        } else {
          setEvents([])
          setEditableOutline([])
          setLoadedDeck(null)
          setLoadedScenes(null)
        }
      } catch (err) {
        setErrorMsg(err instanceof Error ? err.message : 'Unable to load classroom runs.')
      }
    },
    [loadDeckSnapshot],
  )

  useEffect(() => {
    setViewingStage(false)
    if (selectedDocId) {
      void restoreRunsForDocument(selectedDocId)
    }
  }, [selectedDocId, restoreRunsForDocument])

  // Subscribe to SSE whenever activeRun is in non-terminal server execution state
  useEffect(() => {
    if (!activeRun) {
      setStreamState('idle')
      return
    }
    const nonTerminal =
      activeRun.status !== 'completed' &&
      activeRun.status !== 'failed' &&
      activeRun.status !== 'cancelled'
    if (!nonTerminal) {
      setStreamState('closed')
      return
    }

    const lastSeq = events.length > 0 ? events[events.length - 1].sequence_number : 0
    const unsubscribe = subscribeClassroomRunStream(activeRun.id, {
      initialAfterSeq: lastSeq,
      onConnectionChange: (st) => setStreamState(st),
      onEvent: (ev) => {
        setEvents((prev) => {
          if (prev.some((p) => p.sequence_number === ev.sequence_number)) return prev
          return [...prev, ev].sort((a, b) => a.sequence_number - b.sequence_number)
        })
        void getClassroomRun(activeRun.id)
          .then((fresh) => {
            if (!fresh || typeof fresh.status !== 'string') return
            setActiveRun(fresh)
            if (
              fresh.outline?.length > 0 &&
              fresh.status === 'awaiting_outline_confirmation' &&
              populatedOutlineRunRef.current !== fresh.id
            ) {
              populatedOutlineRunRef.current = fresh.id
              setEditableOutline(fresh.outline)
              setEditableTitle(fresh.deck_title)
            }
            if (fresh.status !== 'awaiting_outline_confirmation' && populatedOutlineRunRef.current === fresh.id) {
              populatedOutlineRunRef.current = ''
            }
            if (
              ev.event_type === 'scene_completed' ||
              ev.event_type === 'run_completed' ||
              fresh.status === 'completed'
            ) {
              void loadDeckSnapshot(fresh.deck_id)
            }
          })
          .catch(() => undefined)
      },
      onError: (err) => {
        setErrorMsg(err.message)
      },
    })

    return () => {
      unsubscribe()
    }
    // Re-bind only when run ID or lifecycle status shifts cleanly
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeRun?.id, activeRun?.status])

  async function handleStartRun() {
    if (!selectedDocId) {
      setErrorMsg('Please select an uploaded PDF document first.')
      return
    }
    setBusyAction('start')
    setErrorMsg('')
    try {
      const created = await createClassroomRun({
        document_id: selectedDocId,
        learning_goal: learningGoal.trim(),
        target_depth: targetDepth,
        max_scenes: maxScenes,
        idempotency_key: submitKeyRef.current,
      })
      submitKeyRef.current = makeClientIdempotencyKey()
      setActiveRun(created)
      setEditableOutline(created.outline)
      setEditableTitle(created.deck_title)
      setViewingStage(false)
      const evRes = await listClassroomRunEvents(created.id, 0)
      setEvents(evRes.events)
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to start classroom run.')
    } finally {
      setBusyAction('')
    }
  }

  async function handleConfirmOutline() {
    if (!activeRun || editableOutline.length === 0) return
    setBusyAction('confirm')
    setErrorMsg('')
    try {
      const normalized = editableOutline.map((item, idx) => ({ ...item, position: idx }))
      const confirmed = await confirmClassroomOutline(activeRun.id, {
        title: editableTitle.trim() || null,
        outline: normalized,
      })
      setActiveRun(confirmed)
      setEditableOutline(confirmed.outline)
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to confirm outline.')
    } finally {
      setBusyAction('')
    }
  }

  async function handlePause() {
    if (!activeRun) return
    setBusyAction('pause')
    setErrorMsg('')
    try {
      const next = await pauseClassroomRun(activeRun.id)
      setActiveRun(next)
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Unable to pause run.')
    } finally {
      setBusyAction('')
    }
  }

  async function handleResume() {
    if (!activeRun) return
    setBusyAction('resume')
    setErrorMsg('')
    try {
      const next = await resumeClassroomRun(activeRun.id)
      setActiveRun(next)
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Unable to resume run.')
    } finally {
      setBusyAction('')
    }
  }

  async function handleCancel() {
    if (!activeRun) return
    setBusyAction('cancel')
    setErrorMsg('')
    try {
      const next = await cancelClassroomRun(activeRun.id)
      setActiveRun(next)
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Unable to cancel run.')
    } finally {
      setBusyAction('')
    }
  }

  function updateOutlineItem(idx: number, patch: Partial<ClassroomOutlineItem>) {
    setEditableOutline((prev) => prev.map((it, i) => (i === idx ? { ...it, ...patch } : it)))
  }

  function moveOutlineItem(idx: number, delta: -1 | 1) {
    const target = idx + delta
    if (target < 0 || target >= editableOutline.length) return
    setEditableOutline((prev) => {
      const copy = [...prev]
      const temp = copy[idx]
      copy[idx] = copy[target]
      copy[target] = temp
      return copy.map((it, i) => ({ ...it, position: i }))
    })
  }

  function removeOutlineItem(idx: number) {
    if (editableOutline.length <= 1) return
    setEditableOutline((prev) =>
      prev.filter((_, i) => i !== idx).map((it, i) => ({ ...it, position: i })),
    )
  }

  if (viewingStage && loadedDeck && loadedScenes) {
    return (
      <ClassroomDeckStage
        deck={loadedDeck}
        scenesPayload={loadedScenes}
        sections={sections}
        onInspectPage={onInspectPage}
        onBackToBuilder={() => setViewingStage(false)}
      />
    )
  }

  const canPause =
    activeRun !== null &&
    ['queued', 'analyzing', 'outlining', 'awaiting_outline_confirmation', 'generating'].includes(
      activeRun.status,
    )
  const canResume =
    activeRun !== null && (activeRun.status === 'paused' || activeRun.status === 'failed')
  const canCancel =
    activeRun !== null && activeRun.status !== 'completed' && activeRun.status !== 'cancelled'

  return (
    <div className="space-y-5">
      {/* Start / Configuration Card */}
      <section className="space-y-4 rounded-2xl border border-[#ded8ca] bg-[#fcfbf8] p-4 sm:p-5">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <div className="flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-wider text-[#b85d38]">
              <Sparkles className="h-3.5 w-3.5" />
              <span>Interactive Classroom Engine</span>
            </div>
            <h3 className="m-0 mt-1 font-serif text-xl font-medium text-[#1f241d]">
              Generate a Persistent AI Classroom Deck
            </h3>
            <p className="m-0 mt-0.5 text-xs text-[#5c6155]">
              Build an editable teaching outline first, then checkpoint each slide, whiteboard,
              simulation, and quiz scene cleanly into SQLite.
            </p>
          </div>
          {streamState === 'connected' && (
            <span className="rounded-full border border-[#b9d9bc] bg-[#eef7ee] px-2.5 py-0.5 font-mono text-[10px] text-[#1f4723]">
              Live SSE Connected
            </span>
          )}
          {streamState === 'reconnecting' && (
            <span className="rounded-full border border-[#e3d2b6] bg-[#faf3e6] px-2.5 py-0.5 font-mono text-[10px] text-[#7a4b19]">
              Reconnecting stream…
            </span>
          )}
        </div>

        <div className="grid gap-3 md:grid-cols-12">
          <div className="space-y-1 md:col-span-5">
            <label htmlFor="cr-doc-select" className="block text-xs font-medium text-[#2d3129]">
              Source PDF Document
            </label>
            <select
              id="cr-doc-select"
              value={selectedDocId}
              onChange={(e) => setSelectedDocId(e.target.value)}
              className="w-full rounded-xl border border-[#d6cfc0] bg-white px-3 py-2 text-xs text-[#1f241d]"
            >
              {docs.length === 0 && <option value="">No uploaded documents</option>}
              {docs.map((doc) => (
                <option key={doc.document_id} value={doc.document_id}>
                  {doc.metadata.title || doc.filename} ({doc.page_count}p)
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1 md:col-span-3">
            <label htmlFor="cr-depth-select" className="block text-xs font-medium text-[#2d3129]">
              Teaching Depth
            </label>
            <select
              id="cr-depth-select"
              value={targetDepth}
              onChange={(e) => setTargetDepth(e.target.value as ClassroomTargetDepth)}
              className="w-full rounded-xl border border-[#d6cfc0] bg-white px-3 py-2 text-xs text-[#1f241d]"
            >
              <option value="intuitive">Intuitive Overview</option>
              <option value="balanced">Balanced Course</option>
              <option value="rigorous">Mathematical Rigor</option>
              <option value="exam_prep">Exam Prep</option>
            </select>
          </div>

          <div className="space-y-1 md:col-span-2">
            <label htmlFor="cr-max-scenes" className="block text-xs font-medium text-[#2d3129]">
              Scenes
            </label>
            <input
              id="cr-max-scenes"
              type="number"
              min={2}
              max={10}
              value={maxScenes}
              onChange={(e) => setMaxScenes(Math.max(2, Math.min(10, Number(e.target.value) || 5)))}
              className="w-full rounded-xl border border-[#d6cfc0] bg-white px-3 py-2 text-xs text-[#1f241d]"
            />
          </div>

          <div className="flex items-end md:col-span-2">
            <button
              type="button"
              disabled={!selectedDocId || busyAction === 'start'}
              onClick={() => void handleStartRun()}
              className="inline-flex w-full cursor-pointer items-center justify-center gap-1.5 rounded-xl bg-[#2d3b31] px-4 py-2 text-xs font-medium text-[#fcfbf7] hover:bg-[#223026] disabled:cursor-not-allowed disabled:opacity-50"
            >
              {busyAction === 'start' ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Sparkles className="h-3.5 w-3.5" />
              )}
              <span>Build Classroom</span>
            </button>
          </div>
        </div>

        <div className="space-y-1">
          <label htmlFor="cr-goal-input" className="block text-xs font-medium text-[#2d3129]">
            Learning Goal (optional)
          </label>
          <input
            id="cr-goal-input"
            type="text"
            value={learningGoal}
            onChange={(e) => setLearningGoal(e.target.value)}
            placeholder="e.g., Derive voltage-divider bias stability with an interactive Q-point lab"
            className="w-full rounded-xl border border-[#d6cfc0] bg-white px-3 py-2 text-xs text-[#1f241d]"
          />
        </div>

        {errorMsg && (
          <div
            role="alert"
            className="flex items-start gap-2 rounded-xl border border-[#e6c4b5] bg-[#fdf4ef] p-3 text-xs text-[#7a351c]"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}
      </section>

      {/* Active Run Status & Outline Editor */}
      {activeRun && (
        <section className="space-y-4 rounded-2xl border border-[#ded8ca] bg-[#fcfbf8] p-4 sm:p-5">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#ece7dc] pb-3">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <span
                  data-testid="classroom-run-status"
                  className={`rounded-full border px-2.5 py-0.5 font-mono text-[10px] font-medium uppercase ${statusBadgeStyle(activeRun.status ?? 'queued')}`}
                >
                  {(activeRun.status ?? 'queued').replace(/_/g, ' ')}
                </span>
                <span className="font-mono text-[11px] text-[#6b6557]">
                  {activeRun.progress}% · {activeRun.completed_scenes}/{activeRun.total_scenes} scenes
                </span>
                {activeRun.deduplicated && (
                  <span className="rounded-full bg-[#f4efe4] px-2 py-0.5 font-mono text-[10px] text-[#5c5345]">
                    Reused active run
                  </span>
                )}
              </div>
              <h4 className="m-0 font-serif text-lg font-medium text-[#1f241d]">
                {activeRun.deck_title}
              </h4>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {canPause && (
                <button
                  type="button"
                  disabled={Boolean(busyAction)}
                  onClick={() => void handlePause()}
                  className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-[#d6cfc0] bg-white px-3 py-1.5 text-xs text-[#2d3b31] hover:border-[#2d3b31]"
                >
                  <Pause className="h-3.5 w-3.5" />
                  <span>Pause</span>
                </button>
              )}
              {canResume && (
                <button
                  type="button"
                  disabled={Boolean(busyAction)}
                  onClick={() => void handleResume()}
                  className="inline-flex cursor-pointer items-center gap-1 rounded-lg bg-[#2d3b31] px-3 py-1.5 text-xs font-medium text-[#fcfbf7] hover:bg-[#223026]"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  <span>Resume</span>
                </button>
              )}
              {canCancel && (
                <button
                  type="button"
                  disabled={Boolean(busyAction)}
                  onClick={() => void handleCancel()}
                  className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-[#e6c4b5] bg-[#fdf4ef] px-3 py-1.5 text-xs text-[#8a3a1e]"
                >
                  <XCircle className="h-3.5 w-3.5" />
                  <span>Cancel</span>
                </button>
              )}
              {loadedDeck && loadedScenes && loadedScenes.scenes.length > 0 && (
                <button
                  type="button"
                  onClick={() => setViewingStage(true)}
                  className="inline-flex cursor-pointer items-center gap-1 rounded-lg bg-[#b85d38] px-3.5 py-1.5 text-xs font-medium text-[#fcfbf7] hover:bg-[#9c4c2b]"
                >
                  <Play className="h-3.5 w-3.5" />
                  <span>
                    Open Classroom ({loadedScenes.scenes.length}/{loadedScenes.total_scenes})
                  </span>
                </button>
              )}
              <button
                type="button"
                onClick={() => void restoreRunsForDocument(selectedDocId)}
                title="Refresh run status"
                className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-[#d6cfc0] bg-white px-2.5 py-1.5 text-xs text-[#55594f]"
              >
                <RefreshCw className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>

          {/* Progress Bar */}
          <div className="h-2 w-full overflow-hidden rounded-full bg-[#ece7dc]">
            <div
              className="h-full bg-[#2d3b31] transition-all duration-300"
              style={{ width: `${activeRun.progress}%` }}
            />
          </div>

          {activeRun.error_message && (
            <div className="rounded-xl border border-[#e6c4b5] bg-[#fdf4ef] p-3 text-xs text-[#7a351c]">
              {activeRun.error_message}
            </div>
          )}

          {/* Editable Teaching Outline Confirmation Gate */}
          {activeRun.status === 'awaiting_outline_confirmation' && (
            <div className="space-y-3 rounded-xl border border-[#e3d2b6] bg-[#faf3e6]/60 p-3.5 sm:p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h5 className="m-0 font-serif text-base font-medium text-[#1f241d]">
                    Review & Customize Teaching Outline
                  </h5>
                  <p className="m-0 text-xs text-[#6b4415]">
                    Edit scene titles, switch scene types, or reorder before scene generation runs.
                  </p>
                </div>
                <button
                  type="button"
                  disabled={busyAction === 'confirm' || editableOutline.length === 0}
                  onClick={() => void handleConfirmOutline()}
                  className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl bg-[#2d3b31] px-4 py-2 text-xs font-medium text-[#fcfbf7] hover:bg-[#223026] disabled:opacity-50"
                >
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  <span>Confirm & Generate Classroom</span>
                </button>
              </div>

              <div className="space-y-1">
                <label htmlFor="outline-deck-title" className="block font-mono text-[10px] uppercase text-[#6b6557]">
                  Classroom Title
                </label>
                <input
                  id="outline-deck-title"
                  type="text"
                  value={editableTitle}
                  onChange={(e) => setEditableTitle(e.target.value)}
                  className="w-full rounded-lg border border-[#d6cfc0] bg-white px-3 py-1.5 text-sm font-medium text-[#1f241d]"
                />
              </div>

              <div className="space-y-2.5">
                {editableOutline.map((item, idx) => (
                  <div
                    key={item.outline_id}
                    data-testid={`outline-item-${idx}`}
                    className="space-y-2 rounded-xl border border-[#ded8ca] bg-white p-3"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono text-[10px] font-semibold uppercase text-[#6b6557]">
                        Scene {idx + 1} · Pages {item.source_pages.join(', ') || 'Auto'}
                      </span>
                      <div className="flex items-center gap-1">
                        <button
                          type="button"
                          aria-label={`Move scene ${idx + 1} up`}
                          disabled={idx === 0}
                          onClick={() => moveOutlineItem(idx, -1)}
                          className="cursor-pointer rounded border border-[#ded8ca] bg-[#fcfbf8] p-1 text-[#4f5449] disabled:opacity-35"
                        >
                          <ArrowUp className="h-3 w-3" />
                        </button>
                        <button
                          type="button"
                          aria-label={`Move scene ${idx + 1} down`}
                          disabled={idx >= editableOutline.length - 1}
                          onClick={() => moveOutlineItem(idx, 1)}
                          className="cursor-pointer rounded border border-[#ded8ca] bg-[#fcfbf8] p-1 text-[#4f5449] disabled:opacity-35"
                        >
                          <ArrowDown className="h-3 w-3" />
                        </button>
                        <button
                          type="button"
                          aria-label={`Remove scene ${idx + 1}`}
                          disabled={editableOutline.length <= 1}
                          onClick={() => removeOutlineItem(idx)}
                          className="cursor-pointer rounded border border-[#e6c4b5] bg-[#fdf4ef] p-1 text-[#8a3a1e] disabled:opacity-35"
                        >
                          <Trash2 className="h-3 w-3" />
                        </button>
                      </div>
                    </div>

                    <div className="grid gap-2 sm:grid-cols-12">
                      <div className="sm:col-span-7">
                        <input
                          type="text"
                          aria-label={`Scene ${idx + 1} title`}
                          value={item.title}
                          onChange={(e) => updateOutlineItem(idx, { title: e.target.value })}
                          className="w-full rounded-lg border border-[#d6cfc0] px-2.5 py-1.5 text-xs font-medium text-[#1f241d]"
                        />
                      </div>
                      <div className="sm:col-span-5">
                        <select
                          aria-label={`Scene ${idx + 1} type`}
                          value={item.scene_type}
                          onChange={(e) =>
                            updateOutlineItem(idx, {
                              scene_type: e.target.value as ClassroomSceneType,
                            })
                          }
                          className="w-full rounded-lg border border-[#d6cfc0] bg-[#fcfbf8] px-2.5 py-1.5 text-xs text-[#1f241d]"
                        >
                          {SCENE_TYPE_OPTIONS.map((opt) => (
                            <option key={opt.value} value={opt.value}>
                              {opt.label}
                            </option>
                          ))}
                        </select>
                      </div>
                    </div>

                    <input
                      type="text"
                      aria-label={`Scene ${idx + 1} objective`}
                      value={item.learning_objective}
                      onChange={(e) =>
                        updateOutlineItem(idx, { learning_objective: e.target.value })
                      }
                      className="w-full rounded-lg border border-[#ece7dc] bg-[#fbf8f2] px-2.5 py-1 text-xs text-[#454a40]"
                    />
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Scene Checkpoint Checklist */}
          {loadedScenes && loadedScenes.scene_records.length > 0 && (
            <div className="space-y-2">
              <div className="font-mono text-[10px] uppercase tracking-wide text-[#6b6557]">
                Checkpointed Scenes
              </div>
              <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                {loadedScenes.scene_records.map((rec) => {
                  const outlineItem = activeRun.outline.find((o) => o.position === rec.position)
                  return (
                    <div
                      key={rec.id}
                      className="rounded-xl border border-[#e3ddd0] bg-[#fbf8f2] p-2.5 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono text-[10px] text-[#6b6557]">
                          #{rec.position + 1} · {rec.scene_type}
                        </span>
                        <span
                          className={`rounded-full border px-2 py-0.5 font-mono text-[9.5px] ${statusBadgeStyle(rec.generation_status)}`}
                        >
                          {rec.generation_status}
                        </span>
                      </div>
                      <div className="mt-1 truncate font-medium text-[#1f241d]">
                        {outlineItem?.title ?? `Scene ${rec.position + 1}`}
                      </div>
                      {rec.error_message && (
                        <div className="mt-1 text-[11px] text-[#8a3a1e]">{rec.error_message}</div>
                      )}
                    </div>
                  )
                })}
              </div>
            </div>
          )}

          {/* Ordered Event Audit Feed */}
          {events.length > 0 && (
            <details className="rounded-xl border border-[#ece7dc] bg-[#fbf8f2] p-3">
              <summary className="cursor-pointer font-mono text-[10px] uppercase tracking-wide text-[#6b6557]">
                Generation Timeline Events ({events.length})
              </summary>
              <ul className="mt-2 max-h-48 space-y-1 overflow-y-auto pl-4 font-mono text-[11px] text-[#454a40]">
                {events.map((ev) => (
                  <li key={`${ev.sequence_number}-${ev.id}`}>
                    #{ev.sequence_number} [{ev.event_type}]{' '}
                    {String(ev.payload.message ?? '')}
                  </li>
                ))}
              </ul>
            </details>
          )}
        </section>
      )}
    </div>
  )
}
