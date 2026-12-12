import { Suspense, lazy, useCallback, useEffect, useRef, useState } from 'react'
import { fetchAuthStatusSafe, logoutAccount } from './api/auth'
import { ApiError } from './api/client'
import { fetchWorkspaceSnapshot } from './api/dashboard'
import {
  clearLessonHistory,
  deleteLessonNote,
  listAllNotes,
  listLessonHistory,
  listSavedLessons,
  recordLessonHistory,
  removeSavedLesson,
  saveLessonBookmark,
} from './api/studyRecords'
import {
  deleteDocument,
  extractDocument,
  fetchHealth,
  getDocument,
  uploadDocument,
} from './api/documents'
import {
  generateDocumentCurriculum,
  getDocumentCurriculum,
  getDocumentCurriculumStatus,
  regenerateCurriculum,
} from './api/curricula'
import {
  getDocumentKnowledge,
  getDocumentUnderstandingStatus,
  retryDocumentUnderstanding,
  understandDocument,
} from './api/knowledge'
import {
  generateLesson,
  getLesson,
  getLessonGenerationStatus,
  listDocumentLessons,
} from './api/lessons'
import type { ClassroomSubTab } from './components/Classroom/ClassroomView'
import { curriculumLessonToClassroomPlan } from './components/Curriculum/curriculumToClassroom'

const AuthPanel = lazy(() =>
  import('./components/Auth/AuthPanel').then((m) => ({ default: m.AuthPanel })),
)
const ClassroomView = lazy(() =>
  import('./components/Classroom/ClassroomView').then((m) => ({ default: m.ClassroomView })),
)
const LibraryView = lazy(() =>
  import('./components/Library/LibraryView').then((m) => ({ default: m.LibraryView })),
)

function ViewSuspenseFallback() {
  return (
    <div className="rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-6 text-sm text-[#5c6155]">
      Loading learning studio workspace…
    </div>
  )
}
import { HomeView } from './components/Home/HomeView'
import { ClassroomNav } from './components/Layout/ClassroomNav'
import type { AuthStatusResponse } from './types/auth'
import type {
  AppView,
  ComposerMode,
  DocumentWithLessonCount,
} from './types/dashboard'
import type {
  Curriculum,
  CurriculumGenerationStatus,
  CurriculumLesson,
  CurriculumPreferences,
} from './types/curriculum'
import type { DocumentDetail, HealthStatus } from './types/document'
import type {
  DocumentKnowledgeResponse,
  UnderstandingJobStatus,
} from './types/knowledge'
import type {
  LessonErrorInfo,
  LessonGenerationStatus,
  LessonPlan,
  LessonPreferences,
  LessonSummary,
} from './types/lesson'
import type { CitationInspectionTarget } from './types/qa'
import type {
  LessonHistoryRecord,
  LessonNoteRecord,
  LibraryTab,
  SavedLessonRecord,
} from './types/studyRecords'

function describeLessonError(err: unknown): LessonErrorInfo {
  const fallbackMessage =
    err instanceof Error ? err.message : 'Failed to generate learning path.'
  const code = err instanceof ApiError ? err.code : 'api_error'

  switch (code) {
    case 'ai_provider_overloaded':
      return {
        code,
        title: 'Temporary AI Provider Overload',
        message: fallbackMessage,
        guidance:
          'Upstream models are currently busy. Any completed topics remain saved in SQLite—click Resume or retry in a few moments.',
      }
    case 'ai_timeout':
      return {
        code,
        title: 'AI Request Timed Out',
        message: fallbackMessage,
        guidance:
          'The model did not finish within the request deadline. Saved topics can be resumed without starting over.',
      }
    case 'ai_invalid_model':
      return {
        code,
        title: 'Unavailable or Unsupported Model',
        message: fallbackMessage,
        guidance:
          'Verify GEMINI_MODEL and GEMINI_FALLBACK_MODELS in backend/.env point to accessible models.',
      }
    case 'ai_authentication_failed':
      return {
        code,
        title: 'API Authentication Failure',
        message: fallbackMessage,
        guidance: 'Verify GEMINI_API_KEY in backend/.env on the server.',
      }
    case 'ai_not_configured':
      return {
        code,
        title: 'AI Provider Not Configured',
        message: fallbackMessage,
        guidance: 'Add a valid GEMINI_API_KEY in backend/.env and restart the backend.',
      }
    case 'ai_quota_exceeded':
      return {
        code,
        title: 'AI Quota or Rate Limit Exhausted',
        message: fallbackMessage,
        guidance:
          'Wait briefly before retrying or configure additional accessible fallback models.',
      }
    case 'ai_invalid_response':
      return {
        code,
        title: 'Invalid Structured Response',
        message: fallbackMessage,
        guidance:
          'Output failed strict schema or PDF page-citation verification, so invalid data was discarded.',
      }
    case 'document_no_selectable_text':
    case 'invalid_document':
    case 'section_not_found':
      return {
        code,
        title: 'Document Processing Issue',
        message: fallbackMessage,
        guidance: 'Ensure the selected PDF or section contains extracted selectable text.',
      }
    default:
      return {
        code,
        title: 'Lesson Generation Failed',
        message: fallbackMessage,
        guidance: 'Check backend logs or retry generating the learning path.',
      }
  }
}

export default function App() {
  const [activeView, setActiveView] = useState<AppView>('explore')
  const [classroomTab, setClassroomTab] = useState<ClassroomSubTab>('whiteboard')
  const [composerDocId, setComposerDocId] = useState<string>('')

  const [workspaceDocuments, setWorkspaceDocuments] = useState<DocumentWithLessonCount[]>([])
  const [allLessons, setAllLessons] = useState<LessonSummary[]>([])
  const [workspaceLoading, setWorkspaceLoading] = useState(true)
  const [workspaceError, setWorkspaceError] = useState('')

  const [health, setHealth] = useState<HealthStatus | null>(null)
  const [healthError, setHealthError] = useState('')
  const [authStatus, setAuthStatus] = useState<AuthStatusResponse | null>(null)
  const [authModalOpen, setAuthModalOpen] = useState(false)
  const [activeDocument, setActiveDocument] = useState<DocumentDetail | null>(null)
  const [loadingDetail, setLoadingDetail] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [uploadProgress, setUploadProgress] = useState<number | null>(null)
  const [uploadError, setUploadError] = useState('')
  const [lastUploadedDoc, setLastUploadedDoc] = useState<DocumentDetail | null>(null)
  const [deletingId, setDeletingId] = useState<string | null>(null)
  const [extractingDocument, setExtractingDocument] = useState(false)
  const [extractError, setExtractError] = useState('')
  const [currentPage, setCurrentPage] = useState(1)
  const [citationTarget, setCitationTarget] = useState<CitationInspectionTarget | null>(null)
  const [returnedFromCitation, setReturnedFromCitation] = useState(false)
  const [citationReturnTab, setCitationReturnTab] = useState<ClassroomSubTab>('whiteboard')

  const [knowledge, setKnowledge] = useState<DocumentKnowledgeResponse | null>(null)
  const [knowledgeStatus, setKnowledgeStatus] = useState<UnderstandingJobStatus | null>(null)
  const [understandingBusy, setUnderstandingBusy] = useState(false)
  const [understandingError, setUnderstandingError] = useState('')

  const [curriculum, setCurriculum] = useState<Curriculum | null>(null)
  const [curriculumStatus, setCurriculumStatus] =
    useState<CurriculumGenerationStatus | null>(null)
  const [curriculumBusy, setCurriculumBusy] = useState(false)
  const [curriculumError, setCurriculumError] = useState('')

  const [lessons, setLessons] = useState<LessonSummary[]>([])
  const [activeLesson, setActiveLesson] = useState<LessonPlan | null>(null)
  const [savedLessons, setSavedLessons] = useState<SavedLessonRecord[]>([])
  const [allNotes, setAllNotes] = useState<LessonNoteRecord[]>([])
  const [lessonHistory, setLessonHistory] = useState<LessonHistoryRecord[]>([])
  const [recordsLoading, setRecordsLoading] = useState(false)
  const [recordsError, setRecordsError] = useState('')
  const [libraryTab, setLibraryTab] = useState<LibraryTab>('documents')
  const [openNotesRequestNonce, setOpenNotesRequestNonce] = useState(0)
  const lastRecordedHistoryRef = useRef<string>('')
  const [generatingLesson, setGeneratingLesson] = useState(false)
  const [generationStartedAtMs, setGenerationStartedAtMs] = useState<number>(0)
  const [generationStatus, setGenerationStatus] = useState<LessonGenerationStatus | null>(null)
  const [lessonErrorInfo, setLessonErrorInfo] = useState<LessonErrorInfo | null>(null)
  const [selectedTopicId, setSelectedTopicId] = useState<string | null>(null)

  const refreshHealth = useCallback(async () => {
    try {
      const status = await fetchHealth()
      setHealth(status)
      setHealthError('')
    } catch (err) {
      setHealth(null)
      setHealthError(err instanceof Error ? err.message : 'Backend unavailable')
    }
  }, [])

  const loadLessonsForDocument = useCallback(
    async (documentId: string, preferredLessonId?: string) => {
      setLessonErrorInfo(null)
      setSelectedTopicId(null)
      try {
        const [summaries, status] = await Promise.all([
          listDocumentLessons(documentId),
          getLessonGenerationStatus(documentId).catch(() => null),
        ])
        setLessons(summaries)
        setGenerationStatus(status)
        const targetSummary =
          (preferredLessonId
            ? summaries.find((item) => item.lesson_id === preferredLessonId)
            : undefined) ?? summaries[0]
        if (targetSummary) {
          const plan = await getLesson(targetSummary.lesson_id)
          setActiveLesson(plan)
          setSelectedTopicId(plan.topics[0]?.id ?? null)
        } else {
          setActiveLesson(null)
        }
      } catch (err) {
        setLessons([])
        setActiveLesson(null)
        setGenerationStatus(null)
        setLessonErrorInfo(describeLessonError(err))
      }
    },
    [],
  )

  const syncWorkspaceSnapshot = useCallback(async () => {
    try {
      const snapshot = await fetchWorkspaceSnapshot()
      setWorkspaceDocuments(snapshot.documents)
      setAllLessons(snapshot.allLessons)
      setWorkspaceError('')
      if (snapshot.documents.length > 0) {
        setComposerDocId((prev) =>
          snapshot.documents.some((doc) => doc.document_id === prev)
            ? prev
            : snapshot.documents[0].document_id,
        )
      } else {
        setComposerDocId('')
      }
      return snapshot
    } catch (err) {
      setWorkspaceError(
        err instanceof Error ? err.message : 'Unable to connect to backend.',
      )
      return null
    }
  }, [])

  const loadKnowledgeForDocument = useCallback(async (documentId: string) => {
    setUnderstandingError('')
    setCurriculumError('')
    try {
      const [status, cStatus] = await Promise.all([
        getDocumentUnderstandingStatus(documentId),
        getDocumentCurriculumStatus(documentId),
      ])
      setKnowledgeStatus(status)
      setCurriculumStatus(cStatus)

      const existingKnowledge =
        status && status.status !== 'not_started'
          ? await getDocumentKnowledge(documentId).catch(() => null)
          : null
      setKnowledge(existingKnowledge)

      const existingCurriculum =
        cStatus && (cStatus.status === 'ready' || Boolean(cStatus.curriculum_id))
          ? await getDocumentCurriculum(documentId).catch(() => null)
          : null
      setCurriculum(existingCurriculum)
    } catch {
      setKnowledgeStatus(null)
      setKnowledge(null)
      setCurriculumStatus(null)
      setCurriculum(null)
    }
  }, [])

  const refreshWorkspace = useCallback(
    async (selectId?: string) => {
      setWorkspaceLoading(true)
      setWorkspaceError('')
      const snapshot = await syncWorkspaceSnapshot()
      setWorkspaceLoading(false)
      if (!snapshot) return

      const targetId = selectId ?? snapshot.documents[0]?.document_id
      if (targetId) {
        setLoadingDetail(true)
        try {
          const detail = await getDocument(targetId)
          setActiveDocument(detail)
          setCurrentPage(1)
          await Promise.all([
            loadLessonsForDocument(targetId),
            loadKnowledgeForDocument(targetId),
          ])
        } catch (err) {
          setUploadError(
            err instanceof Error ? err.message : 'Failed to load document.',
          )
        } finally {
          setLoadingDetail(false)
        }
      } else {
        setActiveDocument(null)
        setLessons([])
        setActiveLesson(null)
        setGenerationStatus(null)
        setSelectedTopicId(null)
        setKnowledge(null)
        setKnowledgeStatus(null)
        setCurriculum(null)
        setCurriculumStatus(null)
      }
    },
    [loadKnowledgeForDocument, loadLessonsForDocument, syncWorkspaceSnapshot],
  )

  const refreshStudyRecords = useCallback(async () => {
    setRecordsLoading(true)
    try {
      const [saved, notes, hist] = await Promise.all([
        listSavedLessons().catch(() => [] as SavedLessonRecord[]),
        listAllNotes().catch(() => [] as LessonNoteRecord[]),
        listLessonHistory({ limit: 30 }).catch(() => [] as LessonHistoryRecord[]),
      ])
      setSavedLessons(saved)
      setAllNotes(notes)
      setLessonHistory(hist)
      setRecordsError('')
    } catch (err) {
      setRecordsError(err instanceof Error ? err.message : 'Unable to load study records.')
    } finally {
      setRecordsLoading(false)
    }
  }, [])

  const recordHistorySafely = useCallback(
    async (params: {
      lessonId: string
      documentId: string
      topicId?: string | null
      topicTitle?: string
      subTab?: string
    }) => {
      const key = `${params.lessonId}:${params.subTab ?? 'whiteboard'}`
      if (lastRecordedHistoryRef.current === key) return
      lastRecordedHistoryRef.current = key
      try {
        const rec = await recordLessonHistory({
          lesson_id: params.lessonId,
          document_id: params.documentId,
          topic_id: params.topicId ?? null,
          topic_title: params.topicTitle ?? '',
          sub_tab: params.subTab ?? 'whiteboard',
        })
        setLessonHistory((prev) => [rec, ...prev.filter((h) => h.lesson_id !== rec.lesson_id)])
      } catch {
        // Silently ignore in offline/unmocked legacy tests
      }
    },
    [],
  )

  useEffect(() => {
    void (async () => {
      const [, auth] = await Promise.all([refreshHealth(), fetchAuthStatusSafe()])
      setAuthStatus(auth)
      if (!auth?.auth_required || auth.authenticated) {
        await Promise.all([refreshWorkspace(), refreshStudyRecords()])
      } else {
        setWorkspaceLoading(false)
        setRecordsLoading(false)
      }
    })()
  }, [refreshHealth, refreshWorkspace, refreshStudyRecords])

  const handleAuthenticated = useCallback(
    async (session: { auth_required: boolean; user: AuthStatusResponse['user'] }) => {
      setAuthStatus({
        auth_required: session.auth_required,
        authenticated: true,
        environment: authStatus?.environment ?? 'development',
        user: session.user,
      })
      setAuthModalOpen(false)
      setActiveDocument(null)
      setActiveLesson(null)
      setLessons([])
      await Promise.all([refreshWorkspace(), refreshStudyRecords()])
    },
    [authStatus?.environment, refreshStudyRecords, refreshWorkspace],
  )

  const handleSignOut = useCallback(async () => {
    await logoutAccount().catch(() => undefined)
    setAuthStatus((prev) =>
      prev ? { ...prev, authenticated: false, user: null } : prev,
    )
    setActiveDocument(null)
    setActiveLesson(null)
    setLessons([])
    setSavedLessons([])
    setAllNotes([])
    setLessonHistory([])
    setWorkspaceDocuments([])
    setActiveView('explore')
    if (!authStatus?.auth_required) {
      await Promise.all([refreshWorkspace(), refreshStudyRecords()])
    }
  }, [authStatus?.auth_required, refreshStudyRecords, refreshWorkspace])

  useEffect(() => {
    if (!generatingLesson || !activeDocument) return
    let cancelled = false

    const poll = async () => {
      try {
        const status = await getLessonGenerationStatus(activeDocument.document_id)
        if (!cancelled) {
          const updatedMs = status.updated_at ? Date.parse(status.updated_at) : 0
          if (status.status === 'running' || updatedMs >= generationStartedAtMs - 1000) {
            setGenerationStatus(status)
          }
        }
      } catch {
        // Ignore transient polling hiccups while main POST completes
      }
    }

    void poll()
    const timer = window.setInterval(() => {
      void poll()
    }, 1000)

    return () => {
      cancelled = true
      window.clearInterval(timer)
    }
  }, [generatingLesson, activeDocument, generationStartedAtMs])

  useEffect(() => {
    if (!understandingBusy || !activeDocument) return
    let cancelled = false
    const poll = async () => {
      const status = await getDocumentUnderstandingStatus(activeDocument.document_id)
      if (!cancelled && status) {
        setKnowledgeStatus(status)
      }
    }
    void poll()
    const timer = window.setInterval(() => {
      void poll()
    }, 1000)
    return () => {
      cancelled = true
      window.clearInterval(timer)
    }
  }, [understandingBusy, activeDocument])

  useEffect(() => {
    if (!curriculumBusy || !activeDocument) return
    let cancelled = false
    const poll = async () => {
      const status = await getDocumentCurriculumStatus(activeDocument.document_id)
      if (!cancelled && status) {
        setCurriculumStatus(status)
      }
    }
    void poll()
    const timer = window.setInterval(() => {
      void poll()
    }, 1000)
    return () => {
      cancelled = true
      window.clearInterval(timer)
    }
  }, [curriculumBusy, activeDocument])

  async function handleSelectSavedLesson(lessonId: string) {
    setLessonErrorInfo(null)
    try {
      const plan = await getLesson(lessonId)
      setActiveLesson(plan)
      setSelectedTopicId(plan.topics[0]?.id ?? null)
      void recordHistorySafely({
        lessonId: plan.lesson_id,
        documentId: plan.document_id,
        topicId: plan.topics[0]?.id ?? null,
        topicTitle: plan.topics[0]?.title ?? '',
        subTab: classroomTab,
      })
    } catch (err) {
      setLessonErrorInfo(describeLessonError(err))
    }
  }

  async function runGenerationForDocument(
    docId: string,
    params: {
      selectedSectionId: string | null
      preferences: LessonPreferences
      forceRegenerate: boolean
    },
  ) {
    setGenerationStartedAtMs(Date.now())
    setGenerationStatus(null)
    setGeneratingLesson(true)
    setLessonErrorInfo(null)
    try {
      const generated = await generateLesson({
        document_id: docId,
        selected_section_id: params.selectedSectionId,
        learning_preferences: params.preferences,
        force_regenerate: params.forceRegenerate,
      })
      setActiveLesson(generated)
      setSelectedTopicId(generated.topics[0]?.id ?? null)
      const [summaries, latestStatus] = await Promise.all([
        listDocumentLessons(docId),
        getLessonGenerationStatus(docId).catch(() => null),
      ])
      setLessons(summaries)
      setGenerationStatus(latestStatus)
      void recordHistorySafely({
        lessonId: generated.lesson_id,
        documentId: docId,
        topicId: generated.topics[0]?.id ?? null,
        topicTitle: generated.topics[0]?.title ?? '',
        subTab: classroomTab,
      })
      await syncWorkspaceSnapshot()
    } catch (err) {
      setLessonErrorInfo(describeLessonError(err))
      const latestStatus = await getLessonGenerationStatus(docId).catch(() => null)
      setGenerationStatus(latestStatus)
    } finally {
      setGeneratingLesson(false)
    }
  }

  async function openInClassroom(
    documentId: string,
    options?: { tab?: ClassroomSubTab; lessonId?: string; openNotes?: boolean },
  ) {
    setActiveView('classroom')
    setClassroomTab(options?.tab ?? 'whiteboard')
    setReturnedFromCitation(false)

    if (activeDocument?.document_id !== documentId) {
      setLoadingDetail(true)
      setUploadError('')
      setExtractError('')
      try {
        const detail = await getDocument(documentId)
        setActiveDocument(detail)
        setCurrentPage(1)
        const [summaries, status] = await Promise.all([
          listDocumentLessons(documentId).catch(() => [] as LessonSummary[]),
          getLessonGenerationStatus(documentId).catch(() => null),
        ])
        setLessons(summaries)
        setGenerationStatus(status)

        const [kStatus, cStatus] = await Promise.all([
          getDocumentUnderstandingStatus(documentId).catch(() => null),
          getDocumentCurriculumStatus(documentId).catch(() => null),
        ])
        setKnowledgeStatus(kStatus)
        setCurriculumStatus(cStatus)
        const [loadedKnowledge, loadedCurriculum] = await Promise.all([
          kStatus && kStatus.status !== 'not_started'
            ? getDocumentKnowledge(documentId).catch(() => null)
            : Promise.resolve(null),
          cStatus && (cStatus.status === 'ready' || Boolean(cStatus.curriculum_id))
            ? getDocumentCurriculum(documentId).catch(() => null)
            : Promise.resolve(null),
        ])
        setKnowledge(loadedKnowledge)
        setCurriculum(loadedCurriculum)

        const targetLessonPlanSummary =
          (options?.lessonId
            ? summaries.find((item) => item.lesson_id === options.lessonId)
            : undefined) ?? (!options?.lessonId ? summaries[0] : undefined)

        if (targetLessonPlanSummary) {
          const plan = await getLesson(targetLessonPlanSummary.lesson_id)
          setActiveLesson(plan)
          setSelectedTopicId(plan.topics[0]?.id ?? null)
          void recordHistorySafely({
            lessonId: plan.lesson_id,
            documentId,
            topicId: plan.topics[0]?.id ?? null,
            topicTitle: plan.topics[0]?.title ?? '',
            subTab: options?.tab ?? 'whiteboard',
          })
        } else if (options?.lessonId && loadedCurriculum) {
          const matchedCurLesson = loadedCurriculum.lessons.find(
            (cl) => cl.id === options.lessonId,
          )
          if (matchedCurLesson) {
            const plan = curriculumLessonToClassroomPlan(
              loadedCurriculum,
              matchedCurLesson,
              detail,
              loadedKnowledge,
            )
            setActiveLesson(plan)
            setSelectedTopicId(plan.topics[0]?.id ?? null)
            void recordHistorySafely({
              lessonId: matchedCurLesson.id,
              documentId,
              topicId: plan.topics[0]?.id ?? null,
              topicTitle: plan.topics[0]?.title ?? '',
              subTab: options?.tab ?? 'whiteboard',
            })
          } else {
            setActiveLesson(null)
          }
        } else {
          setActiveLesson(null)
        }
      } catch (err) {
        setUploadError(
          err instanceof Error ? err.message : 'Failed to load document.',
        )
      } finally {
        setLoadingDetail(false)
      }
    } else if (options?.lessonId && activeLesson?.lesson_id !== options.lessonId) {
      const matchedSummary = lessons.find((item) => item.lesson_id === options.lessonId)
      if (matchedSummary) {
        await handleSelectSavedLesson(options.lessonId)
      } else if (curriculum) {
        const matchedCurLesson = curriculum.lessons.find((cl) => cl.id === options.lessonId)
        if (matchedCurLesson && activeDocument) {
          handleOpenCurriculumLessonInClassroom(matchedCurLesson)
        }
      }
    }

    if (options?.openNotes) {
      setOpenNotesRequestNonce((n) => n + 1)
    }
  }

  async function handleStartLearningFromHome(params: {
    question: string
    mode: ComposerMode
    documentId: string | null
  }) {
    if (!params.documentId) return
    await openInClassroom(params.documentId, { tab: 'whiteboard' })

    if (params.question.trim()) {
      await runGenerationForDocument(params.documentId, {
        selectedSectionId: null,
        preferences: {
          learning_goal: params.question,
          target_level: 'auto',
          pacing: 'balanced',
          focus_notes:
            params.mode === 'topic'
              ? 'Teach conceptually step by step with visual derivations'
              : '',
        },
        forceRegenerate: false,
      })
    }
  }

  async function handleUpload(file: File): Promise<DocumentDetail | null> {
    setUploading(true)
    setUploadProgress(0)
    setUploadError('')
    setLastUploadedDoc(null)
    try {
      const created = await uploadDocument(file, {
        onProgress: (percent) => setUploadProgress(percent),
      })
      setActiveDocument(created)
      setComposerDocId(created.document_id)
      setCurrentPage(1)
      setReturnedFromCitation(false)
      setLessons([])
      setActiveLesson(null)
      setGenerationStatus(null)
      setSelectedTopicId(null)
      setLessonErrorInfo(null)
      setKnowledge(null)
      setKnowledgeStatus(null)
      setUnderstandingError('')
      setCurriculum(null)
      setCurriculumStatus(null)
      setCurriculumError('')
      setLastUploadedDoc(created)
      await syncWorkspaceSnapshot()
      return created
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : 'Upload failed.')
      return null
    } finally {
      setUploading(false)
      setUploadProgress(null)
    }
  }

  async function handleDeleteDocument(documentId: string) {
    setDeletingId(documentId)
    setUploadError('')
    try {
      await deleteDocument(documentId)
      const [snapshot] = await Promise.all([
        syncWorkspaceSnapshot(),
        refreshStudyRecords(),
      ])
      const remaining = snapshot?.documents ?? []
      if (activeDocument?.document_id === documentId) {
        const nextId = remaining[0]?.document_id
        if (nextId) {
          const detail = await getDocument(nextId)
          setActiveDocument(detail)
          setCurrentPage(1)
          await Promise.all([
            loadLessonsForDocument(nextId),
            loadKnowledgeForDocument(nextId),
          ])
        } else {
          setActiveDocument(null)
          setLessons([])
          setActiveLesson(null)
          setGenerationStatus(null)
          setSelectedTopicId(null)
          setKnowledge(null)
          setKnowledgeStatus(null)
          setCurriculum(null)
          setCurriculumStatus(null)
        }
      }
    } catch (err) {
      setUploadError(
        err instanceof Error ? err.message : 'Failed to delete document.',
      )
    } finally {
      setDeletingId(null)
    }
  }

  function handleInspectCitedPage(
    pageNumber: number,
    target?: CitationInspectionTarget,
  ) {
    setCitationReturnTab(classroomTab === 'knowledge' ? 'knowledge' : 'whiteboard')
    setCurrentPage(pageNumber)
    setCitationTarget(target ?? { pageNumber })
    setClassroomTab('source')
    setReturnedFromCitation(true)
  }

  async function handleAnalyzeKnowledge(options?: { force?: boolean; resume?: boolean }) {
    if (!activeDocument || understandingBusy) return
    setUnderstandingBusy(true)
    setUnderstandingError('')
    try {
      const result = await understandDocument(activeDocument.document_id, options)
      setKnowledge(result)
      const latestStatus = await getDocumentUnderstandingStatus(activeDocument.document_id)
      setKnowledgeStatus(latestStatus)
    } catch (err) {
      setUnderstandingError(
        err instanceof Error ? err.message : 'Document understanding analysis failed.',
      )
      const latestStatus = await getDocumentUnderstandingStatus(activeDocument.document_id)
      setKnowledgeStatus(latestStatus)
    } finally {
      setUnderstandingBusy(false)
    }
  }

  async function handleRetryKnowledge() {
    if (!activeDocument || understandingBusy) return
    setUnderstandingBusy(true)
    setUnderstandingError('')
    try {
      const result = await retryDocumentUnderstanding(activeDocument.document_id, false)
      setKnowledge(result)
      const latestStatus = await getDocumentUnderstandingStatus(activeDocument.document_id)
      setKnowledgeStatus(latestStatus)
    } catch (err) {
      setUnderstandingError(
        err instanceof Error ? err.message : 'Retrying document understanding failed.',
      )
      const latestStatus = await getDocumentUnderstandingStatus(activeDocument.document_id)
      setKnowledgeStatus(latestStatus)
    } finally {
      setUnderstandingBusy(false)
    }
  }

  async function handleBuildCurriculum(
    preferences: CurriculumPreferences,
    options?: { force?: boolean; resume?: boolean },
  ) {
    if (!activeDocument || curriculumBusy) return
    setCurriculumBusy(true)
    setCurriculumError('')
    try {
      const built = await generateDocumentCurriculum(activeDocument.document_id, {
        preferences,
        force: options?.force ?? false,
        resume: options?.resume ?? true,
      })
      setCurriculum(built)
      const latest = await getDocumentCurriculumStatus(activeDocument.document_id)
      setCurriculumStatus(latest)
    } catch (err) {
      setCurriculumError(
        err instanceof Error ? err.message : 'Curriculum generation failed.',
      )
      const latest = await getDocumentCurriculumStatus(activeDocument.document_id)
      setCurriculumStatus(latest)
    } finally {
      setCurriculumBusy(false)
    }
  }

  async function handleRegenerateCurriculum(preferences: CurriculumPreferences) {
    if (!activeDocument || curriculumBusy) return
    if (!curriculum) {
      await handleBuildCurriculum(preferences, { force: true, resume: false })
      return
    }
    setCurriculumBusy(true)
    setCurriculumError('')
    try {
      const rebuilt = await regenerateCurriculum(curriculum.id, preferences)
      setCurriculum(rebuilt)
      const latest = await getDocumentCurriculumStatus(activeDocument.document_id)
      setCurriculumStatus(latest)
    } catch (err) {
      setCurriculumError(
        err instanceof Error ? err.message : 'Curriculum regeneration failed.',
      )
      const latest = await getDocumentCurriculumStatus(activeDocument.document_id)
      setCurriculumStatus(latest)
    } finally {
      setCurriculumBusy(false)
    }
  }

  function handleOpenCurriculumLessonInClassroom(lesson: CurriculumLesson) {
    if (!activeDocument || !curriculum) return
    const classroomPlan = curriculumLessonToClassroomPlan(
      curriculum,
      lesson,
      activeDocument,
      knowledge,
    )
    setActiveLesson(classroomPlan)
    setSelectedTopicId(classroomPlan.topics[0]?.id ?? null)
    setClassroomTab('whiteboard')
    setReturnedFromCitation(false)
    void recordHistorySafely({
      lessonId: lesson.id,
      documentId: activeDocument.document_id,
      topicId: classroomPlan.topics[0]?.id ?? null,
      topicTitle: classroomPlan.topics[0]?.title ?? '',
      subTab: 'whiteboard',
    })
  }

  async function handleToggleBookmark(lessonId: string, documentId: string) {
    setRecordsError('')
    const existing = savedLessons.find((s) => s.lesson_id === lessonId)
    try {
      if (existing) {
        await removeSavedLesson(existing.id)
        setSavedLessons((prev) => prev.filter((s) => s.id !== existing.id))
      } else {
        const created = await saveLessonBookmark({
          lesson_id: lessonId,
          document_id: documentId,
        })
        setSavedLessons((prev) => [created, ...prev.filter((s) => s.lesson_id !== created.lesson_id)])
      }
    } catch (err) {
      setRecordsError(err instanceof Error ? err.message : 'Unable to update saved lesson bookmark.')
    }
  }

  async function handleReextractDocument(force: boolean) {
    if (!activeDocument || extractingDocument) return
    setExtractingDocument(true)
    setExtractError('')
    try {
      await extractDocument(activeDocument.document_id, force)
      const [detail] = await Promise.all([
        getDocument(activeDocument.document_id),
        syncWorkspaceSnapshot(),
      ])
      setActiveDocument(detail)
    } catch (err) {
      setExtractError(err instanceof Error ? err.message : 'PDF extraction failed.')
    } finally {
      setExtractingDocument(false)
    }
  }

  const activeDocumentTitle = activeDocument
    ? activeDocument.metadata.title || activeDocument.filename
    : undefined

  const authGateActive = Boolean(authStatus?.auth_required && !authStatus.authenticated)

  return (
    <div className={`als-app-shell paper-grid-bg flex min-h-screen flex-col text-[#1f241d]${activeView === 'explore' ? ' is-explore' : ''}`}>
      <ClassroomNav
        activeView={activeView}
        activeClassroomTab={classroomTab}
        activeLibraryTab={libraryTab}
        hasActiveClassroom={Boolean(activeLesson || activeDocument)}
        activeDocumentTitle={activeDocumentTitle}
        documentCount={workspaceDocuments.length}
        health={health}
        healthError={healthError}
        currentUser={authStatus?.user ?? null}
        authRequired={Boolean(authStatus?.auth_required)}
        onOpenAuth={() => setAuthModalOpen(true)}
        onSignOut={() => void handleSignOut()}
        onSelectView={setActiveView}
        onSelectClassroomTab={setClassroomTab}
        onSelectLibraryTab={setLibraryTab}
      />

      <div className="als-app-content">
      <main className="mx-auto w-full max-w-[1380px] flex-1 px-4 py-6 sm:px-6 lg:px-10">
        {authGateActive ? (
          <Suspense fallback={<ViewSuspenseFallback />}>
            <AuthPanel
              mode="gate"
              onAuthenticated={(session) => void handleAuthenticated(session)}
            />
          </Suspense>
        ) : (
          <>
        {activeView === 'explore' && (
          <HomeView
            documents={workspaceDocuments}
            allLessons={allLessons}
            savedLessons={savedLessons}
            lessonHistory={lessonHistory}
            selectedDocId={composerDocId}
            loading={workspaceLoading}
            error={workspaceError}
            uploading={uploading}
            uploadProgress={uploadProgress}
            maxUploadMb={health?.max_upload_mb ?? 30}
            uploadError={uploadError}
            lastUploaded={lastUploadedDoc}
            onRetry={() => {
              void refreshWorkspace()
              void refreshStudyRecords()
            }}
            onSelectDocId={setComposerDocId}
            onStartLearning={(params) => void handleStartLearningFromHome(params)}
            onUploadPdf={handleUpload}
            onDismissUploadSuccess={() => setLastUploadedDoc(null)}
            onOpenLessonInClassroom={(docId, lessonId, subTab) =>
              void openInClassroom(docId, {
                tab: (subTab as ClassroomSubTab | undefined) ?? 'whiteboard',
                lessonId,
              })
            }
            onOpenDocumentInClassroom={(docId) =>
              void openInClassroom(docId, { tab: 'whiteboard' })
            }
            onOpenLibrary={(tab) => {
              if (tab) setLibraryTab(tab)
              setActiveView('library')
            }}
          />
        )}

        {activeView === 'classroom' && (
          <Suspense fallback={<ViewSuspenseFallback />}>
          <ClassroomView
            document={activeDocument}
            documents={workspaceDocuments}
            loadingDetail={loadingDetail}
            lessons={lessons}
            activeLesson={activeLesson}
            selectedTopicId={selectedTopicId}
            subTab={classroomTab}
            currentPage={currentPage}
            citationTarget={citationTarget}
            returnedFromCitation={returnedFromCitation}
            citationReturnLabel={
              citationReturnTab === 'knowledge'
                ? 'Back to Knowledge'
                : citationReturnTab === 'lecture'
                  ? 'Back to Lecture'
                  : 'Back to Whiteboard'
            }
            generatingLesson={generatingLesson}
            generationStatus={generationStatus}
            lessonErrorInfo={lessonErrorInfo}
            extractingDocument={extractingDocument}
            extractError={extractError}
            knowledge={knowledge}
            knowledgeStatus={knowledgeStatus}
            understandingBusy={understandingBusy}
            understandingError={understandingError}
            curriculum={curriculum}
            curriculumStatus={curriculumStatus}
            curriculumBusy={curriculumBusy}
            curriculumError={curriculumError}
            savedLessons={savedLessons}
            openNotesRequestNonce={openNotesRequestNonce}
            onToggleBookmark={handleToggleBookmark}
            onNotesChanged={() => void refreshStudyRecords()}
            onBackToExplore={() => setActiveView('explore')}
            onOpenLibrary={() => setActiveView('library')}
            onChangeSubTab={(tab) => {
              setClassroomTab(tab)
              if (tab !== 'source') {
                setReturnedFromCitation(false)
                setCitationTarget(null)
              }
            }}
            onSelectTopic={setSelectedTopicId}
            onSelectSavedLesson={(id) => void handleSelectSavedLesson(id)}
            onGenerate={async (params) => {
              if (!activeDocument) return
              await runGenerationForDocument(activeDocument.document_id, params)
            }}
            onAnalyzeKnowledge={handleAnalyzeKnowledge}
            onRetryKnowledge={handleRetryKnowledge}
            onBuildCurriculum={handleBuildCurriculum}
            onRegenerateCurriculum={handleRegenerateCurriculum}
            onOpenCurriculumLesson={handleOpenCurriculumLessonInClassroom}
            onReextractDocument={(force) => void handleReextractDocument(force)}
            onInspectPage={handleInspectCitedPage}
            onSelectPage={setCurrentPage}
            onReturnFromCitation={() => {
              setClassroomTab(citationReturnTab)
              setReturnedFromCitation(false)
              setCitationTarget(null)
            }}
          />
          </Suspense>
        )}

        {activeView === 'library' && (
          <Suspense fallback={<ViewSuspenseFallback />}>
          <LibraryView
            documents={workspaceDocuments}
            savedLessons={savedLessons}
            allNotes={allNotes}
            lessonHistory={lessonHistory}
            activeTab={libraryTab}
            onChangeTab={setLibraryTab}
            recordsLoading={recordsLoading}
            recordsError={recordsError}
            loading={workspaceLoading}
            error={workspaceError}
            uploading={uploading}
            uploadProgress={uploadProgress}
            maxUploadMb={health?.max_upload_mb ?? 30}
            uploadError={uploadError}
            lastUploaded={lastUploadedDoc}
            deletingId={deletingId}
            onRetry={() => {
              void refreshWorkspace()
              void refreshStudyRecords()
            }}
            onUpload={handleUpload}
            onDismissUploadSuccess={() => setLastUploadedDoc(null)}
            onOpenSourcePages={(docId) =>
              void openInClassroom(docId, { tab: 'source' })
            }
            onOpenKnowledge={(docId) =>
              void openInClassroom(docId, { tab: 'knowledge' })
            }
            onOpenDocumentClassroom={(docId) =>
              void openInClassroom(docId, { tab: 'whiteboard' })
            }
            onOpenLesson={(docId, lessonId, options) =>
              void openInClassroom(docId, {
                tab: (options?.subTab as ClassroomSubTab | undefined) ?? 'whiteboard',
                lessonId,
                openNotes: options?.openNotes,
              })
            }
            onRemoveSavedLesson={async (savedId) => {
              await removeSavedLesson(savedId)
              setSavedLessons((prev) => prev.filter((s) => s.id !== savedId))
            }}
            onDeleteNote={async (noteId) => {
              await deleteLessonNote(noteId)
              setAllNotes((prev) => prev.filter((n) => n.id !== noteId))
            }}
            onClearHistory={async () => {
              await clearLessonHistory()
              setLessonHistory([])
            }}
            onDeleteDocument={(docId) => void handleDeleteDocument(docId)}
          />
          </Suspense>
        )}
          </>
        )}
      </main>

      {authModalOpen && (
        <Suspense fallback={<ViewSuspenseFallback />}>
          <AuthPanel
            mode="modal"
            onAuthenticated={(session) => void handleAuthenticated(session)}
            onClose={() => setAuthModalOpen(false)}
          />
        </Suspense>
      )}

      <footer className="border-t border-[#e5dfd2] px-4 py-5 font-mono text-[10px] tracking-[0.1em] text-[#7a7e72] sm:px-6 lg:px-10">
        <div className="mx-auto flex max-w-[1380px] flex-wrap items-center justify-between gap-2">
          <span>AI LEARNING STUDIO · ANY PDF. ANY SUBJECT. YOUR PERSONAL AI CLASSROOM.</span>
          <span>FASTAPI + SQLITE + PYMUPDF + GROUNDED CITATIONS</span>
        </div>
      </footer>
      </div>
    </div>
  )
}
