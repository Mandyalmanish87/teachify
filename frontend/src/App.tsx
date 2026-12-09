import { useCallback, useEffect, useState } from 'react'
import { ArrowLeft, BookOpenText, Loader2, Sparkles } from 'lucide-react'
import {
  deleteDocument,
  fetchHealth,
  getDocument,
  listDocuments,
  uploadDocument,
} from './api/documents'
import { generateLesson, getLesson, listDocumentLessons } from './api/lessons'
import { DocumentLibrary } from './components/DocumentLibrary'
import { DocumentOverview } from './components/DocumentOverview'
import { LessonGeneratorCard } from './components/LessonPlanner/LessonGeneratorCard'
import { LessonPlanPanel } from './components/LessonPlanner/LessonPlanPanel'
import { PageTextExplorer } from './components/PageTextExplorer'
import { SectionOutline } from './components/SectionOutline'
import { TopBar } from './components/TopBar'
import { UploadPanel } from './components/UploadPanel'
import type { DocumentDetail, DocumentSummary, HealthStatus } from './types/document'
import type { LessonPlan, LessonPreferences, LessonSummary } from './types/lesson'

type WorkspaceTab = 'learning-path' | 'source'

export default function App() {
  const [health, setHealth] = useState<HealthStatus | null>(null)
  const [healthError, setHealthError] = useState('')
  const [documents, setDocuments] = useState<DocumentSummary[]>([])
  const [loadingList, setLoadingList] = useState(true)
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
  const [lessonError, setLessonError] = useState('')
  const [selectedTopicId, setSelectedTopicId] = useState<string | null>(null)

  const loadLessonsForDocument = useCallback(async (documentId: string) => {
    setLessonError('')
    setSelectedTopicId(null)
    try {
      const summaries = await listDocumentLessons(documentId)
      setLessons(summaries)
      if (summaries[0]) {
        const latestPlan = await getLesson(summaries[0].lesson_id)
        setActiveLesson(latestPlan)
        setSelectedTopicId(latestPlan.topics[0]?.id ?? null)
      } else {
        setActiveLesson(null)
      }
    } catch (err) {
      setLessons([])
      setActiveLesson(null)
      setLessonError(err instanceof Error ? err.message : 'Unable to load saved learning paths.')
    }
  }, [])

  const refreshDocuments = useCallback(
    async (selectId?: string) => {
      setLoadingList(true)
      try {
        const items = await listDocuments()
        setDocuments(items)
        const targetId = selectId ?? items[0]?.document_id
        if (targetId) {
          setLoadingDetail(true)
          const detail = await getDocument(targetId)
          setActiveDocument(detail)
          setCurrentPage(1)
          await loadLessonsForDocument(targetId)
        } else {
          setActiveDocument(null)
          setLessons([])
          setActiveLesson(null)
        }
      } catch (err) {
        setUploadError(err instanceof Error ? err.message : 'Unable to connect to backend.')
      } finally {
        setLoadingList(false)
        setLoadingDetail(false)
      }
    },
    [loadLessonsForDocument],
  )

  useEffect(() => {
    void (async () => {
      try {
        const status = await fetchHealth()
        setHealth(status)
        setHealthError('')
      } catch (err) {
        setHealth(null)
        setHealthError(err instanceof Error ? err.message : 'Backend unavailable')
      }
      await refreshDocuments()
    })()
  }, [refreshDocuments])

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
      setSelectedTopicId(null)
      setLessonError('')
      const items = await listDocuments()
      setDocuments(items)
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
      setUploadError(err instanceof Error ? err.message : 'Failed to load document.')
    } finally {
      setLoadingDetail(false)
    }
  }

  async function handleDeleteDocument(documentId: string) {
    setDeletingId(documentId)
    setUploadError('')
    try {
      await deleteDocument(documentId)
      const remaining = await listDocuments()
      setDocuments(remaining)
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
          setSelectedTopicId(null)
        }
      }
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : 'Failed to delete document.')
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
    setGeneratingLesson(true)
    setLessonError('')
    try {
      const generated = await generateLesson({
        document_id: activeDocument.document_id,
        selected_section_id: params.selectedSectionId,
        learning_preferences: params.preferences,
        force_regenerate: params.forceRegenerate,
      })
      setActiveLesson(generated)
      setSelectedTopicId(generated.topics[0]?.id ?? null)
      const summaries = await listDocumentLessons(activeDocument.document_id)
      setLessons(summaries)
    } catch (err) {
      setLessonError(
        err instanceof Error ? err.message : 'Failed to generate learning path.',
      )
    } finally {
      setGeneratingLesson(false)
    }
  }

  async function handleSelectSavedLesson(lessonId: string) {
    setLessonError('')
    try {
      const plan = await getLesson(lessonId)
      setActiveLesson(plan)
      setSelectedTopicId(plan.topics[0]?.id ?? null)
    } catch (err) {
      setLessonError(err instanceof Error ? err.message : 'Failed to load lesson plan.')
    }
  }

  function handleInspectCitedPage(pageNumber: number) {
    setCurrentPage(pageNumber)
    setActiveTab('source')
    setReturnedFromCitation(true)
  }

  return (
    <main className="mx-auto max-w-[1240px] px-5 sm:px-9">
      <TopBar health={health} healthError={healthError} />

      <section className="py-10 text-center sm:py-12">
        <p className="m-0 font-mono text-[10px] tracking-[0.15em] text-[#a35e40]">
          YOUR PERSONAL AI CLASSROOM
        </p>
        <h1 className="mx-auto mt-3 mb-3 max-w-3xl text-4xl leading-[1.08] font-medium tracking-[-0.04em] text-[#262923] sm:text-5xl">
          Turn what you read{' '}
          <em className="font-serif font-medium text-[#a45d40]">into what you understand.</em>
        </h1>
        <p className="mx-auto max-w-[590px] text-sm leading-relaxed text-[#77786e]">
          Upload educational PDFs, inspect extracted text and structure, and generate a
          page-grounded AI learning path with objectives, concepts, examples, and checkpoints.
        </p>
      </section>

      <section className="grid grid-cols-1 items-start gap-6 lg:grid-cols-[360px_minmax(0,1fr)]">
        <div className="flex flex-col gap-5">
          <UploadPanel busy={uploading} error={uploadError} onUpload={handleUpload} />
          <DocumentLibrary
            documents={documents}
            selectedId={activeDocument?.document_id ?? null}
            loadingList={loadingList}
            deletingId={deletingId}
            onSelect={(id) => void handleSelectDocument(id)}
            onDelete={(id) => void handleDeleteDocument(id)}
          />
          <aside className="rounded-[13px] border border-[#dedbd1] bg-[#eae9df] p-5">
            <p className="m-0 font-mono text-[10px] tracking-[0.15em] text-[#a35e40]">
              PHASE 1–2 ACTIVE
            </p>
            <h3 className="mt-2 mb-2 font-serif text-xl font-medium text-[#262923]">
              Grounded AI lesson planning.
            </h3>
            <p className="m-0 text-xs leading-relaxed text-[#5c5d53]">
              Every generated topic and checkpoint is validated with Pydantic and anchored to
              exact PDF page citations. Interactive tutoring, tldraw/KaTeX/Plotly whiteboards,
              and narrated lectures arrive in Phases 3–5.
            </p>
          </aside>
        </div>

        <div className="flex flex-col gap-5">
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
                className="flex flex-wrap items-center gap-2 rounded-[11px] border border-[#e4e0d6] bg-[#f7f5ef] p-1.5"
              >
                <button
                  type="button"
                  role="tab"
                  aria-selected={activeTab === 'learning-path'}
                  onClick={() => {
                    setActiveTab('learning-path')
                    setReturnedFromCitation(false)
                  }}
                  className={`inline-flex flex-1 cursor-pointer items-center justify-center gap-2 rounded-[8px] px-4 py-2 text-xs font-medium transition-colors ${
                    activeTab === 'learning-path'
                      ? 'bg-[#303c32] text-[#fffdf6]'
                      : 'text-[#4d5047] hover:bg-[#ece8dc]'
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
                  className={`inline-flex flex-1 cursor-pointer items-center justify-center gap-2 rounded-[8px] px-4 py-2 text-xs font-medium transition-colors ${
                    activeTab === 'source'
                      ? 'bg-[#303c32] text-[#fffdf6]'
                      : 'text-[#4d5047] hover:bg-[#ece8dc]'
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
                    error={lessonError}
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
            <div className="flex min-h-[380px] flex-col items-center justify-center rounded-[13px] border border-dashed border-[#d7d2c5] bg-[#fbfaf6]/80 p-10 text-center">
              <span className="text-3xl text-[#a45d40]" aria-hidden="true">
                ✳
              </span>
              <h2 className="mt-3 mb-2 font-serif text-2xl font-medium text-[#262923]">
                Ready for your first PDF
              </h2>
              <p className="m-0 max-w-md text-xs leading-relaxed text-[#77786e]">
                Upload a textbook chapter, lecture slide deck, or research paper on the left to
                inspect extracted pages and generate a structured AI learning path.
              </p>
            </div>
          )}
        </div>
      </section>

      <footer className="mt-10 flex flex-wrap justify-between gap-4 border-t border-[#dedbd1] py-7 font-mono text-[10px] tracking-[0.08em] text-[#99978d]">
        <span>AI LEARNING STUDIO · PHASE 2</span>
        <span>LOCAL FASTAPI + SQLITE + PYMUPDF + PROVIDER ADAPTER</span>
      </footer>
    </main>
  )
}
