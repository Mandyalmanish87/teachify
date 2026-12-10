import { useMemo, useState } from 'react'
import {
  AlertCircle,
  ArrowRight,
  Bookmark,
  BookOpen,
  BookOpenText,
  FileText,
  History,
  NotebookPen,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
} from 'lucide-react'
import type { DocumentWithLessonCount } from '../../types/dashboard'
import type { DocumentDetail } from '../../types/document'
import type {
  LessonHistoryRecord,
  LessonNoteRecord,
  LibraryTab,
  SavedLessonRecord,
} from '../../types/studyRecords'
import { formatBytes, formatShortDate } from '../../utils/format'
import {
  AllNotesTab,
  LessonHistoryTab,
  SavedLessonsTab,
} from '../StudyRecords/LibraryStudyRecordsSection'
import { UploadPanel } from '../UploadPanel'

interface LibraryViewProps {
  documents: DocumentWithLessonCount[]
  savedLessons?: SavedLessonRecord[]
  allNotes?: LessonNoteRecord[]
  lessonHistory?: LessonHistoryRecord[]
  activeTab?: LibraryTab
  onChangeTab?: (tab: LibraryTab) => void
  recordsLoading?: boolean
  recordsError?: string
  loading: boolean
  error: string
  uploading: boolean
  uploadProgress?: number | null
  maxUploadMb?: number
  uploadError: string
  lastUploaded?: DocumentDetail | null
  deletingId: string | null
  onRetry: () => void
  onUpload: (file: File) => Promise<DocumentDetail | null>
  onDismissUploadSuccess: () => void
  onOpenSourcePages: (documentId: string) => void
  onOpenKnowledge?: (documentId: string) => void
  onOpenDocumentClassroom: (documentId: string) => void
  onOpenLesson: (documentId: string, lessonId: string, options?: { openNotes?: boolean; subTab?: string }) => void
  onRemoveSavedLesson?: (savedId: string) => Promise<void>
  onDeleteNote?: (noteId: string) => Promise<void>
  onClearHistory?: () => Promise<void>
  onDeleteDocument: (documentId: string) => void
}

export function LibraryView({
  documents,
  savedLessons = [],
  allNotes = [],
  lessonHistory = [],
  activeTab: controlledTab,
  onChangeTab,
  recordsLoading = false,
  recordsError = '',
  loading,
  error,
  uploading,
  uploadProgress = null,
  maxUploadMb = 30,
  uploadError,
  lastUploaded = null,
  deletingId,
  onRetry,
  onUpload,
  onDismissUploadSuccess,
  onOpenSourcePages,
  onOpenKnowledge,
  onOpenDocumentClassroom,
  onOpenLesson,
  onRemoveSavedLesson,
  onDeleteNote,
  onClearHistory,
  onDeleteDocument,
}: LibraryViewProps) {
  const [internalTab, setInternalTab] = useState<LibraryTab>('documents')
  const [query, setQuery] = useState('')
  const currentTab = controlledTab ?? internalTab
  const setTab = (next: LibraryTab) => {
    setInternalTab(next)
    onChangeTab?.(next)
  }

  const filteredDocuments = useMemo(() => {
    const trimmed = query.trim().toLowerCase()
    if (!trimmed) return documents
    return documents.filter((doc) => {
      const lessonText = doc.lessons
        .map((lesson) => `${lesson.subject} ${lesson.overview}`)
        .join(' ')
      return `${doc.metadata.title} ${doc.filename} ${doc.metadata.subject} ${doc.metadata.author} ${lessonText}`
        .toLowerCase()
        .includes(trimmed)
    })
  }, [documents, query])

  return (
    <div className="mx-auto max-w-[1380px] space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[#e5dfd2] pb-5">
        <div>
          <p className="m-0 font-mono text-[10px] tracking-[0.16em] text-[#b85d38] uppercase">
            STUDY MATERIALS & SAVED LESSON PATHS
          </p>
          <h1 className="mt-1.5 mb-1 font-serif text-3xl font-medium tracking-[-0.02em] text-[#1f241d]">
            Your Study Library
          </h1>
          <p className="m-0 text-sm text-[#5c6155]">
            Open extracted chapters and pages, upload textbooks or notes, or jump directly to
            any saved whiteboard lesson.
          </p>
        </div>

        {currentTab === 'documents' && (
          <div className="relative w-full sm:w-80">
            <Search className="pointer-events-none absolute top-1/2 left-3.5 h-3.5 w-3.5 -translate-y-1/2 text-[#8d9084]" />
            <input
              type="search"
              aria-label="Filter study materials and lessons"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Filter PDFs or saved lessons…"
              className="w-full rounded-full border border-[#ded8ca] bg-[#fcfbf7] py-2 pr-4 pl-9 text-xs text-[#1f241d] placeholder:text-[#8d9084] focus:border-[#b85d38] focus:outline-none"
            />
          </div>
        )}
      </div>

      {/* Library Section Tabs */}
      <div
        role="tablist"
        aria-label="Library sections"
        className="inline-flex max-w-full flex-wrap items-center gap-1 rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-1"
      >
        {(
          [
            ['documents', `Documents & PDFs (${documents.length})`, BookOpen],
            ['saved', `Saved Lessons (${savedLessons.length})`, Bookmark],
            ['notes', `Personal Notes (${allNotes.length})`, NotebookPen],
            ['history', `Lesson History (${lessonHistory.length})`, History],
          ] as const
        ).map(([id, label, Icon]) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={currentTab === id}
            onClick={() => setTab(id)}
            className={`inline-flex cursor-pointer items-center gap-1.5 rounded-xl px-3.5 py-1.5 text-xs font-medium transition-colors ${
              currentTab === id
                ? 'bg-[#2d3b31] text-[#fcfbf7]'
                : 'text-[#4d5247] hover:bg-[#efece3] hover:text-[#1f241d]'
            }`}
          >
            <Icon className="h-3.5 w-3.5" />
            <span>{label}</span>
          </button>
        ))}
      </div>

      {currentTab === 'saved' && (
        <SavedLessonsTab
          savedLessons={savedLessons}
          loading={recordsLoading}
          error={recordsError}
          onOpenLesson={(rec) => onOpenLesson(rec.documentId, rec.lessonId)}
          onRemoveSaved={async (savedId) => {
            if (onRemoveSavedLesson) await onRemoveSavedLesson(savedId)
          }}
        />
      )}

      {currentTab === 'notes' && (
        <AllNotesTab
          notes={allNotes}
          loading={recordsLoading}
          error={recordsError}
          onOpenLessonNotes={(note) =>
            onOpenLesson(note.document_id, note.lesson_id, { openNotes: true })
          }
          onDeleteNote={async (noteId) => {
            if (onDeleteNote) await onDeleteNote(noteId)
          }}
        />
      )}

      {currentTab === 'history' && (
        <LessonHistoryTab
          history={lessonHistory}
          loading={recordsLoading}
          error={recordsError}
          onResumeLesson={(item) =>
            onOpenLesson(item.document_id, item.lesson_id, { subTab: item.sub_tab })
          }
          onClearHistory={async () => {
            if (onClearHistory) await onClearHistory()
          }}
        />
      )}

      {currentTab === 'documents' && (
      <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-[360px_minmax(0,1fr)]">
        <div className="min-w-0">
          <UploadPanel
            busy={uploading}
            progress={uploadProgress}
            maxUploadMb={maxUploadMb}
            error={uploadError}
            lastUploaded={lastUploaded}
            onUpload={onUpload}
            onOpenDocument={onOpenSourcePages}
            onDismissSuccess={onDismissUploadSuccess}
          />
        </div>

        <section className="min-w-0 space-y-4">
          {loading ? (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {[0, 1].map((idx) => (
                <div
                  key={idx}
                  className="h-56 animate-pulse rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7]"
                />
              ))}
            </div>
          ) : error ? (
            <div
              role="alert"
              className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#e3c3be] bg-[#fbefed] p-5 text-xs text-[#8f2e24]"
            >
              <div className="flex items-center gap-2">
                <AlertCircle className="h-4 w-4 shrink-0" />
                <span>{error}</span>
              </div>
              <button
                type="button"
                onClick={onRetry}
                className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#d6a39c] bg-white px-3 py-1.5 font-medium text-[#7c231a] hover:bg-[#f7dedb]"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Retry
              </button>
            </div>
          ) : filteredDocuments.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-[#d8d2c3] bg-[#fcfbf7] p-10 text-center">
              <FileText className="mx-auto h-7 w-7 text-[#9c998d]" />
              <p className="mt-2.5 mb-1 text-sm font-medium text-[#2d3129]">
                {query.trim()
                  ? `No study materials match "${query.trim()}"`
                  : 'Your library is empty'}
              </p>
              <p className="m-0 text-xs text-[#696d61]">
                {query.trim()
                  ? 'Clear the filter to see all indexed PDFs and saved lessons.'
                  : 'Upload an educational PDF on the left to extract its pages, headings, and chapters.'}
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {filteredDocuments.map((doc) => {
                const title = doc.metadata.title || doc.filename
                const isDeleting = deletingId === doc.document_id

                return (
                  <article
                    key={doc.document_id}
                    className="flex min-w-0 flex-col justify-between rounded-2xl border border-[#e3ddd0] bg-[#fcfbf7] p-5 shadow-[0_12px_32px_rgba(45,42,33,0.04)] transition-colors hover:border-[#c8bfad]"
                  >
                    <div className="min-w-0">
                      <div className="flex items-start justify-between gap-2">
                        <div className="flex min-w-0 items-center gap-2">
                          <BookOpen className="h-4 w-4 shrink-0 text-[#b85d38]" />
                          <h2 className="m-0 truncate font-serif text-lg font-medium text-[#1f241d]">
                            {title}
                          </h2>
                        </div>
                        <button
                          type="button"
                          disabled={isDeleting}
                          aria-label={`Delete ${title}`}
                          onClick={() => onDeleteDocument(doc.document_id)}
                          className="shrink-0 cursor-pointer rounded-lg p-1.5 text-[#8d8a7e] transition-colors hover:bg-[#fbefed] hover:text-[#9c3227] disabled:cursor-not-allowed disabled:opacity-45"
                          title="Delete PDF"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>

                      {doc.metadata.title && doc.metadata.title !== doc.filename && (
                        <p className="mt-1 mb-0 truncate font-mono text-[11px] text-[#787c70]">
                          {doc.filename}
                        </p>
                      )}

                      <p className="mt-2 mb-0 flex flex-wrap gap-x-3 gap-y-1 font-mono text-[11px] text-[#787c70]">
                        <span>{doc.page_count} pages</span>
                        <span>{doc.section_count} sections</span>
                        <span>{formatBytes(doc.file_size_bytes)}</span>
                        <span>{formatShortDate(doc.created_at)}</span>
                      </p>

                      <div className="mt-2 flex flex-wrap items-center gap-1.5 font-mono text-[10px]">
                        <span
                          className={`rounded-full px-2 py-0.5 ${
                            doc.extraction_status === 'failed'
                              ? 'bg-[#fbefed] text-[#8f2e24]'
                              : !doc.has_selectable_text
                                ? 'bg-[#faf0df] text-[#84531d]'
                                : 'bg-[#e8f1e7] text-[#355c37]'
                          }`}
                        >
                          {doc.extraction_status === 'failed'
                            ? 'Extraction failed'
                            : !doc.has_selectable_text
                              ? 'Image-only · Needs OCR'
                              : `${doc.text_page_count ?? doc.page_count}/${doc.page_count} text pages`}
                        </span>
                        {doc.extractor_version && (
                          <span className="rounded-full bg-[#efece3] px-2 py-0.5 text-[#6d7064]">
                            v{doc.extractor_version}
                          </span>
                        )}
                      </div>

                      {doc.lessons.length > 0 ? (
                        <div className="mt-4 space-y-1.5 border-t border-[#ede8dc] pt-3">
                          <span className="block font-mono text-[10px] tracking-[0.08em] text-[#436b4f] uppercase">
                            Saved Whiteboard Lessons ({doc.lessons.length})
                          </span>
                          <ul className="m-0 space-y-1.5 pl-0 list-none">
                            {doc.lessons.map((lesson) => (
                              <li key={lesson.lesson_id}>
                                <button
                                  type="button"
                                  onClick={() =>
                                    onOpenLesson(doc.document_id, lesson.lesson_id)
                                  }
                                  className="flex w-full cursor-pointer items-center justify-between gap-2 rounded-xl border border-[#ebe6da] bg-[#f8f6f0] px-3 py-2 text-left text-xs text-[#262b23] transition-colors hover:border-[#b85d38]/60 hover:bg-[#f6ece3]"
                                >
                                  <span className="truncate font-medium">
                                    {lesson.subject}
                                  </span>
                                  <span className="inline-flex shrink-0 items-center gap-1 font-mono text-[10px] text-[#787c70]">
                                    {lesson.topic_count}t
                                    <ArrowRight className="h-3 w-3 text-[#b85d38]" />
                                  </span>
                                </button>
                              </li>
                            ))}
                          </ul>
                        </div>
                      ) : (
                        <p className="mt-4 mb-0 rounded-xl border border-dashed border-[#dfd9cc] bg-[#f8f6f0] px-3 py-2.5 text-xs text-[#696d61]">
                          No lessons generated for this PDF yet.
                        </p>
                      )}
                    </div>

                    <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-[#ede8dc] pt-3.5">
                      <button
                        type="button"
                        onClick={() => onOpenSourcePages(doc.document_id)}
                        className="inline-flex flex-1 cursor-pointer items-center justify-center gap-1.5 whitespace-nowrap rounded-xl border border-[#ded8ca] bg-[#f6f3eb] px-3 py-2 text-xs font-medium text-[#2d3129] hover:border-[#b85d38]/60 hover:bg-[#efeae0]"
                      >
                        <BookOpenText className="h-3.5 w-3.5 text-[#436b4f]" />
                        <span>Read Pages</span>
                      </button>

                      {onOpenKnowledge && (
                        <button
                          type="button"
                          onClick={() => onOpenKnowledge(doc.document_id)}
                          className="inline-flex cursor-pointer items-center justify-center gap-1.5 whitespace-nowrap rounded-xl border border-[#ded8ca] bg-[#f6f3eb] px-3 py-2 text-xs font-medium text-[#2d3129] hover:border-[#b85d38]/60 hover:bg-[#f6ece3]"
                        >
                          <span>Knowledge</span>
                        </button>
                      )}

                      <button
                        type="button"
                        onClick={() => onOpenDocumentClassroom(doc.document_id)}
                        className="inline-flex flex-1 cursor-pointer items-center justify-center gap-1.5 whitespace-nowrap rounded-xl bg-[#2d3b31] px-3 py-2 text-xs font-medium text-[#fcfbf7] hover:bg-[#212b24]"
                      >
                        <Sparkles className="h-3.5 w-3.5 text-[#f2a679]" />
                        <span>
                          {doc.lessons.length > 0 ? 'Open Whiteboard' : 'Generate Lesson'}
                        </span>
                      </button>
                    </div>
                  </article>
                )
              })}
            </div>
          )}
        </section>
      </div>
      )}
    </div>
  )
}
