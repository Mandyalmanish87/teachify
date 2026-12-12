import { Suspense, lazy, useCallback, useEffect, useMemo, useState } from 'react'
import {
  ArrowLeft,
  Bookmark,
  BookMarked,
  BookOpen,
  BookOpenText,
  ClipboardCheck,
  Layers,
  Loader2,
  NotebookPen,
  Presentation,
  SlidersHorizontal,
  Sparkles,
} from 'lucide-react'
import type { DocumentDetail, DocumentSummary } from '../../types/document'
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
  Lecture,
  LectureContextSnapshot,
  LectureProgress,
  LectureSummary,
} from '../../types/lecture'
import type {
  LessonErrorInfo,
  LessonGenerationStatus,
  LessonPlan,
  LessonPreferences,
  LessonSummary,
} from '../../types/lesson'
import type { CitationInspectionTarget } from '../../types/qa'
import type { SavedLessonRecord } from '../../types/studyRecords'
import {
  generateLecture,
  getLecture,
  listDocumentLectures,
  regenerateLecture,
  updateLectureProgress,
} from '../../api/lectures'
import { generateWhiteboardScene } from '../../api/whiteboard'
import type { WhiteboardFrameScene, WhiteboardSceneSequence } from '../../types/whiteboard'
import { DocumentOverview } from '../DocumentOverview'
import { LessonNotesPanel } from '../StudyRecords/LessonNotesPanel'
import { LessonGeneratorCard } from '../LessonPlanner/LessonGeneratorCard'
import { LessonPlanPanel } from '../LessonPlanner/LessonPlanPanel'
import { PageTextExplorer } from '../PageTextExplorer'
import { SectionOutline } from '../SectionOutline'
import { TeachingWhiteboard } from './TeachingWhiteboard'
import { TutorPanel } from './TutorPanel'

const CurriculumPanel = lazy(() =>
  import('../Curriculum/CurriculumPanel').then((m) => ({ default: m.CurriculumPanel })),
)
const LecturePlayer = lazy(() =>
  import('../Lecture/LecturePlayer').then((m) => ({ default: m.LecturePlayer })),
)
const KnowledgeExplorer = lazy(() =>
  import('../Knowledge/KnowledgeExplorer').then((m) => ({ default: m.KnowledgeExplorer })),
)
const QuizWorkspace = lazy(() =>
  import('../Quiz/QuizWorkspace').then((m) => ({ default: m.QuizWorkspace })),
)
const ClassroomGenerationPanel = lazy(() =>
  import('../Scenes/ClassroomGenerationPanel').then((m) => ({
    default: m.ClassroomGenerationPanel,
  })),
)

function TabSuspenseFallback({ label }: { label: string }) {
  return (
    <div className="rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-6 text-xs text-[#5c6155]">
      Loading {label}…
    </div>
  )
}
import {
  buildWhiteboardContextSnapshot,
  reconstructSceneAtStep,
} from './whiteboardSceneReducer'
import { buildBoardFrames } from './whiteboardSteps'

export type ClassroomSubTab =
  | 'scenes'
  | 'whiteboard'
  | 'lecture'
  | 'quiz'
  | 'curriculum'
  | 'knowledge'
  | 'source'

function documentToFallbackTutorPlan(doc: DocumentDetail): LessonPlan {
  const firstPage = doc.pages[0]?.page_number ?? 1
  const title = doc.metadata.title || doc.filename
  return {
    lesson_id: `doc_quiz_${doc.document_id}`,
    document_id: doc.document_id,
    document_title: title,
    document_type: 'other',
    subject: doc.metadata.subject || 'Document Study',
    overview: `Grounded review and assessment for ${doc.filename}.`,
    teaching_sequence_rationale: `Grounded review and assessment for ${doc.filename}.`,
    source_refs: [
      {
        document_id: doc.document_id,
        page_number: firstPage,
        section_id: doc.sections[0]?.id ?? null,
        quote_snippet: '',
      },
    ],
    generation_metadata: {
      provider: 'local',
      model: 'local',
      latency_ms: 0,
      selected_section_id: doc.sections[0]?.id ?? null,
      context_strategy: 'full_document',
      pages_used: [firstPage],
      context_truncated: false,
      input_tokens: null,
      output_tokens: null,
      reused_cached: false,
    },
    created_at: doc.created_at,
    topics: [
      {
        id: doc.sections[0]?.id ?? `top_${doc.document_id}`,
        order_index: 0,
        title,
        summary: `Source-grounded study assistance for ${doc.filename}.`,
        supplementary_guidance: '',
        subtopics: [],
        estimated_minutes: 10,
        prerequisites: [],
        teaching_strategy: {
          approach: 'Source-guided Q&A',
          rationale: 'Connects quiz answers to PDF passages.',
          pacing_minutes: 10,
          adaptation_notes: '',
        },
        learning_objectives: [],
        key_concepts: [],
        equations: [],
        examples: [],
        visual_suggestions: [],
        quiz_questions: [],
        source_refs: [
          {
            document_id: doc.document_id,
            page_number: firstPage,
            section_id: doc.sections[0]?.id ?? null,
            quote_snippet: '',
          },
        ],
      },
    ],
  }
}

function lectureToFallbackTutorPlan(lec: Lecture): LessonPlan {
  const firstRefs = lec.sections[0]?.source_refs.length
    ? lec.sections[0].source_refs
    : [{ document_id: lec.document_id, page_number: 1, section_id: null, quote_snippet: '' }]
  return {
    lesson_id: lec.lesson_id || lec.id,
    document_id: lec.document_id,
    document_title: lec.document_title || lec.title,
    document_type: 'textbook',
    subject: lec.subject,
    overview: lec.description,
    teaching_sequence_rationale: lec.description,
    topics: lec.sections.map((sec, idx) => ({
      id: lec.topic_id || sec.id,
      order_index: idx,
      title: sec.title,
      summary: sec.description || lec.description,
      supplementary_guidance: '',
      subtopics: sec.segments.map((s) => s.heading),
      prerequisites: lec.prerequisites,
      estimated_minutes: Math.max(1, Math.round(sec.estimated_duration_seconds / 60)),
      teaching_strategy: {
        approach: 'structured_lecture',
        rationale: lec.description,
        pacing_minutes: lec.estimated_duration_minutes,
        adaptation_notes: '',
      },
      learning_objectives: lec.learning_objectives.slice(0, 3).map((obj, oIdx) => ({
        id: `${sec.id}-obj-${oIdx}`,
        description: obj,
        bloom_level: 'understand',
        source_refs: sec.source_refs.length ? sec.source_refs : firstRefs,
      })),
      key_concepts: [],
      equations: [],
      visual_suggestions: [],
      examples: [],
      quiz_questions: [],
      source_refs: sec.source_refs.length ? sec.source_refs : firstRefs,
    })),
    source_refs: firstRefs,
    generation_metadata: {
      provider: lec.generation_metadata.provider,
      model: lec.generation_metadata.model,
      input_tokens: null,
      output_tokens: null,
      latency_ms: lec.generation_metadata.latency_ms,
      pages_used: [],
      context_truncated: false,
      reused_cached: lec.generation_metadata.reused_cached,
      selected_section_id: null,
      fallback_used: lec.generation_metadata.fallback_used,
      context_strategy: 'section_focused',
    },
    created_at: lec.created_at,
  }
}

interface ClassroomViewProps {
  document: DocumentDetail | null
  documents?: DocumentSummary[]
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
  savedLessons?: SavedLessonRecord[]
  openNotesRequestNonce?: number
  onToggleBookmark?: (lessonId: string, documentId: string) => Promise<void>
  onNotesChanged?: () => void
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
  documents = [],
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
  savedLessons = [],
  openNotesRequestNonce = 0,
  onToggleBookmark,
  onNotesChanged,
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
  const [pendingRichVisualId, setPendingRichVisualId] = useState<string | null>(null)

  // Day 13 AI Lecture state
  const [lectures, setLectures] = useState<LectureSummary[]>([])
  const [activeLecture, setActiveLecture] = useState<Lecture | null>(null)
  const [activeLectureSegmentId, setActiveLectureSegmentId] = useState<string | null>(null)
  const [loadingLectures, setLoadingLectures] = useState(false)
  const [generatingLecture, setGeneratingLecture] = useState(false)
  const [lectureProgressText, setLectureProgressText] = useState('')
  const [lectureError, setLectureError] = useState('')
  const [notesOpen, setNotesOpen] = useState(false)
  const [bookmarkBusy, setBookmarkBusy] = useState(false)
  const [notesCountForLesson, setNotesCountForLesson] = useState<number | null>(null)
  const [lectureReturnTarget, setLectureReturnTarget] = useState<{
    lectureId: string
    segmentId: string
    heading: string
    visualSpec?: NonNullable<Lecture['sections'][0]['segments'][0]['visual_demonstration']>['visual_spec']
  } | null>(null)
  const [externalTutorPrompt, setExternalTutorPrompt] = useState<{
    prompt: string
    nonce: number
    startNewChat?: boolean
  } | null>(null)

  const activeTopicIndex = useMemo(() => {
    if (!activeLesson || activeLesson.topics.length === 0) return 0
    const idx = activeLesson.topics.findIndex((t) => t.id === selectedTopicId)
    return idx >= 0 ? idx : 0
  }, [activeLesson, selectedTopicId])

  const activeTopic = activeLesson?.topics[activeTopicIndex] ?? null

  useEffect(() => {
    if (openNotesRequestNonce > 0) {
      setNotesOpen(true)
    }
  }, [openNotesRequestNonce])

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
        ? whiteboardScene?.rich_visuals?.find((rv) => rv.id === activeRichVisualId) ??
          (lectureReturnTarget?.visualSpec?.id === activeRichVisualId
            ? lectureReturnTarget.visualSpec
            : null)
        : null,
    [activeRichVisualId, whiteboardScene, lectureReturnTarget],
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
    if (!pendingRichVisualId) return
    if (
      whiteboardScene?.rich_visuals?.some((rv) => rv.id === pendingRichVisualId) ||
      lectureReturnTarget?.visualSpec?.id === pendingRichVisualId
    ) {
      setActiveRichVisualId(pendingRichVisualId)
      setPendingRichVisualId(null)
    }
  }, [pendingRichVisualId, whiteboardScene?.id, lectureReturnTarget])

  const loadLecturesForDoc = useCallback(
    async (docId: string, preferredLectureId?: string | null) => {
      setLoadingLectures(true)
      setLectureError('')
      try {
        const list = await listDocumentLectures(docId)
        setLectures(list)
        const chosen =
          (preferredLectureId
            ? list.find((item) => item.id === preferredLectureId)
            : undefined) ??
          list.find((item) => item.status === 'completed' && item.is_active) ??
          list.find((item) => item.status === 'completed') ??
          list[0]
        if (chosen && chosen.section_count > 0) {
          const detail = await getLecture(chosen.id)
          setActiveLecture(detail)
          const firstSeg = detail.sections[0]?.segments[0]?.id ?? null
          setActiveLectureSegmentId(detail.progress?.current_segment_id ?? firstSeg)
        } else {
          setActiveLecture(null)
          setActiveLectureSegmentId(null)
        }
      } catch {
        setLectures([])
        setActiveLecture(null)
        setActiveLectureSegmentId(null)
      } finally {
        setLoadingLectures(false)
      }
    },
    [],
  )

  useEffect(() => {
    if (!document) {
      setLectures([])
      setActiveLecture(null)
      setActiveLectureSegmentId(null)
      return
    }
    setLectureReturnTarget(null)
    void loadLecturesForDoc(document.document_id)
  }, [document?.document_id, loadLecturesForDoc])

  const lectureContext: LectureContextSnapshot | null = useMemo(() => {
    if (subTab !== 'lecture' || !activeLecture) return null
    const flat: Array<{ sectionTitle: string; sectionId: string; segment: Lecture['sections'][0]['segments'][0] }> = []
    for (const sec of activeLecture.sections) {
      for (const seg of sec.segments) {
        flat.push({ sectionTitle: sec.title, sectionId: sec.id, segment: seg })
      }
    }
    if (flat.length === 0) return null
    const idx = Math.max(
      0,
      flat.findIndex((item) => item.segment.id === activeLectureSegmentId),
    )
    const cur = flat[idx]
    const prev = idx > 0 ? flat[idx - 1] : null
    const seg = cur.segment
    const eqLabels = seg.equations.map((e) => `${e.label}: ${e.latex}`).slice(0, 6)
    const pages = Array.from(
      new Set([
        ...seg.source_refs.map((r) => r.page_number),
        ...seg.equations.flatMap((e) => e.source_refs.map((r) => r.page_number)),
      ]),
    ).slice(0, 10)
    return {
      lecture_id: activeLecture.id,
      lecture_title: activeLecture.title,
      topic_title: activeLecture.topic_title,
      section_id: cur.sectionId,
      section_title: cur.sectionTitle,
      segment_id: seg.id,
      segment_heading: seg.heading,
      segment_type: seg.segment_type,
      segment_excerpt: seg.body.slice(0, 900),
      previous_section_title: prev ? prev.sectionTitle : '',
      previous_segment_heading: prev ? prev.segment.heading : '',
      equations: eqLabels,
      visual_id: seg.visual_demonstration?.visual_id ?? seg.visual_id ?? null,
      visual_title: seg.visual_demonstration?.title ?? '',
      source_pages: pages,
    }
  }, [subTab, activeLecture, activeLectureSegmentId])

  const handleSelectSavedLecture = useCallback(async (lectureId: string) => {
    setLectureError('')
    try {
      const detail = await getLecture(lectureId)
      setActiveLecture(detail)
      const firstSeg = detail.sections[0]?.segments[0]?.id ?? null
      setActiveLectureSegmentId(detail.progress?.current_segment_id ?? firstSeg)
    } catch (err) {
      setLectureError(err instanceof Error ? err.message : 'Unable to load lecture.')
    }
  }, [])

  const handleGenerateLecture = useCallback(
    async (params: {
      curriculumId: string | null
      lessonId: string | null
      topicId: string | null
      topicTitle: string
      focusPrompt: string
      forceRegenerate?: boolean
      resume?: boolean
    }) => {
      if (!document || generatingLecture) return
      setGeneratingLecture(true)
      setLectureError('')
      setLectureProgressText(
        `Planning lecture outline and retrieving verified evidence for ${params.topicTitle || document.filename}…`,
      )
      try {
        const created = await generateLecture({
          document_id: document.document_id,
          curriculum_id: params.curriculumId,
          lesson_id: params.lessonId,
          topic_id: params.topicId,
          topic_title: params.topicTitle,
          focus_prompt: params.focusPrompt,
          force_regenerate: params.forceRegenerate ?? false,
          resume: params.resume ?? true,
        })
        setActiveLecture(created)
        const firstSeg = created.sections[0]?.segments[0]?.id ?? null
        setActiveLectureSegmentId(created.progress?.current_segment_id ?? firstSeg)
        const list = await listDocumentLectures(document.document_id)
        setLectures(list)
      } catch (err) {
        setLectureError(err instanceof Error ? err.message : 'Failed to generate lecture.')
        const list = await listDocumentLectures(document.document_id)
        setLectures(list)
      } finally {
        setGeneratingLecture(false)
        setLectureProgressText('')
      }
    },
    [document, generatingLecture],
  )

  const handleRegenerateLecture = useCallback(
    async (lectureId: string, focusPrompt?: string) => {
      if (!document || generatingLecture) return
      setGeneratingLecture(true)
      setLectureError('')
      setLectureProgressText('Generating new lecture version while retaining prior version…')
      try {
        const nextVer = await regenerateLecture(lectureId, {
          focus_prompt: focusPrompt || null,
          replace_version: false,
        })
        setActiveLecture(nextVer)
        const firstSeg = nextVer.sections[0]?.segments[0]?.id ?? null
        setActiveLectureSegmentId(nextVer.progress?.current_segment_id ?? firstSeg)
        const list = await listDocumentLectures(document.document_id)
        setLectures(list)
      } catch (err) {
        setLectureError(err instanceof Error ? err.message : 'Failed to regenerate lecture.')
      } finally {
        setGeneratingLecture(false)
        setLectureProgressText('')
      }
    },
    [document, generatingLecture],
  )

  const handlePersistLectureProgress = useCallback(
    async (
      lectureId: string,
      update: {
        current_section_id?: string
        current_segment_id?: string
        completed_segment_id?: string
        mark_segment_complete?: boolean
        is_completed?: boolean
      },
    ): Promise<LectureProgress | null> => {
      try {
        const updated = await updateLectureProgress(lectureId, update)
        setActiveLecture((prev) =>
          prev && prev.id === lectureId ? { ...prev, progress: updated } : prev,
        )
        return updated
      } catch {
        return null
      }
    },
    [],
  )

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
          {(() => {
            const targetLessonId = activeLesson?.lesson_id ?? activeLecture?.lesson_id ?? null
            const targetLessonTitle =
              activeLesson?.subject ||
              activeLecture?.title ||
              docTitle
            if (!targetLessonId) return null
            const isSaved = savedLessons.some((s) => s.lesson_id === targetLessonId)
            return (
              <>
                {onToggleBookmark && (
                  <button
                    type="button"
                    disabled={bookmarkBusy}
                    aria-pressed={isSaved}
                    onClick={async () => {
                      setBookmarkBusy(true)
                      try {
                        await onToggleBookmark(targetLessonId, document.document_id)
                      } finally {
                        setBookmarkBusy(false)
                      }
                    }}
                    className={`inline-flex cursor-pointer items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-medium transition-colors ${
                      isSaved
                        ? 'border-[#b85d38] bg-[#f8eae6] text-[#9c4c2b]'
                        : 'border-[#ded8ca] bg-[#f6f3eb] text-[#2d3129] hover:border-[#b85d38]/60'
                    }`}
                  >
                    <Bookmark className={`h-3.5 w-3.5 ${isSaved ? 'fill-[#b85d38]' : ''}`} />
                    <span>{isSaved ? 'Saved Lesson' : 'Save Lesson'}</span>
                  </button>
                )}

                <button
                  type="button"
                  onClick={() => setNotesOpen(true)}
                  title={`Open personal notes for ${targetLessonTitle}`}
                  className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-[#ded8ca] bg-[#f6f3eb] px-3 py-1.5 text-xs font-medium text-[#2d3129] hover:border-[#2d3b31]"
                >
                  <NotebookPen className="h-3.5 w-3.5 text-[#355c37]" />
                  <span>
                    Notes{notesCountForLesson !== null && notesCountForLesson > 0 ? ` (${notesCountForLesson})` : ''}
                  </span>
                </button>
              </>
            )
          })()}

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
              aria-selected={subTab === 'scenes'}
              onClick={() => onChangeSubTab('scenes')}
              className={`inline-flex cursor-pointer items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium ${
                subTab === 'scenes'
                  ? 'bg-[#2d3b31] text-[#fcfbf7]'
                  : 'text-[#4d5247] hover:bg-[#e8e3d6]'
              }`}
            >
              <Sparkles className="h-3.5 w-3.5" />
              <span>AI Classroom</span>
            </button>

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
              aria-selected={subTab === 'lecture'}
              onClick={() => onChangeSubTab('lecture')}
              className={`inline-flex cursor-pointer items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium ${
                subTab === 'lecture'
                  ? 'bg-[#2d3b31] text-[#fcfbf7]'
                  : 'text-[#4d5247] hover:bg-[#e8e3d6]'
              }`}
            >
              <BookOpen className="h-3.5 w-3.5" />
              <span>
                Lecture{lectures.length > 0 ? ` (${lectures.length})` : ''}
              </span>
            </button>

            <button
              type="button"
              role="tab"
              aria-selected={subTab === 'quiz'}
              onClick={() => onChangeSubTab('quiz')}
              className={`inline-flex cursor-pointer items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium ${
                subTab === 'quiz'
                  ? 'bg-[#2d3b31] text-[#fcfbf7]'
                  : 'text-[#4d5247] hover:bg-[#e8e3d6]'
              }`}
            >
              <ClipboardCheck className="h-3.5 w-3.5" />
              <span>Practice &amp; Quizzes</span>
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
          {lectureReturnTarget && (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#cfd9cf] bg-[#eef5ed] px-4 py-2.5 text-xs text-[#213a23]">
              <span>
                Inspecting visual demonstration from Lecture:{' '}
                <strong>{lectureReturnTarget.heading}</strong>
              </span>
              <button
                type="button"
                onClick={() => {
                  const targetSegId = lectureReturnTarget.segmentId
                  setLectureReturnTarget(null)
                  setActiveLectureSegmentId(targetSegId)
                  onChangeSubTab('lecture')
                }}
                className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-[#2d3b31] px-3 py-1 font-medium text-[#fcfbf7] hover:bg-[#212b24]"
              >
                <ArrowLeft className="h-3.5 w-3.5" />
                <span>Return to Lecture</span>
              </button>
            </div>
          )}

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
              externalRichVisual={lectureReturnTarget?.visualSpec ?? null}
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

      {/* Main Experience 1.5: Day 13 AI Lecture Mode + Contextual Tutor */}
      {subTab === 'lecture' && (
        <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-[minmax(0,1.75fr)_minmax(330px,1fr)]">
          <Suspense fallback={<TabSuspenseFallback label="Lecture Player" />}>
          <LecturePlayer
            document={document}
            knowledge={knowledge}
            curriculum={curriculum}
            activeLesson={activeLesson}
            lectures={lectures}
            activeLecture={activeLecture}
            activeSegmentId={activeLectureSegmentId}
            loadingLectures={loadingLectures}
            generatingLecture={generatingLecture}
            generationProgressText={lectureProgressText}
            lectureError={lectureError}
            onSelectLecture={(id) => void handleSelectSavedLecture(id)}
            onGenerateLecture={handleGenerateLecture}
            onRegenerateLecture={handleRegenerateLecture}
            onNavigateSegment={(_secId, segId) => setActiveLectureSegmentId(segId)}
            onPersistProgress={handlePersistLectureProgress}
            onInspectPage={onInspectPage}
            onOpenVisualInWhiteboard={(visualId, returnSegId) => {
              const foundSeg = activeLecture?.sections
                .flatMap((s) => s.segments)
                .find((s) => s.id === returnSegId)
              setLectureReturnTarget({
                lectureId: activeLecture?.id ?? '',
                segmentId: returnSegId,
                heading: foundSeg?.heading ?? 'Current Segment',
                visualSpec: foundSeg?.visual_demonstration?.visual_spec ?? null,
              })
              setPendingRichVisualId(visualId)
              setActiveRichVisualId(visualId)
              onChangeSubTab('whiteboard')
            }}
            onAskTutorAboutSegment={(prompt) =>
              setExternalTutorPrompt((prev) => ({
                prompt,
                nonce: (prev?.nonce ?? 0) + 1,
              }))
            }
          />
          </Suspense>

          {(() => {
            const tutorPlan =
              activeLesson ??
              (activeLecture ? lectureToFallbackTutorPlan(activeLecture) : null)
            const tutorTopic =
              (activeLesson ? activeTopic : null) ??
              tutorPlan?.topics[0] ??
              null
            if (!tutorPlan || !tutorTopic) {
              return (
                <aside className="rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-5 text-xs text-[#5c6155]">
                  Generate or select a lecture or topic to unlock the synchronized AI Tutor sidebar.
                </aside>
              )
            }
            return (
              <TutorPanel
                document={document}
                curriculumId={curriculum?.id ?? null}
                lesson={tutorPlan}
                activeTopic={tutorTopic}
                sections={document.sections}
                frames={frames}
                activeStepIndex={stepIndex}
                whiteboardContext={null}
                lectureContext={lectureContext}
                externalPromptRequest={externalTutorPrompt}
                generating={generatingLesson || generatingLecture}
                onSelectTopic={onSelectTopic}
                onSelectStep={(idx) => {
                  setIsPlaying(false)
                  setStepIndex(idx)
                }}
                onInspectPage={onInspectPage}
                onFocusRegenerate={async (question) => {
                  await onGenerate({
                    selectedSectionId: tutorPlan.generation_metadata.selected_section_id,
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
            )
          })()}
        </div>
      )}

      {/* Main Experience 1.75: Day 16 Practice & Quizzes + Synchronized Tutor */}
      {subTab === 'quiz' && (
        <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-[minmax(0,1.75fr)_minmax(330px,1fr)]">
          <Suspense fallback={<TabSuspenseFallback label="Quiz Workspace" />}>
          <QuizWorkspace
            documentId={document.document_id}
            documentFilename={document.filename}
            sections={document.sections}
            topics={knowledge?.chapters.flatMap((ch) => ch.topics) ?? []}
            curriculumLessons={curriculum?.lessons ?? []}
            lectures={lectures}
            activeLectureId={activeLecture?.id ?? lectures[0]?.id ?? null}
            activeCurriculumId={curriculum?.id ?? null}
            activeLessonId={activeLecture?.lesson_id ?? curriculum?.lessons[0]?.id ?? null}
            onInspectPage={onInspectPage}
            onAskTutor={(prompt) =>
              setExternalTutorPrompt((prev) => ({
                prompt,
                nonce: (prev?.nonce ?? 0) + 1,
                startNewChat: true,
              }))
            }
            onJumpToLecture={(segmentId) => {
              if (segmentId) setActiveLectureSegmentId(segmentId)
              onChangeSubTab('lecture')
            }}
          />
          </Suspense>

          {(() => {
            const quizTutorPlan =
              activeLesson ??
              (activeLecture
                ? lectureToFallbackTutorPlan(activeLecture)
                : documentToFallbackTutorPlan(document))
            const quizTutorTopic =
              (activeLesson ? activeTopic : null) ?? quizTutorPlan.topics[0]
            return (
              <TutorPanel
                document={document}
                curriculumId={curriculum?.id ?? null}
                lesson={quizTutorPlan}
                activeTopic={quizTutorTopic}
                sections={document.sections}
                frames={frames}
                activeStepIndex={stepIndex}
                whiteboardContext={null}
                lectureContext={lectureContext}
                externalPromptRequest={externalTutorPrompt}
                generating={generatingLesson || generatingLecture}
                onSelectTopic={onSelectTopic}
                onSelectStep={(idx) => {
                  setIsPlaying(false)
                  setStepIndex(idx)
                }}
                onInspectPage={onInspectPage}
                onFocusRegenerate={async (question) => {
                  await onGenerate({
                    selectedSectionId: quizTutorPlan.generation_metadata.selected_section_id,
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
            )
          })()}
        </div>
      )}

      {/* Experience 2: Day 7 Curriculum Planner + Quick Staged Lesson Planner */}
      {subTab === 'curriculum' && (
        <div className="space-y-6">
          <Suspense fallback={<TabSuspenseFallback label="Curriculum Planner" />}>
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
            onOpenLessonLecture={(curLes) => {
              onChangeSubTab('lecture')
              void handleGenerateLecture({
                curriculumId: curriculum?.id ?? null,
                lessonId: curLes.id,
                topicId: curLes.topic_ids[0] ?? null,
                topicTitle: curLes.title,
                focusPrompt: '',
              })
            }}
            onInspectPage={onInspectPage}
          />
          </Suspense>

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
        <Suspense fallback={<TabSuspenseFallback label="Knowledge Explorer" />}>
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
        </Suspense>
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

      {subTab === 'scenes' && (
        <Suspense fallback={<TabSuspenseFallback label="Interactive Classroom Scenes" />}>
          <ClassroomGenerationPanel
            initialDocumentId={document.document_id}
            documents={documents.length > 0 ? documents : [document]}
            sections={document.sections}
            onInspectPage={onInspectPage}
          />
        </Suspense>
      )}

      {notesOpen && (activeLesson?.lesson_id ?? activeLecture?.lesson_id) && (
        <LessonNotesPanel
          lessonId={activeLesson?.lesson_id ?? activeLecture?.lesson_id ?? ''}
          lessonTitle={activeLesson?.subject || activeLecture?.title || docTitle}
          documentTitle={docTitle}
          activeTopicId={activeTopic?.id ?? null}
          onNotesChanged={(cnt) => {
            setNotesCountForLesson(cnt)
            onNotesChanged?.()
          }}
          onClose={() => setNotesOpen(false)}
        />
      )}
    </div>
  )
}
