import { useCallback, useEffect, useMemo, useState } from 'react'
import { ArrowLeft, BookOpenText, Loader2, Sparkles } from 'lucide-react'
import { ApiError } from './api/client'
import { fetchWorkspaceSnapshot } from './api/dashboard'
import { deleteDocument, fetchHealth, getDocument, uploadDocument } from './api/documents'
import {
  generateLesson,
  getLesson,
  getLessonGenerationStatus,
  listDocumentLessons,
} from './api/lessons'
import { DashboardView } from './components/Dashboard/DashboardView'
import { DocumentLibrary } from './components/DocumentLibrary'
import { DocumentOverview } from './components/DocumentOverview'
import { HeaderBar } from './components/Layout/HeaderBar'
import { Sidebar } from './components/Layout/Sidebar'
import { LessonGeneratorCard } from './components/LessonPlanner/LessonGeneratorCard'
import { LessonPlanPanel } from './components/LessonPlanner/LessonPlanPanel'
import { PageTextExplorer } from './components/PageTextExplorer'
import { SectionOutline } from './components/SectionOutline'
import { UploadPanel } from './components/UploadPanel'
import { DocumentsView } from './components/Views/DocumentsView'
import { RecentLessonsView } from './components/Views/RecentLessonsView'
import { SettingsView } from './components/Views/SettingsView'
import type {
  ActivityEvent,
  DocumentWithLessonCount,
  NavSection,
} from './types/dashboard'
import type { DocumentDetail, HealthStatus } from './types/document'
import type {
  LessonErrorInfo,
  LessonGenerationStatus,
  LessonPlan,
  LessonPreferences,
  LessonSummary,
} from './types/lesson'

type WorkspaceTab = 'learning-path' | 'source'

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
  // Day 2 navigation & dashboard workspace state
  const [activeNav, setActiveNav] = useState<NavSection>('dashboard')
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const [searchQuery, setSearchQuery] = useState('')
  const [workspaceDocuments, setWorkspaceDocuments] = useState<DocumentWithLessonCount[]>([])
  const [allLessons, setAllLessons] = useState<LessonSummary[]>([])
  const [workspaceLoading, setWorkspaceLoading] = useState(true)
  const [workspaceError, setWorkspaceError] = useState('')
  const [sessionActivity, setSessionActivity] = useState<ActivityEvent[]>([])

  // System health & document detail state
  const [health, setHealth] = useState<HealthStatus | null>(null)
  const [healthError, setHealthError] = useState('')
  const [activeDocument, setActiveDocument] = useState<DocumentDetail | null>(null)
  const [loadingDetail, setLoadingDetail] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [uploadError, setUploadError] = useState('')
  const [deletingId, setDeletingId] = useState<string | null>(null)
  const [currentPage, setCurrentPage] = useState(1)
  const [activeTab, setActiveTab] = useState<WorkspaceTab>('learning-path')
  const [returnedFromCitation, setReturnedFromCitation] = useState(false)

  // Phase 2 lesson planner state
  const [lessons, setLessons] = useState<LessonSummary[]>([])
  const [activeLesson, setActiveLesson] = useState<LessonPlan | null>(null)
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
      return snapshot
    } catch (err) {
      setWorkspaceError(
        err instanceof Error ? err.message : 'Unable to connect to backend.',
      )
      return null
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
          await loadLessonsForDocument(targetId)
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
      }
    },
    [loadLessonsForDocument, syncWorkspaceSnapshot],
  )

  useEffect(() => {
    void (async () => {
      await refreshHealth()
      await refreshWorkspace()
    })()
  }, [refreshHealth, refreshWorkspace])

  // Poll real SQLite-backed generation progress while lesson generation is active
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

  const recordSessionVisit = useCallback(
    (entry: Omit<ActivityEvent, 'id' | 'timestamp'>) => {
      setSessionActivity((prev) => {
        const nextEvent: ActivityEvent = {
          ...entry,
          id: `session-${entry.kind}-${entry.lessonId ?? entry.documentId}`,
          timestamp: new Date().toISOString(),
        }
        return [
          nextEvent,
          ...prev.filter((item) => item.id !== nextEvent.id),
        ].slice(0, 6)
      })
    },
    [],
  )

  async function handleSelectSavedLesson(lessonId: string) {
    setLessonErrorInfo(null)
    try {
      const plan = await getLesson(lessonId)
      setActiveLesson(plan)
      setSelectedTopicId(plan.topics[0]?.id ?? null)
    } catch (err) {
      setLessonErrorInfo(describeLessonError(err))
    }
  }

  async function openInStudio(
    documentId: string,
    options?: { tab?: WorkspaceTab; lessonId?: string; logVisit?: boolean },
  ) {
    const targetTab = options?.tab ?? 'learning-path'
    setActiveNav('studio')
    setActiveTab(targetTab)
    setReturnedFromCitation(false)
    setMobileMenuOpen(false)

    if (activeDocument?.document_id !== documentId) {
      setLoadingDetail(true)
      setUploadError('')
      try {
        const detail = await getDocument(documentId)
        setActiveDocument(detail)
        setCurrentPage(1)
        await loadLessonsForDocument(documentId, options?.lessonId)
      } catch (err) {
        setUploadError(
          err instanceof Error ? err.message : 'Failed to load document.',
        )
      } finally {
        setLoadingDetail(false)
      }
    } else if (options?.lessonId && activeLesson?.lesson_id !== options.lessonId) {
      await handleSelectSavedLesson(options.lessonId)
    }

    if (options?.logVisit) {
      const matchedLesson = options.lessonId
        ? allLessons.find((item) => item.lesson_id === options.lessonId)
        : undefined
      const matchedDoc = workspaceDocuments.find(
        (item) => item.document_id === documentId,
      )
      recordSessionVisit({
        kind: 'lesson_opened',
        title: matchedLesson
          ? `Opened ${matchedLesson.subject}`
          : `Opened ${matchedDoc?.metadata.title || matchedDoc?.filename || 'Document'}`,
        subtitle: matchedLesson
          ? `Resumed learning path · ${matchedLesson.document_title}`
          : targetTab === 'source'
            ? 'Inspecting extracted source pages'
            : 'Opened in Learning Studio',
        documentId,
        lessonId: options.lessonId,
      })
    }
  }

  async function handleUpload(file: File) {
    setUploading(true)
    setUploadError('')
    try {
      const created = await uploadDocument(file)
      setActiveDocument(created)
      setCurrentPage(1)
      setActiveTab('learning-path')
      setReturnedFromCitation(false)
      setLessons([])
      setActiveLesson(null)
      setGenerationStatus(null)
      setSelectedTopicId(null)
      setLessonErrorInfo(null)
      await syncWorkspaceSnapshot()
      setActiveNav('studio')
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : 'Upload failed.')
    } finally {
      setUploading(false)
    }
  }

  async function handleSelectDocument(documentId: string) {
    if (activeDocument?.document_id === documentId) return
    setLoadingDetail(true)
    setUploadError('')
    setReturnedFromCitation(false)
    try {
      const detail = await getDocument(documentId)
      setActiveDocument(detail)
      setCurrentPage(1)
      await loadLessonsForDocument(documentId)
    } catch (err) {
      setUploadError(
        err instanceof Error ? err.message : 'Failed to load document.',
      )
    } finally {
      setLoadingDetail(false)
    }
  }

  async function handleDeleteDocument(documentId: string) {
    setDeletingId(documentId)
    setUploadError('')
    try {
      await deleteDocument(documentId)
      const snapshot = await syncWorkspaceSnapshot()
      const remaining = snapshot?.documents ?? []
      if (activeDocument?.document_id === documentId) {
        const nextId = remaining[0]?.document_id
        if (nextId) {
          const detail = await getDocument(nextId)
          setActiveDocument(detail)
          setCurrentPage(1)
          await loadLessonsForDocument(nextId)
        } else {
          setActiveDocument(null)
          setLessons([])
          setActiveLesson(null)
          setGenerationStatus(null)
          setSelectedTopicId(null)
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

  async function handleGenerateLesson(params: {
    selectedSectionId: string | null
    preferences: LessonPreferences
    forceRegenerate: boolean
  }) {
    if (!activeDocument) return
    setGenerationStartedAtMs(Date.now())
    setGenerationStatus(null)
    setGeneratingLesson(true)
    setLessonErrorInfo(null)
    try {
      const generated = await generateLesson({
        document_id: activeDocument.document_id,
        selected_section_id: params.selectedSectionId,
        learning_preferences: params.preferences,
        force_regenerate: params.forceRegenerate,
      })
      setActiveLesson(generated)
      setSelectedTopicId(generated.topics[0]?.id ?? null)
      const [summaries, latestStatus] = await Promise.all([
        listDocumentLessons(activeDocument.document_id),
        getLessonGenerationStatus(activeDocument.document_id).catch(() => null),
      ])
      setLessons(summaries)
      setGenerationStatus(latestStatus)
      await syncWorkspaceSnapshot()
    } catch (err) {
      setLessonErrorInfo(describeLessonError(err))
      const latestStatus = await getLessonGenerationStatus(
        activeDocument.document_id,
      ).catch(() => null)
      setGenerationStatus(latestStatus)
    } finally {
      setGeneratingLesson(false)
    }
  }

  function handleInspectCitedPage(pageNumber: number) {
    setCurrentPage(pageNumber)
    setActiveTab('source')
    setReturnedFromCitation(true)
  }

  function handleStartLearning() {
    if (allLessons[0]) {
      void openInStudio(allLessons[0].document_id, {
        tab: 'learning-path',
        lessonId: allLessons[0].lesson_id,
        logVisit: true,
      })
      return
    }
    if (workspaceDocuments[0]) {
      void openInStudio(workspaceDocuments[0].document_id, {
        tab: 'learning-path',
        logVisit: true,
      })
      return
    }
    setActiveNav('documents')
  }

  const activityEvents: ActivityEvent[] = useMemo(() => {
    const derivedDocEvents: ActivityEvent[] = workspaceDocuments.map((doc) => ({
      id: `doc-${doc.document_id}`,
      kind: 'document_added',
      title: `Added ${doc.metadata.title || doc.filename}`,
      subtitle: `${doc.page_count} pages · ${doc.section_count} sections`,
      timestamp: doc.created_at,
      documentId: doc.document_id,
    }))

    const derivedLessonEvents: ActivityEvent[] = allLessons.map((lesson) => ({
      id: `lesson-${lesson.lesson_id}`,
      kind: 'lesson_generated',
      title: `Generated ${lesson.subject}`,
      subtitle: `${lesson.topic_count} topics · ${lesson.document_title}`,
      timestamp: lesson.created_at,
      documentId: lesson.document_id,
      lessonId: lesson.lesson_id,
    }))

    return [...sessionActivity, ...derivedLessonEvents, ...derivedDocEvents].sort(
      (a, b) => Date.parse(b.timestamp) - Date.parse(a.timestamp),
    )
  }, [sessionActivity, allLessons, workspaceDocuments])

  const activeDocumentTitle = activeDocument
    ? activeDocument.metadata.title || activeDocument.filename
    : undefined

  return (
    <div className="flex min-h-screen bg-[#0b0f17] text-[#e6edf7]">
      <Sidebar
        activeNav={activeNav}
        collapsed={sidebarCollapsed}
        mobileOpen={mobileMenuOpen}
        documentCount={workspaceDocuments.length}
        lessonCount={allLessons.length}
        onSelectNav={(nav) => {
          setActiveNav(nav)
          setMobileMenuOpen(false)
        }}
        onToggleCollapse={() => setSidebarCollapsed((prev) => !prev)}
        onCloseMobile={() => setMobileMenuOpen(false)}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <HeaderBar
          activeNav={activeNav}
          activeDocumentTitle={activeDocumentTitle}
          searchQuery={searchQuery}
          onSearchChange={setSearchQuery}
          documents={workspaceDocuments}
          lessons={allLessons}
          health={health}
          healthError={healthError}
          onOpenMobileMenu={() => setMobileMenuOpen(true)}
          onOpenDocument={(docId) =>
            void openInStudio(docId, { tab: 'source', logVisit: true })
          }
          onOpenLesson={(docId, lessonId) =>
            void openInStudio(docId, {
              tab: 'learning-path',
              lessonId,
              logVisit: true,
            })
          }
        />

        <main className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-6 sm:px-6 lg:px-8">
          {activeNav === 'dashboard' && (
            <DashboardView
              documents={workspaceDocuments}
              allLessons={allLessons}
              activityEvents={activityEvents}
              loading={workspaceLoading}
              error={workspaceError}
              searchQuery={searchQuery}
              onRetry={() => void refreshWorkspace()}
              onStartLearning={handleStartLearning}
              onUploadPdf={() => setActiveNav('documents')}
              onExploreDocuments={() => setActiveNav('documents')}
              onViewAllLessons={() => setActiveNav('lessons')}
              onOpenDocument={(docId) =>
                void openInStudio(docId, { tab: 'source', logVisit: true })
              }
              onOpenDocumentLessons={(docId) =>
                void openInStudio(docId, { tab: 'learning-path', logVisit: true })
              }
              onContinueLesson={(docId, lessonId) =>
                void openInStudio(docId, {
                  tab: 'learning-path',
                  lessonId,
                  logVisit: true,
                })
              }
              onOpenActivity={(event) => {
                if (event.lessonId) {
                  void openInStudio(event.documentId, {
                    tab: 'learning-path',
                    lessonId: event.lessonId,
                    logVisit: true,
                  })
                } else {
                  void openInStudio(event.documentId, {
                    tab: 'source',
                    logVisit: true,
                  })
                }
              }}
            />
          )}

          {activeNav === 'documents' && (
            <DocumentsView
              documents={workspaceDocuments}
              loading={workspaceLoading}
              error={workspaceError}
              searchQuery={searchQuery}
              uploading={uploading}
              uploadError={uploadError}
              deletingId={deletingId}
              onRetry={() => void refreshWorkspace()}
              onUpload={handleUpload}
              onOpenDocument={(docId) =>
                void openInStudio(docId, { tab: 'source', logVisit: true })
              }
              onOpenDocumentLessons={(docId) =>
                void openInStudio(docId, { tab: 'learning-path', logVisit: true })
              }
              onDeleteDocument={(docId) => void handleDeleteDocument(docId)}
            />
          )}

          {activeNav === 'lessons' && (
            <RecentLessonsView
              lessons={allLessons}
              loading={workspaceLoading}
              error={workspaceError}
              searchQuery={searchQuery}
              onRetry={() => void refreshWorkspace()}
              onExploreDocuments={() => setActiveNav('documents')}
              onContinueLesson={(docId, lessonId) =>
                void openInStudio(docId, {
                  tab: 'learning-path',
                  lessonId,
                  logVisit: true,
                })
              }
            />
          )}

          {activeNav === 'settings' && (
            <SettingsView
              health={health}
              healthError={healthError}
              onRefreshHealth={() => void refreshHealth()}
            />
          )}

          {activeNav === 'studio' && (
            <div className="space-y-6">
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-[#121a29] px-4 py-3">
                <div className="min-w-0">
                  <p className="m-0 font-mono text-[10px] tracking-[0.14em] text-[#e07a5f] uppercase">
                    Active Learning Studio
                  </p>
                  <p className="m-0 truncate text-xs text-slate-300">
                    {activeDocumentTitle
                      ? `Studying ${activeDocumentTitle} with page-grounded citations`
                      : 'Select or upload a PDF to begin generating structured learning paths.'}
                  </p>
                </div>

                <button
                  type="button"
                  onClick={() => setActiveNav('dashboard')}
                  className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-700 bg-[#162033] px-3 py-1.5 text-xs font-medium text-slate-200 transition-colors hover:border-slate-600 hover:bg-slate-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#e07a5f]"
                >
                  <ArrowLeft className="h-3.5 w-3.5" />
                  <span>Back to Dashboard</span>
                </button>
              </div>

              <section className="grid grid-cols-1 items-start gap-6 lg:grid-cols-[360px_minmax(0,1fr)]">
                <div className="flex flex-col gap-5">
                  <UploadPanel
                    busy={uploading}
                    error={uploadError}
                    onUpload={handleUpload}
                  />
                  <DocumentLibrary
                    documents={workspaceDocuments}
                    selectedId={activeDocument?.document_id ?? null}
                    loadingList={workspaceLoading}
                    deletingId={deletingId}
                    onSelect={(id) => void handleSelectDocument(id)}
                    onDelete={(id) => void handleDeleteDocument(id)}
                  />
                  <aside className="rounded-[13px] border border-[#dedbd1] bg-[#eae9df] p-5 text-[#262923]">
                    <p className="m-0 font-mono text-[10px] tracking-[0.15em] text-[#a35e40]">
                      PHASE 1–2 ACTIVE
                    </p>
                    <h3 className="mt-2 mb-2 font-serif text-xl font-medium text-[#262923]">
                      Grounded AI lesson planning.
                    </h3>
                    <p className="m-0 text-xs leading-relaxed text-[#5c5d53]">
                      Every generated topic and checkpoint is validated with Pydantic and
                      anchored to exact PDF page citations. Interactive tutoring,
                      tldraw/KaTeX/Plotly whiteboards, and narrated lectures arrive in
                      upcoming milestones.
                    </p>
                  </aside>
                </div>

                <div className="flex min-w-0 flex-col gap-5">
                  {loadingDetail ? (
                    <div className="flex min-h-[320px] items-center justify-center rounded-[13px] border border-[#e4e0d6] bg-[#fbfaf6] p-8 text-sm text-[#77786e]">
                      <Loader2 className="mr-2 h-4 w-4 animate-spin text-[#a45d40]" />
                      Loading extracted document…
                    </div>
                  ) : activeDocument ? (
                    <>
                      <DocumentOverview document={activeDocument} />

                      <div
                        role="tablist"
                        aria-label="Document workspace views"
                        className="flex flex-wrap items-center gap-2 rounded-[11px] border border-[#e4e0d6] bg-[#f7f5ef] p-1.5 text-[#262923]"
                      >
                        <button
                          type="button"
                          role="tab"
                          aria-selected={activeTab === 'learning-path'}
                          onClick={() => {
                            setActiveTab('learning-path')
                            setReturnedFromCitation(false)
                          }}
                          className={`inline-flex flex-1 cursor-pointer items-center justify-center gap-2 rounded-[8px] px-4 py-2 text-xs font-medium ${
                            activeTab === 'learning-path'
                              ? 'bg-[#303c32] text-[#fffdf6]'
                              : 'bg-transparent text-[#4d5047] hover:bg-[#ece8dc]'
                          }`}
                        >
                          <Sparkles className="h-3.5 w-3.5" />
                          <span>AI Learning Path</span>
                          {lessons.length > 0 && (
                            <span className="rounded-full bg-white/15 px-1.5 py-0.5 font-mono text-[10px]">
                              {lessons.length}
                            </span>
                          )}
                        </button>

                        <button
                          type="button"
                          role="tab"
                          aria-selected={activeTab === 'source'}
                          onClick={() => setActiveTab('source')}
                          className={`inline-flex flex-1 cursor-pointer items-center justify-center gap-2 rounded-[8px] px-4 py-2 text-xs font-medium ${
                            activeTab === 'source'
                              ? 'bg-[#303c32] text-[#fffdf6]'
                              : 'bg-transparent text-[#4d5047] hover:bg-[#ece8dc]'
                          }`}
                        >
                          <BookOpenText className="h-3.5 w-3.5" />
                          <span>Source Document ({activeDocument.page_count} pages)</span>
                        </button>
                      </div>

                      {activeTab === 'learning-path' ? (
                        <div className="space-y-5">
                          <LessonGeneratorCard
                            document={activeDocument}
                            lessons={lessons}
                            activeLessonId={activeLesson?.lesson_id ?? null}
                            generating={generatingLesson}
                            generationStatus={generationStatus}
                            errorInfo={lessonErrorInfo}
                            onGenerate={handleGenerateLesson}
                            onSelectSavedLesson={(id) => void handleSelectSavedLesson(id)}
                          />
                          {activeLesson && (
                            <LessonPlanPanel
                              lesson={activeLesson}
                              sections={activeDocument.sections}
                              selectedTopicId={selectedTopicId}
                              onSelectTopic={setSelectedTopicId}
                              onInspectPage={handleInspectCitedPage}
                            />
                          )}
                        </div>
                      ) : (
                        <div className="space-y-4">
                          {returnedFromCitation && (
                            <div className="flex flex-wrap items-center justify-between gap-2 rounded-[9px] border border-[#dfc8b6] bg-[#f8efe7] px-4 py-2.5 text-xs text-[#6e3f23]">
                              <span>Inspecting source citation on Page {currentPage}.</span>
                              <button
                                type="button"
                                onClick={() => {
                                  setActiveTab('learning-path')
                                  setReturnedFromCitation(false)
                                }}
                                className="inline-flex cursor-pointer items-center gap-1 rounded bg-[#a45d40] px-2.5 py-1 font-medium text-white hover:bg-[#8d4c31]"
                              >
                                <ArrowLeft className="h-3 w-3" />
                                Back to Learning Path
                              </button>
                            </div>
                          )}
                          <div className="grid grid-cols-1 gap-5 xl:grid-cols-[310px_minmax(0,1fr)]">
                            <SectionOutline
                              sections={activeDocument.sections}
                              currentPage={currentPage}
                              onJumpToPage={setCurrentPage}
                            />
                            <PageTextExplorer
                              pages={activeDocument.pages}
                              currentPage={currentPage}
                              onSelectPage={setCurrentPage}
                            />
                          </div>
                        </div>
                      )}
                    </>
                  ) : (
                    <div className="flex min-h-[380px] flex-col items-center justify-center rounded-[13px] border border-dashed border-slate-700 bg-[#121a29] p-10 text-center">
                      <span className="text-3xl text-[#e07a5f]" aria-hidden="true">
                        ✳
                      </span>
                      <h2 className="mt-3 mb-2 font-serif text-2xl font-medium text-slate-100">
                        Ready for your first PDF
                      </h2>
                      <p className="m-0 max-w-md text-xs leading-relaxed text-slate-400">
                        Upload a textbook chapter, lecture slide deck, or research paper on the
                        left to inspect extracted pages and generate a structured AI learning
                        path.
                      </p>
                    </div>
                  )}
                </div>
              </section>
            </div>
          )}
        </main>

        <footer className="border-t border-slate-800/80 px-4 py-4 font-mono text-[10px] tracking-[0.08em] text-slate-500 sm:px-6 lg:px-8">
          <div className="mx-auto flex max-w-[1440px] flex-wrap justify-between gap-2">
            <span>AI LEARNING STUDIO · PERSONAL AI CLASSROOM</span>
            <span>LOCAL FASTAPI + SQLITE + PYMUPDF + PROVIDER ADAPTER</span>
          </div>
        </footer>
      </div>
    </div>
  )
}
