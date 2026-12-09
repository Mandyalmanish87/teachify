import { useCallback, useEffect, useState } from 'react'
import { Loader2 } from 'lucide-react'
import {
  deleteDocument,
  fetchHealth,
  getDocument,
  listDocuments,
  uploadDocument,
} from './api/documents'
import { DocumentLibrary } from './components/DocumentLibrary'
import { DocumentOverview } from './components/DocumentOverview'
import { PageTextExplorer } from './components/PageTextExplorer'
import { SectionOutline } from './components/SectionOutline'
import { TopBar } from './components/TopBar'
import { UploadPanel } from './components/UploadPanel'
import type { DocumentDetail, DocumentSummary, HealthStatus } from './types/document'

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

  const refreshDocuments = useCallback(async (selectId?: string) => {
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
      } else {
        setActiveDocument(null)
      }
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : 'Unable to connect to backend.')
    } finally {
      setLoadingList(false)
      setLoadingDetail(false)
    }
  }, [])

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
    try {
      const detail = await getDocument(documentId)
      setActiveDocument(detail)
      setCurrentPage(1)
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
        } else {
          setActiveDocument(null)
        }
      }
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : 'Failed to delete document.')
    } finally {
      setDeletingId(null)
    }
  }

  return (
    <main className="mx-auto max-w-[1220px] px-5 sm:px-9">
      <TopBar health={health} healthError={healthError} />

      <section className="py-10 text-center sm:py-12">
        <p className="m-0 font-mono text-[10px] tracking-[0.15em] text-[#a35e40]">
          YOUR PERSONAL AI CLASSROOM
        </p>
        <h1 className="mx-auto mt-3 mb-3 max-w-3xl text-4xl leading-[1.08] font-medium tracking-[-0.04em] text-[#262923] sm:text-5xl">
          Turn what you read{' '}
          <em className="font-serif font-medium text-[#a45d40]">into what you understand.</em>
        </h1>
        <p className="mx-auto max-w-[560px] text-sm leading-relaxed text-[#77786e]">
          Phase 1 foundation: upload educational PDFs, extract page-referenced text and headings,
          and browse documents stored locally in SQLite.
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
              PHASE 1 SCOPE
            </p>
            <h3 className="mt-2 mb-2 font-serif text-xl font-medium text-[#262923]">
              Document source of truth.
            </h3>
            <p className="m-0 text-xs leading-relaxed text-[#5c5d53]">
              Every heading and page snippet shown here is extracted directly from your PDF and
              persisted in SQLite. Lesson planning, interactive tutoring, whiteboard rendering,
              lectures, and quizzes will layer onto this verified foundation in upcoming phases.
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
                inspect extracted page text, document metadata, and detected headings.
              </p>
            </div>
          )}
        </div>
      </section>

      <footer className="mt-10 flex flex-wrap justify-between gap-4 border-t border-[#dedbd1] py-7 font-mono text-[10px] tracking-[0.08em] text-[#99978d]">
        <span>AI LEARNING STUDIO · PHASE 1</span>
        <span>LOCAL FASTAPI + SQLITE + PYMUPDF</span>
      </footer>
    </main>
  )
}
