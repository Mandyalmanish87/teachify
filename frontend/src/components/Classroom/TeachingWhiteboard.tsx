import { useEffect, useMemo, useState } from 'react'
import {
  BookMarked,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Compass,
  Eraser,
  Eye,
  EyeOff,
  HelpCircle,
  Highlighter,
  Layers,
  Maximize2,
  Mic,
  Minimize2,
  Pause,
  Pencil,
  Play,
  RefreshCw,
  RotateCcw,
  Sigma,
  Sparkles,
  StickyNote,
  Type,
} from 'lucide-react'
import { MathRenderer } from '../Math/MathRenderer'
import { RichMathText } from '../Math/RichMathText'
import { VisualComponentRenderer } from '../Visuals/VisualComponentRenderer'
import type { VisualComponentSpec } from '../../types/visuals'
import type { DocumentSection } from '../../types/document'
import type { LessonTopic } from '../../types/lesson'
import type { CitationInspectionTarget } from '../../types/qa'
import type {
  StudentAnnotation,
  StudentAnnotationTool,
  WhiteboardFrameScene,
  WhiteboardSceneSequence,
} from '../../types/whiteboard'
import { SourceRefList } from '../LessonPlanner/SourceRefList'
import { WhiteboardCanvas } from './WhiteboardCanvas'
import { reconstructSceneAtStep, type ReconstructedSceneState } from './whiteboardSceneReducer'
import type { BoardFrame } from './whiteboardSteps'

interface TeachingWhiteboardProps {
  lessonSubject: string
  topic: LessonTopic
  topicIndex: number
  totalTopics: number
  sections: DocumentSection[]
  frames: BoardFrame[]
  backendScene?: WhiteboardSceneSequence | null
  sceneLoading?: boolean
  sceneError?: string
  activeStepIndex: number
  showAllSteps: boolean
  isPlaying: boolean
  interactionMode: 'text' | 'voice'
  onSelectStep: (index: number) => void
  onRestart?: () => void
  onToggleShowAll: () => void
  onTogglePlay: () => void
  onSwitchMode: (mode: 'text' | 'voice') => void
  onPrevTopic: () => void
  onNextTopic: () => void
  onInspectPage: (pageNumber: number, target?: CitationInspectionTarget) => void
  onRegenerateScene?: () => void
  activeRichVisualId?: string | null
  externalRichVisual?: VisualComponentSpec | null
  onSelectRichVisual?: (visualId: string | null) => void
}

function getPrefersReducedMotion(): boolean {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return false
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches
}

export function TeachingWhiteboard({
  lessonSubject,
  topic,
  topicIndex,
  totalTopics,
  sections,
  frames,
  backendScene = null,
  sceneLoading = false,
  sceneError = '',
  activeStepIndex,
  showAllSteps,
  isPlaying,
  interactionMode,
  onSelectStep,
  onRestart,
  onToggleShowAll,
  onTogglePlay,
  onSwitchMode,
  onPrevTopic,
  onNextTopic,
  onInspectPage,
  onRegenerateScene,
  activeRichVisualId = null,
  externalRichVisual = null,
  onSelectRichVisual,
}: TeachingWhiteboardProps) {
  const [revealedHints, setRevealedHints] = useState<Record<string, boolean>>({})
  const [revealedAnswers, setRevealedAnswers] = useState<Record<string, boolean>>({})
  const [expandedBoard, setExpandedBoard] = useState(false)
  const [reducedMotion, setReducedMotion] = useState<boolean>(getPrefersReducedMotion)

  // Isolated student annotations layer (never modifies teaching objects)
  const [activeTool, setActiveTool] = useState<StudentAnnotationTool>('none')
  const [annotationsVisible, setAnnotationsVisible] = useState(true)
  const [studentAnnotations, setStudentAnnotations] = useState<StudentAnnotation[]>([])

  useEffect(() => {
    setActiveTool('none')
  }, [topic.id, backendScene?.id])

  const clampedIndex = Math.min(activeStepIndex, Math.max(frames.length - 1, 0))
  const currentFrame = frames[clampedIndex] ?? null

  const sceneFrames: WhiteboardFrameScene[] = useMemo(
    () =>
      frames
        .map((f) => f.sceneFrame)
        .filter((sf): sf is WhiteboardFrameScene => Boolean(sf)),
    [frames],
  )

  const effectiveSceneStepIndex = showAllSteps
    ? Math.max(0, sceneFrames.length - 1)
    : Math.min(clampedIndex, Math.max(0, sceneFrames.length - 1))

  const sceneState: ReconstructedSceneState = useMemo(
    () => reconstructSceneAtStep(sceneFrames, effectiveSceneStepIndex),
    [sceneFrames, effectiveSceneStepIndex],
  )

  const visibleFrames = showAllSteps ? frames : frames.slice(0, clampedIndex + 1)

  const mergedRichVisuals: VisualComponentSpec[] = useMemo(() => {
    const base = backendScene?.rich_visuals ?? []
    if (!externalRichVisual || base.some((rv) => rv.id === externalRichVisual.id)) {
      return base
    }
    return [externalRichVisual, ...base]
  }, [backendScene, externalRichVisual])

  function handleRestartClick() {
    if (onRestart) {
      onRestart()
    } else {
      onSelectStep(0)
    }
  }

  return (
    <section
      aria-label="Teaching whiteboard"
      className={`flex flex-col overflow-hidden rounded-2xl border border-[#dcd6c7] bg-[#fcfbf8] shadow-[0_22px_52px_rgba(45,42,33,0.08)] ${
        expandedBoard ? 'xl:col-span-2 ring-1 ring-[#b85d38]/30' : ''
      }`}
    >
      {/* Whiteboard studio top rule */}
      <div className="flex flex-col gap-3 border-b border-[#e7e1d4] bg-[#f8f5ec] px-3.5 py-3 sm:flex-row sm:items-center sm:justify-between sm:px-5 sm:py-3.5">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2 font-mono text-[10px] tracking-[0.12em] text-[#7a7e72] uppercase">
            <span className="text-[#b85d38]">
              TOPIC {topicIndex + 1} OF {totalTopics}
            </span>
            <span>·</span>
            <span className="truncate">{lessonSubject}</span>
            {backendScene && (
              <span className="rounded-full bg-[#e6efe5] px-2 py-0.5 text-[9px] text-[#355c37]">
                {backendScene.provider === 'grounded-schematic' ? 'Grounded Diagram' : 'Visual Sequence'}
              </span>
            )}
            {sceneLoading && (
              <span className="rounded-full bg-[#faf0df] px-2 py-0.5 text-[9px] text-[#84531d]">
                Preparing board…
              </span>
            )}
          </div>
          <h2 className="mt-1 mb-0 font-serif text-xl leading-snug font-medium text-[#1f241d] sm:truncate sm:text-2xl">
            {backendScene ? backendScene.title : topic.title}
          </h2>
        </div>

        <div className="flex flex-wrap items-center gap-1.5 sm:justify-end">
          <button
            type="button"
            onClick={onToggleShowAll}
            className={`cursor-pointer rounded-full border px-3 py-1 font-mono text-[11px] transition-colors ${
              showAllSteps
                ? 'border-[#2d3b31] bg-[#2d3b31] text-[#fcfbf7]'
                : 'border-[#dcd6c7] bg-white text-[#4d5247] hover:border-[#2d3b31]/50'
            }`}
          >
            {showAllSteps ? 'Full Board View' : 'Progressive Step View'}
          </button>

          <button
            type="button"
            aria-label={reducedMotion ? 'Enable board animations' : 'Reduce board animations'}
            onClick={() => setReducedMotion((prev) => !prev)}
            className={`cursor-pointer rounded-full border px-2.5 py-1 font-mono text-[10px] transition-colors ${
              reducedMotion
                ? 'border-[#dcd6c7] bg-[#efece3] text-[#5c6155]'
                : 'border-[#d3dfd3] bg-[#eef5ed] text-[#355c37]'
            }`}
            title="Toggle smooth step drawing animations"
          >
            {reducedMotion ? 'Instant' : 'Animated'}
          </button>

          <button
            type="button"
            aria-label={expandedBoard ? 'Exit expanded board' : 'Expand board width'}
            onClick={() => setExpandedBoard((prev) => !prev)}
            className="hidden cursor-pointer rounded-lg border border-[#dcd6c7] bg-white p-1.5 text-[#3b4035] hover:bg-[#efece3] xl:inline-flex"
            title={expandedBoard ? 'Standard board width' : 'Expand board view'}
          >
            {expandedBoard ? <Minimize2 className="h-3.5 w-3.5" /> : <Maximize2 className="h-3.5 w-3.5" />}
          </button>

          {onRegenerateScene && (
            <button
              type="button"
              disabled={sceneLoading}
              aria-label="Regenerate visual scene"
              onClick={onRegenerateScene}
              className="cursor-pointer rounded-lg border border-[#dcd6c7] bg-white p-1.5 text-[#3b4035] hover:bg-[#efece3] disabled:opacity-45"
              title="Rebuild grounded visual sequence"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${sceneLoading ? 'animate-spin' : ''}`} />
            </button>
          )}

          <div className="inline-flex items-center gap-1">
            <button
              type="button"
              aria-label="Previous topic"
              disabled={topicIndex <= 0}
              onClick={onPrevTopic}
              className="cursor-pointer rounded-lg border border-[#dcd6c7] bg-white p-1.5 text-[#3b4035] hover:bg-[#efece3] disabled:cursor-not-allowed disabled:opacity-40"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
            <button
              type="button"
              aria-label="Next topic"
              disabled={topicIndex >= totalTopics - 1}
              onClick={onNextTopic}
              className="cursor-pointer rounded-lg border border-[#dcd6c7] bg-white p-1.5 text-[#3b4035] hover:bg-[#efece3] disabled:cursor-not-allowed disabled:opacity-40"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
          </div>
        </div>
      </div>

      {/* Step progress bar + interactive annotation toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#ece7dc] bg-[#fcfbf7] px-3.5 py-2 sm:px-5">
        <div className="flex min-w-0 flex-wrap items-center gap-1.5">
          {frames.map((fr, idx) => {
            const active = idx === clampedIndex
            const completed = idx < clampedIndex || showAllSteps
            return (
              <button
                key={`nav-${fr.id}`}
                type="button"
                aria-label={`Jump to Step ${idx + 1}: ${fr.title}`}
                onClick={() => onSelectStep(idx)}
                className={`inline-flex h-7 min-w-7 cursor-pointer items-center justify-center rounded-md px-1.5 font-mono text-[10px] transition-colors ${
                  active
                    ? 'bg-[#b85d38] font-semibold text-white'
                    : completed
                      ? 'bg-[#e6efe5] text-[#2e5831] hover:bg-[#d7e6d6]'
                      : 'bg-[#f1ede3] text-[#6d7064] hover:bg-[#e4dfd2]'
                }`}
                title={`Step ${idx + 1}: ${fr.title}`}
              >
                {idx + 1}
              </button>
            )
          })}
          {currentFrame && currentFrame.kind === 'scene' && (
            <span className="ml-1 truncate font-mono text-[10px] text-[#5c6155]">
              {currentFrame.title}
            </span>
          )}
        </div>

        {/* Isolated student annotations toolbar (cannot modify AI/lesson objects) */}
        <div
          role="group"
          aria-label="Student board annotations"
          className="flex flex-wrap items-center gap-1"
        >
          <button
            type="button"
            aria-label="Freehand pen note"
            aria-pressed={activeTool === 'pen'}
            onClick={() => setActiveTool((prev) => (prev === 'pen' ? 'none' : 'pen'))}
            className={`inline-flex cursor-pointer items-center gap-1 rounded-md border px-2 py-1 font-mono text-[10px] ${
              activeTool === 'pen'
                ? 'border-[#3e5c76] bg-[#eef3f7] text-[#2c465c]'
                : 'border-[#ded8ca] bg-white text-[#5c6155] hover:bg-[#f4f1e8]'
            }`}
          >
            <Pencil className="h-3 w-3" />
            <span>Pen</span>
          </button>

          <button
            type="button"
            aria-label="Add board note"
            aria-pressed={activeTool === 'note'}
            onClick={() => setActiveTool((prev) => (prev === 'note' ? 'none' : 'note'))}
            className={`inline-flex cursor-pointer items-center gap-1 rounded-md border px-2 py-1 font-mono text-[10px] ${
              activeTool === 'note'
                ? 'border-[#b85d38] bg-[#faf0e8] text-[#8a4224]'
                : 'border-[#ded8ca] bg-white text-[#5c6155] hover:bg-[#f4f1e8]'
            }`}
          >
            <StickyNote className="h-3 w-3" />
            <span>Note</span>
          </button>

          <button
            type="button"
            aria-label="Highlight board region"
            aria-pressed={activeTool === 'highlight_region'}
            onClick={() =>
              setActiveTool((prev) => (prev === 'highlight_region' ? 'none' : 'highlight_region'))
            }
            className={`inline-flex cursor-pointer items-center gap-1 rounded-md border px-2 py-1 font-mono text-[10px] ${
              activeTool === 'highlight_region'
                ? 'border-[#c2842c] bg-[#faf3e2] text-[#7a5216]'
                : 'border-[#ded8ca] bg-white text-[#5c6155] hover:bg-[#f4f1e8]'
            }`}
          >
            <Highlighter className="h-3 w-3" />
            <span>Mark</span>
          </button>

          {studentAnnotations.length > 0 && (
            <>
              <button
                type="button"
                aria-label={annotationsVisible ? 'Hide student notes' : 'Show student notes'}
                onClick={() => setAnnotationsVisible((prev) => !prev)}
                className="inline-flex cursor-pointer items-center gap-1 rounded-md border border-[#ded8ca] bg-white px-2 py-1 font-mono text-[10px] text-[#5c6155] hover:bg-[#f4f1e8]"
              >
                {annotationsVisible ? <EyeOff className="h-3 w-3" /> : <Eye className="h-3 w-3" />}
                <span>{annotationsVisible ? 'Hide' : 'Show'}</span>
              </button>
              <button
                type="button"
                aria-label="Clear student notes"
                onClick={() => setStudentAnnotations([])}
                className="inline-flex cursor-pointer items-center gap-1 rounded-md border border-[#e3c3be] bg-[#fbefed] px-2 py-1 font-mono text-[10px] text-[#8f2e24] hover:bg-[#f7dedb]"
              >
                <Eraser className="h-3 w-3" />
                <span>Clear</span>
              </button>
            </>
          )}
        </div>
      </div>

      {sceneError && (
        <div className="border-b border-[#ecd5be] bg-[#faf2e4] px-5 py-2 text-[11px] text-[#754f25]">
          Visual scene service note: {sceneError} Showing deterministic lesson board steps instead.
        </div>
      )}

      {/* Day 12 Visual Lens Selector (when rich visual schematics / plots / flowcharts exist on scene) */}
      {mergedRichVisuals.length > 0 && (
        <div
          role="group"
          aria-label="Teaching visual lenses"
          className="flex flex-wrap items-center gap-1.5 border-b border-[#ece7dc] bg-[#f8f6f0] px-5 py-2"
        >
          <span className="mr-1 font-mono text-[10px] text-[#787c70] uppercase">Visual Mode:</span>
          <button
            type="button"
            onClick={() => onSelectRichVisual?.(null)}
            className={`cursor-pointer rounded-full border px-2.5 py-0.5 font-mono text-[10px] transition-colors ${
              !activeRichVisualId
                ? 'border-[#2d3b31] bg-[#2d3b31] text-[#fcfbf7]'
                : 'border-[#dcd6c7] bg-white text-[#4d5247] hover:border-[#b85d38]'
            }`}
          >
            Progressive Board
          </button>
          {mergedRichVisuals.map((rv: VisualComponentSpec) => (
            <button
              key={rv.id}
              type="button"
              onClick={() => onSelectRichVisual?.(rv.id)}
              className={`cursor-pointer rounded-full border px-2.5 py-0.5 font-mono text-[10px] transition-colors ${
                activeRichVisualId === rv.id
                  ? 'border-[#b85d38] bg-[#b85d38] text-white'
                  : 'border-[#dcd6c7] bg-white text-[#4d5247] hover:border-[#b85d38]'
              }`}
            >
              {rv.title}
            </button>
          ))}
        </div>
      )}

      {/* Main dot-grid whiteboard canvas */}
      <div className="whiteboard-surface min-h-[460px] flex-1 space-y-5 p-4 sm:p-6">
        {activeRichVisualId &&
        mergedRichVisuals.find((rv) => rv.id === activeRichVisualId) ? (
          <VisualComponentRenderer
            spec={mergedRichVisuals.find((rv) => rv.id === activeRichVisualId)!}
            onInspectPage={(pg) => onInspectPage(pg)}
          />
        ) : (
          sceneFrames.length > 0 && (
            <WhiteboardCanvas
              title={currentFrame?.title ?? topic.title}
              sceneState={sceneState}
              animate={true}
              reducedMotion={reducedMotion}
              activeTool={activeTool}
              annotations={studentAnnotations}
              annotationsVisible={annotationsVisible}
              onAddAnnotation={(ann) =>
                setStudentAnnotations((prev) => [...prev, ann].slice(-40))
              }
            />
          )
        )}

        {/* Active Step Narrative, Equation Reference & Progressive Frame History */}
        {visibleFrames.map((frame, index) => {
          const isCurrent = index === clampedIndex
          const containerRing = isCurrent
            ? 'border-[#b85d38]/65 bg-white shadow-[0_10px_28px_rgba(184,93,56,0.08)]'
            : 'border-[#e5dfd2] bg-white/85'

          return (
            <div
              key={frame.id}
              onClick={() => onSelectStep(index)}
              className={`rounded-xl border p-4 sm:p-5 transition-all ${containerRing}`}
            >
              <div className="mb-2.5 flex flex-wrap items-start justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`rounded-full px-2 py-0.5 font-mono text-[10px] font-medium ${
                      isCurrent
                        ? 'bg-[#b85d38] text-white'
                        : 'bg-[#efece3] text-[#6d7064]'
                    }`}
                  >
                    Step {index + 1}
                  </span>
                  <span className="font-mono text-[10px] tracking-[0.1em] text-[#7a7e72] uppercase">
                    {frame.stepLabel}
                  </span>
                </div>

                <SourceRefList
                  refs={frame.sourceRefs}
                  sections={sections}
                  onInspectPage={onInspectPage}
                />
              </div>

              {frame.kind === 'scene' && (
                <div className="space-y-3">
                  <h3 className="m-0 font-serif text-base font-medium text-[#1f241d] sm:text-lg">
                    {frame.title}
                  </h3>
                  <p className="m-0 text-xs leading-relaxed text-[#2d3129] sm:text-sm">
                    <RichMathText text={frame.explanation} />
                  </p>

                  {frame.sceneFrame.checkpoint && (
                    <div className="space-y-2 rounded-xl border border-[#dcd6c7] bg-[#f8f6f0] p-3.5">
                      <div className="flex items-center gap-1.5 font-mono text-[10px] text-[#8a4d2c] uppercase">
                        <HelpCircle className="h-3.5 w-3.5" />
                        <span>Teaching Checkpoint</span>
                      </div>
                      <p className="m-0 text-xs font-medium text-[#1f241d] sm:text-sm">
                        <RichMathText text={frame.sceneFrame.checkpoint.prompt} />
                      </p>
                      <div className="flex flex-wrap gap-2">
                        {frame.sceneFrame.checkpoint.hint && (
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation()
                              const cpId = frame.sceneFrame.checkpoint!.id
                              setRevealedHints((prev) => ({ ...prev, [cpId]: !prev[cpId] }))
                            }}
                            className="cursor-pointer rounded-lg border border-[#dcd6c7] bg-white px-2.5 py-1 font-mono text-[10px] text-[#5c513e] hover:bg-[#efece3]"
                          >
                            {revealedHints[frame.sceneFrame.checkpoint.id] ? 'Hide hint' : 'Show hint'}
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation()
                            const cpId = frame.sceneFrame.checkpoint!.id
                            setRevealedAnswers((prev) => ({ ...prev, [cpId]: !prev[cpId] }))
                          }}
                          className="cursor-pointer rounded-lg border border-[#cedcc9] bg-[#eef5ed] px-2.5 py-1 font-mono text-[10px] text-[#2e5231] hover:bg-[#e1ede0]"
                        >
                          {revealedAnswers[frame.sceneFrame.checkpoint.id] ? 'Hide answer' : 'Reveal answer'}
                        </button>
                      </div>
                      {revealedHints[frame.sceneFrame.checkpoint.id] && frame.sceneFrame.checkpoint.hint && (
                        <p className="m-0 rounded bg-[#faf3e6] px-2.5 py-1.5 text-[11px] text-[#734b24]">
                          <strong>Hint:</strong>{' '}
                          <RichMathText text={frame.sceneFrame.checkpoint.hint} />
                        </p>
                      )}
                      {revealedAnswers[frame.sceneFrame.checkpoint.id] && (
                        <p className="m-0 rounded bg-[#edf5ec] px-2.5 py-1.5 text-[11px] text-[#264228]">
                          <strong>Answer:</strong>{' '}
                          <RichMathText text={frame.sceneFrame.checkpoint.expected_answer} />
                        </p>
                      )}
                    </div>
                  )}
                </div>
              )}

              {frame.kind === 'overview' && (
                <div className="space-y-4">
                  <p className="m-0 text-sm leading-relaxed text-[#2d3129]">
                    <RichMathText text={frame.topic.summary} />
                  </p>

                  {frame.topic.learning_objectives.length > 0 && (
                    <div className="rounded-xl border border-[#e7e2d5] bg-[#faf8f3] p-4">
                      <p className="mt-0 mb-2.5 flex items-center gap-1.5 font-mono text-[10px] tracking-[0.1em] text-[#436b4f] uppercase">
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        What you will master in this topic
                      </p>
                      <ul className="m-0 space-y-2 pl-0 list-none">
                        {frame.topic.learning_objectives.map((obj) => (
                          <li
                            key={obj.id}
                            className="flex flex-wrap items-start justify-between gap-2 text-xs text-[#2f332b]"
                          >
                            <span>
                              <span className="mr-2 rounded bg-[#e5eee6] px-1.5 py-0.5 font-mono text-[9px] text-[#33583c] uppercase">
                                {obj.bloom_level}
                              </span>
                              <RichMathText text={obj.description} />
                            </span>
                            <SourceRefList
                              refs={obj.source_refs}
                              sections={sections}
                              onInspectPage={onInspectPage}
                            />
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {(frame.topic.prerequisites.length > 0 ||
                    frame.topic.subtopics.length > 0) && (
                    <div className="flex flex-wrap gap-4 text-xs text-[#5c6155]">
                      {frame.topic.prerequisites.length > 0 && (
                        <div>
                          <span className="mr-1.5 font-mono text-[10px] text-[#7a7e72] uppercase">
                            Prerequisites:
                          </span>
                          <span>{frame.topic.prerequisites.join(', ')}</span>
                        </div>
                      )}
                      {frame.topic.subtopics.length > 0 && (
                        <div>
                          <span className="mr-1.5 font-mono text-[10px] text-[#7a7e72] uppercase">
                            Covers:
                          </span>
                          <span>{frame.topic.subtopics.join(', ')}</span>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              )}

              {frame.kind === 'concept' && (
                <div className="space-y-3">
                  <div className="flex items-center gap-2">
                    <BookMarked className="h-4 w-4 text-[#b85d38]" />
                    <h3 className="m-0 font-serif text-lg font-medium text-[#1f241d]">
                      {frame.concept.term}
                    </h3>
                  </div>

                  <div className="rounded-xl border-l-4 border-[#436b4f] bg-[#f4f8f4] px-4 py-3">
                    <span className="block font-mono text-[10px] tracking-[0.08em] text-[#436b4f] uppercase">
                      Grounded definition from PDF
                    </span>
                    <p className="mt-1 mb-0 text-sm leading-relaxed text-[#262b23]">
                      <RichMathText text={frame.concept.source_definition} />
                    </p>
                  </div>

                  {frame.concept.teacher_explanation && (
                    <div className="rounded-xl border border-[#ece6da] bg-[#fbf9f3] px-4 py-3">
                      <span className="block font-mono text-[10px] tracking-[0.08em] text-[#b85d38] uppercase">
                        Intuition & Teacher Explanation
                      </span>
                      <p className="mt-1 mb-0 text-xs leading-relaxed text-[#4d5247]">
                        <RichMathText text={frame.concept.teacher_explanation} />
                      </p>
                    </div>
                  )}
                </div>
              )}

              {frame.kind === 'equation' && (
                <div className="space-y-3">
                  <div className="flex items-center gap-2">
                    <Sigma className="h-4 w-4 text-[#2d3b31]" />
                    <h3 className="m-0 font-serif text-lg font-medium text-[#1f241d]">
                      {frame.equation.label}
                    </h3>
                  </div>

                  <MathRenderer
                    latex={frame.equation.latex}
                    displayMode
                    number={index + 1}
                    className="text-center"
                  />

                  <p className="m-0 text-xs leading-relaxed text-[#4d5247]">
                    <strong className="text-[#1f241d]">Physical / Mathematical meaning:</strong>{' '}
                    <RichMathText text={frame.equation.meaning} />
                  </p>
                </div>
              )}

              {frame.kind === 'visual' && (
                <div className="space-y-3">
                  <div className="flex items-center gap-2">
                    <Sparkles className="h-4 w-4 text-[#b85d38]" />
                    <h3 className="m-0 font-serif text-lg font-medium text-[#1f241d]">
                      {frame.visual.title}
                    </h3>
                  </div>
                  <p className="m-0 text-xs leading-relaxed text-[#4d5247]">
                    <RichMathText text={frame.visual.description} />
                  </p>
                </div>
              )}

              {frame.kind === 'example' && (
                <div className="space-y-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <Compass className="h-4 w-4 text-[#436b4f]" />
                    <h3 className="m-0 font-serif text-lg font-medium text-[#1f241d]">
                      {frame.example.title}
                    </h3>
                    <span
                      className={`rounded-full px-2.5 py-0.5 font-mono text-[10px] ${
                        frame.example.is_supplementary_ai_example
                          ? 'bg-[#faecd9] text-[#834d21]'
                          : 'bg-[#e6efe5] text-[#355c37]'
                      }`}
                    >
                      {frame.example.is_supplementary_ai_example
                        ? 'Supplementary AI Example'
                        : 'Worked Example from PDF'}
                    </span>
                  </div>

                  <p className="m-0 whitespace-pre-line text-sm leading-relaxed text-[#34382f]">
                    <RichMathText text={frame.example.walkthrough} />
                  </p>
                </div>
              )}

              {frame.kind === 'checkpoint' && (
                <div className="space-y-3">
                  <div className="flex items-center gap-2">
                    <HelpCircle className="h-4 w-4 text-[#b85d38]" />
                    <h3 className="m-0 font-serif text-lg font-medium text-[#1f241d]">
                      <RichMathText text={frame.question.prompt} />
                    </h3>
                  </div>

                  {frame.question.options.length > 0 && (
                    <ul className="m-0 space-y-1.5 pl-4 text-xs text-[#3f443a]">
                      {frame.question.options.map((opt) => (
                        <li key={opt}>
                          <RichMathText text={opt} />
                        </li>
                      ))}
                    </ul>
                  )}

                  <div className="flex flex-wrap gap-2">
                    {frame.question.hint && (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation()
                          setRevealedHints((prev) => ({
                            ...prev,
                            [frame.question.id]: !prev[frame.question.id],
                          }))
                        }}
                        className="cursor-pointer rounded-lg border border-[#dcd6c7] bg-[#f8f5ec] px-3 py-1.5 font-mono text-[11px] text-[#5c513e] hover:bg-[#efe9db]"
                      >
                        {revealedHints[frame.question.id] ? 'Hide hint' : 'Show hint'}
                      </button>
                    )}

                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation()
                        setRevealedAnswers((prev) => ({
                          ...prev,
                          [frame.question.id]: !prev[frame.question.id],
                        }))
                      }}
                      className="cursor-pointer rounded-lg border border-[#cedcc9] bg-[#eef5ed] px-3 py-1.5 font-mono text-[11px] text-[#2e5231] hover:bg-[#e1ede0]"
                    >
                      {revealedAnswers[frame.question.id] ? 'Hide solution' : 'Reveal solution'}
                    </button>
                  </div>

                  {revealedHints[frame.question.id] && frame.question.hint && (
                    <p className="m-0 rounded-lg bg-[#faf3e6] px-3.5 py-2.5 text-xs text-[#734b24]">
                      <strong>Hint:</strong> <RichMathText text={frame.question.hint} />
                    </p>
                  )}

                  {revealedAnswers[frame.question.id] && (
                    <div className="rounded-lg bg-[#edf5ec] px-3.5 py-2.5 text-xs text-[#264228]">
                      <p className="m-0 font-semibold">
                        Answer: <RichMathText text={frame.question.expected_answer} />
                      </p>
                      <p className="mt-1 mb-0 text-[#3e5940]">
                        <RichMathText text={frame.question.explanation} />
                      </p>
                    </div>
                  )}
                </div>
              )}
            </div>
          )
        })}
      </div>

      {/* Classroom playback & mode control dock */}
      <div className="border-t border-[#e5dfd2] bg-[#f8f5ec] px-4 py-3 sm:px-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={clampedIndex <= 0 && !isPlaying}
              onClick={handleRestartClick}
              aria-label="Restart steps"
              className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-[#dcd6c7] bg-white px-2.5 py-1.5 text-xs font-medium text-[#2d3129] hover:bg-[#efece3] disabled:cursor-not-allowed disabled:opacity-40"
              title="Reset board to Step 1"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              <span>Restart</span>
            </button>

            <button
              type="button"
              disabled={clampedIndex <= 0}
              onClick={() => onSelectStep(Math.max(0, clampedIndex - 1))}
              className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-[#dcd6c7] bg-white px-2.5 py-1.5 text-xs font-medium text-[#2d3129] hover:bg-[#efece3] disabled:cursor-not-allowed disabled:opacity-40"
            >
              <ChevronLeft className="h-3.5 w-3.5" />
              Prev Step
            </button>

            <button
              type="button"
              onClick={onTogglePlay}
              disabled={frames.length <= 1}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-[#2d3b31] px-3.5 py-1.5 text-xs font-medium text-[#fcfbf7] hover:bg-[#212b24] disabled:cursor-not-allowed disabled:opacity-45"
            >
              {isPlaying ? (
                <>
                  <Pause className="h-3.5 w-3.5" />
                  <span>Pause</span>
                </>
              ) : (
                <>
                  <Play className="h-3.5 w-3.5" />
                  <span>{clampedIndex >= frames.length - 1 ? 'Replay Steps' : 'Play Steps'}</span>
                </>
              )}
            </button>

            <button
              type="button"
              disabled={clampedIndex >= frames.length - 1}
              onClick={() => onSelectStep(Math.min(frames.length - 1, clampedIndex + 1))}
              className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-[#dcd6c7] bg-white px-2.5 py-1.5 text-xs font-medium text-[#2d3129] hover:bg-[#efece3] disabled:cursor-not-allowed disabled:opacity-40"
            >
              Next Step
              <ChevronRight className="h-3.5 w-3.5" />
            </button>

            <span className="ml-1 font-mono text-[11px] text-[#6d7064]">
              Step {clampedIndex + 1} of {frames.length}
            </span>
          </div>

          <div
            role="group"
            aria-label="Classroom delivery mode"
            className="inline-flex items-center rounded-full border border-[#dcd6c7] bg-white p-0.5"
          >
            <button
              type="button"
              onClick={() => onSwitchMode('text')}
              className={`inline-flex cursor-pointer items-center gap-1 rounded-full px-3 py-1 text-[11px] font-medium transition-colors ${
                interactionMode === 'text'
                  ? 'bg-[#2d3b31] text-[#fcfbf7]'
                  : 'text-[#5c6155] hover:text-[#1f241d]'
              }`}
            >
              <Type className="h-3 w-3" />
              <span>Text Mode</span>
            </button>
            <button
              type="button"
              onClick={() => onSwitchMode('voice')}
              className={`inline-flex cursor-pointer items-center gap-1 rounded-full px-3 py-1 text-[11px] font-medium transition-colors ${
                interactionMode === 'voice'
                  ? 'bg-[#b85d38] text-white'
                  : 'text-[#5c6155] hover:text-[#1f241d]'
              }`}
            >
              <Mic className="h-3 w-3" />
              <span>Voice (Upcoming)</span>
            </button>
          </div>
        </div>

        {interactionMode === 'voice' && (
          <p className="mt-2.5 mb-0 flex items-center gap-1.5 rounded-lg border border-[#e7d6be] bg-[#faf2e4] px-3 py-2 text-[11px] text-[#754f25]">
            <Layers className="h-3.5 w-3.5 shrink-0" />
            <span>
              Synchronized TTS voice lecture playback arrives in upcoming Days 13–15. Step-by-step
              whiteboard narration remains active in Text Mode.
            </span>
          </p>
        )}
      </div>
    </section>
  )
}
