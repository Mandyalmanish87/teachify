import { useEffect, useMemo, useState } from 'react'
import {
  ArrowLeft,
  BookMarked,
  BookOpenText,
  Layers,
  Loader2,
  Presentation,
  SlidersHorizontal,
} from 'lucide-react'
import type { DocumentDetail } from '../../types/document'
import type {
  Curriculum,
  CurriculumGenerationStatus,
  CurriculumLesson,
  CurriculumPreferences,
} from '../../types/curriculum'
import type {
  DocumentKnowledgeResponse,
  UnderstandingJobStatus,
} from '../../types/knowledge'
import type {
  LessonErrorInfo,
  LessonGenerationStatus,
  LessonPlan,
  LessonPreferences,
  LessonSummary,
} from '../../types/lesson'
import type { CitationInspectionTarget } from '../../types/qa'
import { CurriculumPanel } from '../Curriculum/CurriculumPanel'
import { generateWhiteboardScene } from '../../api/whiteboard'
import type { WhiteboardFrameScene, WhiteboardSceneSequence } from '../../types/whiteboard'
import { DocumentOverview } from '../DocumentOverview'
import { KnowledgeExplorer } from '../Knowledge/KnowledgeExplorer'
import { LessonGeneratorCard } from '../LessonPlanner/LessonGeneratorCard'
import { LessonPlanPanel } from '../LessonPlanner/LessonPlanPanel'
import { PageTextExplorer } from '../PageTextExplorer'
import { SectionOutline } from '../SectionOutline'
import { TeachingWhiteboard } from './TeachingWhiteboard'
import { TutorPanel } from './TutorPanel'
import {
  buildWhiteboardContextSnapshot,
  reconstructSceneAtStep,
} from './whiteboardSceneReducer'
import { buildBoardFrames } from './whiteboardSteps'

export type ClassroomSubTab = 'whiteboard' | 'curriculum' | 'knowledge' | 'source'

interface ClassroomViewProps {
  document: DocumentDetail | null
  loadingDetail: boolean
  lessons: LessonSummary[]
  activeLesson: LessonPlan | null
  selectedTopicId: string | null
  subTab: ClassroomSubTab
  currentPage: number
  citationTarget?: CitationInspectionTarget | null
  returnedFromCitation: boolean
  citationReturnLabel?: string
  generatingLesson: boolean
  generationStatus: LessonGenerationStatus | null
  lessonErrorInfo: LessonErrorInfo | null
  extractingDocument?: boolean
  extractError?: string
  knowledge?: DocumentKnowledgeResponse | null
  knowledgeStatus?: UnderstandingJobStatus | null
  understandingBusy?: boolean
  understandingError?: string
  curriculum?: Curriculum | null
  curriculumStatus?: CurriculumGenerationStatus | null
  curriculumBusy?: boolean
  curriculumError?: string
  onBackToExplore: () => void
  onOpenLibrary: () => void
  onChangeSubTab: (tab: ClassroomSubTab) => void
  onSelectTopic: (topicId: string) => void
  onSelectSavedLesson: (lessonId: string) => void
  onGenerate: (params: {
    selectedSectionId: string | null
    preferences: LessonPreferences
    forceRegenerate: boolean
  }) => Promise<void>
  onAnalyzeKnowledge?: (options?: { force?: boolean; resume?: boolean }) => Promise<void>
  onRetryKnowledge?: () => Promise<void>
  onBuildCurriculum?: (
    preferences: CurriculumPreferences,
    options?: { force?: boolean; resume?: boolean },
  ) => Promise<void>
  onRegenerateCurriculum?: (preferences: CurriculumPreferences) => Promise<void>
  onOpenCurriculumLesson?: (lesson: CurriculumLesson) => void
  onReextractDocument?: (force: boolean) => void
  onInspectPage: (pageNumber: number, target?: CitationInspectionTarget) => void
  onSelectPage: (pageNumber: number) => void
  onReturnFromCitation: () => void
}

export function ClassroomView({
  document,
  loadingDetail,
  lessons,
  activeLesson,
  selectedTopicId,
  subTab,
  currentPage,
  citationTarget = null,
  returnedFromCitation,
  citationReturnLabel = 'Back to Whiteboard',
  generatingLesson,
  generationStatus,
  lessonErrorInfo,
  extractingDocument = false,
  extractError = '',
  knowledge = null,
  knowledgeStatus = null,
  understandingBusy = false,
  understandingError = '',
  curriculum = null,
  curriculumStatus = null,
  curriculumBusy = false,
  curriculumError = '',
  onBackToExplore,
  onOpenLibrary,
  onChangeSubTab,
  onSelectTopic,
  onSelectSavedLesson,
  onGenerate,
  onAnalyzeKnowledge,
  onRetryKnowledge,
  onBuildCurriculum,
  onRegenerateCurriculum,
  onOpenCurriculumLesson,
  onReextractDocument,
  onInspectPage,
  onSelectPage,
  onReturnFromCitation,
}: ClassroomViewProps) {
  const [stepIndex, setStepIndex] = useState(0)
  const [showAllSteps, setShowAllSteps] = useState(false)
  const [isPlaying, setIsPlaying] = useState(false)
  const [interactionMode, setInteractionMode] = useState<'text' | 'voice'>('text')
  const [whiteboardScene, setWhiteboardScene] = useState<WhiteboardSceneSequence | null>(null)
  const [whiteboardLoading, setWhiteboardLoading] = useState(false)
  const [whiteboardError, setWhiteboardError] = useState('')
  const [activeRichVisualId, setActiveRichVisualId] = useState<string | null>(null)

  const activeTopicIndex = useMemo(() => {
    if (!activeLesson || activeLesson.topics.length === 0) return 0
    const idx = activeLesson.topics.findIndex((t) => t.id === selectedTopicId)
    return idx >= 0 ? idx : 0
  }, [activeLesson, selectedTopicId])

  const activeTopic = activeLesson?.topics[activeTopicIndex] ?? null

  useEffect(() => {
    if (!document || !activeLesson || !activeTopic) {
      setWhiteboardScene(null)
      return
    }
    let cancelled = false
    const controller = new AbortController()
    setWhiteboardScene(null)
    setWhiteboardLoading(true)
    setWhiteboardError('')
    void generateWhiteboardScene(
      {
        document_id: document.document_id,
        curriculum_id: curriculum?.id ?? null,
        lesson_id: activeLesson.lesson_id,
        topic_id: activeTopic.id,
        force_regenerate: false,
      },
      { signal: controller.signal },
    )
      .then((scene) => {
        if (!cancelled) setWhiteboardScene(scene)
      })
      .catch((err) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        // Gracefully keep deterministic local board frames in tests or unsupported endpoints
        if (!cancelled) setWhiteboardScene(null)
      })
      .finally(() => {
        if (!cancelled) setWhiteboardLoading(false)
      })
    return () => {
      cancelled = true
      controller.abort()
    }
  }, [document?.document_id, curriculum?.id, activeLesson?.lesson_id, activeTopic?.id])

  const frames = useMemo(
    () => (activeTopic ? buildBoardFrames(activeTopic, whiteboardScene) : []),
    [activeTopic, whiteboardScene],
  )

  const sceneFrames = useMemo(
    () =>
      frames
        .map((f) => f.sceneFrame)
        .filter((sf): sf is WhiteboardFrameScene => Boolean(sf)),
    [frames],
  )

  const currentClampedIndex = Math.min(stepIndex, Math.max(frames.length - 1, 0))
  const currentFrame = frames[currentClampedIndex] ?? null

  const activeRichVisual = useMemo(
    () =>
      activeRichVisualId
        ? whiteboardScene?.rich_visuals?.find((rv) => rv.id === activeRichVisualId) ?? null
        : null,
    [activeRichVisualId, whiteboardScene],
  )

  const whiteboardContext = useMemo(() => {
    if (!activeTopic || frames.length === 0 || sceneFrames.length === 0) return null
    const reconstructed = reconstructSceneAtStep(sceneFrames, currentClampedIndex)
    return buildWhiteboardContextSnapshot({
      sceneTitle: whiteboardScene?.title ?? activeTopic.title,
      stepNumber: currentClampedIndex + 1,
      totalSteps: frames.length,
      stepTitle: currentFrame?.title ?? activeTopic.title,
      stepExplanation:
        currentFrame?.kind === 'scene'
          ? currentFrame.explanation
          : currentFrame?.sceneFrame?.explanation ?? activeTopic.summary,
      state: reconstructed,
      activeRichVisual,
    })
  }, [activeTopic, whiteboardScene, frames.length, sceneFrames, currentClampedIndex, currentFrame, activeRichVisual])

  useEffect(() => {
    setStepIndex(0)
    setIsPlaying(false)
    setActiveRichVisualId(null)
  }, [activeTopic?.id, activeLesson?.lesson_id, whiteboardScene?.id])

  useEffect(() => {
    if (!isPlaying || frames.length <= 1) return
    if (stepIndex >= frames.length - 1) {
      setIsPlaying(false)
      return
    }
    const duration = frames[stepIndex]?.sceneFrame?.duration_ms ?? 3500
    const timer = window.setTimeout(() => {
      setStepIndex((prev) => Math.min(frames.length - 1, prev + 1))
    }, duration)
    return () => window.clearTimeout(timer)
  }, [isPlaying, stepIndex, frames])

  function handleTogglePlay() {
    if (stepIndex >= frames.length - 1 && !isPlaying) {
      setStepIndex(0)
      setIsPlaying(true)
      return
    }
    setShowAllSteps(false)
    setIsPlaying((prev) => !prev)
  }

  function handleRestartBoard() {
    setIsPlaying(false)
    setShowAllSteps(false)
    setStepIndex(0)
  }

  async function handleRegenerateWhiteboardScene() {
    if (!document || !activeLesson || !activeTopic || whiteboardLoading) return
    setWhiteboardLoading(true)
    setWhiteboardError('')
    try {
      const rebuilt = await generateWhiteboardScene({
        document_id: document.document_id,
        curriculum_id: curriculum?.id ?? null,
        lesson_id: activeLesson.lesson_id,
        topic_id: activeTopic.id,
        force_regenerate: true,
      })
      setWhiteboardScene(rebuilt)
      setStepIndex(0)
    } catch (err) {
      setWhiteboardError(err instanceof Error ? err.message : 'Unable to regenerate board scene.')
    } finally {
      setWhiteboardLoading(false)
    }
  }

  if (loadingDetail) {
    return (
      <div className="mx-auto flex min-h-[420px] max-w-[1160px] items-center justify-center rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-8 text-sm text-[#696d61]">
        <Loader2 className="mr-2.5 h-4 w-4 animate-spin text-[#b85d38]" />
        Entering classroom & loading document…
      </div>
    )
  }

  if (!document) {
    return (
      <div className="mx-auto max-w-[760px] rounded-2xl border border-dashed border-[#d8d2c3] bg-[#fcfbf7] p-10 text-center">
        <Presentation className="mx-auto h-8 w-8 text-[#b85d38]" />
        <h2 className="mt-3 mb-2 font-serif text-2xl font-medium text-[#1f241d]">
          No material open in the classroom yet
        </h2>
        <p className="m-0 text-sm text-[#5c6155]">
          Start from Explore to ask a question or pick a PDF from your Study Materials library.
        </p>
        <div className="mt-5 flex flex-wrap justify-center gap-3">
          <button
            type="button"
            onClick={onBackToExplore}
            className="cursor-pointer rounded-xl bg-[#2d3b31] px-4 py-2 text-xs font-medium text-[#fcfbf7] hover:bg-[#212b24]"
          >
            Go to Explore
          </button>
          <button
            type="button"
            onClick={onOpenLibrary}
            className="cursor-pointer rounded-xl border border-[#ded8ca] bg-[#f6f3eb] px-4 py-2 text-xs font-medium text-[#2d3129] hover:bg-[#efece3]"
          >
            Browse Study Materials
          </button>
        </div>
      </div>
    )
  }

  const docTitle = document.metadata.title || document.filename

  return (
    <div className="mx-auto max-w-[1380px] space-y-6">
      {/* Slim Classroom Header Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] px-4 py-3 sm:px-5">
        <div className="flex min-w-0 items-center gap-3">
          <button
            type="button"
            onClick={onBackToExplore}
            className="inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-full border border-[#ded8ca] bg-[#f6f3eb] px-3 py-1.5 text-xs font-medium text-[#2d3129] hover:border-[#b85d38]/60 hover:bg-[#efece3]"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            <span>Explore</span>
          </button>

          <div className="min-w-0">
            <h1 className="m-0 truncate font-serif text-lg font-medium text-[#1f241d] sm:text-xl">
              {docTitle}
            </h1>
            <p className="m-0 font-mono text-[11px] text-[#787c70]">
              {document.page_count} pages · {document.section_count} sections
              {activeLesson ? ` · ${activeLesson.topics.length} board topics` : ''}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {lessons.length > 0 && (
            <select
              aria-label="Switch active classroom lesson"
              value={activeLesson?.lesson_id ?? ''}
              onChange={(e) => {
                if (e.target.value) onSelectSavedLesson(e.target.value)
              }}
              className="max-w-[230px] rounded-full border border-[#ded8ca] bg-[#f6f3eb] px-3 py-1.5 text-xs text-[#262923]"
            >
              {lessons.map((item) => (
                <option key={item.lesson_id} value={item.lesson_id}>
                  {item.subject} ({item.topic_count})
                </option>
              ))}
            </select>
          )}

          <div
            role="tablist"
            aria-label="Classroom views"
            className="inline-flex flex-wrap items-center gap-1 rounded-full border border-[#e3ddd0] bg-[#f4f1e8] p-1"
          >
            <button
              type="button"
              role="tab"
              aria-selected={subTab === 'whiteboard'}
              onClick={() => onChangeSubTab('whiteboard')}
              className={`inline-flex cursor-pointer items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium ${
                subTab === 'whiteboard'
                  ? 'bg-[#2d3b31] text-[#fcfbf7]'
                  : 'text-[#4d5247] hover:bg-[#e8e3d6]'
              }`}
            >
              <Presentation className="h-3.5 w-3.5" />
              <span>Whiteboard</span>
            </button>

            <button
              type="button"
              role="tab"
              aria-selected={subTab === 'curriculum'}
              onClick={() => onChangeSubTab('curriculum')}
              className={`inline-flex cursor-pointer items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium ${
                subTab === 'curriculum'
                  ? 'bg-[#2d3b31] text-[#fcfbf7]'
                  : 'text-[#4d5247] hover:bg-[#e8e3d6]'
              }`}
            >
              <SlidersHorizontal className="h-3.5 w-3.5" />
              <span>
                Lesson Path ({curriculum ? curriculum.total_lessons : lessons.length})
              </span>
            </button>

            <button
              type="button"
              role="tab"
              aria-selected={subTab === 'knowledge'}
              onClick={() => onChangeSubTab('knowledge')}
              className={`inline-flex cursor-pointer items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium ${
                subTab === 'knowledge'
                  ? 'bg-[#2d3b31] text-[#fcfbf7]'
                  : 'text-[#4d5247] hover:bg-[#e8e3d6]'
              }`}
            >
              <BookMarked className="h-3.5 w-3.5" />
              <span>
                Knowledge{knowledge ? ` (${knowledge.overview.topic_count})` : ''}
              </span>
            </button>

            <button
              type="button"
              role="tab"
              aria-selected={subTab === 'source'}
              onClick={() => onChangeSubTab('source')}
              className={`inline-flex cursor-pointer items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium ${
                subTab === 'source'
                  ? 'bg-[#2d3b31] text-[#fcfbf7]'
                  : 'text-[#4d5247] hover:bg-[#e8e3d6]'
              }`}
            >
              <BookOpenText className="h-3.5 w-3.5" />
              <span>Source PDF ({document.page_count})</span>
            </button>
          </div>
        </div>
      </div>

      {/* Live Generation Progress or Error Alert in Classroom */}
      {subTab === 'whiteboard' && (!activeLesson || generatingLesson || lessonErrorInfo) && (
        <LessonGeneratorCard
          document={document}
          lessons={lessons}
          activeLessonId={activeLesson?.lesson_id ?? null}
          generating={generatingLesson}
          generationStatus={generationStatus}
          errorInfo={lessonErrorInfo}
          onGenerate={onGenerate}
          onSelectSavedLesson={onSelectSavedLesson}
        />
      )}

      {/* Main Experience 1: Interactive Whiteboard + AI Tutor */}
      {subTab === 'whiteboard' && activeLesson && activeTopic && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-[minmax(0,1.7fr)_minmax(330px,1fr)]">
            <TeachingWhiteboard
              lessonSubject={activeLesson.subject}
              topic={activeTopic}
              topicIndex={activeTopicIndex}
              totalTopics={activeLesson.topics.length}
              sections={document.sections}
              frames={frames}
              backendScene={whiteboardScene}
              sceneLoading={whiteboardLoading}
              sceneError={whiteboardError}
              activeStepIndex={stepIndex}
              showAllSteps={showAllSteps}
              isPlaying={isPlaying}
              interactionMode={interactionMode}
              onSelectStep={(idx) => {
                setIsPlaying(false)
                setStepIndex(idx)
              }}
              onRestart={handleRestartBoard}
              onToggleShowAll={() => setShowAllSteps((prev) => !prev)}
              onTogglePlay={handleTogglePlay}
              onSwitchMode={setInteractionMode}
              onPrevTopic={() => {
                if (activeTopicIndex > 0) {
                  onSelectTopic(activeLesson.topics[activeTopicIndex - 1].id)
                }
              }}
              onNextTopic={() => {
                if (activeTopicIndex < activeLesson.topics.length - 1) {
                  onSelectTopic(activeLesson.topics[activeTopicIndex + 1].id)
                }
              }}
              onInspectPage={onInspectPage}
              onRegenerateScene={() => void handleRegenerateWhiteboardScene()}
              activeRichVisualId={activeRichVisualId}
              onSelectRichVisual={setActiveRichVisualId}
            />

            <TutorPanel
              document={document}
              curriculumId={curriculum?.id ?? null}
              lesson={activeLesson}
              activeTopic={activeTopic}
              sections={document.sections}
              frames={frames}
              activeStepIndex={stepIndex}
              whiteboardContext={whiteboardContext}
              generating={generatingLesson}
              onSelectTopic={onSelectTopic}
              onSelectStep={(idx) => {
                setIsPlaying(false)
                setStepIndex(idx)
              }}
              onInspectPage={onInspectPage}
              onFocusRegenerate={async (question) => {
                await onGenerate({
                  selectedSectionId: activeLesson.generation_metadata.selected_section_id,
                  preferences: {
                    learning_goal: question,
                    target_level: 'auto',
                    pacing: 'balanced',
                    focus_notes: `Student follow-up question: ${question}`,
                  },
                  forceRegenerate: true,
                })
              }}
            />
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#e5dfd2] bg-[#fcfbf7]/80 px-4 py-2.5 text-xs text-[#5c6155]">
            <span className="flex items-center gap-2 font-mono text-[11px]">
              <Layers className="h-3.5 w-3.5 text-[#436b4f]" />
              {activeLesson.generation_metadata.provider} ·{' '}
              {activeLesson.generation_metadata.model}
              {activeLesson.generation_metadata.fallback_used && ' · Fallback model'}
              {activeLesson.generation_metadata.reused_cached && ' · Loaded from SQLite'}
            </span>
            <button
              type="button"
              onClick={() => onChangeSubTab('curriculum')}
              className="cursor-pointer rounded-lg border border-[#ded8ca] bg-white px-3 py-1 font-medium text-[#2d3b31] hover:border-[#b85d38]"
            >
              Customize / Regenerate Path
            </button>
          </div>
        </div>
      )}

      {/* Experience 2: Day 7 Curriculum Planner + Quick Staged Lesson Planner */}
      {subTab === 'curriculum' && (
        <div className="space-y-6">
          <CurriculumPanel
            document={document}
            knowledge={knowledge}
            curriculum={curriculum}
            status={curriculumStatus}
            busy={curriculumBusy}
            error={curriculumError}
            activeClassroomLessonId={activeLesson?.lesson_id ?? null}
            onBuildCurriculum={async (prefs, options) => {
              if (onBuildCurriculum) await onBuildCurriculum(prefs, options)
            }}
            onRegenerate={async (prefs) => {
              if (onRegenerateCurriculum) await onRegenerateCurriculum(prefs)
            }}
            onOpenKnowledgeTab={() => onChangeSubTab('knowledge')}
            onOpenLessonInClassroom={(lesson) => {
              if (onOpenCurriculumLesson) onOpenCurriculumLesson(lesson)
            }}
            onInspectPage={onInspectPage}
          />

          <LessonGeneratorCard
            document={document}
            lessons={lessons}
            activeLessonId={activeLesson?.lesson_id ?? null}
            generating={generatingLesson}
            generationStatus={generationStatus}
            errorInfo={lessonErrorInfo}
            onGenerate={onGenerate}
            onSelectSavedLesson={onSelectSavedLesson}
          />
          {activeLesson && (
            <LessonPlanPanel
              lesson={activeLesson}
              sections={document.sections}
              selectedTopicId={selectedTopicId}
              onSelectTopic={onSelectTopic}
              onInspectPage={onInspectPage}
            />
          )}
        </div>
      )}

      {/* Experience 2.5: Structured Document Understanding & Knowledge Explorer */}
      {subTab === 'knowledge' && (
        <KnowledgeExplorer
          document={document}
          knowledge={knowledge}
          status={knowledgeStatus}
          busy={understandingBusy}
          error={understandingError}
          onAnalyze={async (options) => {
            if (onAnalyzeKnowledge) await onAnalyzeKnowledge(options)
          }}
          onRetry={async () => {
            if (onRetryKnowledge) await onRetryKnowledge()
          }}
          onInspectPage={onInspectPage}
        />
      )}

      {/* Experience 3: Source Document Reader & Citations */}
      {subTab === 'source' && (
        <div className="space-y-5">
          {returnedFromCitation && (
            <div
              aria-label="Source Explorer"
              className="space-y-2.5 rounded-xl border border-[#dfc8b6] bg-[#f8efe7] px-4 py-3 text-xs text-[#6e3f23]"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="min-w-0 space-y-0.5">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-medium">
                      Inspecting source citation on Page {currentPage}.
                    </span>
                    {citationTarget?.paragraphIndex != null && (
                      <span className="rounded-full bg-[#ecd8c6] px-2 py-0.5 font-mono text-[10px] text-[#6e3f23]">
                        Paragraph {citationTarget.paragraphIndex + 1}
                      </span>
                    )}
                    {citationTarget?.sectionTitle && (
                      <span className="rounded-full bg-white/80 px-2 py-0.5 font-mono text-[10px] text-[#5c5345]">
                        {citationTarget.sectionTitle}
                      </span>
                    )}
                  </div>
                  {citationTarget?.claimText && (
                    <p className="m-0 break-words text-[11px] text-[#4f3422]">
                      <strong>Supports claim:</strong> &ldquo;{citationTarget.claimText}&rdquo;
                    </p>
                  )}
                </div>

                <button
                  type="button"
                  onClick={onReturnFromCitation}
                  className="inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg bg-[#b85d38] px-3 py-1.5 font-medium text-white hover:bg-[#9c4c2b]"
                >
                  <ArrowLeft className="h-3.5 w-3.5" />
                  {citationReturnLabel}
                </button>
              </div>

              {citationTarget?.excerpt && (
                <blockquote className="m-0 rounded-lg border border-[#e4ccb9] bg-white/85 px-3 py-2 text-[11px] leading-relaxed text-[#3c3026]">
                  &ldquo;{citationTarget.excerpt}&rdquo;
                </blockquote>
              )}

              {citationTarget?.citations && citationTarget.citations.length > 1 && (
                <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                  <span className="font-mono text-[10px] text-[#7b5237] uppercase">
                    All claim passages ({citationTarget.citations.length}):
                  </span>
                  {citationTarget.citations.map((cit) => {
                    const isActiveCit =
                      cit.evidence_id === citationTarget.evidenceId ||
                      (cit.page_number === currentPage &&
                        cit.paragraph_index === citationTarget.paragraphIndex)
                    return (
                      <button
                        key={cit.evidence_id}
                        type="button"
                        onClick={() =>
                          onInspectPage(cit.page_number, {
                            pageNumber: cit.page_number,
                            evidenceId: cit.evidence_id,
                            paragraphIndex: cit.paragraph_index,
                            startOffset: cit.start_offset,
                            endOffset: cit.end_offset,
                            excerpt: cit.excerpt,
                            claimText: citationTarget.claimText,
                            sectionTitle:
                              document.sections.find((s) => s.id === cit.section_id)?.title ??
                              null,
                            supportType: citationTarget.supportType,
                            citations: citationTarget.citations,
                          })
                        }
                        className={`cursor-pointer rounded-full border px-2 py-0.5 font-mono text-[10px] transition-colors ${
                          isActiveCit
                            ? 'border-[#9c4c2b] bg-[#b85d38] text-white'
                            : 'border-[#d9c0ab] bg-white text-[#5c3d28] hover:border-[#b85d38]'
                        }`}
                      >
                        Page {cit.page_number} · ¶{cit.paragraph_index + 1}
                      </button>
                    )
                  })}
                </div>
              )}
            </div>
          )}

          <DocumentOverview
            document={document}
            extracting={extractingDocument}
            extractError={extractError}
            onReextract={onReextractDocument}
          />

          <div className="grid grid-cols-1 gap-5 xl:grid-cols-[320px_minmax(0,1fr)]">
            <SectionOutline
              sections={document.sections}
              headingSource={document.heading_source}
              currentPage={currentPage}
              onJumpToPage={onSelectPage}
            />
            <PageTextExplorer
              pages={document.pages}
              currentPage={currentPage}
              highlightTarget={returnedFromCitation ? citationTarget : null}
              onSelectPage={onSelectPage}
            />
          </div>
        </div>
      )}
    </div>
  )
}
